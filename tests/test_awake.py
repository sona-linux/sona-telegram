# SPDX-License-Identifier: GPL-3.0-or-later
"""The computer stays awake during a call (awake.py), on each desktop."""

import unittest
from types import SimpleNamespace

import helpers
from sona_telegram import awake

assert helpers.HERE  # it puts the program on the path


class App:
    """A desktop that GTK knows (gtk: the number it gives), or one with a
    screen saver, which gives the number 7."""

    def __init__(self, gtk=0, saver=True):
        self.gtk, self.saver, self.asked, self.waiting = gtk, saver, [], []

    def inhibit(self, _window, _flags, why):
        self.asked.append("gtk: " + why)
        return self.gtk

    def uninhibit(self, number):
        self.asked.append("gtk: no more %d" % number)

    def get_dbus_connection(self):
        return self if self.saver else None

    def call(self, _name, _path, _interface, method, words, *more):
        self.asked.append("%s%s" % (method, words.unpack()))
        self.waiting.append(lambda: more[-1](self, None))

    def call_finish(self, _result):
        return SimpleNamespace(unpack=lambda: (7,))

    def answers(self):
        waiting, self.waiting = self.waiting, []
        for one in waiting:
            one()


class AwakeTest(unittest.TestCase):
    def test_a_desktop_that_gtk_knows(self):
        a = App(gtk=5)
        w = awake.Awake(a)
        w.on(None, "A call")
        w.on(None, "A call")
        w.off()
        w.off()
        self.assertEqual(a.asked, ["gtk: A call", "gtk: no more 5"])

    def test_one_with_a_screen_saver(self):
        a = App()
        w = awake.Awake(a)
        w.on(None, "A call")
        a.answers()
        w.off()
        a.answers()
        self.assertEqual(a.asked[1:], ["Inhibit('Sona Telegram', 'A call')", "UnInhibit(7,)"])
        w.on(None, "Another call")
        self.assertEqual(len(a.asked), 5)

    def test_a_call_that_is_over_before_it_answers(self):
        a = App()
        w = awake.Awake(a)
        w.on(None, "A call")
        w.off()
        self.assertEqual(len(a.asked), 2)
        a.answers()
        self.assertEqual(a.asked[2:], ["UnInhibit(7,)"])

    def test_a_desktop_without_any(self):
        a = App(saver=False)
        w = awake.Awake(a)
        w.on(None, "A call")
        w.off()
        self.assertEqual(a.asked, ["gtk: A call"])


if __name__ == "__main__":
    unittest.main()
