# Parts of the window and the program that need no display: locking by
# itself when you are away, and cleaning up what was made to be sent.

import os
import shutil
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import helpers

assert helpers.HERE

try:
    from sona_telegram import app, config, window, writing
    HAVE = True
except (ImportError, ValueError):
    HAVE = False


@unittest.skipUnless(HAVE, "GTK is not here")
class Away(unittest.TestCase):
    def away(self, minutes, **more):
        """Whether it locks, when nobody pressed a key for so long."""
        locked = []
        settings = dict({"lock_after": 5, "passcode": "a hash"}, **more.pop("settings", {}))
        w = SimpleNamespace(
            app=SimpleNamespace(settings=settings, player=SimpleNamespace(playing=more.pop("playing", False)),
                                recorder=SimpleNamespace(recording=more.pop("recording", False)),
                                account=SimpleNamespace(adding=more.pop("adding", False))),
            locked=more.pop("locked", False), last_used=time.monotonic() - minutes * 60,
            outer=SimpleNamespace(get_visible_child_name=lambda page=more.pop("page", "main"): page),
            lock=lambda: locked.append(True))
        with mock.patch.object(window.Gtk, "grab_get_current", lambda: more.get("dialog")):
            self.assertTrue(window.Window.lock_when_away(w), "it has to go on looking")
        return bool(locked)

    def test_locks_after_the_minutes_you_chose(self):
        self.assertFalse(self.away(4.9))
        self.assertTrue(self.away(5.1))
        self.assertTrue(self.away(600))

    def test_not_without_a_passcode_or_when_switched_off(self):
        self.assertFalse(self.away(600, settings={"passcode": ""}))
        self.assertFalse(self.away(600, settings={"lock_after": 0}))

    def test_not_while_something_goes_on(self):
        self.assertFalse(self.away(600, playing=True))
        self.assertFalse(self.away(600, recording=True))
        self.assertFalse(self.away(600, dialog=object()))
        self.assertFalse(self.away(600, page="login"))
        self.assertFalse(self.away(600, locked=True))

    def test_also_on_the_login_page_of_one_more_account(self):
        # Escape there goes back to your chats.
        self.assertTrue(self.away(600, page="login", adding=True))


@unittest.skipUnless(HAVE, "GTK is not here")
class Drafts(unittest.TestCase):
    def test_the_same_reply(self):
        def to(number, chat_id=0, words=""):
            quote = {"text": {"@type": "formattedText", "text": words}} if words else None
            return {"message_id": number, "chat_id": chat_id, "quote": quote}
        self.assertTrue(writing.same_reply(None, None))
        self.assertTrue(writing.same_reply(None, {"message_id": 0}))
        self.assertTrue(writing.same_reply(to(5), to(5)))
        self.assertFalse(writing.same_reply(to(5), None))
        self.assertFalse(writing.same_reply(to(5), to(6)))
        self.assertFalse(writing.same_reply(to(5), to(5, chat_id=-7)))
        self.assertFalse(writing.same_reply(to(5), to(5, words="only this")))
        self.assertTrue(writing.same_reply(to(5, words="only this"), to(5, words="only this")))


@unittest.skipUnless(HAVE, "GTK is not here")
class Cache(unittest.TestCase):
    def test_only_old_files_of_ours_go(self):
        folder = tempfile.mkdtemp(prefix="sona-telegram-test-")
        self.addCleanup(shutil.rmtree, folder, True)
        old = time.time() - 8 * 86400
        for name, when in (("voice-1.ogg", old), ("voice-2.ogg", None), ("photo-1.jpg", old), ("picture-1.png", old),
                           ("notes.txt", old), ("voice-1.txt", old)):
            path = os.path.join(folder, name)
            with open(path, "w") as f:
                f.write("x")
            if when:
                os.utime(path, (when, when))
        with mock.patch.object(config, "cache_dir", lambda: folder):
            app.App.clean_cache(None)
        self.assertEqual(sorted(os.listdir(folder)), ["notes.txt", "voice-1.txt", "voice-2.ogg"])


if __name__ == "__main__":
    unittest.main()
