# SPDX-License-Identifier: GPL-3.0-or-later
"""What is in the parts of a stream (streamparts.py)."""

import base64
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import stream_files as files  # noqa: E402
from sona_telegram import streamparts  # noqa: E402

ALICE, BOB = 4000000001, 1234


def part(owners=(), channels=8, packets=50, **more):
    tags = dict({"TG_META": files.tg_meta(channels, list(owners))}, **more)
    return files.ogg(files.opus_head(channels), files.opus_tags(**tags), [b"p%d" % i for i in range(packets)])


class OggTest(unittest.TestCase):
    def test_packets(self):
        """Also long ones, that go on in the next piece or the next page."""
        some = [b"a" * n for n in (0, 1, 254, 255, 256, 510, 511, 4000)]
        self.assertEqual(streamparts.packets(files.ogg_page(some, 0)), some)
        # A packet over two pages: the first one ends with 255.
        first = files.ogg_page([b"x" * 510], 0)
        self.assertEqual(first[26:30], b"\x03\xff\xff\x00")
        first = first[:26] + b"\x02\xff\xff" + first[30:]
        second = files.ogg_page([b"y" * 10, b"z"], 1)
        self.assertEqual(streamparts.packets(first + second), [b"x" * 510 + b"y" * 10, b"z"])

    def test_cut_off(self):
        """What is there to its end counts; wherever it was cut."""
        whole = files.ogg_page([b"one"], 0) + files.ogg_page([b"two", b"three"], 1)
        for at in range(len(whole)):
            self.assertIn(streamparts.packets(whole[:at]), ([], [b"one"]))
        self.assertEqual(streamparts.packets(whole), [b"one", b"two", b"three"])

    def test_something_in_between(self):
        a, b = files.ogg_page([b"one"], 0), files.ogg_page([b"two"], 1)
        self.assertEqual(streamparts.packets(b"noise" + a + b"more noise" + b), [b"one", b"two"])
        # Another sound in the same file is not for us.
        other = b[:14] + b"else" + b[18:]
        self.assertEqual(streamparts.packets(a + other + b), [b"one", b"two"])
        for nothing in (b"", b"OggS", b"nonsense" * 20):
            self.assertEqual(streamparts.packets(nothing), [])

    def test_comments(self):
        tags = files.opus_tags(TG_META="abc", other="a=b")
        self.assertEqual(streamparts.comments(tags), {"TG_META": "abc", "OTHER": "a=b"})
        self.assertEqual(streamparts.comments(tags[:-2]), {"TG_META": "abc", "OTHER": "a"})
        self.assertEqual(streamparts.comments(b"OpusTags"), {})
        self.assertEqual(streamparts.comments(b"OpusTags" + b"\xff" * 9), {})
        with self.assertRaises(streamparts.BadPart):
            streamparts.comments(b"OpusHead")


class VoicesTest(unittest.TestCase):
    def test_whose_channel(self):
        told = [(0, 0, ALICE), (0, 3, BOB), (50, 3, ALICE)]
        self.assertEqual(streamparts.owners(files.tg_meta(8, told), 8), told)

    def test_nonsense(self):
        """Nobody is heard then, but nothing breaks."""
        good = files.tg_meta(8, [(0, 0, ALICE)])
        self.assertEqual(streamparts.owners(" %s\n" % good.rstrip("="), 8), [(0, 0, ALICE)])
        for words in ("", "%%%", "A", "AAAA", good[:12], base64.b64encode(struct.pack("<ii", 8, -1)).decode(),
                      base64.b64encode(struct.pack("<ii", 8, 1 << 30)).decode()):
            self.assertEqual(streamparts.owners(words, 8), [], words)
        # A channel that is not there, and a time before the beginning.
        told = [(0, 8, BOB), (0, -1, BOB), (-1, 0, BOB), (0, 7, BOB)]
        self.assertEqual(streamparts.owners(files.tg_meta(8, told), 8), [(0, 7, BOB)])

    def test_a_part(self):
        got = streamparts.Voices(part([(0, 1, ALICE)]))
        self.assertEqual((got.channels, got.family, got.streams, got.coupled), (8, 255, 8, 0))
        self.assertEqual(got.mapping, tuple(range(8)))
        self.assertEqual(got.packets, [b"p%d" % i for i in range(50)])
        self.assertEqual(got.turns(100), {ALICE: [(0, 100, 1)]})
        self.assertEqual(got.kind(), streamparts.Voices(part()).kind())
        self.assertNotEqual(got.kind(), streamparts.Voices(part(channels=4)).kind())

    def test_usual_opus(self):
        """One or two channels need no list of them in the header."""
        for channels in (1, 2):
            head = b"OpusHead" + bytes([1, channels]) + struct.pack("<HIhB", 312, 48000, 0, 0)
            got = streamparts.Voices(files.ogg(head, files.opus_tags(TG_META=files.tg_meta(channels, [(0, 0, BOB)])),
                                               [b"p"]))
            self.assertEqual(got.kind(), (channels, 0, 1, channels - 1, tuple(range(channels))))
            self.assertEqual(got.turns(100), {BOB: [(0, 100, 0)]})

    def test_no_part(self):
        head, tags = files.opus_head(8), files.opus_tags()
        for data in (b"", b"nonsense", files.ogg_page([head], 0), files.ogg(b"else", tags, []),
                     files.ogg(head, b"else", []), files.ogg(head[:20], tags, []), files.ogg(head[:25], tags, []),
                     files.ogg(files.opus_head(9), tags, []), files.ogg(files.opus_head(0), tags, []),
                     files.ogg(head[:18] + b"\x00", tags, [])):
            with self.assertRaises(streamparts.BadPart):
                streamparts.Voices(data)

    def test_who_when(self):
        """Channels change their owner in the middle, or belong to nobody."""
        def turns(*told, count=100):
            return streamparts.Voices(part(told)).turns(count)
        self.assertEqual(turns((0, 0, ALICE), (30, 0, BOB)), {ALICE: [(0, 30, 0)], BOB: [(30, 100, 0)]})
        self.assertEqual(turns((0, 0, ALICE), (30, 0, 0)), {ALICE: [(0, 30, 0)]})
        self.assertEqual(turns((0, 0, ALICE), (30, 5, ALICE)), {ALICE: [(0, 30, 0), (30, 100, 5)]})
        self.assertEqual(turns((40, 0, ALICE)), {ALICE: [(40, 100, 0)]})
        self.assertEqual(turns((40, 0, ALICE), count=40), {})
        self.assertEqual(turns((60, 1, BOB), (0, 0, ALICE)), {ALICE: [(0, 60, 0), (60, 100, 0)], BOB: [(60, 100, 1)]})
        self.assertEqual(turns(), {})


class FilmTest(unittest.TestCase):
    def test_a_film(self):
        self.assertEqual(streamparts.film(files.film_head() + b"the film"), b"the film")

    def test_long_words(self):
        """From 254 letters on, their number is written in another way."""
        for size in (0, 1, 2, 3, 4, 253, 254, 255, 256, 1000):
            words = b"w" * size
            packed = files.telegram_words(words)
            self.assertEqual(len(packed) % 4, 0)
            self.assertEqual(streamparts._words(b"1234" + packed + b"more", 4), (words, 4 + len(packed)))

    def test_no_film(self):
        good = files.film_head()
        for data in [good[:at] for at in range(len(good) + 1)] + [
                b"", part(), files.film_head(b"webm") + b"the film", good[:4] + b"\xfe\xff\xff\xff" + good[8:] + b"x"]:
            with self.assertRaises(streamparts.BadPart):
                streamparts.film(data)


if __name__ == "__main__":
    unittest.main()
