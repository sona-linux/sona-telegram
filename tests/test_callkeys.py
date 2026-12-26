# SPDX-License-Identifier: GPL-3.0-or-later
"""The secret messages that set up a call (callkeys.py)."""

import os
import random
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from sona_telegram import callkeys  # noqa: E402

KEY = bytes((i * 7 + i // 5) % 256 for i in range(256))


class AesTest(unittest.TestCase):
    def test_the_example_of_the_standard(self):
        # FIPS 197, appendix C.3.
        cipher = callkeys.Aes(bytes(range(32)))
        got = cipher.block(int("00112233445566778899aabbccddeeff", 16))
        self.assertEqual("%032x" % got, "8ea2b7ca516745bfeafc49904b496089")

    def test_counter_mode_as_in_the_standard(self):
        # NIST SP 800-38A, F.5.5, CTR-AES256.
        cipher = callkeys.Aes(bytes.fromhex("603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4"))
        start = bytes.fromhex("f0f1f2f3f4f5f6f7f8f9fafbfcfdfeff")
        plain = bytes.fromhex("6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e51"
                              "30c81c46a35ce411e5fbc1191a0a52eff69f2445df4f9b17ad2b417be66c3710")
        sealed = cipher.counter(start, plain)
        self.assertEqual(sealed.hex(),
                         "601ec313775789a5b7a7f504bbf3d228f443e3ca4d62b59aca84e990cacaf5c5"
                         "2b0930daa23de94ce87017ba2d84988ddfc9c58db67aada613c2dd08457941a6")
        self.assertEqual(cipher.counter(start, sealed), plain)
        self.assertEqual(cipher.counter(start, plain[:21]), sealed[:21])

    def test_the_counter_goes_round(self):
        cipher = callkeys.Aes(bytes(32))
        self.assertEqual(cipher.counter(b"\xff" * 16, bytes(32))[16:], cipher.counter(bytes(16), bytes(16)))

    def test_only_a_key_of_the_right_length(self):
        with self.assertRaises(ValueError):
            callkeys.Aes(bytes(16))


def numbered(number, words):
    return number.to_bytes(4, "big") + words


class SecretsTest(unittest.TestCase):
    def setUp(self):
        self.caller = callkeys.Secrets(KEY, True)
        self.called = callkeys.Secrets(KEY, False)

    def test_both_ways(self):
        for i, words in enumerate((b"{}", b"x", b"y" * 5000), 1):
            plain = numbered(i, words)
            self.assertEqual(self.called.open(self.caller.seal(plain)), plain)
            self.assertEqual(self.caller.open(self.called.seal(plain)), plain)

    def test_it_is_not_readable_and_never_the_same_twice(self):
        words = b'{"@type":"InitialSetup"}'
        one, two = self.caller.seal(numbered(1, words)), self.caller.seal(numbered(2, words))
        self.assertNotIn(b"InitialSetup", one)
        self.assertNotEqual(one[:16], two[:16])
        self.assertNotEqual(one[20:], two[20:])
        self.assertEqual(len(one), 16 + 4 + len(words))

    def test_what_is_not_from_the_other_side(self):
        packet = self.caller.seal(numbered(1, b"hello"))
        self.assertIsNone(self.caller.open(packet), "its own message came back")
        for i in (0, 15, 16, 19, 20, len(packet) - 1):
            changed = bytearray(packet)
            changed[i] ^= 1
            self.assertIsNone(self.called.open(bytes(changed)), "byte %d was changed" % i)
        other = callkeys.Secrets(KEY[1:] + KEY[:1], False)
        self.assertIsNone(other.open(packet), "another call's key")
        for short in (b"", packet[:16], packet[:20]):
            self.assertIsNone(self.called.open(short))
        self.assertIsNone(self.called.open(bytes(1 << 18)), "far too long")
        self.assertEqual(self.called.open(packet), numbered(1, b"hello"))

    def test_each_only_once_and_in_any_order(self):
        packets = [self.caller.seal(numbered(i, b"%d" % i)) for i in range(1, 6)]
        for i in (1, 0, 4, 3, 2):
            self.assertEqual(self.called.open(packets[i]), numbered(i + 1, b"%d" % (i + 1)))
        for packet in packets:
            self.assertIsNone(self.called.open(packet))

    def test_the_highest_bits_are_not_part_of_the_number(self):
        self.assertIsNotNone(self.called.open(self.caller.seal(numbered(5 | 1 << 31, b"a"))))
        self.assertIsNone(self.called.open(self.caller.seal(numbered(5 | 1 << 30, b"b"))))
        self.assertIsNotNone(self.called.open(self.caller.seal(numbered(6, b"c"))))

    def test_one_that_is_much_too_late(self):
        first = self.caller.seal(numbered(1, b"first"))
        for i in range(2, self.called.REMEMBERED + 5):
            self.assertIsNotNone(self.called.open(self.caller.seal(numbered(i, b"next"))))
        self.assertIsNone(self.called.open(first))
        self.assertLessEqual(len(self.called.seen), self.called.REMEMBERED)

    def test_a_long_one_is_quick(self):
        begin = time.monotonic()
        self.called.open(self.caller.seal(bytes(20000)))
        self.assertLess(time.monotonic() - begin, 3)

    def test_only_a_key_of_the_right_length(self):
        with self.assertRaises(ValueError):
            callkeys.Secrets(KEY[:255], True)


class PostTest(unittest.TestCase):
    def setUp(self):
        self.clock = 100.0
        self.caller = callkeys.Post(KEY, True, lambda: self.clock)
        self.called = callkeys.Post(KEY, False, lambda: self.clock)
        # The seals alone, to look into a packet or to make one by hand.
        self.look = callkeys.Secrets(KEY, False)
        self.by_hand = callkeys.Secrets(KEY, True)

    def test_the_form_that_telegrams_programs_know(self):
        """Byte for byte, written down from their EncryptedConnection.cpp."""
        self.assertEqual(self.look.open(self.caller.seal(b"one")), bytes.fromhex("40000001 7f 00000003") + b"one")
        # The second one: nothing in front, then both.
        self.assertEqual(self.look.open(self.caller.seal(b"three")),
                         bytes.fromhex("00000003 fe 40000001 7f 00000003") + b"one"
                         + bytes.fromhex("40000002 7f 00000005") + b"three")
        # Theirs: a message, a confirmation, and one more message.
        plain = (bytes.fromhex("40000007 7f 00000002") + b"hi" + bytes.fromhex("40000001 ff 40000009 7f 00000001")
                 + b"!")
        self.assertEqual(self.called.open(self.by_hand.seal(plain)), [b"hi", b"!"])
        self.assertEqual(callkeys.Secrets(KEY, True).open(self.called.confirm()),
                         bytes.fromhex("00000001 fe 40000007 ff 40000009 ff"))

    def test_confirmed_ones_are_not_sent_again(self):
        self.assertEqual(self.called.open(self.caller.seal(b"a")), [b"a"])
        self.assertEqual(self.caller.open(self.called.confirm()), [])
        self.assertIsNone(self.called.confirm(), "said twice")
        self.assertIsNone(self.caller.confirm(), "a confirmation needs no confirmation")
        self.assertEqual(self.caller.waiting, [])
        self.clock += 60
        self.assertIsNone(self.caller.again())
        self.assertIsNone(self.called.again())
        self.assertEqual(len(self.look.open(self.caller.seal(b"b"))), 10, "only the new one")

    def test_a_lost_one_comes_with_the_next(self):
        self.caller.seal(b"a")
        self.assertEqual(self.called.open(self.caller.seal(b"b")), [b"a", b"b"])
        self.assertEqual(self.called.open(self.caller.seal(b"c")), [b"c"], "a and b came already")
        self.caller.open(self.called.confirm())
        self.assertEqual(self.caller.waiting, [])

    def test_a_lost_one_comes_after_a_while(self):
        self.caller.seal(b"a")
        self.clock += 1
        self.assertIsNone(self.caller.again(), "too soon")
        self.clock += 1.5
        packet = self.caller.again()
        self.assertIsNone(self.caller.again(), "just sent")
        self.assertEqual(self.called.open(packet), [b"a"])

    def test_a_lost_confirmation_is_given_again(self):
        self.called.open(self.caller.seal(b"a"))
        self.called.confirm()                           # lost
        self.clock += 3
        self.assertEqual(self.called.open(self.caller.again()), [])
        self.assertIsNone(self.called.confirm(), "nothing new came")
        self.caller.open(self.called.again())
        self.assertEqual(self.caller.waiting, [])

    def test_turned_around(self):
        packets = [self.caller.seal(b"%d" % i) for i in range(5)]
        got = []
        for i in (3, 1, 0, 4, 2):
            got += self.called.open(packets[i])
        self.assertEqual(got, [b"0", b"1", b"2", b"3", b"4"])

    def test_a_bad_line(self):
        """Half of everything is lost, and some of it comes late."""
        dice = random.Random(5)
        got, said, air = {True: [], False: []}, {True: [], False: []}, []
        sides = {True: self.caller, False: self.called}
        for turn in range(400):
            self.clock += 0.5
            for who, side in sides.items():
                packets = [side.again()] if turn % 2 else []
                if turn < 60 and dice.random() < 0.4:
                    said[who].append(b"%d of %r" % (turn, who))
                    packets.append(side.seal(said[who][-1]))
                air += [(not who, p) for p in packets if p and dice.random() < 0.5]
            dice.shuffle(air)
            for _ in range(len(air) * 2 // 3):
                to, packet = air.pop()
                got[to] += sides[to].open(packet)
                answer = sides[to].confirm()
                if answer and dice.random() < 0.5:
                    air.append((not to, answer))
        self.assertGreater(len(said[True]), 10)
        self.assertEqual(got[False], said[True])
        self.assertEqual(got[True], said[False])
        self.assertEqual(self.caller.waiting + self.called.waiting, [])

    def test_more_than_fits_into_a_packet(self):
        words = [bytes([65 + i]) * 5000 for i in range(5)]
        packets = [self.caller.seal(w) for w in words]
        self.assertLessEqual(max(len(p) for p in packets), 16 * 1024)
        got = []
        for _ in range(4):
            self.clock += 3
            packet = self.caller.again()
            if packet:
                got += self.called.open(packet)
                self.caller.open(self.called.confirm())
        self.assertEqual(got, words)
        self.assertEqual(self.caller.waiting, [])

    def test_damaged_ones(self):
        """From the other side, but not as agreed: nothing breaks."""
        for i, end in enumerate(("7f", "7f 0000", "7f 00000009 41", "05 41", "ff", "fe fe", "fe 40000001 fe",
                                 "7f 7fffffff 41"), 1):
            plain = numbered(i | 1 << 30, bytes.fromhex(end))
            self.assertEqual(self.called.open(self.by_hand.seal(plain)), [], end)
        self.assertEqual(self.called.open(b"no packet at all, only words"), [])
        self.caller.count = i
        self.assertEqual(self.called.open(self.caller.seal(b"still there")), [b"still there"])


if __name__ == "__main__":
    unittest.main()
