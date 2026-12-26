# SPDX-License-Identifier: GPL-3.0-or-later
"""The sound of a voice chat (voiceengine.py): some of our engines in this
program, each with a tone of its own in place of the microphone, talk through
a stand-in for Telegram's server (standin_sfu.py). Nobody hears it.

As for test_callengine.py, this computer needs a network address, but no
network."""

import gc
import math
import os
import random
import struct
import sys
import threading
import time
import unittest
import weakref
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gi  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

import standin_sfu  # noqa: E402
from sona_telegram import voiceengine  # noqa: E402

RATE = 48000
TONES = {"Alice": 440, "Bob": 660, "Carol": 880}
EAR = "appsink name=ear emit-signals=true sync=true"


def loud(samples, tone):
    """How much of this tone is in there, between 0 and 1."""
    step = 2 * math.pi * tone / RATE
    a = sum(s * math.cos(step * i) for i, s in enumerate(samples))
    b = sum(s * math.sin(step * i) for i, s in enumerate(samples))
    return 2 * math.hypot(a, b) / max(1, len(samples)) / 32768


class Person:
    def __init__(self, server, name, source="", **more):
        self.server, self.name, self.told, self.sound = server, name, [], b""
        os.environ["SONA_TELEGRAM_CALL_SOURCE"] = source or (
            "audiotestsrc is-live=true freq=%d volume=0.2" % TONES[name])
        # What takes out echo and noise is made for voices, not for tones.
        self.room = voiceengine.Room(self.ready, lambda *what: self.told.append(what), **dict({"clean": False}, **more))
        self.ssrc = self.room.ssrc
        self.room.start()
        found = self.room.pipe.get_by_name("ear")
        if found is not None:
            found.connect("new-sample", self.hears)

    def ready(self, ssrc, payload):
        assert ssrc == self.ssrc
        self.room.joined(self.server.join(self.name, payload))

    def hears(self, sink):
        buffer = sink.emit("pull-sample").get_buffer()
        self.sound = (self.sound + buffer.extract_dup(0, buffer.get_size()))[-RATE // 5 * 4:]
        return Gst.FlowReturn.OK

    def tones(self):
        """Whom they hear in the last fifth of a second."""
        samples = struct.unpack("<%dh" % (len(self.sound) // 2), self.sound)[::2]      # the left ear
        return {name for name, tone in TONES.items() if loud(samples, tone) > 0.02}

    def states(self):
        return [value for what, value in self.told if what == "state"]

    def speaks(self, person):
        """Whether this one says that person speaks; None: never said."""
        ssrc = 0 if person is self else person.ssrc
        return next((on for what, (n, on) in reversed([t for t in self.told if t[0] == "speaks"]) if n == ssrc), None)


@unittest.skipIf(voiceengine.missing(), "parts of GStreamer are missing: %s" % ", ".join(voiceengine.missing()))
@unittest.skipUnless(standin_sfu.address(), "this computer has no network address")
class VoiceTest(unittest.TestCase):
    def setUp(self):
        os.environ["SONA_TELEGRAM_CALL_SINK"] = "audio/x-raw,format=S16LE,channels=2,rate=48000 ! " + EAR
        self.addCleanup(os.environ.pop, "SONA_TELEGRAM_CALL_SINK", None)
        self.addCleanup(os.environ.pop, "SONA_TELEGRAM_CALL_SOURCE", None)
        self.server = standin_sfu.Server()
        self.addCleanup(self.server.stop)
        self.people = []

    def come(self, *names, **more):
        for name in names:
            person = Person(self.server, name, **more)
            self.addCleanup(person.room.stop)
            self.people.append(person)
        return self.people[-len(names):]

    def until(self, check, what, seconds=20):
        end, context, good = time.monotonic() + seconds, GLib.MainContext.default(), False
        clock = GLib.timeout_add(50, lambda: True)
        while not good and time.monotonic() < end:
            context.iteration(True)
            good = check()
        GLib.source_remove(clock)
        self.assertTrue(good, "%s. %s" % (what, [(p.name, p.told, p.tones()) for p in self.people]))

    def wait(self, seconds):
        end = time.monotonic() + seconds
        self.until(lambda: time.monotonic() > end, "time stands still", seconds + 5)

    def test_three_people(self):
        alice, bob, carol = self.come(*TONES)
        self.until(lambda: all(p.states() == ["connecting", "connected"] for p in self.people), "not all got in")
        # Everybody comes with the microphone off.
        self.wait(1)
        self.assertEqual([p.tones() for p in self.people], [set()] * 3)
        for p in self.people:
            p.room.mute(False)
        self.until(lambda: alice.tones() == {"Bob", "Carol"} and bob.tones() == {"Alice", "Carol"}
                   and carol.tones() == {"Alice", "Bob"}, "they don't hear each other")
        self.until(lambda: alice.speaks(bob) and alice.speaks(carol) and alice.speaks(alice) and bob.speaks(alice),
                   "nobody noticed who speaks")

    def both(self):
        """Two people who hear each other."""
        alice, bob = self.come("Alice", "Bob")
        for p in (alice, bob):
            p.room.mute(False)
        self.until(lambda: alice.tones() == {"Bob"} and bob.tones() == {"Alice"}, "they don't hear each other")
        return alice, bob

    def test_the_microphone_off(self):
        """Then nothing is sent, not even silence; and it goes on after a
        long while."""
        alice, bob = self.both()
        packets = self.server.places["Bob"].packets
        bob.room.mute(True)
        self.until(lambda: not alice.tones(), "it was still heard")
        self.wait(0.3)
        before = packets[bob.ssrc]
        self.wait(4)
        self.assertEqual(packets[bob.ssrc], before)
        self.assertIs(alice.speaks(bob), False)
        self.assertEqual(bob.tones(), {"Alice"})
        for _again in range(2):
            bob.room.mute(False)
            began = time.monotonic()
            self.until(lambda: alice.tones() == {"Bob"}, "it stayed off")
            self.assertLess(time.monotonic() - began, 1.5)
            self.until(lambda: alice.speaks(bob), "nobody noticed that")
            bob.room.mute(True)
            self.until(lambda: not alice.tones(), "it was still heard")
            self.wait(1)
        self.assertEqual(set(alice.states()), {"connecting", "connected"})

    def test_how_loud_somebody_is_for_you(self):
        alice, bob, carol = self.come(*TONES)
        alice.room.volume(bob.ssrc, 0)          # before anything is heard of them
        for p in (bob, carol):
            p.room.mute(False)
        self.until(lambda: alice.tones() == {"Carol"} and carol.tones() == {"Bob"}, "Bob should be quiet for Alice")
        alice.room.volume(bob.ssrc, 2)
        alice.room.volume(carol.ssrc, 0)
        self.until(lambda: alice.tones() == {"Bob"}, "now Bob should be heard, and not Carol")

    def test_somebody_leaves(self):
        """And comes back, with another number; and somebody comes late."""
        alice, bob = self.both()
        self.until(lambda: alice.speaks(bob), "nobody noticed that Bob speaks")
        self.server.leave("Bob")
        bob.room.stop()
        alice.room.forget(bob.ssrc)
        self.assertEqual(alice.room.voices, {})
        self.assertIs(alice.speaks(bob), False)
        self.until(lambda: not alice.tones(), "who left is still heard")
        carol, again = self.come("Carol", "Bob")
        for p in (carol, again):
            p.room.mute(False)
        self.until(lambda: alice.tones() == {"Bob", "Carol"} and again.tones() == {"Alice", "Carol"},
                   "they don't hear each other")
        # What was made for the first Bob is given back.
        self.until(lambda: not alice.room.gone, "that stays for ever", 10)
        self.wait(0.5)
        self.assertEqual((alice.tones(), alice.states()), ({"Bob", "Carol"}, ["connecting", "connected"]))

    def test_somebody_leaves_while_they_speak(self):
        """Some of their packets still come after we know that they left.
        They are not heard any more, and the others are all the same."""
        alice, bob, carol = self.come(*TONES)
        for p in (bob, carol):
            p.room.mute(False)
        self.until(lambda: alice.tones() == {"Bob", "Carol"} and alice.speaks(bob), "they are not heard")
        alice.room.forget(bob.ssrc)
        self.until(lambda: alice.tones() == {"Carol"}, "Bob is still heard")
        self.wait(voiceengine.EMPTY + 1)
        self.assertEqual((alice.tones(), alice.states()), ({"Carol"}, ["connecting", "connected"]))
        self.assertIs(alice.speaks(bob), False)
        # They did not leave after all: Telegram told us of them once more.
        alice.room.volume(bob.ssrc, 1)
        self.until(lambda: alice.tones() == {"Bob", "Carol"} and alice.speaks(bob), "Bob is not heard any more")

    def test_many_come_and_go(self):
        """One after the other: a few packets of each, and they leave again.
        Carol is heard all the time."""
        alice, bob, carol = self.come(*TONES)
        for p in (bob, carol):
            p.room.mute(False)
        self.until(lambda: alice.tones() == {"Bob", "Carol"}, "they are not heard")
        hand_on, others = self.server.hand_on, []

        def as_others(place, data):
            """What Bob says, somebody else says every time."""
            if place.who == "Bob" and others:
                data = data[:8] + struct.pack("!I", others[-1]) + data[12:]
            hand_on(place, data)
        self.server.hand_on = as_others
        with mock.patch.object(voiceengine, "EMPTY", 0.2):
            alice.room.forget(bob.ssrc)
            for number in range(1, 31):
                others.append(number)
                self.until(lambda number=number: number in alice.room.voices, "%d is not heard" % number, 5)
                self.wait(0.1 * random.random())
                alice.room.forget(number)
            others.append(99)
            self.until(lambda: 99 in alice.room.voices and not alice.room.gone, "they stay for ever", 10)
            self.until(lambda: alice.tones() == {"Bob", "Carol"}, "somebody is not heard any more")
        self.assertEqual(set(alice.room.voices), {99, carol.ssrc})
        self.assertEqual(alice.states(), ["connecting", "connected"])

    def test_other_packets(self):
        """What is no sound (a picture, a tone of a telephone), or is sound
        of our own, that comes back: it is left alone, and does no harm."""
        alice, bob = self.both()
        hand_on, sent = self.server.hand_on, []

        def with_more(place, data):
            hand_on(place, data)
            if place.who == "Bob":
                for kind, ssrc in ((100, 7), (126, 8), (13, 9), (0, 10), (111, alice.ssrc)):
                    more = data[:1] + bytes([kind | data[1] & 0x80]) + data[2:8] + struct.pack("!I", ssrc) + data[12:]
                    self.server.places["Alice"].voices.emit("push-buffer", Gst.Buffer.new_wrapped(more))
                    sent.append(kind)
        self.server.hand_on = with_more
        self.until(lambda: len(sent) > 200, "nothing was sent")
        self.assertEqual((alice.states(), alice.tones(), set(alice.room.voices)),
                         (["connecting", "connected"], {"Bob"}, {bob.ssrc}))

    def test_a_dozen_at_once(self):
        alice, bob = self.both()
        hand_on, many = self.server.hand_on, set(range(101, 113))

        def as_many(place, data):
            for ssrc in many if place.who == "Bob" else ():
                hand_on(place, data[:8] + struct.pack("!I", ssrc) + data[12:])
        self.server.hand_on = as_many
        self.until(lambda: many <= set(alice.room.voices), "not all of them are heard")
        self.wait(2)
        late = [n for n in many if time.monotonic() - alice.room.voices[n].came > 1]
        self.assertEqual((late, alice.states()), ([], ["connecting", "connected"]))
        self.assertEqual(alice.tones(), {"Bob"})

    def test_the_loudness_is_told(self):
        """Telegram's server learns from each packet how loud it is."""
        alice, bob = self.both()
        packet = self.server.places["Alice"].last
        self.assertEqual(packet[0] & 0x10, 0x10, "there is nothing beside the sound")
        self.assertEqual(packet[12:14], b"\xbe\xde")
        self.assertEqual(packet[16] >> 4, 1)
        # A tone at 0.2 is 17 decibels under the loudest.
        self.assertLess(abs((packet[17] & 0x7F) - 17), 3)

    def test_not_telegrams_server(self):
        """With another certificate than Telegram told us: not a word goes
        there."""
        real = self.server.join
        self.server.join = lambda who, payload: real(who, payload).replace('"fingerprint": "', '"fingerprint": "00:')
        bob, = self.come("Bob")
        bob.room.mute(False)
        self.until(lambda: "wrong" in bob.states(), "nobody noticed")
        self.wait(1)
        self.assertEqual(bob.states(), ["connecting", "wrong"])
        # What got there has no sound in it.
        packet = self.server.places["Bob"].last
        self.assertTrue(not packet or packet[17] & 0x7F == 127, packet[:20])

    def test_the_way_is_gone(self):
        alice, bob = self.both()
        self.server.lose = lambda who, _packet: who == "Bob"
        self.server.muted.add("Bob")
        self.until(lambda: not alice.tones(), "Bob is still there")
        started = time.monotonic()
        self.until(lambda: "lost" in bob.states(), "Bob did not notice", 80)
        print("noticed after", time.monotonic() - started, bob.told)

    def test_two_at_the_same_moment(self):
        """Whoever is heard for the first time gets a place of their own in
        the mix, also when somebody else asks for one just then."""
        alice, = self.come("Alice")
        coming, first, hear = threading.Semaphore(0), threading.Event(), alice.room.hear

        def comes(pad):
            coming.release()
            hear(pad)

        def place(_mix, _pad):
            """The first one stops here until the second one has asked."""
            if not first.is_set():
                first.set()
                for _both in range(2):
                    coming.acquire(timeout=5)
                time.sleep(0.3)
        alice.room.hear = comes
        alice.room.mix.connect("pad-added", place)
        for p in self.come("Bob", "Carol"):
            p.room.mute(False)
        self.until(lambda: alice.tones() == {"Bob", "Carol"}, "one of them is not heard")
        self.assertTrue(first.is_set())

    def test_nothing_is_received_any_more(self):
        """What takes in the packets has stopped: then the connection counts
        as lost, whatever the server thinks."""
        alice, _bob = self.both()
        part = alice.room.pipe.iterate_all_by_element_factory_name("nicesrc").next()[1]
        part.post_message(Gst.Message.new_error(part, GLib.Error("streaming stopped, reason not-linked"), "test"))
        self.until(lambda: alice.states()[-1] == "lost", "nobody noticed")
        self.wait(1)
        self.assertEqual(alice.states(), ["connecting", "connected", "lost"])

    def test_a_speaker_that_breaks(self):
        """As when the computer's sound starts anew: that is said, and the
        voice chat is begun again."""
        os.environ["SONA_TELEGRAM_CALL_SINK"] = "identity error-after=100 ! fakesink sync=true"
        alice, bob = self.come("Alice", "Bob")
        bob.room.mute(False)
        self.until(lambda: alice.states()[-1] == "lost", "it goes on without a speaker")
        self.assertEqual([t for t in alice.told if t[0] == "sound"],
                         [("sound", "The speaker does not work, so you can't hear them.")])
        self.assertTrue(alice.room.deaf)

    def test_nothing_is_left(self):
        """What was made for a voice chat is given back when it is over."""
        os.environ["SONA_TELEGRAM_CALL_SINK"] = "fakesink sync=true"

        def talk():
            """Two hear each other, and leave."""
            alice, bob = Person(self.server, "Alice"), Person(self.server, "Bob")
            for p in (alice, bob):
                p.room.mute(False)
            self.until(lambda: alice.speaks(bob) and bob.speaks(alice), "they don't hear each other")
            for p in (alice, bob):
                p.room.stop()
                self.server.leave(p.name)
            return [weakref.ref(p.room) for p in (alice, bob)]
        files = []
        for _again in range(3):
            rooms = talk()
            self.until(lambda rooms=rooms: gc.collect() >= 0 and not any(room() for room in rooms), "it is still there", 5)
            self.wait(0.3)
            files.append(len(os.listdir("/proc/self/fd")))
        self.assertLess(files[2] - files[1], 5, "open files: %s" % files)

    def test_a_stream(self):
        """Then there is nothing to connect to."""
        alice, = self.come("Alice")
        self.server.join = lambda _who, _payload: '{"stream":true}'
        bob, = self.come("Bob")
        self.until(lambda: "stream" in bob.states(), "that is a stream")
        self.server.join = lambda _who, _payload: '{"transport":null}'
        carol, = self.come("Carol")
        self.until(lambda: "lost" in carol.states(), "that is nothing")


if __name__ == "__main__":
    unittest.main()
