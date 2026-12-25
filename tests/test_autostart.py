"""Starting when you log in: the switch in Sona Telegram's own Settings.

Everything is in a folder made for the test; the person's own
~/.config/autostart is never read or written."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sona_telegram import autostart  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


class Autostart(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = os.path.join(self.tmp.name, "config")
        self.system = os.path.join(self.tmp.name, "xdg")
        env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.config, "XDG_CONFIG_DIRS": self.system,
                                           "HOME": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.mine = os.path.join(self.config, "autostart", "sona-telegram.desktop")
        self.theirs = os.path.join(self.system, "autostart", "sona-telegram.desktop")

    def package(self):
        os.makedirs(os.path.dirname(self.theirs))
        with open(os.path.join(DATA, "sona-telegram-autostart.desktop"), encoding="utf-8") as f:
            words = f.read()
        with open(self.theirs, "w", encoding="utf-8") as f:
            f.write(words)
        return words

    def test_on_as_the_package_brings_it(self):
        self.assertFalse(autostart.is_on())
        self.package()
        self.assertTrue(autostart.is_on())
        self.assertFalse(os.path.exists(self.mine))

    def test_off_and_on_again(self):
        self.package()
        autostart.switch(False)
        self.assertFalse(autostart.is_on())
        with open(self.mine, encoding="utf-8") as f:
            words = f.read()
        self.assertIn("Hidden=true", words)
        self.assertIn("Exec=sona-telegram --background", words)
        self.assertNotIn("X-GNOME-Autostart-enabled", words)
        autostart.switch(True)
        self.assertTrue(autostart.is_on())
        self.assertFalse(os.path.exists(self.mine), "back to the package's own entry")

    def test_the_package_entry_is_never_changed(self):
        words = self.package()
        autostart.switch(False)
        autostart.switch(True)
        with open(self.theirs, encoding="utf-8") as f:
            self.assertEqual(f.read(), words)

    def test_switched_off_by_sona_manager_or_gnome(self):
        self.package()
        os.makedirs(os.path.dirname(self.mine))
        for line in ("Hidden=true", "X-Sona-Autostart-enabled=false", "X-GNOME-Autostart-enabled=false",
                     "X-MATE-Autostart-enabled=false"):
            with open(self.mine, "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\nType=Application\nName=Sona Telegram\n"
                        "Exec=sona-telegram --background\n%s\n" % line)
            self.assertFalse(autostart.is_on(), line)

    def test_without_the_package(self):
        autostart.switch(True)
        self.assertTrue(autostart.is_on())
        autostart.switch(False)
        self.assertFalse(autostart.is_on())
        autostart.switch(True)
        self.assertTrue(autostart.is_on())

    def test_your_own_entry_is_kept(self):
        self.package()
        os.makedirs(os.path.dirname(self.mine))
        with open(self.mine, "w", encoding="utf-8") as f:
            f.write("[Desktop Entry]\nType=Application\nName=Sona Telegram\n"
                    "Exec=nice sona-telegram --background\n")
        self.assertTrue(autostart.is_on())
        autostart.switch(False)
        with open(self.mine, encoding="utf-8") as f:
            self.assertIn("Exec=nice sona-telegram --background", f.read())

    def test_a_file_that_says_nothing_does_not_count(self):
        self.package()
        os.makedirs(os.path.dirname(self.mine))
        with open(self.mine, "w", encoding="utf-8"):
            pass
        self.assertTrue(autostart.is_on())
        autostart.switch(False)
        self.assertFalse(autostart.is_on())


if __name__ == "__main__":
    unittest.main()
