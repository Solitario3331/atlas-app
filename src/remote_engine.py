"""Local models for a PC that uses the graphics card of another PC (ollama_url.txt holds that PC's address).
Searching happens here; Get, Delete and answering happen on the other PC, through its Ollama.
It gives the page the same answers as engine.Engine, plus "pc" = what the other PC is called."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import engine as local
from engine import CATALOG, Cancelled, EngineError, fit_note

_QUIET = 600   # checking a big file can take minutes without a word


class RemoteEngine(local.Engine):
    whole_files = True   # Ollama cannot download models that are cut into several files

    def __init__(self, url, facts_file, home=local.HOME, log=lambda m: None):
        super().__init__(home=home, log=log, use_ollama_models=False)
        self.url = url.rstrip("/")
        self.on_ready = lambda: None   # nothing to announce: the address stays the other PC's
        try:
            d = json.loads(Path(facts_file).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        self.pc = str(d.get("pc") or "the other PC")
        self._facts = {"name": str(d.get("name") or ""), "vram": int(d.get("vram") or 24e9), "ram": int(d.get("ram") or 32e9), "nvidia": False}

    def hardware(self) -> dict:
        return self._facts

    # ---- talking to the other PC ----
    def _ask(self, path, body=None, method=None, timeout=4):
        req = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method=method)
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout)

    def _tags(self) -> list:
        with self._ask("/api/tags") as r:
            return json.loads(r.read()).get("models") or []

    # ---- which models came from this Atlas: only those may be deleted here ----
    def _mine(self) -> list:
        try:
            d = json.loads((self.home / "remote_models.json").read_text(encoding="utf-8"))
            return [str(x) for x in d] if isinstance(d, list) else []
        except (OSError, ValueError):
            return []

    def _set_mine(self, names) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        tmp = self.home / "remote_models.json.tmp"
        tmp.write_text(json.dumps(sorted(set(names))), encoding="utf-8")
        os.replace(tmp, self.home / "remote_models.json")

    # ---- downloads ----
    def _pull_name(self, m) -> str:
        """The name under which the other PC gets exactly the file that was picked."""
        name, sha, _size = m["files"][0]
        kind = local._QUANT.search(name)
        if kind:
            tag = kind.group(1).upper()
            try:
                d = local._get_json("https://huggingface.co/v2/%s/manifests/%s" % (m["repo"], tag))
                if any(x.get("digest") == "sha256:" + sha for x in d.get("layers") or []):
                    return "hf.co/%s:%s" % (m["repo"], tag)
            except (OSError, ValueError, AttributeError):
                pass
        return "hf.co/%s:%s" % (m["repo"], name.split("/")[-1])

    def get_model(self, mid) -> bool:
        m = next((x for x in CATALOG if x["id"] == mid), None) or self.hub.get(mid)
        return bool(m) and self._begin(mid, sum(f[2] for f in m["files"]), lambda s, c: self._pull(m, s, c))

    def _pull(self, m, step, cancelled) -> None:
        away = "%s does not answer. It must be on, and on the same Wi-Fi." % (self.pc[:1].upper() + self.pc[1:])
        try:
            before = {str(x.get("name")).lower() for x in self._tags()}
        except (OSError, ValueError):
            raise EngineError(away)
        name, parts, ok = self._pull_name(m), {}, False
        try:
            with self._ask("/api/pull", {"model": name, "stream": True}, timeout=_QUIET) as r:
                for line in r:
                    if cancelled():
                        raise Cancelled()   # closing the line stops the download there; what is there is kept for next time
                    d = json.loads(line or b"{}")
                    if d.get("error"):
                        raise EngineError(self._plain(d["error"]))
                    if d.get("digest") and d.get("completed"):
                        step(d["completed"] - parts.get(d["digest"], 0))
                        parts[d["digest"]] = d["completed"]
                    ok = ok or d.get("status") == "success"
        except urllib.error.HTTPError as exc:
            raise EngineError(self._plain(exc.read().decode("utf-8", "replace")))
        except (OSError, ValueError) as exc:
            self.log("remote download %s: %r" % (name, exc))
            raise EngineError("The download stopped. Is %s still on? Try again, it goes on where it was." % self.pc)
        if not ok:
            raise EngineError("The download stopped. Try again, it goes on where it was.")
        if name.lower() not in before:
            self._set_mine(self._mine() + [name])

    def _plain(self, text) -> str:
        self.log("remote download: " + str(text)[:300])
        low = str(text).lower()
        if "space" in low or "disk" in low:
            return "Not enough free space on %s." % self.pc
        if "newer version" in low or "412" in low:
            return "This model needs a newer Ollama on %s." % self.pc
        return "%s could not download this model. Try another one." % (self.pc[:1].upper() + self.pc[1:])

    def remove(self, name) -> bool:
        """Only a model that was downloaded with this Atlas; the ones of the other PC's owner stay."""
        mine = self._mine()
        if name.lower() not in {x.lower() for x in mine}:
            return False
        try:
            self._ask("/api/delete", {"model": name}, "DELETE", 30).close()
        except urllib.error.HTTPError as exc:
            if exc.code != 404:   # 404 = it was already gone
                return False
        except OSError:
            return False
        self._set_mine([x for x in mine if x.lower() != name.lower()])
        return True

    # ---- not here: the other PC has everything it needs ----
    def ready(self) -> bool:
        return True

    def get_pack(self, kind) -> bool:
        return False

    def setup(self) -> bool:
        return False

    def link_file(self, path) -> str:
        raise EngineError("A model file on this PC cannot be used: models run on %s." % self.pc)

    def state(self) -> dict:
        hw, away, tags, now = self.hardware(), False, [], []
        try:
            tags = self._tags()
            with self._ask("/api/ps") as r:
                now = json.loads(r.read()).get("models") or []
        except (OSError, ValueError):
            away = True
        have = [m for m in tags if m.get("name") and "embedding" not in (m.get("capabilities") or []) and "embed" not in m["name"].lower()]
        mine = {x.lower() for x in self._mine()}
        names = {m["name"].lower() for m in have}
        repos = {n.split("/", 1)[1].rsplit(":", 1)[0] for n in names if n.startswith(("hf.co/", "huggingface.co/"))}
        run = next((m for m in now if "embed" not in str(m.get("name")).lower()), {})
        size, card = run.get("size") or 0, run.get("size_vram") or 0

        def dl(jid):
            j = self.jobs.get(jid)
            return {"pct": min(100, int(100 * j["done"] / max(1, j["total"]))), "error": j["error"], "running": j["running"], "starting": False} if j else None

        def there(c):
            return c["id"].lower() in names or c["repo"].lower() in repos
        return {
            "pc": self.pc, "away": away,
            "have": ["hf:" + m["name"].split("/", 1)[1].rsplit(":", 1)[0] for m in have if m["name"].lower().startswith(("hf.co/", "huggingface.co/"))]
                    + [j for j, m in list(self.hub.items()) if m["repo"].lower() in repos] + [c["id"] for c in CATALOG if there(c)],
            "found": [{"id": j, "label": self.hub[j]["label"].replace("-", " "), "size": sum(f[2] for f in self.hub[j]["files"]), "dl": dl(j)}
                      for j in list(self.jobs) if j in self.hub],
            "best": None, "fresh": "", "base_dl": None, "ready": True,
            "card": hw["name"], "vram": hw["vram"], "ram": hw["ram"], "nvidia": False, "cuda": True, "cuda_mb": 0, "cuda_dl": None,
            "loaded": run.get("name", ""), "where": "" if not run else "card" if card >= size * 0.98 else "both" if card else "cpu",
            "models": [{"name": m["name"], "size": m.get("size") or 0, "own": m["name"].lower() in mine, "linked": False} for m in have],
            "more": [] if away else [{"id": c["id"], "label": c["label"], "note": c["note"], "size": sum(f[2] for f in c["files"]),
                                      "fit": fit_note(sum(f[2] for f in c["files"]), hw["vram"], hw["ram"]), "dl": dl(c["id"])}
                                     for c in CATALOG if not there(c) or c["id"] in self.jobs]}
