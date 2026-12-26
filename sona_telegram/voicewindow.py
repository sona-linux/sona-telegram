# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of a voice chat: your microphone, who is there, what people
write there, and what those who run it can do.

The list of people keeps still: they stay in the order they came, only that
who wants to speak, or can, is before those who just listen. That somebody
speaks stands in their row; but as long as you are on it, a screen reader is
not told of that, or it would talk over them all the time. F2 says who
speaks.
"""

import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from . import keys, menus, shared, wording  # noqa: E402
from .callwindow import PAUSE, sound_menu  # noqa: E402
from .dialogs import Dialogs  # noqa: E402
from .pages import PageList  # noqa: E402
from .voicechat import USUAL, may_speak, person_words  # noqa: E402
from .voicepages import PROGRAM, choose_speaker, program_words  # noqa: E402
from .widgets import (Buttons, Stops, bring_forward, button, button_row, describe, key_parts, label,  # noqa: E402
                      pressed_at)

MANY = 20               # from so many people on, the list has a search box
STEP = 10               # percent: how much louder or quieter at a time
VOLUMES = (10, 25, 50, 75, 100, 125, 150, 200)
LONGEST = 128           # letters in a message, as long as Telegram does not say another number
AT_ONCE = 10            # so many people can be invited at a time
LAST = (9, 0)


class VoiceWindow(Stops, Dialogs, Gtk.Window):
    def __init__(self, voice, chat):
        super().__init__(application=voice.app)
        self.voice, self.chat = voice, chat
        self.rows, self.places = {}, {}     # of the people: their row, and where it stands
        self.deaf_until, self.fresh = 0.0, False    # as in the window of a call
        self.set_icon_name("sona-telegram")
        self.set_default_size(560, 640)
        self.set_position(Gtk.WindowPosition.CENTER)
        # A question that is open in the window with the chats takes the
        # keyboard from all windows of its group: so this one has its own.
        self.group = Gtk.WindowGroup()
        self.group.add_window(self)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(12)
        self.name, self.how = label(""), label("")
        self.mute_button = button("Unmute", voice.mute, keys.shortcut("mute_call"))
        self.end_button = button("Leave", voice.hang_up, keys.shortcut("end_call"))
        self.say_button = button("Say how it is", self.say, "F2 or Alt+T", "How many people are there, who speaks, and "
                                 "whether your microphone is on.")
        there = max(voice.told(chat).get("participant_count") or 0, len(chat.people))
        self.people = PageList(
            self, "People", [], open_row=lambda _key: self.people.options(), entries=self.person_menu, buttons=(
                ("Quieter", lambda key: self.louder(key, -STEP), "Left arrow"),
                ("Louder", lambda key: self.louder(key, STEP), "Right arrow")),
            empty="Nobody is here yet.", search=there > MANY, more=voice.more_people)
        self.people.list.set_sort_func(self.sorted)
        self.messages = PageList(self, "Messages", [])
        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text("Message to everybody here")
        self.entry.get_accessible().set_name("Message to everybody here")
        self.entry.set_hexpand(True)
        self.entry.set_max_length(self.model.options.get("group_call_message_text_length_max") or LONGEST)
        self.entry.connect("activate", lambda *_: self.send())
        self.messages.answers_in(self.entry)
        self.writing = Gtk.Box(spacing=8)
        self.writing.pack_start(self.entry, True, True, 0)
        self.writing.pack_start(button("Send", self.send, "Enter, in the box"), False, False, 0)
        self.sound_button = button("Microphone and speaker...", self.sound,
                                   about="Which ones are used, also while you are here.")
        self.more_button = button(wording.big(voice.what(chat)) + " options", self.more, "F10", "Inviting people, its "
                                  "title, its link, and what you want to hear of.")
        self.chats_button = button("Go to the chats", voice.app.show_window, "Escape", "The voice chat goes on.")
        for w in (self.name, self.how, button_row(self.mute_button, self.end_button, self.say_button)):
            box.pack_start(w, False, False, 0)
        box.pack_start(self.people, True, True, 0)
        box.pack_start(self.messages, True, True, 0)
        box.pack_start(self.writing, False, False, 0)
        box.pack_start(button_row(self.sound_button, self.more_button, self.chats_button,
                                  button("Keys", self.help, "F1")), False, False, 0)
        self.add(box)
        box.show_all()
        for w in (self.messages, self.writing):
            w.set_no_show_all(True)
        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", self.closed)
        self.connect("set-focus", self.on_focus)
        self.connect("notify::is-active", self.on_active)
        self.connect("destroy", self.gone)
        for key in chat.people:
            self.show_person(key)
        self.update()
        self.first_button().grab_focus()

    @property
    def model(self):
        return self.chat.account.model

    @property
    def told(self):
        return self.voice.told(self.chat)

    def ask(self, kind, **more):
        """See Voice.ask; but not when it is over meanwhile."""
        if self.voice.now is self.chat:
            self.voice.ask(kind, **more)

    def first_button(self):
        """Where the keyboard is when nothing else has it: Leave would be
        pressed too easily."""
        return self.mute_button if self.mute_button.get_visible() else self.say_button

    # ----- what it shows -----
    def update(self, person=None):
        """After something has changed; person: only about this one."""
        voice, chat = self.voice, self.chat
        self.how.set_text(voice.state_words(chat))
        speaks = voice.mute_words(chat)
        if self.mute_button.get_label() != speaks:
            self.mute_button.set_label(speaks)
        if not speaks and self.mute_button.is_focus():
            self.say_button.grab_focus()
        self.mute_button.set_visible(bool(speaks))
        describe(self.mute_button, keys.shortcut("mute_call"), voice.mine_words(chat) + ".")
        if person is not None:
            self.show_person(person)
            return
        if self.get_title() != voice.title(chat):
            self.set_title(voice.title(chat))
        self.name.set_text(voice.title(chat))
        there = {m[0] for m in chat.messages}
        for row in [r for r in self.messages.list.get_children() if r.key not in there]:
            self.messages.take(row.key)
        for number, name, date, words in chat.messages:
            row = self.messages.put(number, wording.sentences(["%s: %s" % (name, words), wording.time_words(date)]))
        if chat.messages and self.messages.list.get_focus_child() is None:
            self.messages.list.select_row(row)      # you come to the newest one first
        # With the window with the chats locked, who is here and what they
        # write is not for everybody to see.
        shows = {self.people: not voice.film(chat), self.more_button: True, self.messages: bool(chat.messages),
                 self.writing: bool(self.told.get("can_send_messages"))}
        locked, focus = voice.app.closed_to_others(), self.get_focus()
        if locked and focus is not None and any(focus is w or focus.is_ancestor(w) for w in shows):
            self.first_button().grab_focus()
        for w, on in shows.items():
            w.set_visible(on and not locked)

    def show_person(self, key):
        """The row of somebody: made, changed or taken away."""
        p, row = self.chat.people.get(key), self.rows.get(key)
        if p is None:
            if self.rows.pop(key, None) is not None:
                self.people.take(key)
            return
        name = self.voice.name(self.chat, p)
        words, still = person_words(name, p), person_words(name, p, speaks=False)
        place, before = self.place(key, p), self.places.get(key)
        self.places[key] = place
        if row is None:
            row = self.rows[key] = self.people.put(key, words)
            row.connect("focus-out-event", lambda r, _e: r.set_text(r.text))
        elif row.is_focus() and row.still == still:
            row.text = words
            row.lab.set_text(words)     # seen, not said
        else:
            row.set_text(words)
        row.still = still
        if before not in (None, place):
            self.people.list.invalidate_sort()

    def place(self, key, p):
        """You, who wants to speak (for those who can let them), who can,
        and who only listens; among these, in the order they came."""
        rank = 0 if p.get("is_current_user") else 1 if p.get("is_hand_raised") and self.told.get("can_be_managed") \
            else 2 if may_speak(p) else 3
        return rank, self.chat.turn[key]

    def sorted(self, a, b):
        a, b = self.places.get(a.key, LAST), self.places.get(b.key, LAST)
        return (a > b) - (a < b)

    # ----- coming and going -----
    def come(self):
        # The first button has the keyboard: the Enter that brought you here,
        # still held down, was not meant for it.
        self.deaf_until, self.fresh = time.monotonic() + PAUSE, True
        bring_forward(self)

    def on_active(self, *_):
        self.voice.app.check_online()
        if self.is_active():
            if self.fresh:              # only now it has the keyboard
                self.deaf_until, self.fresh = time.monotonic() + PAUSE, False
            # A screen reader says where the keyboard is again.
            self.on_focus(self, self.get_focus())

    def gone(self, *_):
        self.chat.window = None

    def closed(self, *_):
        """Closing the window is leaving: nobody should be heard who thinks
        that they are gone."""
        self.voice.hang_up()
        return True

    # ----- the keys -----
    def on_key(self, _window, event):
        name, ctrl, shift, alt = key_parts(event)
        pressed, focus = keys.chord(name, ctrl, shift, alt), self.get_focus()
        self.voice.app.used()
        if focus is self.first_button() and pressed in ("Return", "space") and pressed_at() < self.deaf_until:
            return True
        lst = focus if isinstance(focus, Gtk.ListBox) else focus.get_ancestor(Gtk.ListBox) if focus else None
        if lst is not None and name in ("Tab", "ISO_Left_Tab", "KP_Tab") and not (ctrl or alt):
            return self.tab_from(-1 if shift or name == "ISO_Left_Tab" else 1)
        way = {"Left": -1, "Up": -1, "Right": 1, "Down": 1}.get(pressed)
        if way and lst is self.people.list and pressed in ("Left", "Right"):
            self.people.with_key(lambda key: self.louder(key, way * STEP))
            return True
        if way and focus is not None and focus.get_ancestor(Buttons) is not None:
            return self.step_button(way)
        does = {"alt+a": self.voice.mute, "alt+n": self.voice.hang_up, "ctrl+w": self.voice.hang_up, "alt+t": self.say,
                "F2": self.say, "F1": self.help, "alt+h": self.help, "F10": self.more, "alt+m": self.more,
                "alt+d": self.to_box, "Escape": self.voice.app.show_window}.get(pressed)
        if not does:
            return False
        does()
        return True

    def to_box(self):
        """To the box for a message, and back to the people."""
        if self.locked():
            return
        if self.entry.is_focus():
            self.people.focus()
        elif self.writing.get_visible():
            self.entry.grab_focus()
        else:
            self.announce("Nobody can write here now.")

    def locked(self):
        """Then the lists and the options are not there. Says so."""
        if self.voice.app.closed_to_others():
            self.announce("Sona Telegram is locked. Unlock the window with the chats first.")
            return True
        return False

    # ----- the buttons -----
    def say(self):
        self.announce(self.voice.all_words(self.chat))

    def sound(self):
        menus.popup(sound_menu(self.voice.app), self.sound_button)

    def help(self):
        self.text_dialog("Keys", keys.HELP_VOICE)

    def send(self):
        words = self.entry.get_text().strip()
        if not words:
            self.announce("Type something first.")
            return
        self.entry.set_text("")
        self.ask("sendGroupCallMessage", done="Sent.", paid_message_star_count=0,
                       text={"@type": "formattedText", "text": words, "entities": []})

    def in_chats(self, do):
        """Something that the window with the chats does."""
        app = self.voice.app
        app.show_window()
        app.show_account(self.chat.account)
        if app.window.outer.get_visible_child_name() == "main":
            do(app.window)

    # ----- somebody who is there -----
    def louder(self, key, by):
        p = self.chat.people[key]
        if p.get("is_current_user"):
            self.announce("That is you.")
        elif p.get("is_muted_for_current_user"):
            self.announce("%s is muted for you." % self.voice.name(self.chat, p))
        else:
            now = round((p.get("volume_level") or USUAL) * 100 / USUAL)
            self.set_volume(p, min(200, max(STEP, (now + by) // STEP * STEP)))

    def set_volume(self, p, percent):
        self.ask("setGroupCallParticipantVolumeLevel", participant_id=p["participant_id"],
                       volume_level=percent * USUAL // 100, done="%d percent." % percent)

    def person_menu(self, key):
        """What can be done with somebody."""
        p, voice, model = self.chat.people[key], self.voice, self.model
        name, chat_id, who = voice.name(self.chat, p), self.chat.chat_id, p["participant_id"]
        if p.get("is_current_user"):
            return [(voice.mute_words(self.chat), voice.mute, keys.shortcut("mute_call")),
                    ("Be here as somebody else...", self.be_somebody_else)]

        def mute(on, done):
            self.ask("toggleGroupCallParticipantIsMuted", participant_id=who, is_muted=on, done=done)
        now, user_id = round((p.get("volume_level") or USUAL) * 100 / USUAL), who.get("user_id")
        removes = user_id and model.may(chat_id, "can_restrict_members")
        return [
            p.get("can_be_unmuted_for_all_users") and ("Let them speak", lambda: mute(False, name + " may speak now.")),
            p.get("can_be_muted_for_all_users") and ("Mute for everybody", lambda: mute(True, name + " is muted.")),
            p.get("is_hand_raised") and self.told.get("can_be_managed") and ("Lower their hand", lambda: self.ask(
                "toggleGroupCallParticipantIsHandRaised", participant_id=who, is_hand_raised=False,
                done="Their hand is down.")),
            p.get("can_be_muted_for_current_user") and (
                "Mute for me", lambda: mute(True, "You don't hear %s any more." % name)),
            p.get("can_be_unmuted_for_current_user") and (
                "Hear them again", lambda: mute(False, "You hear %s again." % name)),
            ("Volume", [menus.Check("%d percent" % n, n == now, lambda n=n: self.set_volume(p, n), radio=True)
                        for n in VOLUMES]), None,
            user_id and ("Write to them", lambda: self.in_chats(lambda w: w.write_to(user_id))),
            user_id and ("Info", lambda: self.in_chats(lambda w: w.open_user_info(user_id))),
            not user_id and ("Open the chat", lambda: self.in_chats(lambda w: w.open_chat(who.get("chat_id")))),
            removes and ("Remove them from the group...", lambda: self.in_chats(
                lambda w: w.remove_member(chat_id, user_id)))]

    def be_somebody_else(self):
        def chosen(sender):
            if self.voice.now is self.chat:
                self.voice.speak_as(sender)
                self.announce("You are here as %s now." % (
                    "yourself" if sender.get("user_id") else self.model.sender(sender)))
        choose_speaker(self, self.chat.account, self.chat.chat_id, chosen, again=True)

    # ----- the voice chat itself -----
    def more(self):
        if not self.locked():
            menus.popup(self.more_menu(), self.more_button)

    def more_menu(self):
        told, settings = self.told, self.voice.app.settings
        runs, what = told.get("can_be_managed"), self.voice.what(self.chat)
        quiet, writes = told.get("mute_new_participants"), told.get("are_messages_allowed")

        def switch(name, value):
            settings[name] = value
        public = shared.public_link(self.model.group_of(self.chat.chat_id).get("usernames"))
        return [
            ("Invite people...", self.invite),
            public and ("Copy its link" if not (runs and quiet) else "Copy a link to listen", lambda: self.link(False)),
            public and runs and quiet and ("Copy a link to speak", lambda: self.link(True)), None,
            runs and self.voice.film(self.chat) and (PROGRAM, lambda: program_words(
                self, self.chat.account, self.chat.chat_id)),
            runs and ("Its title...", self.change_title),
            told.get("can_toggle_mute_new_participants") and menus.Check(
                "Who comes may speak", not quiet, lambda: self.ask(
                    "toggleVideoChatMuteNewParticipants", mute_new_participants=not quiet, done=(
                        "Who comes may speak." if quiet else "Who comes only listens, until you let them speak."))),
            told.get("can_toggle_are_messages_allowed") and menus.Check(
                "People may write here", writes, lambda: self.ask(
                    "toggleGroupCallAreMessagesAllowed", are_messages_allowed=not writes,
                    done="Nobody can write here now." if writes else "People may write here.")),
            runs and (("Stop the recording", lambda: self.ask("endGroupCallRecording")) if told.get("record_duration")
                      else ("Record it...", self.record)),
            runs and ("End the %s for everybody..." % what, self.end_all), None,
            menus.Check("Say who comes and goes", settings["voice_people"], lambda: switch(
                "voice_people", not settings["voice_people"])),
            menus.Check("Say what people write", settings["voice_messages"], lambda: switch(
                "voice_messages", not settings["voice_messages"]))]

    def invite(self):
        """People of the group who are not there."""
        model, chat = self.model, self.chat

        def got(result):
            there = {number for kind, number in chat.people if kind == "user"}
            ids = {(m.get("member_id") or {}).get("user_id") for m in result.get("members") or []}
            items = self.user_items([i for i in ids - there if (model.users.get(i, {}).get("type") or {}).get(
                "@type") == "userTypeRegular"])
            if not items:
                self.announce("Everybody of the group is here.")
                return
            chosen = self.choose("Invite to the " + self.voice.what(chat), items, "_Invite", many=True, name="People")
            if chosen:
                self.ask("inviteVideoChatParticipants", user_ids=chosen[:AT_ONCE], done=(
                    "Invited." if len(chosen) <= AT_ONCE else "The first %d are invited, more can't be at a time." %
                    AT_ONCE))
        self.voice.request({"@type": "searchChatMembers", "chat_id": chat.chat_id, "query": "", "limit": 200,
                            "filter": None}, then=got)

    def link(self, speak):
        def got(result):
            self.copy(result.get("url") or "")
        self.ask("getVideoChatInviteLink", can_self_unmute=speak, then=got, done="Link copied.")

    def change_title(self):
        words = self.ask_text("Title of the " + self.voice.what(self.chat), "Title", self.told.get("title") or "",
                              "_Save")
        if words and words.strip():
            self.ask("setVideoChatTitle", title=words.strip()[:64], done="Saved.")

    def record(self):
        words = self.ask_text("Record the " + self.voice.what(self.chat), "Name of the recording", "", "_Record",
                              "When it ends, you find it in your Saved Messages. Everybody here sees that it is "
                              "recorded.")
        if words is not None:
            self.ask("startGroupCallRecording", title=words.strip()[:64], record_video=False,
                           use_portrait_orientation=False)

    def end_all(self):
        if self.question("End the %s for everybody?" % self.voice.what(self.chat), "To go only yourself, choose Leave.",
                         (("_End it", 1),)):
            self.ask("endGroupCall")
