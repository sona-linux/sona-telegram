# SPDX-License-Identifier: GPL-3.0-or-later
"""Whether you want to be left alone (quiet.py), on each desktop."""

import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import helpers
from gi.repository import Gio, GLib

from sona_telegram import quiet

assert helpers.HERE  # it puts the program on the path


class QuietTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="tg-quiet-")
        self.addCleanup(folder.cleanup)
        self.folder = os.path.join(folder.name, "sona")
        self.on("Sona", XDG_CONFIG_HOME=folder.name)

    def on(self, names, **more):
        """The desktop that is used, as it calls itself."""
        env = mock.patch.dict(os.environ, dict(more, XDG_CURRENT_DESKTOP=names))
        env.start()
        self.addCleanup(env.stop)

    def test_sona(self):
        self.assertFalse(quiet.quiet())
        os.makedirs(self.folder)
        for words, told in (('{"quiet": true}', True), ('{"quiet": false}', False), ("{}", False), ("[]", False),
                            ("no JSON", False)):
            with open(os.path.join(self.folder, "notifications.json"), "w") as f:
                f.write(words)
            self.assertIs(quiet.quiet(), told, words)

    def settings(self, there, value):
        """there: whether this computer has these settings."""
        asked = []
        schema = SimpleNamespace(has_key=lambda key: asked.append(key) or there)
        source = SimpleNamespace(lookup=lambda name, _up: asked.append(name) or schema)
        made = SimpleNamespace(get_boolean=lambda key: asked.append(key) or value)
        with mock.patch.object(quiet, "Gio", SimpleNamespace(
                SettingsSchemaSource=SimpleNamespace(get_default=lambda: source if there is not None else None),
                Settings=SimpleNamespace(new=lambda name: asked.append(name) or made))):
            return quiet.quiet(), asked

    def test_the_settings_of_a_desktop(self):
        for names, name, key, silent in (
                ("GNOME", "org.gnome.desktop.notifications", "show-banners", False),
                ("ubuntu:GNOME", "org.gnome.desktop.notifications", "show-banners", False),
                ("MATE", "org.mate.NotificationDaemon", "do-not-disturb", True),
                ("X-Cinnamon", "org.cinnamon.desktop.notifications", "display-notifications", False)):
            self.on(names)
            self.assertEqual(self.settings(True, silent), (True, [name, key, name, key]), names)
            self.assertFalse(self.settings(True, not silent)[0], names)
            # Asking for settings that are not there would end the program.
            self.assertEqual(self.settings(False, silent), (False, [name, key]), names)
            self.assertEqual(self.settings(None, silent), (False, []), names)
        self.on("XFCE")
        self.assertEqual(self.settings(True, True), (False, []))

    def test_plasma(self):
        self.on("KDE")

        class Bus:
            def call_sync(self, name, _path, _interface, _method, words, _kind, flags, _ms, _stop):
                if value is None:
                    raise GLib.Error("nobody there")
                assert flags == Gio.DBusCallFlags.NO_AUTO_START and words.unpack() == (name, "Inhibited")
                return GLib.Variant("(v)", (GLib.Variant("b", value),))
        for value in (True, False, None):
            with mock.patch.object(quiet.Gio, "bus_get_sync", lambda _kind: Bus()):
                self.assertIs(quiet.quiet(), value is True)


if __name__ == "__main__":
    unittest.main()
