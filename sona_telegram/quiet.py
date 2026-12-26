# SPDX-License-Identifier: GPL-3.0-or-later
"""Whether you want to be left alone: the "do not disturb" of your desktop.

As long as it is on, nothing sounds, nothing is said, and a call does not
ring. What came is there when you look at the window.
"""

import json
import os

from gi.repository import Gio, GLib

from . import config

# Which desktop: where its settings have it, and what stands there when you
# do not want to be disturbed.
SETTINGS = {
    "GNOME": ("org.gnome.desktop.notifications", "show-banners", False),
    "MATE": ("org.mate.NotificationDaemon", "do-not-disturb", True),
    "X-Cinnamon": ("org.cinnamon.desktop.notifications", "display-notifications", False),
}
NOTICES = "org.freedesktop.Notifications"


def quiet():
    return sona() or desktop()


def sona():
    """Sona's own (sona-notify quiet on)."""
    base = os.environ.get("XDG_CONFIG_HOME") or config.home(".config")
    try:
        with open(os.path.join(base, "sona", "notifications.json"), encoding="utf-8") as f:
            return bool(json.load(f).get("quiet"))
    except (OSError, ValueError, AttributeError):
        return False


def desktop():
    names = os.environ.get("XDG_CURRENT_DESKTOP", "").split(":")
    for schema, key, value in (SETTINGS[name] for name in names if name in SETTINGS):
        source = Gio.SettingsSchemaSource.get_default()
        found = source and source.lookup(schema, True)
        return bool(found and found.has_key(key)) and Gio.Settings.new(schema).get_boolean(key) is value
    return "KDE" in names and plasma()


def plasma():
    """KDE's part for notices knows it."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        got = bus.call_sync(NOTICES, "/org/freedesktop/Notifications", "org.freedesktop.DBus.Properties", "Get",
                            GLib.Variant("(ss)", (NOTICES, "Inhibited")), GLib.VariantType("(v)"),
                            Gio.DBusCallFlags.NO_AUTO_START, 500, None)
    except GLib.Error:
        return False
    return got.unpack()[0] is True
