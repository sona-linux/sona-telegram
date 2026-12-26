# SPDX-License-Identifier: GPL-3.0-or-later
"""What the window with the chats has of voice chats: a button above a chat
that has one, the way into it, and starting one, or planning it. The voice
chat itself is in voicechat.py, its window in voicewindow.py.
"""

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from . import keys, menus, shared, wording  # noqa: E402
from .dialogs import OK  # noqa: E402
from .widgets import button, describe, icon_button, label  # noqa: E402

AHEAD = 8               # days: how far ahead one can be planned
LONGEST_TITLE = 64      # letters
NEW_KEY = 2             # a button
PROGRAM = "Server and key for the program that sends..."


def choose_speaker(window, account, chat_id, then, again=False):
    """As whom you take part: as yourself, as the group (an admin whom
    nobody knows), or as a channel of yours. then(MessageSender, or None for
    yourself). It is only asked when there is a choice, and once for each
    group; again: you want to choose another one."""
    before = ((account.model.chats.get(chat_id) or {}).get("video_chat") or {}).get("default_participant_id")
    if before and not again:
        then(before)
        return

    def got(result):
        senders = dict(enumerate(result.get("senders") or []))
        if len(senders) < 2:
            if again:
                window.announce("There is nobody else that you could be here.")
            else:
                then(senders.get(0))
            return
        chosen = window.choose("As whom do you want to be there?", [
            (n, "Yourself" if s.get("user_id") else "%s, %s" % (
                account.model.sender(s), account.model.kind(s.get("chat_id")))) for n, s in senders.items()],
            "_Choose", name="You are there as")
        if chosen:
            speaker = senders[chosen[0]]
            account.client.request({"@type": "setVideoChatDefaultParticipant", "chat_id": chat_id,
                                    "default_participant_id": speaker}, lambda _r: None)
            then(speaker)
    account.client.request({"@type": "getVideoChatAvailableParticipants", "chat_id": chat_id}, got)


def program_words(win, account, chat_id, ok=None, then=None):
    """What another program has to know to send a live stream to a chat. ok:
    the button that goes on from there, to then()."""
    def show(told):
        if told.get("@type") == "error":
            win.announce(wording.error_words(told))
            return
        d, box = win.new_dialog("For the program that sends", ok, "_Cancel" if ok else "_Close")
        box.pack_start(label("OBS, for example, asks for these two in its settings, under Stream. Keep the key to "
                             "yourself: who has it can send here."), False, False, 0)
        for name, field in (("Server", "url"), ("Stream key", "stream_key")):
            w = Gtk.Entry()
            w.set_text(told.get(field) or "")
            w.set_editable(False)
            w.set_hexpand(True)
            w.get_accessible().set_name(name)
            line = Gtk.Box(spacing=8)
            line.pack_start(label(name + ":", wrap=False), False, False, 0)
            line.pack_start(w, True, True, 0)
            line.pack_start(button("Copy the " + wording.small(name), lambda w=w, name=name: (
                win.copy(w.get_text()), win.announce(name + " copied."))), False, False, 0)
            box.pack_start(line, False, False, 0)
        if (account.model.my_status(chat_id)).get("@type") == "chatMemberStatusCreator":
            d.add_button("_Make a new key", NEW_KEY)
        d.show_all()
        answer = win.answer_of(d)
        d.destroy()
        if answer == NEW_KEY:
            if win.question("Make a new key?", "The one from before does not work any more then.",
                            (("_Make a new key", 1),)):
                get("replaceVideoChatRtmpUrl")
        elif answer == OK and then:
            then()

    def get(kind):
        account.client.request({"@type": kind, "chat_id": chat_id}, show)
    get("getVideoChatRtmpUrl")


class VoicePages:
    """Voice chats, and the live streams of channels (a part of
    window.Window)."""

    voice_page = (0, None)      # the group whose topics are shown, and the button for its voice chat there

    # ----- its buttons -----
    def voice_bar(self):
        """The button above the messages of a chat that has one."""
        self.voice_asked = set()        # what was asked of Telegram: (account's number, voice chat's number)
        self.voice_button = self.new_voice_button(lambda: self.go_voice(self.current_chat))
        return self.voice_button

    def new_voice_button(self, do):
        b = button("", do)
        b.set_no_show_all(True)
        b.connect("focus-out-event", lambda *_: self.update_voice(b))
        return b

    def voice_top(self):
        """The one beside the name of a chat where you may start one."""
        self.voice_start = icon_button("audio-input-microphone-symbolic", "Start a voice chat",
                                       lambda: self.go_voice(self.current_chat), keys.shortcut("call"))
        self.voice_start.set_no_show_all(True)
        return self.voice_start

    def voice_in_topics(self, box, chat_id):
        """The one on the page with the topics of a group."""
        b = self.new_voice_button(lambda: self.go_voice(chat_id))
        b.set_halign(Gtk.Align.START)
        box.pack_start(b, False, False, 0)
        self.voice_page = (chat_id, b)
        self.update_voice()

    def update_voice(self, left=None):
        """All of these, after something has changed. left: a button that
        the keyboard goes away from."""
        chat_id, b = self.voice_page
        if b is not None and b.get_parent() is not None:
            self.name_voice_button(b, (self.voice_entry(chat_id) or ("",))[0], b is not left)
        chat_id, b = self.current_chat, self.voice_button
        if not chat_id:
            return False
        words, inside = self.voice_above(chat_id), b.is_focus() and b is not left
        self.name_voice_button(b, words, b is not left)
        if inside and not words:
            self.focus_messages()       # it is gone
        entry = not words and not self.in_voice(chat_id) and self.model.may(
            chat_id, "can_manage_video_chats") and self.voice_entry(chat_id)
        self.voice_start.set_visible(bool(entry))
        name = entry[0].rstrip(".") if entry else ""
        if name and self.voice_start.get_accessible().get_name() != name:
            self.voice_start.get_accessible().set_name(name)
            self.voice_start.set_tooltip_text("%s. Shortcut: %s." % (name, keys.shortcut("call")))
        if self.tells_of_voice(self.selected_message()):
            self.update_message_buttons()
        return False

    @staticmethod
    def only_count(b, words):
        """Whether just the number of people on a button is another one.
        That is not said again and again while you are on it."""
        return b.is_focus() and bool(words) and words.split(",")[0] == (b.get_label() or "").split(",")[0]

    def name_voice_button(self, b, words, here=True):
        """here: whether the keyboard, when it is on it, stays there."""
        if words != (b.get_label() or "") and not (here and self.only_count(b, words)):
            b.set_label(words)
            describe(b, keys.shortcut("call"), "What you can do about it." if " planned for " in words else "")
        b.set_visible(bool(words))

    def voice_known(self, _number):
        """Telegram has told something of a voice chat."""
        self.update_voice()

    def in_voice(self, chat_id):
        """Whether you are in the voice chat of this chat."""
        now = self.app.voice.now
        return now is not None and now.account is self.app.account and now.chat_id == chat_id

    def voice_told(self, chat_id):
        """What is known of the voice chat of a chat (a groupCall), or {}:
        then Telegram is asked, once."""
        number, account = self.model.voice_chat(chat_id), self.app.account
        key = (account.number, number)
        told = self.app.voice.known.get(key) or {}
        if number and not told and key not in self.voice_asked:
            self.voice_asked.add(key)
            self.app.client.request({"@type": "getGroupCall", "group_call_id": number}, lambda r: (
                r.get("@type") == "groupCall" and self.app.voice.update(account, r)))
        return told

    def voice_above(self, chat_id):
        """The words of the button above a chat: for a voice chat where
        people are, or one that is planned. The one that you are in has a
        row at the top of the window."""
        told, what = self.voice_told(chat_id), self.model.voice_words(chat_id)
        if not self.model.voice_chat(chat_id) or self.in_voice(chat_id):
            return ""
        called = told.get("title") if told.get("title") != self.model.chat(chat_id) else ""
        if told.get("scheduled_start_date"):
            return ", ".join(x for x in ("%s planned for %s" % (
                wording.big(what), wording.time_words(told["scheduled_start_date"])), called) if x)
        many = told.get("participant_count") or 0
        if not many and not ((self.model.chats.get(chat_id) or {}).get("video_chat") or {}).get("has_participants"):
            return ""
        return ", ".join(x for x in ("Join the " + what, called, many and wording.plural(many, "person", "people"))
                         if x)

    def voice_entry(self, chat_id):
        """The entry for it in the menu of a chat; or nothing."""
        told, what, key = self.voice_told(chat_id), self.model.voice_words(chat_id), keys.shortcut("call")
        if self.in_voice(chat_id):
            return "Go to the " + what, self.app.voice.show, key
        if told.get("scheduled_start_date"):
            return self.voice_above(chat_id), self.planned_menu(chat_id, told)
        if self.model.voice_chat(chat_id):
            return self.voice_above(chat_id) or "Join the " + what, lambda: self.go_voice(chat_id), key
        return self.model.may(chat_id, "can_manage_video_chats") and (
            "Start a %s..." % what, lambda: self.start_voice(chat_id), key)

    @staticmethod
    def tells_of_voice(m):
        """The number of the voice chat that a message tells of, or 0."""
        content = (m or {}).get("content") or {}
        return content.get("group_call_id") or 0 if "VideoChat" in content.get("@type", "") else 0

    def voice_of(self, m):
        """The entry for the voice chat that a message tells of, as long as
        that is there; or nothing."""
        number = self.tells_of_voice(m)
        return bool(number) and number == self.model.voice_chat(m["chat_id"]) and self.voice_entry(m["chat_id"])

    # ----- the way in -----
    def go_voice(self, chat_id, invite=""):
        """Into the voice chat of a chat; or what else there is to do about
        it. invite: from a link that lets you speak there."""
        m, voice = self.model, self.app.voice
        number, what = m.voice_chat(chat_id), m.voice_words(chat_id)
        if self.in_voice(chat_id):
            voice.show()
        elif not number and m.may(chat_id, "can_manage_video_chats"):
            self.start_voice(chat_id)
        elif not number:
            self.announce("There is no %s in %s now." % (what, m.chat(chat_id)))
        elif voice.known.get((self.app.account.number, number)):
            self.enter_voice(chat_id, voice.known[self.app.account.number, number], invite)
        else:
            self.ask({"@type": "getGroupCall", "group_call_id": number},
                     lambda told: self.enter_voice(chat_id, told, invite))

    def enter_voice(self, chat_id, told, invite=""):
        account = self.app.account
        if told.get("scheduled_start_date"):
            menus.popup(self.planned_menu(chat_id, told), self.get_focus() or self.outer)
            return
        lacks = self.app.voice.lacking()
        if lacks:
            self.announce(lacks)
            return
        if not self.leaves_others("_Leave it, and join this one"):
            return

        def enter(speaker):
            if self.app.going_on() is None:     # (nobody has called you meanwhile)
                self.app.voice.begin(account, chat_id, told["id"], speaker, invite)
        self.choose_place(account, chat_id, told.get("is_rtmp_stream"), enter)

    def choose_place(self, account, chat_id, film, then):
        """As whom you are there. When another program sends, nobody sees or
        hears you anyway."""
        if film:
            then(None)
        else:
            choose_speaker(self, account, chat_id, then)

    def leaves_others(self, ok):
        """Before you join a voice chat, or call somebody: whether you are
        free for it. In another voice chat, you are asked."""
        voice = self.app.voice
        if self.app.calls.now is not None:
            self.announce("You are in a call. Hang up first.")
            return False
        if voice.now is not None:
            if not self.question("You are in the %s now." % wording.small(voice.title(voice.now)),
                                 "You can only be in one at a time.", ((ok, 1),)):
                return False
            voice.stop()
        return True

    # ----- starting one -----
    def start_voice(self, chat_id):
        """Now, or later."""
        what, account = self.model.voice_words(chat_id), self.app.account
        got = self.form("Start a " + what, [
            ("text", "title", "Title", "", "Not needed. Without it, it is called like the %s." % self.model.kind(
                chat_id)),
            ("check", "later", "Plan it for later", False, "You choose the day and the time then, and everybody can "
             "see it."),
            ("check", "program", "Send with another program, like OBS", False, "Everybody hears and sees what that "
             "program sends, and nobody can speak. Next you see what it has to know.")],
            "_Start", "You come in with your microphone off.")
        if got is None:
            return
        when = 0
        if got["later"]:
            when = self.choose_time("When does it begin?", "_Plan it", "At most %d days from now." % AHEAD, days=AHEAD)
            if not when:
                return
        elif self.app.voice.lacking():
            self.announce(self.app.voice.lacking())
            return
        elif not self.leaves_others("_Leave it, and start this one"):
            return

        def made(result):
            if when:
                self.announce("Planned for %s." % wording.time_words(when))
                return
            self.choose_place(account, chat_id, got["program"], lambda speaker: self.app.going_on() is None and (
                self.app.voice.begin(account, chat_id, result["id"], speaker)))

        def make():
            self.ask({"@type": "createVideoChat", "chat_id": chat_id, "title": got["title"].strip()[:LONGEST_TITLE],
                      "start_date": when, "is_rtmp_stream": got["program"]}, made)
        if got["program"] and not when:
            program_words(self, account, chat_id, "_Start", make)
        else:
            make()

    def planned_menu(self, chat_id, told):
        """What you can do about one that is planned."""
        what, runs = self.model.voice_words(chat_id), told.get("can_be_managed")
        call, tells = {"group_call_id": told["id"]}, told.get("enabled_start_notification")

        def start():
            if self.leaves_others("_Leave it, and start this one"):
                self.ask(dict(call, **{"@type": "startScheduledVideoChat"}), lambda _r: self.enter_voice(
                    chat_id, dict(told, scheduled_start_date=0)))

        def rename():
            words = self.ask_text("Title of the " + what, "Title", told.get("title") or "", "_Save")
            if words and words.strip():
                self.ask(dict(call, **{"@type": "setVideoChatTitle", "title": words.strip()[:LONGEST_TITLE]}),
                         done="Saved.")

        def call_off():
            if self.question("Call off the %s?" % what, buttons=(("_Call it off", 1),)):
                self.ask(dict(call, **{"@type": "endGroupCall"}), done="It is called off.")
        return [
            menus.Check("Tell me when it starts", tells, lambda: self.ask(
                dict(call, **{"@type": "toggleVideoChatEnabledStartNotification",
                              "enabled_start_notification": not tells}),
                done="You won't be told." if tells else "You will be told when it starts.")),
            shared.public_link(self.model.group_of(chat_id).get("usernames")) and ("Copy its link", lambda: self.ask(
                dict(call, **{"@type": "getVideoChatInviteLink", "can_self_unmute": False}),
                lambda r: self.copy(r.get("url") or ""), done="Link copied.")),
            runs and told.get("is_rtmp_stream") and (PROGRAM, lambda: program_words(self, self.app.account, chat_id)),
            runs and ("Start it now", start), runs and ("Its title...", rename), runs and ("Call it off...", call_off)]
