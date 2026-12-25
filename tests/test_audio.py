# Recording a voice message with GStreamer, from a test tone instead of
# the microphone, and reading the file back: Ogg Opus, as Telegram wants.
# Then the player, with a file made here: where it is, going forward and
# back, pausing, the speed, the end. It plays into nothing: no sound is
# made, and no microphone is opened.

import os
import shutil
import tempfile
import time
import unittest

import helpers

assert helpers.HERE

try:
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import GLib, Gst
    Gst.init(None)
    HAVE = all(Gst.ElementFactory.find(e) for e in ("audiotestsrc", "opusenc", "oggmux", "oggdemux"))
    CAN_PLAY = HAVE and all(Gst.ElementFactory.find(e) for e in ("playbin", "scaletempo", "fakesink", "opusdec"))
except (ImportError, ValueError):
    HAVE = CAN_PLAY = False


@unittest.skipUnless(HAVE, "GStreamer with Opus is not here")
class Recording(unittest.TestCase):
    def test_record_ogg_opus(self):
        from sona_telegram import audio
        folder = tempfile.mkdtemp(prefix="sona-telegram-audio-")
        self.addCleanup(shutil.rmtree, folder, True)
        os.environ["SONA_TELEGRAM_RECORD_SOURCE"] = "audiotestsrc is-live=true"
        os.environ.pop("SONA_TELEGRAM_RECORD_COMMAND", None)
        self.addCleanup(os.environ.pop, "SONA_TELEGRAM_RECORD_SOURCE")
        rec = audio.Recorder()
        path = os.path.join(folder, "voice.ogg")
        rec.start(path)
        self.assertTrue(rec.recording)
        time.sleep(1.2)
        got, seconds = rec.finish()
        self.assertEqual(got, path)
        self.assertEqual(seconds, 1)
        self.assertFalse(rec.recording)
        with open(path, "rb") as f:
            head = f.read(64)
        self.assertTrue(head.startswith(b"OggS") and b"OpusHead" in head)
        # It reads back to its end.
        pipe = Gst.parse_launch("filesrc location=%s ! oggdemux ! opusdec ! fakesink" % path)
        pipe.set_state(Gst.State.PLAYING)
        msg = pipe.get_bus().timed_pop_filtered(5 * Gst.SECOND,
                                                Gst.MessageType.EOS | Gst.MessageType.ERROR)
        pipe.set_state(Gst.State.NULL)
        self.assertEqual(msg.type, Gst.MessageType.EOS)

    def test_cancel_removes_the_file(self):
        from sona_telegram import audio
        folder = tempfile.mkdtemp(prefix="sona-telegram-audio-")
        self.addCleanup(shutil.rmtree, folder, True)
        os.environ["SONA_TELEGRAM_RECORD_SOURCE"] = "audiotestsrc is-live=true"
        self.addCleanup(os.environ.pop, "SONA_TELEGRAM_RECORD_SOURCE")
        rec = audio.Recorder()
        path = os.path.join(folder, "voice.ogg")
        rec.start(path)
        time.sleep(0.3)
        rec.cancel()
        self.assertFalse(os.path.exists(path))


@unittest.skipUnless(CAN_PLAY, "GStreamer's player is not here")
class Playing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="sona-telegram-audio-")
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        cls.path = os.path.join(cls.folder, "a voice message.ogg")
        # Six seconds of a tone, made at once.
        pipe = Gst.parse_launch("audiotestsrc num-buffers=300 samplesperbuffer=960 ! audio/x-raw,rate=48000,channels=1 ! "
                                "opusenc ! oggmux ! filesink name=to")
        pipe.get_by_name("to").set_property("location", cls.path)
        pipe.set_state(Gst.State.PLAYING)
        msg = pipe.get_bus().timed_pop_filtered(20 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        pipe.set_state(Gst.State.NULL)
        assert msg is not None and msg.type == Gst.MessageType.EOS

    def setUp(self):
        from sona_telegram import audio
        os.environ.pop("SONA_TELEGRAM_PLAY_COMMAND", None)
        os.environ["SONA_TELEGRAM_PLAY_SINK"] = "fakesink sync=true"
        self.addCleanup(os.environ.pop, "SONA_TELEGRAM_PLAY_SINK")
        self.ended = 0
        self.player = audio.Player()
        self.addCleanup(self.player.stop)

    def end(self, fine):
        self.ended += 1
        self.fine = fine

    def wait(self, seconds, until=lambda: False):
        """Time goes by, and the player's own messages are handled."""
        context = GLib.MainContext.default()
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and not until():
            if not context.iteration(False):
                time.sleep(0.005)

    def start(self, path=None):
        self.assertTrue(self.player.play(path or self.path, self.end))
        self.wait(5, lambda: self.player.position() > 0.05 or not self.player.playing)

    def test_forward_back_and_the_end(self):
        self.start()
        self.assertTrue(self.player.playing)
        self.assertLess(self.player.position(), 1.5)
        to = self.player.jump(3)
        self.assertTrue(3 <= to < 4.6, to)
        self.wait(0.3)
        self.assertTrue(to <= self.player.position() < to + 1.5, self.player.position())
        self.assertLess(self.player.jump(-10), 0.01)
        self.wait(0.2)
        self.assertLess(self.player.position(), 1.5)
        # Further than there is: just before the end, and then it ends.
        self.assertTrue(5.5 < self.player.jump(60) < 6, "not at the end")
        self.wait(5, lambda: self.ended)
        self.assertEqual((self.ended, self.fine), (1, True))
        self.assertFalse(self.player.playing)
        self.assertEqual(self.player.position(), 0.0)

    def test_pause(self):
        self.start()
        self.player.pause(True)
        self.wait(0.2)
        here = self.player.position()
        self.wait(0.6)
        self.assertAlmostEqual(self.player.position(), here, delta=0.05)
        self.player.pause(False)
        self.wait(5, lambda: self.player.position() > here + 0.3)
        self.assertGreater(self.player.position(), here + 0.3)

    def test_the_speed(self):
        """Twice as fast, set before it plays and while it plays."""
        for before in (True, False):
            self.player.set_speed(2.0 if before else 1.0)
            self.start()
            self.wait(0.3)
            self.player.set_speed(2.0)
            self.wait(0.2)
            here, now = self.player.position(), time.monotonic()
            self.wait(1)
            rate = (self.player.position() - here) / (time.monotonic() - now)
            self.assertTrue(1.6 < rate < 2.4, "%s times as fast" % rate)
            self.player.stop()

    def test_the_speed_from_the_start(self):
        """The speed you chose last time, without a word."""
        self.player.speed = 2.0
        self.start()
        self.wait(0.3)
        here, now = self.player.position(), time.monotonic()
        self.wait(1)
        rate = (self.player.position() - here) / (time.monotonic() - now)
        self.assertTrue(1.6 < rate < 2.4, "%s times as fast" % rate)

    def test_stopped_is_not_the_end(self):
        self.start()
        self.assertTrue(self.player.stop())
        self.wait(0.3)
        self.assertEqual(self.ended, 0)
        self.assertFalse(self.player.stop())

    def test_not_a_sound(self):
        path = os.path.join(self.folder, "broken.ogg")
        with open(path, "wb") as f:
            f.write(b"This is no sound at all. " * 200)
        self.start(path)
        self.wait(5, lambda: self.ended)
        self.assertEqual((self.ended, self.fine), (1, False))
        self.assertFalse(self.player.playing)

    def test_music_as_telegram_has_it(self):
        """The kinds of files that music comes in; m4a needs a part of
        GStreamer that not every computer has."""
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds")
        for name, element in (("tone.mp3", "mpg123audiodec"), ("tone.m4a", "avdec_aac")):
            with self.subTest(name):
                if Gst.ElementFactory.find(element) is None:
                    self.skipTest(element + " is not here")
                self.ended = 0
                self.start(os.path.join(here, name))
                self.wait(5, lambda: self.ended)
                self.assertEqual((self.ended, self.fine), (1, True))

    def test_many_leave_nothing_open(self):
        """Each file that was played, stopped or not, is let go."""
        def files():
            return len(os.listdir("/proc/self/fd"))
        self.start()
        self.player.stop()
        self.wait(0.2)
        before = files()
        for _ in range(12):
            self.start()
            self.player.stop()
        self.wait(0.3)
        self.assertLess(files() - before, 12)


if __name__ == "__main__":
    unittest.main()
