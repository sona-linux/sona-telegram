# SPDX-License-Identifier: GPL-3.0-or-later
"""The secret messages that set up a call (callkeys.py)."""

import os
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


class SecretsTest(unittest.TestCase):
    def setUp(self):
        self.caller = callkeys.Secrets(KEY, True)
        self.called = callkeys.Secrets(KEY, False)

    def test_both_ways(self):
        for words in (b"{}", b"x", b"y" * 5000):
            self.assertEqual(self.called.open(self.caller.seal(words)), words)
            self.assertEqual(self.caller.open(self.called.seal(words)), words)

    def test_it_is_not_readable_and_never_the_same_twice(self):
        words = b'{"@type":"InitialSetup"}'
        one, two = self.caller.seal(words), self.caller.seal(words)
        self.assertNotIn(b"InitialSetup", one)
        self.assertNotEqual(one, two)
        self.assertEqual(len(one), 16 + 4 + len(words))

    def test_what_is_not_from_the_other_side(self):
        packet = self.caller.seal(b"hello")
        self.assertIsNone(self.caller.open(packet), "its own message came back")
        for i in (0, 15, 16, 19, 20, len(packet) - 1):
            changed = bytearray(packet)
            changed[i] ^= 1
            self.assertIsNone(self.called.open(bytes(changed)), "byte %d was changed" % i)
        other = callkeys.Secrets(KEY[1:] + KEY[:1], False)
        self.assertIsNone(other.open(packet), "another call's key")
        for short in (b"", packet[:16], packet[:20]):
            self.assertIsNone(self.called.open(short))
        self.assertEqual(self.called.open(packet), b"hello")

    def test_each_only_once_and_in_any_order(self):
        packets = [self.caller.seal(b"%d" % i) for i in range(5)]
        for i in (1, 0, 4, 3, 2):
            self.assertEqual(self.called.open(packets[i]), b"%d" % i)
        for packet in packets:
            self.assertIsNone(self.called.open(packet))

    def test_one_that_is_much_too_late(self):
        first = self.caller.seal(b"first")
        for i in range(self.called.REMEMBERED + 3):
            self.assertEqual(self.called.open(self.caller.seal(b"next")), b"next")
        self.assertIsNone(self.called.open(first))
        self.assertLessEqual(len(self.called.seen), self.called.REMEMBERED)

    def test_a_long_one_is_quick(self):
        begin = time.monotonic()
        self.called.open(self.caller.seal(bytes(20000)))
        self.assertLess(time.monotonic() - begin, 3)

    def test_only_a_key_of_the_right_length(self):
        with self.assertRaises(ValueError):
            callkeys.Secrets(KEY[:255], True)


if __name__ == "__main__":
    unittest.main()
