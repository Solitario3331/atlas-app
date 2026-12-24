import re

def strip_tag(text: str) -> tuple:
    if not text:
        return (None, text)
    m = re.match(r'^\[([A-Za-z]+)\] (.*)$', text, re.DOTALL)
    if m:
        return (m.group(1), m.group(2))
    return (None, text)


def build_context(messages, since_tag=None, max_messages=12, per_msg=500, max_chars=3000) -> str:
    if not messages:
        return ""

    kept = list(messages)

    if since_tag is not None:
        last_idx = -1
        for i, msg in enumerate(kept):
            if msg.get("role") == "assistant":
                tag, _ = strip_tag(msg.get("text", ""))
                if tag == since_tag:
                    last_idx = i
        if last_idx != -1:
            kept = kept[last_idx + 1:]
        # Check if any assistant message remains
        has_assistant = any(m.get("role") == "assistant" for m in kept)
        if not has_assistant:
            return ""

    # Take last max_messages
    if len(kept) > max_messages:
        kept = kept[-max_messages:]

    lines = []
    for msg in kept:
        role = msg.get("role")
        text = msg.get("text", "")
        if role == "user":
            body = text
        else:
            _, body = strip_tag(text)
        # Collapse newlines to single spaces
        body = body.replace("\n", " ").replace("\r", " ")
        body = body.strip()
        if not body:
            continue
        if len(body) > per_msg:
            body = body[:per_msg] + "..."
        label = "You" if role == "user" else "Atlas"
        lines.append(f"{label}: {body}")

    if not lines:
        return ""

    # Drop oldest lines until fits max_chars
    while len(lines) > 1 and sum(len(l) for l in lines) + (len(lines) - 1) > max_chars:
        lines.pop(0)

    head = "Earlier in this chat (background only, do not repeat or redo it):" + "\n"
    return head + "\n".join(lines) + "\n\n"


def full_context(messages, since_tag=None, speaker=None, max_chars=24000, recent=6000, older=1500) -> str:
    """The chat for a model that joins it (or has no memory of its own): as much as fits, newest first, line breaks kept.
    speaker(message) = the name shown for an answer. When something is left out, your first message stays (it holds the goal)."""
    kept = list(messages or [])
    if since_tag is not None:
        last = max((i for i, m in enumerate(kept) if m.get("role") == "assistant" and strip_tag(m.get("text", ""))[0] == since_tag), default=-1)
        kept = kept[last + 1:]
        if not any(m.get("role") == "assistant" for m in kept):
            return ""
    lines = []
    for n, m in enumerate(kept):
        user = m.get("role") == "user"
        body = ((m.get("text") or "") if user else (strip_tag(m.get("text", ""))[1] or "")).strip()
        if not body:
            continue
        lim = recent if len(kept) - n <= 6 else older
        body = body if len(body) <= lim else body[:lim].rstrip() + "..."
        lines.append((user, ("User" if user else (speaker(m) if speaker else "") or "Assistant") + ": " + body))
    if not lines:
        return ""
    out, size, cut = [], 0, 0
    for i in range(len(lines) - 1, -1, -1):
        if out and size + len(lines[i][1]) > max_chars:
            cut = i + 1
            break
        out.insert(0, lines[i][1])
        size += len(lines[i][1]) + 2
    if cut:
        first = next((i for i in range(cut) if lines[i][0]), None)
        left = cut - (first is not None)
        head = [lines[first][1][:older]] if first is not None else []
        out = head + (["(%d messages in between are left out)" % left] if left else []) + out
    return "Earlier in this chat (background only, do not repeat or redo it):\n" + "\n\n".join(out) + "\n\n"
