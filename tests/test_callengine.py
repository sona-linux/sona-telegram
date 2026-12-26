# SPDX-License-Identifier: GPL-3.0-or-later
"""The sound of a call (callengine.py): two engines in this program call each
other, with a tone in place of the microphone, and nobody hears it.

They find each other by this computer's own network address, and need no
other network. Where there is none at all (Nix's build sandbox), or a part of
GStreamer is missing, these tests are left out; Sona Telegram's flake runs
them with a network of their own (checks.calls)."""

import fcntl
import gc
import os
import socket
import struct
import sys
import time
import unittest
import weakref

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gi  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from sona_telegram import callengine, callsetup  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
