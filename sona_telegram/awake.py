# SPDX-License-Identifier: GPL-3.0-or-later
"""While you talk with somebody, you press no keys: most desktops would then
switch the screen off, lock it, and after a while send the computer to
sleep, in the middle of the call. Here they are asked not to."""

from gi.repository import Gio, GLib, Gtk

SCREEN = ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver")


class Awake:
    def __init__(self, app):
        self.app = app
        self.wanted = False
        self.by_gtk = self.by_screen = 0        # the numbers under which it was asked

    def on(self, window, why):
        """GTK knows how to ask GNOME, MATE, Cinnamon and XFCE; the others,
        like KDE, have the older way of the screen saver."""
        if self.wanted:
            return
        self.wanted = True
        self.by_gtk = self.app.inhibit(
            window, Gtk.ApplicationInhibitFlags.SUSPEND | Gtk.ApplicationInhibitFlags.IDLE, why)
        if not self.by_gtk:
            self.ask("Inhibit", GLib.Variant("(ss)", ("Sona Telegram", why)), self.asked)

    def asked(self, number):
        if self.wanted:
            self.by_screen = number
        else:
            self.ask("UnInhibit", GLib.Variant("(u)", (number,)))      # the call is over already

    def off(self):
        if not self.wanted:
            return
        self.wanted = False
        if self.by_gtk:
            self.app.uninhibit(self.by_gtk)
        if self.by_screen:
            self.ask("UnInhibit", GLib.Variant("(u)", (self.by_screen,)))
        self.by_gtk = self.by_screen = 0

    def ask(self, method, words, then=None):
        bus = self.app.get_dbus_connection()
        if bus is None:
            return

        def answer(bus, result):
            try:
                got = bus.call_finish(result)
            except GLib.Error:
                return                  # this desktop has none
            if then:
                then(got.unpack()[0])
        bus.call(*SCREEN, method, words, None, Gio.DBusCallFlags.NO_AUTO_START, -1, None, answer)
