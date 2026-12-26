# Sona Telegram: formatted text.
#
# Telegram writes formatted text as plain text and a list of entities
# (bold from here to there, a link, a mention...), counted in UTF-16 code
# units: an emoji counts as two. Here are the ways between that, the
# message box, and what is read aloud. No window in here.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

STYLES = {
    "bold": "textEntityTypeBold",
    "italic": "textEntityTypeItalic",
    "underline": "textEntityTypeUnderline",
    "strike": "textEntityTypeStrikethrough",
    "mono": "textEntityTypeCode",
    "spoiler": "textEntityTypeSpoiler",
    "quote": "textEntityTypeBlockQuote",
}
STYLE_OF = {v: k for k, v in STYLES.items()}
STYLE_OF.update({"textEntityTypePre": "mono", "textEntityTypePreCode": "mono",
                 "textEntityTypeExpandableBlockQuote": "quote"})


def units(text):
    """How many UTF-16 code units a text has."""
    return len(text) + sum(1 for c in text if ord(c) > 0xFFFF)


def index_of(text, count):
    """The place in text after so many UTF-16 code units."""
    seen = 0
    for i, c in enumerate(text):
        if seen >= count:
            return i
        seen += 2 if ord(c) > 0xFFFF else 1
    return len(text)


def plain(text):
    return {"@type": "formattedText", "text": text, "entities": []}


def pieces(formatted):
    """(start, end, type) of each entity, in places of the text."""
    formatted = formatted or {}
    text = formatted.get("text", "")
    out = []
    for e in formatted.get("entities") or []:
        start = index_of(text, e.get("offset", 0))
        end = index_of(text, e.get("offset", 0) + e.get("length", 0))
        out.append((start, end, e.get("type") or {}))
    return out


def make(text, spans):
    """A formattedText from text and (start, end, type) spans. Spaces and
    empty lines around the text go, and the spans move along."""
    left = len(text) - len(text.lstrip())
    kept = text.strip()
    out = []
    for start, end, kind in spans:
        start, end = max(0, start - left), min(len(kept), end - left)
        if start < end:
            out.append({"@type": "textEntity", "offset": units(kept[:start]),
                        "length": units(kept[start:end]), "type": kind})
    out.sort(key=lambda e: (e["offset"], -e["length"]))
    return {"@type": "formattedText", "text": kept, "entities": out}


def cut(formatted, start, end):
    """The part of a formattedText between two places of its text."""
    text = (formatted or {}).get("text", "")
    spans = [(max(s, start) - start, min(e, end) - start, kind) for s, e, kind in pieces(formatted)
             if s < end and e > start]
    return make(text[start:end], spans)


def split(formatted, limit):
    """A long text as several that Telegram takes, cut between lines or
    words."""
    text = (formatted or {}).get("text", "")
    if units(text) <= limit:
        return [formatted]
    out, start = [], 0
    while start < len(text):
        end = start + index_of(text[start:], limit)
        if end < len(text):
            for sign in ("\n", " "):
                at = text.rfind(sign, start + 1, end)
                if at > start + limit // 2:
                    end = at
                    break
        part = cut(formatted, start, end)
        if part["text"]:
            out.append(part)
        start = max(end, start + 1)
    return out


def spoken(formatted, revealed=False):
    """The text as it is read aloud: hidden text says that it is hidden,
    until it is shown."""
    formatted = formatted or {}
    text = formatted.get("text", "") if isinstance(formatted, dict) else ""
    if revealed or not text:
        return text
    hidden = [(s, e) for s, e, kind in pieces(formatted) if kind.get("@type") == "textEntityTypeSpoiler"]
    for start, end in sorted(hidden, reverse=True):
        text = text[:start] + "(hidden text)" + text[end:]
    return text


def has_hidden(formatted):
    return any(kind.get("@type") == "textEntityTypeSpoiler" for _s, _e, kind in pieces(formatted))


def links(formatted):
    """What can be opened in a text: (words, kind, value), each once. kind
    is url, user, mention, hashtag, command, email or phone."""
    text = (formatted or {}).get("text", "")
    out, seen = [], set()
    for start, end, t in pieces(formatted):
        words, kind = text[start:end], t.get("@type", "")
        found = {
            "textEntityTypeUrl": ("url", words),
            "textEntityTypeTextUrl": ("url", t.get("url", "")),
            "textEntityTypeMentionName": ("user", t.get("user_id", 0)),
            "textEntityTypeMention": ("mention", words.lstrip("@")),
            "textEntityTypeHashtag": ("hashtag", words),
            "textEntityTypeCashtag": ("hashtag", words),
            "textEntityTypeBotCommand": ("command", words),
            "textEntityTypeEmailAddress": ("email", words),
            "textEntityTypePhoneNumber": ("phone", words),
        }.get(kind)
        if found and found[1] and found not in seen:
            seen.add(found)
            out.append((words,) + found)
    return out


def as_url(value):
    """A web address as a browser wants it."""
    value = (value or "").strip()
    head = value.split(":", 1)[0].lower()
    if ":" in value and head.isalpha() and head in ("http", "https", "tg", "ton", "tonsite", "mailto", "tel", "ftp"):
        return value
    return "https://" + value


# ---------- the message box (a Gtk.TextBuffer) ----------

def buffer_text(buf):
    return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)


def from_buffer(buf):
    """What was typed, as a formattedText. Tags of the buffer: a style's
    name, "link:ADDRESS" or "user:NUMBER"."""
    text = buffer_text(buf)
    spans, opened = [], {}
    place = buf.get_start_iter()
    while True:
        here = place.get_offset()
        for tag in place.get_toggled_tags(False):
            name = tag.get_property("name") or ""
            if name in opened:
                spans.append((opened.pop(name), here, tag_type(name)))
        for tag in place.get_toggled_tags(True):
            name = tag.get_property("name") or ""
            if tag_type(name):
                opened[name] = here
        if place.is_end() or not place.forward_to_tag_toggle(None):
            if place.is_end() and not opened:
                break
            place = buf.get_end_iter()
            for name, start in opened.items():
                spans.append((start, place.get_offset(), tag_type(name)))
            break
    return make(text, spans)


def tag_type(name):
    if name in STYLES:
        return {"@type": STYLES[name]}
    if name.startswith("link:"):
        return {"@type": "textEntityTypeTextUrl", "url": name[5:]}
    if name.startswith("user:"):
        return {"@type": "textEntityTypeMentionName", "user_id": int(name[5:])}
    return None


def to_buffer(buf, formatted, tag):
    """Fills the message box. tag(name) gives the buffer's tag."""
    formatted = formatted or plain("")
    buf.set_text(formatted.get("text", ""))
    for start, end, kind in pieces(formatted):
        t = kind.get("@type", "")
        name = STYLE_OF.get(t)
        if t == "textEntityTypeTextUrl":
            name = "link:" + kind.get("url", "")
        elif t == "textEntityTypeMentionName":
            name = "user:%d" % kind.get("user_id", 0)
        if name:
            buf.apply_tag(tag(name), buf.get_iter_at_offset(start), buf.get_iter_at_offset(end))
    buf.place_cursor(buf.get_end_iter())
