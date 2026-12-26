# SPDX-License-Identifier: GPL-3.0-or-later
"""What the window with the chats has of calls: a row at its top while one
goes on (or a voice chat, voicechat.py), the buttons and keys to call
somebody, the page with the calls so far, and the settings. The calls
themselves are in calls.py.
"""

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from . import keys, wording  # noqa: E402
from .callwindow import devices  # noqa: E402
from .pages import PageList  # noqa: E402
from .settings import PRIVACY  # noqa: E402
from .widgets import Buttons, button, label, strip  # noqa: E402

SOME = 50               # so many of the calls so far are asked for at a time
RATINGS = [("5", "Very good"), ("4", "Good"), ("3", "So so"), ("2", "Bad"), ("1", "Very bad")]


class CallPages:
    """Calls (a part of window.Window)."""

    call_shown = None       # the call or voice chat that the row at the top is for

    # ----- the row at the top -----
    def call_bar(self):
        bar = self.call_row = Gtk.Box(spacing=8)
        self.call_words = label("", wrap=False)
        self.call_words.set_ellipsize(3)
        bar.pack_start(self.call_words, True, True, 0)
        self.call_buttons = Buttons("Call")
        put = self.call_buttons.put
        self.call_answer = put(button("Answer", self.key_answer_call, keys.shortcut("answer_call")))
        self.call_mute = put(button("Mute", self.key_mute_call, keys.shortcut("mute_call")))
        self.call_end = put(button("Hang up", self.key_end_call, keys.shortcut("end_call")))
        self.call_go = put(button("Go to the call", lambda: self.app.going_on().show(),
                                  about="Its window has everything for it."))
        bar.pack_start(strip(self.call_buttons), False, False, 0)
        bar.set_border_width(6)
        return bar

    def call_changed(self):
        """What the row says now; without a call or a voice chat it is not
        there. A call that rings comes before the voice chat you are in."""
        part, inside = self.app.going_on(), self.in_call_bar()
        self.update_voice()
        if part is None:
            self.call_shown = None
            self.call_row.hide()
            if inside:
                self.focus_right()
            return
        now = part.now
        rings = now.state == "ringing"
        self.call_words.set_text(part.row_words(now))
        # The new one first: Tab comes to it when the other one goes.
        for b, on in ((self.call_answer, True), (self.call_mute, False)) if rings else (
                (self.call_mute, True), (self.call_answer, False)):
            b.set_visible(on)
        for b, words in ((self.call_mute, part.mute_words(now)), (self.call_end, part.end_words(now)),
                         (self.call_go, "Go to the " + part.what(now))):
            if b.get_label() != words:
                b.set_label(words)
        if self.call_shown is not now:          # another one: Tab comes to its first button
            self.call_shown = now
            self.call_buttons.stop_at(None)
            self.call_buttons.settle()
        self.call_row.show()
        if inside and self.get_focus() is None:
            self.call_buttons.focus()

    def in_call_bar(self):
        focus = self.get_focus()
        return focus is not None and focus.is_ancestor(self.call_row)

    # ----- the keys -----
    def call_key(self, name, ctrl, shift, alt):
        """While there is a call or a voice chat, its keys work everywhere
        in the window: also where the same letter is another button's, or
        while it is locked. So do the arrows in the row for it."""
        if self.app.going_on() is None or ctrl or shift:
            return None
        if alt:
            return {"y": "answer_call", "n": "end_call", "a": "mute_call", "v": "call_camera"}.get(name.lower())
        return self.in_call_bar() and {"Left": "button_left", "Right": "button_right"}.get(name) or None

    def key_answer_call(self):
        call = self.app.calls.now
        if call is not None and call.state == "ringing":
            self.app.calls.answer()
        else:
            self.announce("You are in the call already." if call is not None else "Nobody is calling.")

    def key_end_call(self):
        part = self.app.going_on()
        if part is None:
            self.announce("There is no call.")
        else:
            part.hang_up()

    def key_mute_call(self):
        part = self.app.going_on()
        if part is None:
            self.announce("There is no call.")
        elif part.now.state == "ringing":
            self.announce("Answer it first. %s." % keys.shortcut("answer_call"))
        else:
            part.mute()

    def key_call_camera(self):
        call = self.app.calls.now
        if call is None:
            self.announce("There is no call.")
        elif call.state == "ringing":
            self.announce("Answer it first. %s." % keys.shortcut("answer_call"))
        else:
            self.app.calls.show_camera()

    def key_video_call(self):
        self.key_call(True)

    def key_call(self, video=False):
        """Calls the person whose chat you are in, or on; in a group, it is
        for its voice chat."""
        chat_id, calls = self.chat_here(), self.app.calls
        if calls.now is not None:
            calls.show()
        elif not chat_id:
            self.announce("Choose a chat first.")
        else:
            self.call_chat(chat_id, video)

    # ----- calling -----
    def may_call(self, chat_id, perhaps=False):
        """Whether there is somebody to call in this chat. perhaps: what
        to say as long as Telegram did not tell that about them."""
        m = self.model
        return (m.is_private(chat_id) and m.user_of(chat_id) != m.me and not m.is_bot(chat_id)
                and bool(m.full_of(chat_id).get("can_be_called", perhaps)))

    def may_video_call(self, chat_id):
        return self.may_call(chat_id) and bool(self.model.full_of(chat_id).get("supports_video_calls"))

    def call_chat(self, chat_id, video=False):
        user_id = self.model.user_of(chat_id)
        if not self.model.is_private(chat_id):
            if video:
                self.announce("Only a person can be called with your camera on.")
            else:
                self.go_voice(chat_id)
        elif user_id == self.model.me:
            self.announce("These are your own notes. You can't call yourself.")
        elif self.model.is_bot(chat_id):
            self.announce("You can't call a bot.")
        else:
            self.call_user(user_id, video)

    def call_user(self, user_id, video=False):
        if self.app.calls.now is not None or self.leaves_others("_Leave it, and call"):
            self.app.calls.call(self.app.account, user_id, video)

    def make_quiet(self):
        """A call or a voice chat begins: what plays is paused, and a
        recording too."""
        player, recorder = self.app.player, self.app.recorder
        if player.playing and not player.paused:
            player.pause(True)
            self.playing_changed()
        if self.record_pending:
            self.recording_ended()
        elif recorder.recording and not recorder.paused:
            recorder.pause(True)
            self.update_cancel()

    def rate_call(self, call):
        """Telegram wants to know how a call was; you need not say it."""
        if not self.is_visible() or self.locked:
            return False
        words, call.words = call.words, ""      # how it ended is said here, if it was not yet
        got = self.form("How was the call with %s?" % self.app.calls.who(call), [
            ("choice", "rating", "The sound was", "5", RATINGS),
            ("text", "comment", "What was wrong, if anything", "")], "_Send",
            about=(words + " Telegram asks this now and then. It helps them to make calls better.").strip())
        if got is not None:
            call.account.client.request({
                "@type": "sendCallRating", "call_id": {"@type": "inputCallDiscarded", "call_id": call.number},
                "rating": int(got["rating"]), "comment": got["comment"].strip(), "problems": []}, lambda _r: None)
        return False

    # ----- the calls so far -----
    def open_calls(self, missed=False):
        """All your calls, the newest first."""
        def query(offset):
            return {"@type": "searchCallMessages", "offset": offset, "limit": SOME, "only_missed": missed}

        def show(result):
            found, after, lists = {}, [""], []

            def keep(result):
                """What to ask with for the ones after these; nothing at the end."""
                after[0] = result.get("next_offset") or ""
                new = {(m["chat_id"], m["id"]): m for m in result.get("messages") or []}
                found.update(new)
                return rows(new)

            def rows(calls):
                return [(key, wording.call_row_words(m, self.model)) for key, m in calls.items()]
            keep(result)

            def more():
                offset, after[0], lst = after[0], "", lists[0]
                if not offset:
                    return

                def got(result):
                    if result.get("@type") == "error":
                        after[0] = offset
                        return
                    for key, words in keep(result):
                        lst.put(key, words)
                self.app.client.request(query(offset), got)

            def forget(key):
                if self.delete([found[key]]):
                    del found[key]
                    lists[0].take(key)

            def forget_all():
                answer = self.question("Delete all calls?", "The notes of them go from your chats. They are messages "
                                       "too.", (("Delete for _both sides", 1), ("Delete for _me only", 2)))
                if answer:
                    self.ask({"@type": "deleteAllCallMessages", "revoke": answer == 1},
                             lambda _r: self.open_calls(missed), done="Deleted.")

            def fill(box):
                lists[:] = [PageList(
                    self, "Calls", rows(found), open_row=lambda key: self.call_chat(key[0]), more=more,
                    buttons=(("Call", lambda key: self.call_chat(key[0]), "Enter"),
                             ("Go to it in the chat", lambda key: self.open_chat(key[0], target=key[1])),
                             ("Delete...", forget)),
                    empty="You missed no calls." if missed else "There are no calls yet.")]
                box.pack_start(lists[0], True, True, 0)
                self.add_check(box, "Only missed calls", missed, self.open_calls)
                self.add_button(box, "Call somebody...", self.call_somebody)
                self.add_button(box, "Settings for calls", lambda: self.open_settings("calls"))
                if found:
                    self.add_button(box, "Delete all calls...", forget_all)
            self.open_page("Your calls", fill)
        self.ask(query(""), show)

    def call_somebody(self):
        """One of your contacts."""
        def people(ids):
            got = self.choose("Call somebody", self.user_items(ids), "_Call", name="Contacts")
            if got:
                self.call_user(got[0])
        self.with_contacts(people)

    # ----- the settings -----
    def call_settings(self):
        """Who may call you is Telegram's to know: that is asked first."""
        rules = [(name, words) for name, words in PRIVACY if name in ("AllowCalls", "AllowPeerToPeerCalls")]
        got, s = {}, self.app.settings

        def came(name, result):
            got[name] = result
            if len(got) == len(rules):
                self.open_page("Calls", fill)

        def take(on):
            self.ask({"@type": "toggleSessionCanAcceptCalls", "session_id": "0", "can_accept_calls": on}, lambda _r: (
                self.model.options.__setitem__("can_accept_calls", on)),
                done="Calls ring on this computer." if on else "Calls ring only on your other devices.")

        def fill(box):
            lacks = self.app.calls.lacking()
            if lacks:
                self.add_text(box, "Calls do not work here yet", lacks, 60)
            self.add_quiet(box)
            self.add_check(box, "Take calls on this computer", self.model.options.get("can_accept_calls", True), take,
                           "When this is off, only your other devices ring.")
            for name, question in rules:
                if got[name].get("@type") != "error":
                    self.add_button(box, self.rule_words(question, got[name]),
                                    lambda n=name, q=question: self.privacy_rule(n, q, got))
            self.add_words(box, "These are only for this computer.")
            self.add_check(box, "Ring when somebody calls", s["ring"], lambda on: s.__setitem__("ring", on),
                           "Without it you still hear who calls.")
            found = devices()
            for what in ("microphone", "speaker", "camera"):
                there = found.get(what) or []
                gone = s[what] and s[what] not in dict(there)
                self.add_choice(box, "%s for calls" % what.capitalize(), [("", "The usual one")] + there + (
                    [(s[what], "One that is not here now")] if gone else []), s[what],
                    lambda name, w=what: self.app.use_sound(w, name))
            self.add_check(box, "Take out echo and noise", s["clean_sound"],
                           lambda on: s.__setitem__("clean_sound", on),
                           "Without it they hear all that the microphone hears, music too. Then use headphones. "
                           "It counts from the next call on.")
            self.add_check(box, "In voice chats, say who comes and goes", s["voice_people"],
                           lambda on: s.__setitem__("voice_people", on), "Only while there are few people.")
            self.add_check(box, "In voice chats, say what people write", s["voice_messages"],
                           lambda on: s.__setitem__("voice_messages", on))
        for name, _words in rules:
            self.app.client.request({"@type": "getUserPrivacySettingRules", "setting": {
                "@type": "userPrivacySetting" + name}}, lambda r, n=name: came(n, r))
