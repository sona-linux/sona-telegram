# Sona Telegram's unit tests: the version is the same everywhere it stands.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import os
import re
import unittest

import helpers  # noqa: F401
from sona_telegram import __version__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def first(path, pattern):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        m = re.search(pattern, f.read(), re.M)
    return m.group(1) if m else None


class Versions(unittest.TestCase):
    def here(self, path, pattern):
        # The Nix package builds from a copy that may leave a file out.
        if not os.path.exists(os.path.join(ROOT, path)):
            self.skipTest("no %s here" % path)
        self.assertEqual(first(path, pattern), __version__, path)

    def test_nix(self):
        self.here("package.nix", r'version \? "([^"]+)"')

    def test_fedora(self):
        self.here("packaging/fedora/sona-telegram.spec", r"^Version:\s+(\S+)")

    def test_fedora_changes(self):
        self.here("packaging/fedora/sona-telegram.spec", r"(?s)%changelog\n\*[^\n]*- ([0-9.]+)-\d+\n")

    def test_software_centers(self):
        self.here("data/org.sona.Telegram.metainfo.xml", r'<release version="([^"]+)"')


if __name__ == "__main__":
    unittest.main()
