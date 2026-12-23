# Recording a voice message with GStreamer, from a test tone instead of
# the microphone, and reading the file back: Ogg Opus, as Telegram wants.
# Nothing is played and no microphone is opened.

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
    from gi.repository import Gst
    Gst.init(None)
    HAVE = all(Gst.ElementFactory.find(e) for e in ("audiotestsrc", "opusenc", "oggmux", "oggdemux"))
except (ImportError, ValueError):
    HAVE = False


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


if __name__ == "__main__":
    unittest.main()
