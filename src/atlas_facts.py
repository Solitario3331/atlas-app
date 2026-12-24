"""What Atlas itself is and can do, in one place. Every model gets this text (Claude through app.py, all others through agent.py).
A new feature in Atlas = add it here, then every model knows it."""
import json
import os
from pathlib import Path


def models_dir() -> str:
    """Where Atlas keeps downloaded models on this PC."""
    home = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Atlas"
    try:
        chosen = json.loads((home / "engine.json").read_text(encoding="utf-8")).get("models_dir")
    except (OSError, ValueError, AttributeError):
        chosen = ""
    return str(Path(chosen or home / "models"))


ROOT = Path(__file__).resolve().parent.parent


def remote_pc() -> str:
    """What the PC is called whose graphics card runs the models ("" = models run on this PC)."""
    if not (ROOT / "ollama_url.txt").exists():
        return ""
    try:
        return str(json.loads((ROOT / "remote_pc.json").read_text(encoding="utf-8")).get("pc") or "") or "the other PC"
    except (OSError, ValueError, AttributeError):
        return "the other PC"


def text(local=True) -> str:
    """local=False: a copy of Atlas without models on the PC."""
    out = ("ABOUT ATLAS (facts, for when the user asks what Atlas can do or how; when they say \"here\" or \"on Atlas\" they mean this app;"
           " do not bring it up unprompted): ")
    pc = remote_pc() if local else ""
    if pc:
        out += ("LOCAL MODELS: here they run on " + pc + " (its graphics card, over the home Wi-Fi), not on this PC; that PC must be on. Nothing has to be"
                " installed on this PC for them. To get a model: open the model menu (the button in the message box), type any name in its search box,"
                " press the round download arrow (Get) next to the model, and keep Atlas open while it downloads to " + pc + ". The same is in"
                " Settings > Local models: a search over Hugging Face (any free chat model in the GGUF format; a pasted link works too) where each"
                " result says how it fits " + pc + ". A downloaded model appears in the model menu; models downloaded here can be deleted there again."
                " \"Uncensored\" models are hidden in the search until the user turns them on in Settings > Local models. ")
    elif local:
        out += ("LOCAL MODELS: Atlas runs models on this PC with its OWN built-in engine (llama.cpp). Ollama, LM Studio or any other program"
                " is NOT needed, so never tell the user to install one or to run `ollama pull`; models they already have in Ollama also show up."
                " To get a model: open the model menu (the button in the message box), type any name in its search box, press the round download arrow (Get) next to the model, and keep Atlas open while it downloads. The same is in Settings > Local models, with more: \"Set up the best model for this PC\" (one click), a search over"
                " Hugging Face (any free chat model in the GGUF format; a pasted link works too) where each result says how it fits this PC and has the same download arrow (Atlas picks the right version/size of the model by itself, there is nothing to choose), and \"Add a model file\" for a .gguf they"
                " already have. A downloaded model appears in the model menu. \"Uncensored\" models are hidden in the search until the user turns them on in Settings > Local models. Downloads are kept in "
                + models_dir() + ". One model is loaded at a time and leaves the graphics card after 5 idle minutes. A model bigger than the"
                " graphics card's memory still runs if there is enough RAM, but slowly; Atlas marks how each one fits. When asked which model"
                " to get, name one that fits this PC and the words to type in that search box (just the name, for example deepseek r1 32b). ")
    return out + (
        "MODEL MENU: Claude models, online models" + (" and local models" if local else "") + "; Effort next to it."
        " WEB: every model here can search the web by itself. CALL AN AGENT: typing @ in the message box and picking a name (for example @Chef)"
        " brings that agent into the same chat; it knows everything said so far and answers until the user clicks the x on its name."
        " LEFT BAR: Chats, New chat, Agents (ready-made helpers, or make your own), Connections (Gmail, Notion and other services), light / dark;"
        " an incognito chat is next to New chat. RIGHT PANEL: Overview, Preview, Browser, Files and Terminal tabs."
        " SETTINGS (open it by typing /settings in the message box, or with the menu button at the top left: File > Settings; there is no Settings button on the left bar): updates, look (light / dark), chat, " + ("local models, " if local else "") + "memory, scheduled tasks, usage, shortcuts."
        " COMMANDS: typing / shows them all (for example /export pdf, /schedule, /undo, /pictures, /btw)."
        " If a question about Atlas is not answered here, check it if you can, else say you are not sure; do not guess.")
