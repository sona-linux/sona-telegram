# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of a call: who it is, and the buttons for it.

It comes to the front by itself when somebody calls, perhaps while you
write something somewhere else. So for a moment, and as long as you go on
typing, its keys do nothing: a space that was meant for a letter must not
take the call.
"""

import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import keys, menus, wording  # noqa: E402
from .dialogs import Dialogs  # noqa: E402
from .widgets import bring_forward, button, button_row, describe, key_parts, label, pressed_at  # noqa: E402

DEAF = 1.0              # so many seconds after it came, its keys do nothing
PAUSE = 0.7             # ... and as long as there is no such pause between them


def sound_menu(app):
    """The microphones and the speakers, to choose one from."""
    from .calls import engine
    found, settings = engine().devices() or {}, app.settings

    def choices(what):
        there = found.get(what) or []
        now = settings[what] if settings[what] in dict(there) else ""
        return [menus.Check(words, name == now, lambda n=name: app.use_sound(what, n), radio=True)
                for name, words in [("", "The usual one")] + there]
    return [("Microphone", choices("microphone")), ("Speaker", choices("speaker"))]


class CallWindow(Dialogs, Gtk.Window):
    def __init__(self, calls, call):
        super().__init__(application=calls.app)
        self.calls, self.call = calls, call
        self.deaf_until = self.mute_deaf_until = 0.0
        self.fresh = False              # it came, and did not have the keyboard yet
        self.set_icon_name("sona-telegram")
        self.set_default_size(480, -1)
        self.set_position(Gtk.WindowPosition.CENTER)
        # A question that is open in the window with the chats takes the
        # keyboard from all windows of its group: so this one has its own.
        self.group = Gtk.WindowGroup()
        self.group.add_window(self)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(16)
        self.name, self.how = label(""), label("")
        self.answer_button = button("Answer", self.answer, keys.shortcut("answer_call"))
        self.mute_button = button("Mute", calls.mute, keys.shortcut("mute_call"))
        self.end_button = button("Hang up", self.end, keys.shortcut("end_call"))
        self.sound_button = button("Microphone and speaker...", self.sound,
                                   about="Which ones are used, also in the middle of the call.")
        self.say_button = button("Say how it is", self.say, "F2 or Alt+T", "Who it is, how long already, and whether "
                                 "the microphones are on.")
        self.emoji_button = button("", self.say_emoji)
        self.write_button = button("Write to them", self.write, about="Opens the chat with them. The call goes on.")
        self.chats_button = button("Go to the chats", self.leave, "Escape", "The call goes on.")
        self.help_button = button("Keys", self.help, "F1")
        for w in (self.name, self.how, button_row(self.answer_button, self.mute_button, self.end_button),
                  self.emoji_button, button_row(self.sound_button, self.say_button),
                  button_row(self.write_button, self.chats_button, self.help_button)):
            box.pack_start(w, False, False, 0)
        self.emoji_button.set_halign(Gtk.Align.START)
        self.add(box)
        box.show_all()
        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", self.closed)
        self.connect("set-focus", self.on_focus)
        self.connect("notify::is-active", self.on_active)
        self.clock = GLib.timeout_add_seconds(1, self.tick)
        self.connect("destroy", self.gone)
        self.update()
        (self.answer_button if call.state == "ringing" else self.end_button).grab_focus()

    # ----- what it shows -----
    def update(self):
        """After something about the call has changed."""
        calls, call, voice = self.calls, self.call, self.calls.app.voice
        rings, focus = call.state == "ringing", self.get_focus()
        title = calls.title(call)
        if self.get_title() != title:
            self.set_title(title)
        self.name.set_text(title)
        self.how.set_text(calls.state_words(call))
        self.answer_button.set_visible(rings)
        describe(self.answer_button, keys.shortcut("answer_call"),
                 "Then you leave the %s." % voice.what(voice.now) if voice.now is not None else "")
        for b in (self.mute_button, self.say_button, self.write_button):
            b.set_visible(not rings)
        self.mute_button.set_label(calls.mute_words(call))
        describe(self.mute_button, keys.shortcut("mute_call"),
                 "They don't hear you now." if call.muted else "Then they don't hear you.")
        self.end_button.set_label(calls.end_words(call))
        self.chats_button.set_label("Stop the ringing" if rings else "Go to the chats")
        describe(self.chats_button, "Escape", "This window goes, and you can still take the call in the window with "
                 "your chats." if rings else "The call goes on.")
        self.emoji_button.set_visible(bool(call.emoji))
        if call.emoji:
            self.emoji_button.set_label(self.emoji_words())
            describe(self.emoji_button, about="When %s has the same four, nobody else can listen." % calls.who(call))
        if focus is not None and not focus.get_visible():
            self.mute_button.grab_focus()

    def emoji_words(self):
        return "Emoji to compare: " + ", ".join(wording.emoji_name(e) or e for e in self.call.emoji)

    def tick(self):
        """How long it takes, for who looks at it."""
        if self.call.state == "talking":
            self.how.set_text(self.calls.state_words(self.call))
        return True

    # ----- coming and going -----
    def come(self):
        self.deaf_until, self.fresh = time.monotonic() + DEAF, True
        bring_forward(self)
        if self.call.state == "ringing":
            self.set_urgency_hint(True)

    def on_active(self, *_):
        self.calls.app.check_online()
        if self.is_active():
            if self.fresh:              # only now it has the keyboard
                self.deaf_until, self.fresh = time.monotonic() + DEAF, False
            self.set_urgency_hint(False)
            # A screen reader says where the keyboard is again.
            self.on_focus(self, self.get_focus())

    def gone(self, *_):
        GLib.source_remove(self.clock)
        self.call.window = None

    def closed(self, *_):
        """Closing the window ends the call."""
        self.end()
        return True

    # ----- the keys -----
    def on_key(self, _window, event):
        name, ctrl, shift, alt = key_parts(event)
        now, rings = pressed_at(), self.call.state == "ringing"
        self.calls.app.used()
        if not (event.is_modifier or ctrl or alt or name in ("F1", "F2")) and now < self.deaf_until:
            self.deaf_until = max(self.deaf_until, now + PAUSE)
            return True
        if self.get_focus() is self.mute_button and now < self.mute_deaf_until and not (ctrl or alt) and (
                name in ("Return", "KP_Enter", "space")):
            return True
        does = {"alt+y": rings and self.answer, "alt+a": not rings and self.calls.mute, "alt+n": self.end,
                "alt+t": self.say, "F2": self.say, "F1": self.help, "alt+h": self.help, "ctrl+w": self.end,
                "Escape": self.leave}.get(keys.chord(name, ctrl, shift, alt))
        if not does:
            return False
        does()
        return True

    # ----- the buttons -----
    def answer(self):
        # Mute has the keyboard now: a second Enter was not meant for that.
        self.mute_deaf_until = time.monotonic() + PAUSE
        self.calls.answer()

    def end(self):
        self.calls.hang_up()

    def say(self):
        self.announce(self.calls.all_words(self.call))

    def say_emoji(self):
        self.announce(self.emoji_words())

    def sound(self):
        menus.popup(sound_menu(self.calls.app), self.sound_button)

    def write(self):
        """The chat with them, to send them something while you talk."""
        app, call = self.calls.app, self.call
        app.show_window()
        app.show_account(call.account)
        if app.window.outer.get_visible_child_name() == "main":
            app.window.write_to(call.user_id)

    def leave(self):
        """Escape: to the chats; or, when it rings, back to what you were
        doing, in peace."""
        if self.call.state == "ringing":
            self.calls.sounds.stop()
            self.hide()
        else:
            self.calls.app.show_window()

    def help(self):
        self.text_dialog("Keys", keys.HELP_CALL)
