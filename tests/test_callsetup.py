# SPDX-License-Identifier: GPL-3.0-or-later
"""How two programs agree on a call (callsetup.py)."""

import gzip
import hashlib
import json
import os
import ssl
import sys
import textwrap
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sona_telegram import callsetup  # noqa: E402
import telegram_reader  # noqa: E402

PRINT = ":".join("%02X" % (i * 7 % 256) for i in range(32))
# As webrtcbin writes it, shortened.
OURS = """v=0
o=- 123 0 IN IP4 0.0.0.0
s=-
t=0 0
a=ice-options:trickle
a=group:BUNDLE audio0 application1
m=audio 9 UDP/TLS/RTP/SAVPF 111
c=IN IP4 0.0.0.0
a=setup:actpass
a=ice-ufrag:abcd+EFG/
a=ice-pwd:0123456789abcdefghijklmn+/
a=mid:audio0
a=fingerprint:sha-256 %s
m=application 9 UDP/DTLS/SCTP webrtc-datachannel
a=mid:application1
a=sctp-port:5000
""" % PRINT.lower()
# As Telegram's programs write it.
THEIRS = {"@type": "InitialSetup", "ufrag": "XyZ1", "pwd": "abcdefghijklmnopqrstuvwx", "renomination": True,
          "fingerprints": [{"hash": "sha-256", "setup": "passive", "fingerprint": PRINT}]}


class MessagesTest(unittest.TestCase):
    def test_there_and_back(self):
        m = {"@type": "MediaState", "muted": True, "name": "Zoë"}
        self.assertEqual(callsetup.unpack(callsetup.pack(m)), m)

    def test_packed_ones(self):
        m = {"@type": "Candidates", "candidates": []}
        self.assertEqual(callsetup.unpack(gzip.compress(json.dumps(m).encode())), m)

    def test_what_is_no_message(self):
        for words in (b"", b"x", b"[]", b"7", b"null", b"{}", b'{"@type": 5}', b"\x1f\x8b", b"\x1f\x8bgarbage",
                      b"\xff\xfe", b"[" * 100000, gzip.compress(b'"' + b"a" * (2 * callsetup.LONGEST) + b'"')):
            self.assertIsNone(callsetup.unpack(words), words[:20])

    def test_what_comes_in(self):
        def packet(first, second, ssrc=5):
            return bytes([first, second]) + bytes(6) + ssrc.to_bytes(4, "big")
        for good in (packet(0x80, 111), packet(0x90, 111 | 0x80), packet(0xBF, 111),    # sound, with this or that
                     packet(0x80, 200), packet(0x81, 201, 7), packet(0x80, 207),        # how it arrives
                     packet(0, 1), packet(22, 254), packet(23, 100), b"", b"\x80\x64"):   # STUN, DTLS
            self.assertTrue(callsetup.expected(good, 7), good)
        for bad in (packet(0x80, 100), packet(0x80, 126), packet(0x80, 96 | 0x80), packet(0x80, 0),
                    packet(0x80, 111, 7)):
            self.assertFalse(callsetup.expected(bad, 7), bad)
        for kind, ssrc, good in ((96, 5, True), (100 | 0x80, 5, True), (100, 6, False), (13, 5, False), (111, 7, False)):
            self.assertEqual(callsetup.expected(packet(0x80, kind, ssrc), 7, (5, 8)), good, (kind, ssrc))

    def test_muted(self):
        for on in (True, False):
            self.assertEqual(telegram_reader.read(callsetup.pack(callsetup.media_state(on))), ("MediaState", on))


class SetupTest(unittest.TestCase):
    def test_ours_as_telegram_reads_it(self):
        parts = callsetup.Parts.ours(OURS, "actpass")
        self.assertTrue(parts.good)
        kind, (ufrag, pwd, prints) = telegram_reader.read(callsetup.pack(parts.message()))
        self.assertEqual((kind, ufrag, pwd), ("InitialSetup", "abcd+EFG/", "0123456789abcdefghijklmn+/"))
        self.assertEqual(prints, [{"hash": "sha-256", "setup": "actpass", "fingerprint": PRINT}])

    def test_theirs_for_webrtcbin(self):
        places = callsetup.sections(OURS)
        self.assertEqual(places, [("audio", "audio0"), ("application", "application1")])
        words = callsetup.description(callsetup.Parts.told(THEIRS), places)
        lines = words.split("\r\n")
        self.assertIn("a=group:BUNDLE audio0 application1", lines)
        for line in ("a=ice-ufrag:XyZ1", "a=ice-pwd:abcdefghijklmnopqrstuvwx", "a=setup:passive",
                     "a=fingerprint:sha-256 " + PRINT):
            self.assertEqual(lines.count(line), 2, line)
        self.assertEqual(callsetup.sections(words.replace("\r", "")), places)

    def test_only_what_belongs_there(self):
        """Words from the other side can't begin a line of their own."""
        for field, value in (("ufrag", "a\r\na=candidate:1"), ("pwd", "x y"), ("ufrag", ""), ("pwd", None),
                             ("ufrag", 5 * [1]), ("pwd", "p" * 300)):
            self.assertFalse(callsetup.Parts.told(dict(THEIRS, **{field: value})).good, value)
        for one in ({}, {"hash": "sha-256"}, {"hash": "sha-256\n", "fingerprint": PRINT},
                    {"hash": "sha-256", "fingerprint": PRINT + "\na=x"}, "words"):
            self.assertFalse(callsetup.Parts.told(dict(THEIRS, fingerprints=[one])).good, one)
        for prints in (None, 5, "words"):
            self.assertFalse(callsetup.Parts.told({"@type": "InitialSetup", "fingerprints": prints}).good)
        self.assertEqual(callsetup.Parts.told(dict(THEIRS, fingerprints=[
            {"hash": "sha-256", "setup": "active\r\na=x", "fingerprint": PRINT}])).setup, "actpass")

    def test_the_right_certificate(self):
        """Only the one that they told of, sealed, counts."""
        theirs, another = (ssl.DER_cert_to_PEM_cert(b"certificate %d" % n) for n in (1, 2))
        for name, make in ("sha-256", hashlib.sha256), ("sha-512", hashlib.sha512), ("sha-1", hashlib.sha1):
            made = make(b"certificate 1").hexdigest().upper()
            parts = callsetup.Parts.told(dict(THEIRS, fingerprints=[{
                "hash": name, "setup": "passive", "fingerprint": ":".join(textwrap.wrap(made, 2))}]))
            self.assertTrue(parts.good)
            self.assertEqual(parts.fits(theirs), name != "sha-1", "sha-1 can be made to fit another one")
            for wrong in (another, None, "", "words", theirs[:-40]):
                self.assertFalse(parts.fits(wrong), wrong)

    def test_the_best_fingerprint(self):
        prints = [{"hash": "sha-1", "setup": "active", "fingerprint": "AA:BB"}] + THEIRS["fingerprints"]
        parts = callsetup.Parts.told(dict(THEIRS, fingerprints=prints))
        self.assertEqual((parts.digest, parts.setup), ("sha-256", "passive"))


class AgreementTest(unittest.TestCase):
    def setUp(self):
        self.line = []
        self.caller = callsetup.Agreement(True, lambda m: self.line.append(("called", m)), 1111)
        self.called = callsetup.Agreement(False, lambda m: self.line.append(("caller", m)), 2222)

    def talk(self):
        """All that is on its way, until nobody says anything more."""
        for _ in range(20):
            if not self.line:
                return
            to, m = self.line.pop(0)
            telegram_reader.read(callsetup.pack(m))
            getattr(self, to).take(m)
        self.fail("they never stop")

    def check(self):
        self.assertTrue(self.caller.agreed and self.called.agreed)
        self.assertEqual((self.caller.theirs, self.called.theirs), (2222, 1111))
        self.assertEqual((self.caller.asked, self.called.asked), (0, 0))

    def test_the_caller_asks(self):
        self.caller.ask()
        self.talk()
        self.check()

    def test_both_at_the_same_moment(self):
        for first in ("caller", "called"):
            self.setUp()
            getattr(self, first).ask()
            {"caller": self.called, "called": self.caller}[first].ask()
            self.talk()
            self.check()

    def test_asked_twice(self):
        self.caller.ask()
        self.caller.ask()
        self.assertEqual(len(self.line), 1)
        self.talk()
        self.caller.ask()
        self.assertEqual(self.line, [])

    def test_what_a_telegram_program_asks(self):
        """With what WebRTC has besides: more kinds of sound, and video."""
        self.called.take({"@type": "NegotiateChannels", "exchangeId": "77", "contents": [
            {"type": "video", "ssrc": "5", "payloadTypes": [{"id": 96, "name": "VP8", "clockrate": 90000}]},
            {"type": "audio", "ssrc": "4000000000", "payloadTypes": [
                {"id": 9, "name": "G722", "clockrate": 8000},
                {"id": 109, "name": "opus", "clockrate": 48000, "channels": 2}],
             "rtpExtensions": [{"id": 1, "uri": "urn:ietf:params:rtp-hdrext:ssrc-audio-level"}]}]})
        kind, (exchange, contents) = telegram_reader.read(callsetup.pack(self.line[0][1]))
        self.assertEqual((kind, exchange), ("NegotiateChannels", 77))
        # It sends with the number from our answer, and that is the one we take.
        self.assertEqual(contents, [(5, [(96, "VP8", 90000, 0)]), (4000000000, [(111, "opus", 48000, 2)])])
        self.assertEqual((self.called.their_picture, self.called.theirs), (5, 4000000000))
        # After the answer it says what it sends itself.
        self.assertEqual(self.line[1][1]["contents"][0]["ssrc"], "2222")
        self.assertEqual(len(self.line), 2)

    def test_a_camera(self):
        """It goes on, and off, and on while the other side still answers;
        and both at the same moment."""
        self.caller.ask()
        self.talk()
        for shows, other in ((self.caller, self.called), (self.called, self.caller)):
            shows.show(True)
            self.talk()
            self.assertEqual((shows.agreed, shows.taken, other.their_picture), (True, True, shows.picture))
            shows.show(False)
            self.talk()
            self.assertEqual((shows.agreed, shows.taken, other.their_picture), (True, False, 0))
            shows.show(True)
            shows.show(False)
            shows.show(True)
            self.talk()
            self.assertEqual((shows.agreed, shows.taken, other.their_picture), (True, True, shows.picture))
            shows.show(False)
            self.talk()
        self.caller.show(True)
        self.called.show(True)
        self.talk()
        self.assertEqual((self.caller.taken, self.called.taken), (True, True))
        self.assertEqual((self.caller.theirs, self.called.theirs), (2222, 1111))

    def test_the_numbers_of_a_picture(self):
        """Telegram's programs take them from the groups, also in an answer."""
        groups = [{"semantics": "FID", "ssrcs": ["5", "6"]}]
        self.called.take({"@type": "NegotiateChannels", "exchangeId": "7", "contents": [
            {"type": "video", "ssrc": "5", "ssrcGroups": groups + [{"semantics": "FID", "ssrcs": ["x"]}, 5, {}],
             "payloadTypes": [{"id": 101, "name": "H264"}, {"id": 100, "name": "VP8"}]}]})
        content = self.line[0][1]["contents"][0]
        self.assertEqual((content["ssrcGroups"], content["payloadTypes"][0]["id"]), (groups, 100))
        self.called.sees = False
        self.called.take({"@type": "NegotiateChannels", "exchangeId": "8", "contents": [content]})
        self.assertEqual((self.line[-2][1]["contents"], self.called.their_picture), ([], 0))

    def test_what_makes_no_sense(self):
        for contents in (None, 5, "x", [], ["x"], [{"type": "audio"}], [{"type": "audio", "ssrc": "9", "payloadTypes": 5}], [{"type": "audio", "ssrc": "0"}],
                         [{"type": "audio", "ssrc": "9", "payloadTypes": ["opus"]}],
                         [{"type": "audio", "ssrc": "9", "payloadTypes": [{"name": "opus", "id": 900}]}]):
            self.assertFalse(self.called.take({"@type": "NegotiateChannels", "exchangeId": "5", "contents": contents}))
            self.assertEqual(self.called.theirs, 0)


class CandidatesTest(unittest.TestCase):
    LINE = "candidate:1 1 UDP 2015363327 192.168.4.30 45678 typ host"

    def test_a_line(self):
        c = callsetup.Candidate("a=" + self.LINE)
        self.assertEqual((c.good, c.line, c.protocol, c.priority, c.host, c.port, c.kind),
                         (True, self.LINE, "udp", 2015363327, "192.168.4.30", 45678, "host"))
        self.assertEqual(callsetup.Candidate(c.at("10.0.0.1", 99)).host, "10.0.0.1")

    def test_ours_as_telegram_reads_them(self):
        relay = callsetup.Candidate.relay("reflector-1-5.reflector", 598, False)
        self.assertEqual(telegram_reader.read(callsetup.pack(callsetup.candidates([self.LINE, relay]))),
                         ("Candidates", [self.LINE, relay]))

    def test_the_way_through_a_relay_comes_last(self):
        by = {tcp: callsetup.Candidate(callsetup.Candidate.relay("reflector-1-5.reflector", 598, tcp)) for tcp in (0, 1)}
        self.assertTrue(all(c.good and c.kind == "relay" for c in by.values()))
        self.assertLess(by[1].priority, by[0].priority)
        self.assertLess(by[0].priority, callsetup.Candidate(self.LINE).priority)

    def test_the_good_ones_once(self):
        told = {"@type": "Candidates", "candidates": [{"sdpString": s} for s in (
            self.LINE, "a=" + self.LINE, "", "candidate:1", self.LINE.replace("45678", "0"),
            self.LINE + "\r\na=x", "candidate:" + "x " * 600, None)] + ["words", {}]}
        self.assertEqual([c.line for c in callsetup.told_candidates(told)], [self.LINE])
        for some in (None, 5, "words"):
            self.assertEqual(callsetup.told_candidates({"@type": "Candidates", "candidates": some}), [])
        many = [{"sdpString": self.LINE.replace("45678", str(n))} for n in range(1, 1000)]
        self.assertEqual(len(callsetup.told_candidates({"candidates": many})), 100)


if __name__ == "__main__":
    unittest.main()
