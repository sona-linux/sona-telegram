# Sona Telegram: whether it starts when you log in.
#
# The package brings a login entry for everyone on the computer
# (/etc/xdg/autostart/sona-telegram.desktop). You switch it off, for
# yourself only, with a copy of it in ~/.config/autostart that says
# Hidden=true: the freedesktop way, which GNOME, KDE, MATE and Sona's own
# desktop all keep to. Sona Manager's Startup Programs page writes the
# same file, so both always agree.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import os

FILE = "sona-telegram.desktop"
OFF_KEYS = ("X-GNOME-Autostart-enabled", "X-MATE-Autostart-enabled", "X-Sona-Autostart-enabled")
SWITCHES = ("Hidden",) + OFF_KEYS

# When the package brought no entry (a run from the source folder).
ENTRY = """[Desktop Entry]
Type=Application
Name=Sona Telegram
Comment=Tells you about new Telegram messages while its window is closed
Exec=sona-telegram --background
Icon=sona-telegram
Terminal=false
"""


def user_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "autostart", FILE)


def system_path():
    """The login entry the package brought, or None."""
    for folder in (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":"):
        path = os.path.join(folder, "autostart", FILE)
        if folder and os.path.exists(path):
            return path
    return None


def lines_of(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return []


def entry(path):
    """The keys of a desktop entry; {} when it says nothing."""
    out, inside = {}, False
    for line in lines_of(path) if path else []:
        line = line.strip()
        if line.startswith("["):
            inside = line == "[Desktop Entry]"
        elif inside and "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            out.setdefault(key.strip(), value.strip())
    return out


def enabled(keys):
    return bool(keys) and keys.get("Hidden", "false").lower() != "true" \
        and all(keys.get(k, "true").lower() != "false" for k in OFF_KEYS)


def is_on():
    """Whether Sona Telegram starts when you log in. An entry of yours
    counts before the package's."""
    return enabled(entry(user_path()) or entry(system_path()))


def fixed():
    """Whether your entry is a link into something that can't be changed
    here (Home Manager puts such links there)."""
    return os.path.realpath(user_path()).startswith("/nix/store/")


def switch(on):
    """Switches it, for you only. OSError when that can't be written."""
    mine, base = user_path(), system_path()
    if fixed():
        raise OSError("your own system settings decide that")
    if on and base and enabled(entry(base)):
        # Back to how it comes.
        if os.path.lexists(mine):
            os.remove(mine)
        return
    lines = (lines_of(mine) if entry(mine) else []) or (lines_of(base) if base else []) \
        or ENTRY.splitlines()
    out = []
    for line in lines:
        if line.split("=")[0].strip() in SWITCHES:
            continue
        out.append(line)
        if line.strip() == "[Desktop Entry]":
            out.append("Hidden=" + ("false" if on else "true"))
    os.makedirs(os.path.dirname(mine), exist_ok=True)
    tmp = mine + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(tmp, mine)
