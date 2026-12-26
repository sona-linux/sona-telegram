# SPDX-License-Identifier: GPL-3.0-or-later
"""The sound of a call (callengine.py): two engines in this program call each
other, with a tone in place of the microphone, and nobody hears it.

They find each other by this computer's own network address, and need no
other network. Where there is none at all (Nix's build sandbox), or a part of
GStreamer is missing, these tests are left out; Sona Telegram's flake runs
them with a network of their own (checks.calls)."""

import fcntl
import gc
import inspect
import math
import os
import random
import socket
import struct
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

from sona_telegram import callaudio, callengine, callsetup, voiceengine, voicestream  # noqa: E402
from standin_relay import Relay  # noqa: E402

TONE = "audiotestsrc is-live=true freq=440 volume=0.5"
EAR = "level interval=100000000 ! fakesink sync=true"
QUIET, LOUD = -60, -30          # decibels
TAG = bytes(range(16))


def address():
    """An address of this computer that is not only for itself."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for _number, name in socket.if_nameindex():
            try:
                got = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name.encode()[:15]))     # SIOCGIFADDR
            except OSError:
                continue
            found = socket.inet_ntoa(got[20:24])
            if not found.startswith("127."):
                return found
    return ""


class Side:
    """One of the two."""

    def __init__(self, talk, key, outgoing, **more):
        self.talk, self.heard, self.loudness, self.loudest, self.told = talk, [], -700, -700, []
        self.engine = callengine.Engine(key, outgoing, self.send, lambda *what: self.heard.append(what), **more)
        tell = self.engine.tell
        self.engine.tell = lambda m: (self.told.append(m), tell(m))

    def send(self, packet):
        GLib.timeout_add(5, lambda: self.talk.carry(self, packet) and False)

    def start(self):
        self.engine.start()
        self.engine.pipe.get_bus().connect("message::element", self.level)

    def level(self, _bus, message):
        s = message.get_structure()
        if s is not None and s.get_name() == "level":
            self.loudness = s.get_value("rms")[0]
            self.loudest = max(self.loudest, self.loudness)

    def states(self):
        return [value for what, value in self.heard if what == "state"]


@unittest.skipIf(callengine.missing(), "parts of GStreamer are missing: %s" % ", ".join(callengine.missing()))
@unittest.skipUnless(address(), "this computer has no network address")
class CallTest(unittest.TestCase):
    def setUp(self):
        for name, value in (("SOURCE", TONE), ("SINK", EAR)):
            os.environ["SONA_TELEGRAM_CALL_" + name] = value
            self.addCleanup(os.environ.pop, "SONA_TELEGRAM_CALL_" + name)
        self.lost = lambda side, packet: False      # which packets don't arrive

    def carry(self, side, packet):
        if not self.lost(side, packet):
            other = self.called if side is self.caller else self.caller
            other.engine.take(packet)

    def call(self, keys=None, sources=(TONE, TONE), tune=None, stop_later=True, **more):
        """tune(kind, part): what is set on the parts of GStreamer."""
        # The same tone from both sides is an echo. So it would be taken out.
        more.setdefault("clean", False)
        keys = keys or [os.urandom(256)] * 2
        self.caller = Side(self, keys[0], True, **more)
        self.called = Side(self, keys[1], False, **more)
        for side, source in zip((self.caller, self.called), sources):
            if tune:
                usual = side.engine.tune
                side.engine.tune = lambda pipe, box, part, usual=usual: (
                    tune(part.get_factory().get_name() if part.get_factory() else "", part), usual(pipe, box, part))
            os.environ["SONA_TELEGRAM_CALL_SOURCE"] = source
            if stop_later:
                self.addCleanup(side.engine.stop)
            side.start()
        os.environ["SONA_TELEGRAM_CALL_SOURCE"] = TONE

    def until(self, check, what, seconds=30):
        end, context = time.monotonic() + seconds, GLib.MainContext.default()
        clock = GLib.timeout_add(20, lambda: True)
        while not check() and time.monotonic() < end:
            context.iteration(True)
        GLib.source_remove(clock)
        self.assertTrue(check(), "%s. The caller: %s, the other: %s" % (what, self.caller.heard, self.called.heard))

    def connected(self):
        self.until(lambda: "connected" in self.caller.states() and "connected" in self.called.states(),
                   "they did not find each other")
        self.until(lambda: min(self.caller.loudness, self.called.loudness) > LOUD, "they don't hear each other")

    def test_a_call(self):
        self.call()
        self.connected()
        for side in (self.caller, self.called):
            self.assertEqual(side.states(), ["connecting", "connected"])
            self.assertEqual([m["@type"] for m in side.told][0], "InitialSetup")
            self.assertTrue(side.engine.agreement.agreed)
        self.assertEqual(self.caller.engine.agreement.theirs, self.called.engine.agreement.ssrc)
        self.until(lambda: ("muted", False) in self.caller.heard and ("muted", False) in self.called.heard,
                   "nobody said whether the microphone is on")
        # The microphone off, and on again.
        self.called.engine.mute(True)
        self.until(lambda: self.caller.loudness < QUIET, "it was still heard")
        self.assertEqual(self.caller.heard[-1], ("muted", True))
        self.assertGreater(self.called.loudness, LOUD)
        self.called.engine.mute(False)
        self.until(lambda: self.caller.loudness > LOUD, "it stayed off")
        self.assertEqual(self.caller.heard[-1], ("muted", False))

    def test_nothing_is_left(self):
        """What was made for a call is given back when it is over."""
        def talk():
            """They hear each other, and hang up."""
            self.call(stop_later=False)
            self.connected()
            engines = [side.engine for side in (self.caller, self.called)]
            for engine in engines:
                engine.stop()
            self.caller = self.called = None
            return [weakref.ref(engine) for engine in engines]
        files = []
        for _again in range(3):
            engines = talk()
            end, context = time.monotonic() + 5, GLib.MainContext.default()
            while time.monotonic() < end and any(engine() for engine in engines):
                gc.collect()
                context.iteration(False)
                time.sleep(0.02)
            self.assertEqual([engine() for engine in engines], [None, None])
            files.append(len(os.listdir("/proc/self/fd")))
        self.assertLess(files[2] - files[1], 5, "open files: %s" % files)

    def test_a_bad_line_at_the_beginning(self):
        """Every second packet of what they agree on is lost."""
        count = {}

        def lost(side, _packet):
            count[side] = count.get(side, 0) + 1
            return count[side] % 2 == 1
        self.lost = lost
        self.call()
        self.connected()

    def relayed(self, tcp=False, settings=None):
        """Neither may show the other its address."""
        relay = Relay()
        self.addCleanup(relay.stop)
        self.call(servers=[relay.server(7, TAG, tcp), dict(relay.server(-3, TAG), port=9)], p2p=False,
                  settings=settings)
        self.connected()
        self.assertGreater(relay.passed, 20)
        self.assertEqual(relay.wrong, [])
        for side in (self.caller, self.called):
            for m in side.told:
                for c in callsetup.told_candidates(m):
                    self.assertTrue(c.host.endswith(".reflector"), "it told its address: " + c.line)

    def test_through_a_relay(self):
        self.relayed()

    def test_through_a_relay_by_tcp(self):
        self.relayed(tcp=True)

    def test_through_a_relay_with_fixed_numbers(self):
        self.relayed(settings={"network_standalone_reflectors": True})
        for side, number in ((self.caller, 1), (self.called, 2)):
            self.assertEqual({r.number for r in side.engine.relays.relays}, {number})

    def test_a_microphone_that_breaks(self):
        """The call goes on without it, and with another one."""
        self.call(sources=(TONE + " ! identity error-after=80", TONE))
        self.connected()
        self.until(lambda: self.called.loudness < QUIET, "it did not break")
        self.assertEqual([what for what, _words in self.caller.heard].count("sound"), 1)
        self.assertGreater(self.caller.loudness, LOUD)
        self.caller.engine.mute(True)
        self.caller.engine.use("microphone", "")
        self.assertTrue(self.caller.engine.mine.get_property("mute"), "the new one is not muted")
        self.caller.engine.mute(False)
        self.until(lambda: self.called.loudness > LOUD, "the other one is not heard")
        self.assertEqual(self.called.states(), ["connecting", "connected"])

    def test_another_microphone_while_it_speaks(self):
        """No two packets have the same number: the encryption takes only
        the first of them, and then the new microphone would be dead. This
        one sends as fast as it can, so there is always one on its way."""
        numbers, engine = [], callengine.Engine(os.urandom(256), True, lambda packet: None, lambda *what: None)
        self.addCleanup(engine.stop)
        speak = engine.speak

        def look(_pad, info):
            numbers.append(int.from_bytes(info.get_buffer().extract_dup(2, 2), "big"))
            return Gst.PadProbeReturn.DROP

        def speak_and_look(*what):
            speak(*what)
            engine.microphone_part.get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, look)
        engine.speak = speak_and_look
        engine.start()
        context = GLib.MainContext.default()
        for _i in range(100):
            engine.other_source("audiotestsrc volume=0.5")
            end, before = time.monotonic() + 5, len(numbers)
            while len(numbers) < before + 5 and time.monotonic() < end:
                context.iteration(False)
                time.sleep(0.001)
            self.assertGreater(len(numbers), before, "it sends nothing")
        engine.stop()
        # (One can be missing at a change: it was on its way just then.)
        self.assertLessEqual({(b - a) & 0xFFFF for a, b in zip(numbers, numbers[1:])}, {1, 2})

    def test_the_other_side_is_gone(self):
        for name, seconds in (("SILENT", 2), ("PATIENCE", 4)):
            self.addCleanup(setattr, callengine, name, getattr(callengine, name))
            setattr(callengine, name, seconds)
        self.call()
        self.connected()
        self.called.engine.stop()
        self.until(lambda: self.caller.states()[-1] == "lost", "it was not noticed")
        self.assertEqual(self.caller.states(), ["connecting", "connected", "trouble", "lost"])

    def test_no_sound_for_a_while(self):
        """The other side is on hold: it sends nothing but that it is still
        there. That comes every second here, instead of every five."""
        self.addCleanup(setattr, callengine, "SILENT", callengine.SILENT)
        self.assertGreater(callengine.SILENT, 5 * 1.5)
        callengine.SILENT = 2.5
        self.call(tune=lambda kind, element: kind == "rtpsession" and element.set_property(
            "rtcp-min-interval", 1000000000))
        self.connected()
        self.called.engine.microphone_part.get_static_pad("src").add_probe(
            Gst.PadProbeType.BUFFER, lambda *_a: Gst.PadProbeReturn.DROP)
        self.until(lambda: self.caller.loudness < QUIET, "it was still heard")
        end = time.monotonic() + 6
        self.until(lambda: time.monotonic() > end, "")
        self.assertEqual(self.caller.states(), ["connecting", "connected"])

    def test_a_gap(self):
        """The network is away for a moment."""
        self.addCleanup(setattr, callengine, "SILENT", callengine.SILENT)
        self.call()
        self.connected()
        callengine.SILENT = 0
        self.until(lambda: self.caller.states()[-1] == "trouble", "it was not noticed")
        callengine.SILENT = 9
        self.until(lambda: self.caller.states()[-1] == "connected", "it did not see that all is well again")

    def test_somebody_in_between(self):
        """The encryption does not end where the other side says it does:
        the call is over, and nothing you said went there."""
        for who, other in ("caller", "called"), ("called", "caller"):
            with self.subTest(who=who):
                self.call()
                engine = getattr(self, who).engine
                meet = engine.meet

                def another(parts, meet=meet):
                    parts.fingerprint = ":".join(["AB"] * 32)
                    meet(parts)
                engine.meet = another
                self.until(lambda who=who: "wrong" in getattr(self, who).states(), "it was not noticed")
                end = time.monotonic() + 1.5
                self.until(lambda end=end: time.monotonic() > end, "")
                self.assertEqual(getattr(self, who).states(), ["connecting", "wrong"])
                self.assertLess(getattr(self, who).loudest, QUIET, "it was heard")
                self.assertLess(getattr(self, other).loudest, QUIET, "it heard something")

    def test_nobody_there(self):
        """The other one has another key: nothing that it says counts."""
        self.addCleanup(setattr, callengine, "PATIENCE", callengine.PATIENCE)
        callengine.PATIENCE = 2
        self.call(keys=[bytes(256), bytes(range(256))])
        self.until(lambda: "lost" in self.caller.states() and "lost" in self.called.states(), "they wait for ever")
        self.assertIsNone(self.caller.engine.theirs)
        self.assertIsNone(self.called.engine.theirs)

    def test_it_ends_at_once(self):
        self.call()
        self.caller.engine.stop()
        heard = list(self.caller.heard)
        self.caller.engine.stop()
        self.caller.engine.mute(True)
        self.caller.engine.take(b"too late" * 10)
        end = time.monotonic() + 0.5
        self.until(lambda: time.monotonic() > end, "")
        self.assertEqual(self.caller.heard, heard, "it still said something")

    def test_an_echo(self):
        """Robert's microphone hears what comes out of his loudspeaker. But
        Alice does not hear herself, also when it comes out late, as it
        does with a box that is connected by Bluetooth. Robert she hears."""
        mouth = "appsrc name=mouth is-live=true format=time caps=" + callaudio.SOUND % 1
        # (The filter lets nothing through at first; so it takes some seconds until that is sure.)
        for late, clean, seconds in (100, False, 3), (100, True, 5), (700, True, 8):
            with self.subTest(late=late, clean=clean):
                self.call(sources=(mouth, mouth), clean=clean)
                alice, robert = self.caller, self.called
                robert.engine.lag = lambda late=late: late          # that the sound system tells
                room, there = Room(robert.engine, late), Room(alice.engine)
                self.addCleanup(room.leave)
                self.addCleanup(there.leave)
                self.until(lambda: "connected" in alice.states() and "connected" in robert.states(), "no call")
                there.speaks = True
                loud, end = [], time.monotonic() + seconds

                def listen(loud=loud, end=end):
                    loud.append(alice.loudness > -40)
                    return time.monotonic() > end
                self.until(listen, "time stands still")
                if clean:
                    # (While it learns the room, a syllable may get through, more so on a busy computer: up to
                    # 0.06 was seen. Told a wrong time it was 0.37 and more, and 0.64 without the filter.)
                    self.assertLess(sum(loud) / len(loud), 0.15, "Alice hears herself")
                else:
                    self.assertGreater(sum(loud) / len(loud), 0.3, "there is no echo in this room")
                there.speaks, room.speaks = False, True
                self.until(lambda: alice.loudness > LOUD, "Alice does not hear Robert")
                for side in (alice, robert):
                    side.engine.stop()


def voice(seconds, chance):
    """Something like speech: syllables, each with a pitch that goes up or
    down, and with two tones that make it a vowel."""
    out = array("h")
    while len(out) < 48000 * seconds:
        pitch, change = chance.uniform(100, 180), chance.uniform(-40, 40)
        filters = [[2 * math.exp(-math.pi * 90 / 48000) * math.cos(2 * math.pi * f / 48000),
                    -math.exp(-2 * math.pi * 90 / 48000), 0.0, 0.0]
                   for f in (chance.uniform(300, 800), chance.uniform(900, 2300))]
        length, phase = chance.randrange(6000, 14000), 0.0
        for i in range(length):
            phase += (pitch + change * i / length) / 48000
            push = 1500.0 * min(1, i / 1500, (length - i) / 3000) if phase >= 1 else 0.0
            phase %= 1
            total = 0.0
            for f in filters:
                f[2], f[3] = push + f[0] * f[2] + f[1] * f[3], f[2]
                total += f[2]
            out.append(int(max(-30000, min(30000, total))))
        out.extend(bytes(chance.randrange(1000, 5000)))
    return out


class Room:
    """Where somebody makes a call. late: so many milliseconds later than
    planned does the sound come out of the loudspeaker; None: they have
    headphones."""

    PIECE = 480                 # samples: 10 milliseconds
    ECHOES = ((150, 0.3), (600, 0.15), (1500, 0.08))        # so many samples later, and so loud

    def __init__(self, engine, late=None):
        self.engine, self.late, self.speaks, self.gone = engine, late, False, False
        self.air = array("h", bytes(2 * 48000 * 60))        # what the loudspeaker played
        self.words = voice(4, random.Random(late or 1))
        if late is not None:
            engine.pipe.get_by_name("mix").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, self.plays)
        threading.Thread(target=self.speak, daemon=True).start()

    def leave(self):
        self.gone = True

    def plays(self, _pad, info):
        piece = info.get_buffer()
        at = piece.pts * 48 // 10 ** 6 + 48 * (self.engine.plan() + self.late)
        sound = array("h", piece.extract_dup(0, piece.get_size()))
        if at + len(sound) <= len(self.air):
            self.air[at:at + len(sound)] = sound
        return Gst.PadProbeReturn.OK

    def heard(self, at):
        """What gets into the microphone."""
        out = [0] * self.PIECE
        if self.speaks:
            out = [self.words[(at + i) % len(self.words)] for i in range(self.PIECE)]
        for later, loud in self.ECHOES if self.late is not None else ():
            echo = self.air[max(0, at - later):max(0, at - later) + self.PIECE]
            out = [a + loud * b for a, b in zip(out, echo)]
        return array("h", [int(max(-32768, min(32767, a))) for a in out]).tobytes()

    def speak(self):
        mouth, count = self.engine.pipe.get_by_name("mouth"), None
        while not self.gone and self.engine.pipe is not None:
            now = self.engine.pipe.get_current_running_time()
            if now != Gst.CLOCK_TIME_NONE:
                now = now * 48 // 10 ** 6 // self.PIECE
                for number in range(now if count is None else count, now):
                    piece = Gst.Buffer.new_wrapped(self.heard(number * self.PIECE))
                    piece.pts, piece.duration = number * 10 * Gst.MSECOND, 10 * Gst.MSECOND
                    mouth.emit("push-buffer", piece)
                count = now
            time.sleep(0.004)


@unittest.skipIf(callaudio.Gst is None, "GStreamer is missing")
class NamesTest(unittest.TestCase):
    def test_no_name_is_taken_twice(self):
        """The engines share so much that one of them could take a name that
        means something else in another."""
        for engine in (callengine.Engine(bytes(256), True, None, None), voiceengine.Room(None, None),
                       voicestream.Stream(None, 1, None)):
            kind = type(engine)
            self.assertEqual([name for name in vars(engine) if hasattr(kind, name)], [], kind)
            for name, function in inspect.getmembers(kind, inspect.isfunction):
                for other in [vars(one)[name] for one in kind.__mro__ if name in vars(one) and name != "__init__"]:
                    with self.subTest(kind=kind.__name__, name=name):
                        self.assertEqual(*[len(inspect.signature(f).parameters) for f in (function, other)])


@unittest.skipIf(callaudio.Gst is None, "GStreamer is missing")
class InTimeTest(unittest.TestCase):
    """The sound has to be at the speaker when it is taken, always."""

    def setUp(self):
        self.speaker = callaudio.Speaker(lambda *what: None)
        self.speaker.out, self.speaker.pipe, self.speaker.waits = mock.Mock(), mock.Mock(), mock.Mock()
        self.speaker.pipe.get_current_running_time = lambda: self.now * Gst.MSECOND
        self.speaker.waits.get_property = lambda _name: self.waiting * Gst.MSECOND
        self.speaker.waits.get_static_pad.return_value.peer_query = self.needs
        self.speaker.out.get_property = lambda name: {
            "stats": mock.Mock(get_value=lambda _what: self.played),
            "last-sample": mock.Mock(**{"get_buffer.return_value.pts": self.at * Gst.MSECOND})}[name]
        self.now, self.at, self.played, self.waiting, self.slow = 1000, 0, 0, 1000, 0

    def needs(self, about):
        about.set_latency(True, self.slow * Gst.MSECOND, Gst.CLOCK_TIME_NONE)
        return True

    def look(self, *lefts, plays=True, times=1):
        """At the next looks, the sound is so many milliseconds too early.
        And then: so much later than planned is everything heard."""
        for left in lefts * times:
            self.now += 100
            self.at = self.now - callaudio.MIXED - left
            self.played += 10 if plays else 0
            self.assertTrue(self.speaker.enough())
        if self.speaker.out.set_property.called:
            self.speaker.out.set_property.assert_called_with("ts-offset", self.speaker.given * Gst.MSECOND)
        return self.speaker.given

    def test_all_is_well(self):
        self.assertEqual(self.look(40, 60, 50), 0)
        self.assertEqual(self.look(40, 60, 130, 5, 0, 20, 145, 300, 90, times=20), 0)
        self.speaker.out.set_property.assert_not_called()

    def test_set_right_at_the_beginning(self):
        """A speaker does not begin at once. As soon as it runs evenly, that
        is put right exactly. Later only much of it counts."""
        self.assertEqual(self.look(-150, -50, 60, 95, 85), 0)
        self.assertEqual(self.look(90), -40)
        self.assertEqual(self.look(50, 95, 140, 60, times=20), -40)
        self.assertEqual(self.look(200, 160, 170, 50, 160), -40 - 110)

    def test_a_little_more_at_the_beginning(self):
        self.assertEqual(self.look(20, 25, 15), 30)
        self.assertEqual(self.look(20, times=100), 30)

    def test_somebody_is_heard_already(self):
        """Then a little does not matter any more."""
        self.speaker.begun = True
        self.assertEqual(self.look(90, times=100), 0)

    def test_it_comes_too_late(self):
        """Then it gets more time, and still more when that is no help; but
        not without an end."""
        self.speaker.begun = True
        self.assertEqual([self.look(0, times=4) for _i in range(8)], [0, 50, 50, 150, 150, 350, 350, 750])
        self.assertEqual(self.look(0, times=200), 50 + 100 + 200 + 400 + 800)
        self.assertEqual(self.look(30, 0, 0, 0, 0, 0, 0, 0, 0), 1550 + 50)

    def test_so_late_that_nothing_waits(self):
        """What is played now would have been early. But when nothing waits
        after it, the next one does not come in time."""
        self.waiting = 0
        self.assertEqual(self.look(150, times=3), 50)

    def test_somebody_needs_more_time(self):
        """A part that takes longer than others: the sound gets that."""
        self.assertEqual(self.look(50, times=8), 0)
        self.slow = 120
        self.assertEqual(self.look(50, times=8), 110)

    def test_nothing_is_played(self):
        """The speaker is not open yet, or it was unplugged."""
        self.assertEqual(self.look(-500, times=50, plays=False), 0)
        self.speaker.out = None
        self.assertTrue(self.speaker.enough())


@unittest.skipIf(callaudio.Gst is None, "GStreamer is missing")
class TellingTest(unittest.TestCase):
    """What takes out the echo has to know how late it comes."""

    def setUp(self):
        self.audio = callaudio.Audio(lambda *what: None, 1)
        self.audio.pipe, self.told = mock.Mock(), []
        self.audio.pipe.get_by_name.return_value.get_static_pad.return_value.send_event = self.event

    def event(self, event):
        self.told.append(event.parse_latency() // Gst.MSECOND - self.audio.plan())

    def look(self, *lags):
        for lag in lags:
            self.audio.lag = lambda lag=lag: lag
            self.assertTrue(self.audio.enough())
        told, self.told = self.told, []
        return told

    def test_once_at_the_beginning(self):
        """Not before the speaker is open: then its clock stands still, and it
        seems to be later and later."""
        self.assertEqual(self.look(None, None, 60, 160, 260, 330, 328, 340, 360, 390), [328])

    def test_only_when_it_matters(self):
        self.assertEqual(self.look(50, 50, 70, 100, 150, 190), [50])
        self.assertEqual(self.look(195, 199, 200, 201, 201), [200])
        self.assertEqual(self.look(150, 141, 140, 139), [140])
        self.assertEqual(self.look(None, None, 145, 142), [])

    def test_when_the_sound_is_moved(self):
        """What enough() gives counts, too."""
        self.assertEqual(self.look(80, 80), [80])
        self.audio.given = -50
        self.assertEqual(self.look(80, 80), [])
        self.audio.given = -110
        self.assertEqual(self.look(80, 80), [-30])

    def test_another_speaker(self):
        self.assertEqual(self.look(50, 50, 300, 302, 302, 48, 50, 50), [50, 302, 50])

    def test_again_after_a_new_plan(self):
        """All the parts of the pipeline are told what is planned then."""
        message = mock.Mock(type=Gst.MessageType.LATENCY)
        self.audio.message(None, message)
        self.assertEqual(self.told, [])
        self.assertEqual(self.look(80, 80), [80])
        self.audio.message(None, message)
        self.audio.pipe.recalculate_latency.assert_called_with()
        self.assertEqual(self.told, [80])


if __name__ == "__main__":
    unittest.main()
