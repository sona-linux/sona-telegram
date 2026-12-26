# SPDX-License-Identifier: GPL-3.0-or-later
"""The way through Telegram's relays (callrelay.py), with a stand-in for one,
and plain sockets where webrtcbin would be."""

import base64
import os
import socket
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sona_telegram import callrelay  # noqa: E402
from standin_relay import Relay  # noqa: E402

TAG = bytes(range(100, 116))


def soon(check, seconds=5):
    """Waits until it is so."""
    end = time.monotonic() + seconds
    while not check():
        if time.monotonic() > end:
            return False
        time.sleep(0.01)
    return True


class Side:
    """One side of a call: its Relays, and a socket like webrtcbin's."""

    def __init__(self, servers, number=0):
        self.places = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(5)
        self.relays = callrelay.Relays(servers, self.places.append, number)
        self.relays.home = self.sock.getsockname()

    def start(self):
        self.relays.start()
        return self

    def stop(self):
        self.relays.stop()
        self.sock.close()


class RelayTest(unittest.TestCase):
    def setUp(self):
        self.relay = Relay()
        self.addCleanup(self.relay.stop)

    def side(self, servers, number=0):
        side = Side(servers, number)
        self.addCleanup(side.stop)
        return side.start()

    def two(self, tcp=False, numbers=(0, 0)):
        """Both sides of a call, with their places at the relay."""
        servers = [self.relay.server(7, TAG, tcp)]
        sides = [self.side(servers, n) for n in numbers]
        for side in sides:
            self.assertTrue(soon(lambda s=side: s.places), "the relay did not answer")
        return sides

    def through(self, tcp):
        one, other = self.two(tcp)
        place = other.places[0]
        door, = one.relays.meet(place.name, place.port)
        for words in (b"a", b"hello there", bytes(range(256)) * 5):
            one.sock.sendto(words, door)
            data, back = other.sock.recvfrom(4096)
            self.assertEqual(data, words)
            # The other side was not told yet where this came from: a door
            # opened for it by itself, and answers go the same way back.
            other.sock.sendto(words[::-1], back)
            data, where = one.sock.recvfrom(4096)
            self.assertEqual(data, words[::-1])
            self.assertEqual(where, door, "from another door than it went out of")
        self.assertEqual(self.relay.passed, 6)
        self.assertEqual(self.relay.wrong, [])

    def test_there_and_back(self):
        self.through(False)

    def test_there_and_back_by_tcp(self):
        self.through(True)

    def test_numbers_that_telegram_gives(self):
        one, other = self.two(numbers=(1, 2))
        self.assertEqual([one.places[0].name, other.places[0].name], ["reflector-1-1.reflector", "reflector-1-2.reflector"])

    def test_nobody_else_gets_in(self):
        one, other = self.two()
        place = other.places[0]
        door, = one.relays.meet(place.name, place.port)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as stranger:
            stranger.sendto(b"let me in", door)
            one.sock.sendto(b"it is me", door)
            self.assertEqual(other.sock.recvfrom(4096)[0], b"it is me")
        # And at the relay, who has another key.
        self.assertEqual(self.relay.passed, 1)

    def test_the_same_door_each_time(self):
        one, other = self.two()
        place = other.places[0]
        self.assertEqual(one.relays.meet(place.name, place.port), one.relays.meet(place.name, place.port))
        self.assertEqual(one.relays.meet(place.name, place.port + 1), [], "a port that no relay has")
        self.assertEqual(one.relays.meet("reflector-9-5.reflector", place.port), [], "a server that is not there")

    def test_not_too_many_doors(self):
        one, other = self.two()
        port = other.places[0].port
        for number in range(1, 200):
            one.relays.meet("reflector-1-%d.reflector" % number, port)
        self.assertEqual(sum(len(r.doors) for r in one.relays.relays), callrelay.MOST_DOORS)

    def test_no_door_before_webrtcbin_listens(self):
        side = Side([self.relay.server(7, TAG)])
        self.addCleanup(side.stop)
        side.relays.home = None
        side.start()
        self.assertEqual(side.relays.meet("reflector-1-5.reflector", self.relay.port), [])

    def test_a_relay_that_is_silent_at_first(self):
        self.relay.answers = False
        side = self.side([self.relay.server(7, TAG)])
        time.sleep(0.7)
        self.assertEqual(side.places, [])
        self.relay.answers = True
        self.assertTrue(soon(lambda: side.places), "it asked only once")

    def test_a_line_that_breaks(self):
        """By TCP: the relay hangs up, and a new line is made."""
        side = self.side([self.relay.server(7, TAG, True)])
        self.assertTrue(soon(lambda: side.places))
        self.assertTrue(soon(lambda: self.relay.places))
        self.relay.places.clear()
        for line in list(self.relay.lines):
            line.shutdown(socket.SHUT_RDWR)
        self.assertTrue(soon(lambda: self.relay.places), "it did not come back")
        self.assertEqual(self.relay.wrong, [])

    def test_a_relay_that_can_not_be_reached(self):
        nowhere = dict(self.relay.server(7, TAG, True), port=1)
        side = self.side([nowhere, self.relay.server(9, TAG)])
        self.assertTrue(soon(lambda: side.places))
        self.assertEqual([p.server for p in side.places], [2])


class ServersTest(unittest.TestCase):
    """What TDLib says about the servers of a call."""

    @staticmethod
    def server(number, host="127.0.0.1", tag=TAG, port=5000, ipv6="", tcp=False, kind="TelegramReflector"):
        return {"@type": "callServer", "id": number, "ip_address": host, "ipv6_address": ipv6, "port": port,
                "type": {"@type": "callServerType" + kind, "peer_tag": tag, "is_tcp": tcp}}

    def relays(self, *servers):
        got = callrelay.Relays(list(servers), None)
        self.addCleanup(got.stop)
        return got.relays

    def test_the_tag_as_tdlib_writes_it(self):
        for tag in (TAG, base64.b64encode(TAG).decode()):
            relay, = self.relays(self.server("7", tag=tag))
            self.assertEqual(relay.key, TAG[:12])
            self.assertEqual((relay.tag[:12], len(relay.tag)), (TAG[:12], 16))
        for tag in ("", "no base64!", base64.b64encode(TAG[:9]).decode(), None):
            self.assertEqual(self.relays(self.server("7", tag=tag)), [])

    def test_their_places_in_the_row(self):
        """The servers count in the order of their numbers, which may be
        below zero; one with several ports or ways is one server."""
        got = self.relays(self.server("900"), self.server("-5"), self.server("900", port=5001, tcp=True),
                          self.server("30", ipv6="::1"), self.server("1", kind="Webrtc"))
        self.assertEqual([(r.server, r.port, r.tcp, r.where[0]) for r in got], [
            (3, 5000, False, "127.0.0.1"), (1, 5000, False, "127.0.0.1"), (3, 5001, True, "127.0.0.1"),
            (2, 5000, False, "127.0.0.1"), (2, 5000, False, "::1")])

    def test_what_makes_no_sense(self):
        self.assertEqual(self.relays(self.server("1", host="relay.example.org"), self.server("2", port=0),
                                     self.server("3", port=70000), self.server("4", host=None),
                                     {"@type": "callServer", "id": "5"}), [])

    def test_the_names_of_places(self):
        self.assertEqual(callrelay.place("reflector-3-4000000000.reflector"), (3, 4000000000))
        for name in ("reflector-3.reflector", "reflector-300-1.reflector", "reflector-1-0.reflector",
                     "reflector-1-4294967296.reflector", "example.org", "reflector-1-5.reflector.example.org",
                     "reflector-1-5.reflector\n"):
            self.assertIsNone(callrelay.place(name), name)

    def test_nothing_to_do(self):
        relays = callrelay.Relays([], None)
        relays.start()
        self.assertIsNone(relays.thread)
        relays.stop()


if __name__ == "__main__":
    unittest.main()
