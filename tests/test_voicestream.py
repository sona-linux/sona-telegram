# SPDX-License-Identifier: GPL-3.0-or-later
"""The sound of a live stream (voicestream.py), with a stand-in for
Telegram's server that makes its parts second by second (standin_stream.py).
Nobody hears it. It goes on in real time, about three seconds late."""

import gc
import os
import sys
import threading
import time
import unittest
import weakref
from array import array
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gi  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

import standin_stream  # noqa: E402
import stream_files as files  # noqa: E402
from sona_telegram import voiceengine, voicestream  # noqa: E402
from test_voiceengine import EAR, RATE, loud  # noqa: E402

ALICE, BOB = 4000000001, 1234       # one of them has a sign, as Telegram writes it
HERS, HIS = 440, 660
FIFTH = RATE // 5
# For films: what this computer needs beside that.
AAC = Gst.ElementFactory.find("fdkaacenc") and voicestream.decoder(Gst.Caps.from_string(
    "audio/mpeg,mpegversion=4,stream-format=raw,framed=true,rate=48000,channels=2"))


@unittest.skipIf(voiceengine.missing(), "parts of GStreamer are missing: %s" % ", ".join(voiceengine.missing()))
class StreamTest(unittest.TestCase):
    def setUp(self):
        os.environ["SONA_TELEGRAM_CALL_SINK"] = "audio/x-raw,format=S16LE,channels=2,rate=48000 ! " + EAR
        self.addCleanup(os.environ.pop, "SONA_TELEGRAM_CALL_SINK", None)
        self.told, self.sound = [], bytearray()

    def listen(self, voices, **more):
        self.studio = standin_stream.Studio(**more)
        self.addCleanup(self.studio.stop)
        self.addCleanup(self.assertEqual, self.studio.problems, [])
        self.studio.voices = voices
        self.stream = voicestream.Stream(self.studio.request, 5, lambda *what: self.told.append(what),
                                         film=bool(more.get("film")))
        self.addCleanup(self.stream.stop)
        self.stream.start()
        self.stream.pipe.get_by_name("ear").connect("new-sample", self.hears)
        return self.stream

    def hears(self, sink):
        buffer = sink.emit("pull-sample").get_buffer()
        self.sound += buffer.extract_dup(0, buffer.get_size())
        return Gst.FlowReturn.OK

    def left(self, begin=0, end=None):
        """What the left ear heard, as numbers."""
        data = bytes(self.sound)
        return array("h", data[:len(data) // 4 * 4])[::2][begin:end]

    def tones(self, *which):
        """Which of these tones there are in the last fifth of a second."""
        last = self.left()[-FIFTH:]
        return {t for t in which or (HERS, HIS) if loud(last, t) > 0.02}

    def states(self):
        return [value for what, value in self.told if what == "state"]

    def speaks(self, ssrc):
        return next((on for what, (n, on) in reversed([t for t in self.told if t[0] == "speaks"]) if n == ssrc), None)

    def until(self, check, what, seconds=12):
        end, context, good = time.monotonic() + seconds, GLib.MainContext.default(), False
        clock = GLib.timeout_add(50, lambda: True)
        while not good and time.monotonic() < end:
            context.iteration(True)
            good = check()
        GLib.source_remove(clock)
        self.assertTrue(good, "%s. %s, tones %s" % (what, self.told, self.tones()))

    def wait(self, seconds):
        end = time.monotonic() + seconds
        self.until(lambda: time.monotonic() > end, "time stands still", seconds + 5)

    def asked(self, kind):
        return [q for q in self.studio.asked if q["@type"] == kind]

    def even(self, begin, end=None):
        """Her tone is heard from there to there without a gap or a click:
        when it slips anywhere, the waves don't fit any more."""
        heard = self.left(begin, end)
        whole = loud(heard, HERS)
        self.assertGreater(whole, 0.18)
        for at in range(0, len(heard) - RATE // 44, RATE // 50):
            self.assertAlmostEqual(loud(heard[at:at + RATE // 44], HERS), whole, delta=0.03,
                                   msg="at %d of %d" % (at, len(heard)))

    # ----- voices -----
    def test_two_voices(self):
        """Each has a channel, another one each second. You hear both, and
        who speaks is said; and each is as loud as you like."""
        stream = self.listen({ALICE: HERS, BOB: HIS})
        self.studio.turns = True
        self.assertEqual(self.states(), ["connected"])
        self.until(lambda: self.tones() == {HERS, HIS}, "they are not heard")
        self.until(lambda: self.speaks(ALICE) and self.speaks(BOB), "nobody said who speaks")
        stream.volume(BOB, 0.0)
        self.until(lambda: self.tones() == {HERS}, "he is still heard", 2)
        stream.volume(BOB, 1.0)
        self.until(lambda: self.tones() == {HERS, HIS}, "he is not heard again", 2)
        del self.studio.voices[ALICE]
        self.until(lambda: self.tones() == {HIS}, "she is still heard")
        self.until(lambda: self.speaks(ALICE) is False, "she still speaks")
        self.assertTrue(self.speaks(BOB))
        self.assertEqual(self.states(), ["connected"])
        segments = self.asked("getGroupCallStreamSegment")
        self.assertEqual({(q["group_call_id"], q["scale"], q["channel_id"], q.get("video_quality"))
                          for q in segments}, {(5, 0, 0, None)})

    def test_it_is_said_in_time(self):
        """That she speaks is said when you hear it, not when the sound gets
        here; and once."""
        self.listen({BOB: HIS})
        self.until(lambda: self.tones() == {HIS}, "he is not heard")
        self.studio.voices[ALICE] = HERS
        self.until(lambda: self.speaks(ALICE), "nobody said that she speaks")
        self.assertNotIn(HERS, self.tones(), "that comes late")
        said = time.monotonic()
        self.until(lambda: HERS in self.tones(), "she is not heard")
        self.assertLess(time.monotonic() - said, 1, "that was too early")
        self.wait(2)
        self.assertEqual([on for what, (n, on) in [t for t in self.told if t[0] == "speaks"] if n == ALICE], [True])

    def test_what_you_chose_before(self):
        """How loud somebody is for you, before they say anything."""
        stream = self.listen({ALICE: HERS, BOB: HIS})
        stream.volume(ALICE, 0.0)
        self.until(lambda: self.tones() == {HIS}, "he is not heard")
        self.wait(1)
        self.assertEqual(self.tones(), {HIS})

    def test_no_gap(self):
        """One part follows the other without a gap or a click, also when
        Telegram answers the first question for the time once more."""
        stream = self.listen({ALICE: HERS})
        self.until(lambda: self.tones() == {HERS}, "she is not heard")
        begin = len(self.left()) + RATE // 5
        self.wait(1)
        stream.told_time({"@type": "optionValueInteger", "value": str(int(time.time()) - 2)}, "")
        self.wait(5)
        self.assertGreater(len(self.left()), begin + 5 * RATE)
        self.even(begin, begin + 5 * RATE)
        # And not more than one part too many was asked for.
        parts = [q["time_offset"] for q in self.asked("getGroupCallStreamSegment")]
        self.assertEqual(sorted(set(parts)), list(range(parts[0], parts[0] + 1000 * len(set(parts)), 1000)))

    def test_eight_at_once(self):
        many = {1000 + i: 300 + 150 * i for i in range(8)}
        self.listen(many)
        self.until(lambda: self.tones(*many.values()) == set(many.values()), "not all of them are heard")
        self.until(lambda: all(self.speaks(ssrc) for ssrc in many), "not all of them speak")

    def test_nobodys_channel(self):
        """What is on a channel that belongs to nobody is not for us."""
        self.listen({ALICE: HERS})
        self.studio.nobodys = HIS
        self.until(lambda: self.tones() == {HERS}, "she is not heard")
        self.wait(2)
        self.assertEqual(self.tones(), {HERS})

    def test_who_is_quiet_for_long(self):
        """Their part is taken away, and comes again when they speak."""
        with mock.patch.multiple(voicestream, IDLE=1), mock.patch.multiple(voiceengine, EMPTY=1.0):
            stream = self.listen({ALICE: HERS, BOB: HIS})
            self.until(lambda: self.tones() == {HERS, HIS}, "they are not heard")
            stream.volume(BOB, 0.5)
            chain, begin = weakref.ref(stream.voices[BOB].chain), len(self.left())
            del self.studio.voices[BOB]
            stream.forget(BOB)
            self.until(lambda: set(stream.voices) == {ALICE} and not stream.gone, "his part stays")
            gc.collect()
            self.assertIsNone(chain())
            self.wait(0.5)
            self.assertEqual(self.tones(), {HERS})
            self.even(begin)        # she goes on all the while
            self.studio.voices[BOB] = HIS
            self.until(lambda: self.tones() == {HERS, HIS}, "he is not heard again")
            self.wait(0.5)
            ears = self.left()[-FIFTH:]
            self.assertAlmostEqual(loud(ears, HIS) / loud(ears, HERS), 0.5, delta=0.05)
            # Soon after they became quiet, and before it is taken away:
            stream.volume(BOB, 1.0)
            del self.studio.voices[BOB]
            self.until(lambda: BOB in stream.gone, "he is not gone")
            self.studio.voices[BOB] = HIS
            self.until(lambda: self.tones() == {HERS, HIS}, "he is not heard for the third time")
            self.assertEqual(self.states(), ["connected"])

    # ----- what goes wrong -----
    def test_late(self):
        """The parts come too late for a while. Then it goes on."""
        self.listen({ALICE: HERS})
        self.until(lambda: self.tones() == {HERS}, "she is not heard")
        self.studio.delay = 3300
        self.until(lambda: not self.tones(), "where does that come from?")
        self.studio.delay = 15
        self.until(lambda: self.tones() == {HERS}, "it does not go on")
        begin = len(self.left())
        self.wait(2)
        self.assertGreater(loud(self.left(begin + FIFTH, begin + RATE), HERS), 0.19)
        self.assertEqual(self.states(), ["connected"])

    def test_the_connection_is_gone(self):
        with mock.patch.multiple(voicestream, SILENT=1.5, PATIENCE=6, STUCK=1):
            self.listen({ALICE: HERS})
            self.until(lambda: self.tones() == {HERS}, "she is not heard")
            self.studio.away = True
            self.until(lambda: self.states()[-1] == "trouble", "it was not noticed")
            self.assertEqual(self.stream.ahead(), 0, "all that is there is heard first")
            self.wait(self.stream.plan() / 1000 + 0.4)
            self.assertEqual(self.tones(), set())
            self.studio.away = False
            self.until(lambda: self.states()[-1] == "connected", "it did not come back")
            self.until(lambda: self.tones() == {HERS}, "she is not heard again")
            self.studio.away = True
            self.until(lambda: self.states()[-1] == "lost", "it is not lost")
            self.assertEqual(self.states(), ["connected", "trouble", "connected", "trouble", "lost"])

    def test_telegram_does_not_know_us(self):
        self.listen({ALICE: HERS})
        self.until(lambda: self.tones() == {HERS}, "she is not heard")
        self.studio.wrong = lambda part: "GROUPCALL_JOIN_MISSING"
        self.until(lambda: self.states()[-1] == "lost", "it goes on")
        self.assertEqual(self.states(), ["connected", "lost"])

    def test_another_error(self):
        """It begins anew from the present, after a second, then after two
        more, and so on."""
        self.listen({ALICE: HERS})
        self.studio.wrong = lambda part: "SOMETHING_IS_WRONG"
        self.wait(1.7)
        self.assertEqual(len(self.asked("getOption")), 2)
        self.wait(2)
        self.assertEqual(len(self.asked("getOption")), 3)
        self.assertLess(len(self.studio.asked), 20)
        self.studio.wrong = lambda part: ""
        self.until(lambda: self.tones() == {HERS}, "she is not heard")
        self.assertEqual(self.states(), ["connected"])

    def test_parts_that_never_come(self):
        """The server says "too early" about one and the same part for ever."""
        with mock.patch.multiple(voicestream, STUCK=1.5):
            self.listen({ALICE: HERS})
            self.until(lambda: self.tones() == {HERS}, "she is not heard")
            bad = max(self.studio.parts) + 2000
            self.studio.wrong = lambda part: "TIME_TOO_BIG" if part == bad else ""
            self.until(lambda: not self.tones(), "where does that come from?")
            self.until(lambda: self.tones() == {HERS}, "it does not go on")
            self.assertEqual(self.states(), ["connected"])

    def test_bad_parts(self):
        """Nonsense, half a file, packets that are no Opus, and a file with
        nobody in it."""
        self.listen({ALICE: HERS})
        self.until(lambda: self.tones() == {HERS}, "she is not heard")
        last, good, given = max(self.studio.parts), self.studio.part, []

        def part(when):
            data, which = good(when), (when - last) // 1000
            if when not in given:
                given.append(when)
            if which == 2:
                return b"nonsense"
            if which == 3:
                return data[:len(data) // 2]
            if which == 4:
                return files.ogg(files.opus_head(8), files.opus_tags(TG_META=files.tg_meta(8, [(0, 0, ALICE)])),
                                 [b"\xff" * 40] * 50)
            if which == 5:
                return files.ogg(files.opus_head(8), files.opus_tags(TG_META="%%%"), [])
            return data
        self.studio.part = part
        self.until(lambda: len(given) > 8, "it stands still", 15)
        self.until(lambda: self.tones() == {HERS}, "she is not heard again")
        self.assertEqual(self.states(), ["connected"])
        self.assertEqual([what for what in self.told if what[0] == "sound"], [])

    def test_nothing_but_bad_parts(self):
        """That is said, once. And the program does not stand still."""
        self.listen({ALICE: HERS})
        packets = [b"\xff" * 40] * 50
        self.studio.part = lambda _when: files.ogg(files.opus_head(8), files.opus_tags(), packets)
        self.until(lambda: any(what == "sound" for what, _value in self.told), "it says nothing")
        self.assertGreaterEqual(self.stream.bad, voicestream.NO_USE)
        self.wait(2)
        self.assertEqual([value for what, value in self.told if what == "sound"],
                         ["There is no sound in this stream that this computer can play."])
        begin = time.monotonic()
        with self.assertRaises(voicestream.streamparts.BadPart):
            self.stream.hear_voices(self.studio.part(0), 0)
        self.assertLess(time.monotonic() - begin, 0.3)

    def test_a_speaker_that_breaks(self):
        os.environ["SONA_TELEGRAM_CALL_SINK"] = "identity error-after=100 ! fakesink sync=true name=ear"
        self.studio = standin_stream.Studio()
        self.addCleanup(self.studio.stop)
        stream = voicestream.Stream(self.studio.request, 5, lambda *what: self.told.append(what))
        self.addCleanup(stream.stop)
        stream.start()
        self.until(lambda: self.states()[-1] == "lost", "it was not noticed")
        self.assertTrue(stream.deaf)
        self.assertEqual([value for what, value in self.told if what == "sound"],
                         ["The speaker does not work, so you can't hear them."])

    # ----- films -----
    @unittest.skipUnless(AAC, "GStreamer can't make or read AAC here")
    def test_a_film(self):
        """Somebody sends with another program. At first nothing comes."""
        stream = self.listen({1: HERS}, film=True)
        self.studio.sends = False
        self.until(lambda: ("sends", False) in self.told, "it did not say that nothing comes")
        self.wait(2.5)
        self.assertEqual(self.told, [("state", "connected"), ("sends", False)])
        self.studio.sends = True
        self.until(lambda: self.tones() == {HERS}, "it is not heard")
        self.assertEqual(self.told, [("state", "connected"), ("sends", False), ("sends", True)])
        begin = len(self.left()) + RATE // 5
        self.wait(4)
        self.even(begin, begin + 3 * RATE)
        self.assertEqual({(q["channel_id"], q["video_quality"]["@type"])
                          for q in self.asked("getGroupCallStreamSegment")}, {(1, "groupCallVideoQualityFull")})
        self.assertEqual(self.asked("getOption"), [])
        # A decoder that breaks is not the speaker's fault.
        broken = stream.sound
        stream.not_right(broken.source, True)
        self.until(lambda: stream.sound not in (None, broken) and self.tones() == {HERS}, "it does not go on")
        self.assertFalse(stream.deaf)

    @unittest.skipUnless(AAC, "GStreamer can't make or read AAC here")
    def test_a_film_that_nothing_can_play(self):
        with mock.patch.object(voicestream, "decoder", lambda kind: ""):
            self.listen({1: HERS}, film=True)
            self.until(lambda: any(what == "sound" for what, _value in self.told), "it says nothing")
            self.wait(2.5)
        self.assertEqual(len([what for what, _value in self.told if what == "sound"]), 1, "once is enough")
        self.assertEqual(self.states(), ["connected"])

    # ----- the end -----
    def test_nothing_is_left(self):
        """Neither threads nor open files stay behind, nor we ourselves."""
        def count():
            gc.collect()
            return threading.active_count(), len(os.listdir("/proc/self/task")), len(os.listdir("/proc/self/fd"))

        def one():
            stream = self.listen({ALICE: HERS, BOB: HIS})
            self.until(lambda: self.tones() == {HERS, HIS}, "they are not heard")
            stream.stop()
            self.studio.stop()
            self.doCleanups()
            self.setUp()
            self.stream = self.studio = None
            return weakref.ref(stream)
        one()
        self.wait(1)
        before = count()
        gone = [one() for _i in range(2)]
        self.wait(1)
        after = count()
        self.assertEqual([ref() for ref in gone], [None] * 2)
        self.assertLessEqual(after[1], before[1] + 1)
        self.assertLessEqual(after[2], before[2] + 1)


if __name__ == "__main__":
    unittest.main()
