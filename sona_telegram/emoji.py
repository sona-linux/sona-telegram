# Sona Telegram: emoji and their names, to choose and to find them.
#
# The names are the ones GTK's own emoji chooser has (made from Unicode's
# list), in its order: faces first, then hands, people, animals, food...
# Without them, the names Python knows for the common ones.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import unicodedata

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402,F401  (Gtk brings its resources)

RESOURCE = "/org/gtk/libgtk/emoji/en.data"
COMMON = "😀😃😄😁😆😅😂🙂🙃😉😊😇🥰😍😘😋😜🤔😐😴😎😢😭😡👍👎👏🙏💪👋❤️🎉🔥✨✅❌"

everything = []         # (emoji, name, words to find it by)


def load():
    """All of them, read once."""
    if everything:
        return everything
    try:
        data = Gio.resources_lookup_data(RESOURCE, Gio.ResourceLookupFlags.NONE)
        for entry in GLib.Variant.new_from_bytes(GLib.VariantType.new("a(ausasu)"), data, True).unpack():
            codes, name, words = entry[0], entry[1], entry[2]
            # A 0 stands where a skin colour may be: left out, it is yellow.
            text = "".join(chr(c) for c in codes if c)
            everything.append((text, name.lower(), [w.lower() for w in words]))
    except (GLib.Error, TypeError, ValueError, IndexError):
        pass
    if not everything:
        for c in COMMON:
            if c != "\ufe0f":
                everything.append((c, unicodedata.name(c, "emoji").lower(), []))
    return everything


def find(letters, limit=40):
    """(emoji, name) of those with these letters, the best ones first."""
    letters = letters.lower().replace("_", " ").replace("-", " ").strip()
    if not letters:
        return []
    ranked = []
    for n, (text, name, words) in enumerate(load()):
        plain = name.replace("-", " ")
        if plain == letters:
            rank = 0
        elif plain.startswith(letters):
            rank = 1
        elif any(w.startswith(letters) for w in plain.split()):
            rank = 2
        elif any(w == letters for w in words):
            rank = 3
        elif any(w.startswith(letters) for w in words):
            rank = 4
        else:
            continue
        ranked.append((rank, n, text, name))
    ranked.sort()
    return [(text, name) for _r, _n, text, name in ranked[:limit]]


def name_of(text):
    """An emoji's name, or "" when it is not known."""
    bare = text.replace("\ufe0f", "")
    for one, name, _words in load():
        if one.replace("\ufe0f", "") == bare:
            return name
    return ""
