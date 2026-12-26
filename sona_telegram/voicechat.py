# SPDX-License-Identifier: GPL-3.0-or-later
"""The voice chats of groups, and the live streams of channels: getting in,
who is there, and your microphone.

You are in one at a time, for all accounts that are logged in here. This
part hears from Telegram what becomes of it (through account.py), as
calls.py does for calls. The sound is in voiceengine.py, the window in
voicewindow.py, and voicepages.py has what the window with the chats shows
of it.

You come in with your microphone off. When the connection goes, it is looked
for again by itself, for two minutes.

Where many listen, Telegram sends all voices to them as one stream
(voicestream.py). Who may speak gets in the usual way there. And somebody can
send with another program, like OBS: that is a stream too, a "film", and
nobody can speak there.
"""

import time

from gi.repository import GLib

from . import awake, callsounds, keys, notices, voicesetup, wording
from .calls import TELL_AFTER, engine

GIVE_UP = 120           # so many seconds without a connection, and you are out
PAUSES = (0, 1, 2, 4, 8)        # ... and between two tries
STEADY = 30             # a connection that held for so many seconds was a good one
FEW = 30                # in a larger one it is not said who comes and goes
SETTLED = 2             # so many seconds after you came in, who comes is new
TOGETHER = 1500         # milliseconds: who comes within these is said at once
SOME = 100              # so many people are asked for at a time
USUAL = 10000           # how loud somebody is, as Telegram writes it: 100 percent
MANY = 5                # so many names are said, the others are counted
KEPT = 200              # so many messages
NOTHING = "Nothing is sent at the moment. It begins by itself"


def key_of(sender):
    """A MessageSender, to find somebody by."""
    sender = sender or {}
    return ("user", sender["user_id"]) if sender.get("user_id") else ("chat", sender.get("chat_id"))


def loud(p):
    """How loud somebody is for you: 1 as they are, 0 not at all."""
    return 0.0 if p.get("is_muted_for_current_user") else (p.get("volume_level") or USUAL) / USUAL


def may_speak(p):
    """Whether somebody can switch their microphone on by themselves."""
    return not p.get("is_muted_for_all_users") or bool(p.get("can_unmute_self"))


def person_words(name, p, speaks=True):
    """Somebody in the list of who is there."""
    hears = "microphone on" if not p.get("is_muted_for_all_users") else "microphone off" if may_speak(p) else \
        "only listens"
    level = round((p.get("volume_level") or USUAL) * 100 / USUAL)
    return ", ".join(w for w in (
        name, speaks and p.get("is_speaking") and "speaks now", p.get("is_hand_raised") and "wants to speak", hears,
        "muted for you" if p.get("is_muted_for_current_user") else level != 100 and "volume %d percent" % level,
        p.get("video_info") and "camera on", p.get("screen_sharing_video_info") and "shows their screen") if w)


class VoiceChat:
    """One that you are in, or on the way into. state is one of
        "joining"   you are on the way in
        "in"        you hear the others
        "trouble"   not at the moment"""

    def __init__(self, account, chat_id, number, speaker=None, invite=""):
        self.account, self.chat_id, self.number = account, chat_id, number
        self.speaker = speaker          # as whom you are there: a MessageSender, or None for yourself
        self.invite = invite            # what a link to it had, that lets you speak
        self.state = "joining"
        self.room = None                # its sound
        self.muted = True               # your microphone
        self.listens = False            # you may only listen, as far as we know before you are in
        self.people = {}                # key_of() of them: groupCallParticipant
        self.turn = {}                  # ... the how manyth they came
        self.messages = []              # (number, key_of() who wrote it, when, its words)
        self.window = None
        self.since = 0.0                # when you came in
        self.settled = 0.0              # who comes after that is new ...
        self.complete = False           # ... when those who were there before are known
        self.gone_since = 0.0           # since when there is no connection
        self.tries = 0
        self.usual_speaker = False      # the one that you chose broke again and again
        self.stream = False             # all voices come as one stream now
        self.sends = True               # ... and there is something in it
        self.asked_in = False           # you may speak, so we got in anew, to have it the usual way
        self.timer = self.news_timer = 0
        self.came, self.went = [], []   # their names, not said yet
        self.loading = False            # more people were asked for

    def me(self):
        return next((p for p in self.people.values() if p.get("is_current_user")), {})

    def may_speak(self):
        me = self.me()
        return may_speak(me) if me else not self.listens

    def seconds(self):
        return int(time.monotonic() - self.since) if self.since else 0


class Voice:
    def __init__(self, app):
        self.app = app
        self.now = None                 # the VoiceChat that you are in
        self.known = {}                 # (account's number, its number): groupCall, as Telegram told it last
        self.sounds = callsounds.Sounds()
        self.awake = awake.Awake(app)

    # ----- in words -----
    def told(self, chat):
        """What Telegram says of it (a groupCall)."""
        return self.known.get((chat.account.number, chat.number)) or {}

    @staticmethod
    def what(chat):
        return chat.account.model.voice_words(chat.chat_id)

    def film(self, chat):
        """Whether somebody sends with another program."""
        return bool(self.told(chat).get("is_rtmp_stream"))

    def no_microphone(self, chat):
        """Nobody can speak in a film. And it can be that you may speak, but
        Telegram sends the stream all the same."""
        return self.film(chat) or chat.stream and chat.asked_in and chat.may_speak()

    def title(self, chat):
        """What its window is called."""
        if self.app.closed_to_others():
            return "A voice chat"
        group, called = chat.account.model.chat(chat.chat_id), self.told(chat).get("title") or ""
        words = "%s of %s" % (wording.big(self.what(chat)), group)
        return "%s, %s" % (called, wording.small(words)) if called and called != group else words

    @staticmethod
    def name(chat, p):
        """Somebody who is there."""
        name = chat.account.model.sender(p.get("participant_id"))
        return name if not p.get("is_current_user") else "You" if name == "You" else "You, as " + name

    def count_words(self, chat):
        told = self.told(chat)
        return wording.plural(max(told.get("participant_count") or 0, len(chat.people)), "person", "people")

    def state_words(self, chat, speakers=True):
        """How it is there."""
        if chat.state != "in":
            return "Getting in." if chat.state == "joining" else "The connection is gone. Trying to get it back."
        speak = [self.name(chat, p) for p in chat.people.values() if p.get("is_speaking")]
        return wording.sentences([
            self.count_words(chat), speakers and speak and not self.app.closed_to_others() and "%s now" % (
                wording.names_words(speak, MANY) + (" speaks" if len(speak) == 1 and speak[0] != "You" else " speak")),
            self.told(chat).get("record_duration") and "It is recorded",
            chat.stream and not chat.sends and NOTHING]).rstrip(".") + "."

    def mine_words(self, chat):
        """Your microphone; or that you may not speak."""
        if self.no_microphone(chat):
            return "You only listen"
        if chat.may_speak():
            return "Your microphone is %s" % ("off" if chat.muted else "on")
        return "You only listen, and your hand is up" if chat.me().get("is_hand_raised") else "You may only listen"

    def all_words(self, chat):
        """Everything about it, for who asks."""
        return wording.sentences([self.title(chat), self.state_words(chat), self.mine_words(chat)]).rstrip(".") + "."

    def row_words(self, chat):
        """The row for it in the window with the chats."""
        return "%s, %s" % (self.title(chat), wording.small(self.mine_words(chat)))

    def mute_words(self, chat):
        """The button for your microphone, or your hand; or nothing."""
        if self.no_microphone(chat):
            return ""
        if chat.may_speak():
            return "Unmute" if chat.muted else "Mute"
        return "Lower your hand" if chat.me().get("is_hand_raised") else "Raise your hand"

    @staticmethod
    def end_words(_chat):
        return "Leave"

    # ----- getting in -----
    def lacking(self):
        return self.app.calls.lacking("Voice chats")

    def begin(self, account, chat_id, number, speaker=None, invite=""):
        """Into a voice chat, as speaker (a MessageSender), or as yourself."""
        chat = self.now = VoiceChat(account, chat_id, number, speaker, invite)
        told = self.told(chat)
        chat.listens = bool(told.get("mute_new_participants")) and not (told.get("can_be_managed") or invite)
        notices.test_log("VOICE", "joins " + self.title(chat))
        if self.app.window is not None:
            self.app.window.make_quiet()
        self.awake.on(self.app.window, "You are in a voice chat")
        self.show()
        self.changed()
        self.go_in(chat)

    def go_in(self, chat):
        """Our end of the sound is made, and then Telegram is asked to let
        us in; also when the connection was lost."""
        chat.timer, chat.complete, chat.stream = 0, False, False
        mine = self.app.settings
        room = None

        def ready(ssrc, payload):
            chat.account.client.request({
                "@type": "joinVideoChat", "group_call_id": chat.number, "participant_id": chat.speaker,
                "join_parameters": {"@type": "groupCallJoinParameters", "audio_source_id": voicesetup.signed(ssrc),
                                    "payload": payload, "is_muted": chat.muted, "is_my_video_enabled": False},
                "invite_hash": chat.invite}, answer)

        def answer(result):
            if chat is not self.now or room is not chat.room:
                return
            if result.get("@type") == "error":
                self.refused(chat, result)
            else:
                room.joined(result.get("text") or "")
        try:
            room = chat.room = engine("voiceengine").Room(
                ready, lambda what, value: self.heard(chat, room, what, value), microphone=mine["microphone"],
                speaker="" if chat.usual_speaker else mine["speaker"], clean=mine["clean_sound"])
            room.start()
        except (GLib.Error, ValueError, TypeError, AttributeError) as e:
            self.no_sound(chat, e)
            return False
        room.mute(chat.muted)
        for p in chat.people.values():
            self.sound_of(chat, {}, p)
        return False

    def no_sound(self, chat, error):
        self.leave(chat)
        self.end("The sound of the %s could not start: %s." % (self.what(chat), str(error).rstrip(".")))

    def listen(self, chat):
        """All voices come as one stream."""
        self.close_room(chat)
        chat.stream = True
        if self.in_anew(chat):
            return
        if not chat.muted:
            self.set_mute(chat, True)
            self.app.tell("Your microphone is off now.")
        mine, stream = self.app.settings, None
        try:
            stream = chat.room = engine("voicestream").Stream(
                chat.account.client.request, chat.number, lambda what, value: self.heard(chat, stream, what, value),
                speaker="" if chat.usual_speaker else mine["speaker"], film=self.film(chat))
            stream.start()
        except (GLib.Error, ValueError, TypeError, AttributeError) as e:
            self.no_sound(chat, e)
            return
        for p in chat.people.values():
            self.sound_of(chat, {}, p)

    def in_anew(self, chat):
        """Who may speak gets in the usual way, also where many listen: they
        hear the others at once then, and are heard. That goes by getting in
        once more. (When Telegram sends the stream all the same, it stays
        with that.)"""
        me = chat.me()
        if me and not may_speak(me):
            chat.asked_in = False
        if not me or not may_speak(me) or not chat.stream or chat.asked_in or chat.timer or self.film(chat):
            return False
        chat.asked_in = True
        self.close_room(chat)
        self.go_in(chat)
        return True

    def refused(self, chat, error):
        """Telegram does not let us in."""
        message = error.get("message") or ""
        if "SSRC_DUPLICATE" in message or "JOIN_MISSING" in message or error.get("code") in (429, 500):
            self.again(chat)
            return
        if "ANONYMOUS" in message:
            words = "You are an unknown admin here, so you can only speak as the group."
        elif any(word in message for word in ("FORBIDDEN", "GROUPCALL_INVALID", "finished")):
            words = "The %s has ended." % self.what(chat)
        else:
            words = "You can't get into the %s. %s" % (self.what(chat), wording.error_words(error))
        self.end(words)

    def again(self, chat):
        """The connection is gone, or there never was one."""
        if chat.timer:
            return
        now, deaf = time.monotonic(), chat.room is not None and chat.room.deaf
        chat.gone_since = chat.gone_since or now
        self.close_room(chat)
        if now - chat.gone_since > GIVE_UP:
            words = ("The connection to the %s was lost." if chat.since else "The %s could not be reached.") % (
                self.what(chat))
            self.leave(chat)
            self.end(words)
            return
        if chat.since:
            self.trouble(chat)
        chat.usual_speaker = chat.usual_speaker or deaf and chat.tries > 0
        pause = PAUSES[min(chat.tries, len(PAUSES) - 1)]
        chat.tries += 1
        chat.timer = GLib.timeout_add(pause * 1000 + 1, self.go_in, chat)

    def trouble(self, chat):
        if chat.state == "in":
            if time.monotonic() - chat.settled > STEADY:
                chat.tries = 0
            self.becomes("trouble")
            self.app.tell("The connection is gone. Trying to get it back.")

    def heard(self, chat, room, what, value):
        """What the sound says."""
        if chat is not self.now or room is not chat.room:
            return
        if what == "sound":
            self.app.tell(value)
        elif what == "sends":
            if chat.sends and not value:
                self.app.tell(NOTHING + ".")
            chat.sends = value
            self.changed()
        elif what == "speaks":
            # Telegram then says it of the person, and to whom it belongs
            # when we do not know.
            ssrc, on = value
            chat.account.client.request({
                "@type": "setGroupCallParticipantIsSpeaking", "group_call_id": chat.number,
                "audio_source": voicesetup.signed(ssrc), "is_speaking": on}, lambda _r: None)
        elif value == "connected":
            self.connected(chat)
        elif value == "trouble":
            self.trouble(chat)
        elif value == "lost":
            self.again(chat)
        elif value == "wrong":
            self.leave(chat)
            self.end("The %s was ended, so that nobody else can listen: who answered was not Telegram." %
                     self.what(chat))
        elif value == "stream":
            self.listen(chat)

    def connected(self, chat):
        chat.asked_in = chat.asked_in and chat.stream
        first, chat.since = not chat.since, chat.since or time.monotonic()
        chat.settled = time.monotonic() + SETTLED
        chat.gone_since = 0.0
        if chat.state == "in":
            return
        self.becomes("in")
        if first:
            self.sounds.play("connected")
            self.app.tell(wording.sentences(["You are in", self.state_words(chat, speakers=False),
                                             self.mine_words(chat) + ".", self.key_words(chat)]))
        else:
            self.app.tell("The connection is back.")

    def key_words(self, chat):
        """What the key for your microphone does now."""
        if self.no_microphone(chat):
            return ""
        does = "raises your hand" if not chat.may_speak() else "switches it on" if chat.muted else "switches it off"
        return "%s %s." % (keys.shortcut("mute_call"), does)

    # ----- what you do -----
    def ask(self, kind, done="", then=None, **more):
        """Asks Telegram for something about the voice chat that you are in.
        What goes wrong is said."""
        self.request(dict({"@type": kind, "group_call_id": self.now.number}, **more), done, then)

    def request(self, query, done="", then=None):
        def answer(result):
            if result.get("@type") == "error":
                self.app.tell(wording.error_words(result))
                return
            if done:
                self.app.tell(done)
            if then:
                then(result)
        self.now.account.client.request(query, answer)

    def mute(self):
        """Your microphone off, or on again, also while the connection is
        gone; or, when you may not speak, your hand up, or down."""
        chat = self.now
        me = chat.me()
        if self.film(chat):
            self.app.tell("Nobody can speak here. Another program sends what you hear.")
        elif chat.state == "joining" or not me:
            self.app.tell("Wait a moment, you are not in yet.")
        elif not chat.may_speak():
            up = not me.get("is_hand_raised")
            self.ask("toggleGroupCallParticipantIsHandRaised", participant_id=me["participant_id"], is_hand_raised=up,
                     done="Your hand is up. An admin can let you speak." if up else "Your hand is down.")
        elif self.no_microphone(chat):
            self.app.tell("You can only listen at the moment.")
        else:
            self.set_mute(chat, not chat.muted)
            self.app.tell("Microphone off." if chat.muted else "Microphone on.")

    def set_mute(self, chat, on):
        """The sound first: nobody hears you any more, whatever becomes of
        the request."""
        chat.muted = on
        if chat.room is not None:
            chat.room.mute(on)

        def answer(result):
            if result.get("@type") == "error" and chat is self.now and chat.muted == on and not on:
                chat.muted = True
                if chat.room is not None:
                    chat.room.mute(True)
                self.changed()
                self.app.tell("Your microphone stays off. " + wording.error_words(result))
        if chat.me():
            chat.account.client.request({
                "@type": "toggleGroupCallParticipantIsMuted", "group_call_id": chat.number,
                "participant_id": chat.me()["participant_id"], "is_muted": on}, answer)
        self.changed()

    def use(self, what, name):
        """Another "microphone" or "speaker", from now on."""
        if self.now is None:
            return
        self.now.usual_speaker = self.now.usual_speaker and what != "speaker"
        if self.now.room is not None:
            self.now.room.use(what, name)

    def hang_up(self):
        """You leave."""
        chat = self.now
        self.leave(chat)
        self.end("You left the %s." % self.what(chat))

    def leave(self, chat):
        """Telegram is told that you are gone."""
        chat.account.client.request({"@type": "leaveGroupCall", "group_call_id": chat.number}, lambda _r: None)

    def speak_as(self, speaker):
        """As somebody else from now on: that is getting in anew. When the
        connection is gone, that comes in a moment anyway."""
        chat = self.now
        chat.speaker = speaker
        if not chat.timer:
            self.close_room(chat)
            self.go_in(chat)

    def more_people(self):
        """The next ones of a large voice chat."""
        chat = self.now
        if chat is None or chat.loading or chat.state != "in" or self.told(chat).get("loaded_all_participants"):
            return
        chat.loading = True
        chat.account.client.request({"@type": "loadGroupCallParticipants", "group_call_id": chat.number,
                                     "limit": SOME}, lambda _r: setattr(chat, "loading", False))

    # ----- from Telegram -----
    def update(self, account, told):
        """What Telegram says of a voice chat, also one you are not in."""
        key = (account.number, told["id"])
        old, self.known[key] = self.known.get(key) or {}, told
        chat = self.now
        if chat is not None and chat.account is account and chat.number == told["id"]:
            self.count_known(chat)
            self.became(chat, old, told)
        elif old.get("scheduled_start_date") and old.get("enabled_start_notification") and told.get("is_active"):
            self.has_begun(account, told["id"])
        if self.app.window is not None and account.shown():
            self.app.window.voice_known(told["id"])

    def became(self, chat, old, told):
        if not told.get("is_active"):
            self.end("The %s has ended." % self.what(chat))
            return
        if told.get("need_rejoin"):
            if not old.get("need_rejoin"):
                self.again(chat)
        elif chat.state == "in" and not told.get("is_joined"):
            self.end("You are not in the %s any more." % self.what(chat))
            return
        if chat.state == "in" and bool(told.get("record_duration")) != bool(old.get("record_duration")):
            self.app.tell("It is recorded now." if told.get("record_duration") else "It is not recorded any more.")
        self.changed()

    def has_begun(self, account, number):
        """One that you wanted to be told of. In a chat that is not muted,
        its message says so."""
        chat_id = next((i for i in account.model.chats if account.model.voice_chat(i) == number), 0)
        if chat_id and account.model.is_muted(chat_id) and account.wanted():
            self.app.sound()
            account.tell("A voice chat has begun on Telegram." if self.app.closed_to_others() else
                         "The %s of %s has begun." % (account.model.voice_words(chat_id), account.model.chat(chat_id)))

    def person(self, account, number, p):
        """Somebody came or left, or something about them is new."""
        chat = self.now
        if chat is None or chat.account is not account or chat.number != number:
            return
        key = key_of(p.get("participant_id"))
        old = chat.people.get(key) or {}
        if p.get("order"):
            chat.people[key] = p
            chat.turn.setdefault(key, len(chat.turn))
        else:
            chat.people.pop(key, None)
        self.sound_of(chat, old, p)
        if p.get("is_current_user"):
            if old and p.get("order"):
                self.about_me(chat, old, p)
            self.in_anew(chat)
        elif bool(old) != bool(p.get("order")):
            self.comes_or_goes(chat, p)
        elif p.get("is_hand_raised") and not old.get("is_hand_raised") and self.told(chat).get("can_be_managed"):
            self.app.tell("%s wants to speak." % ("Somebody" if self.app.closed_to_others() else self.name(chat, p)))
        self.count_known(chat)
        self.changed(key)

    def sound_of(self, chat, old, p):
        """How loud somebody is for you, and that they are gone."""
        was, ssrc = old.get("audio_source_id") or 0, p.get("audio_source_id") or 0
        if chat.room is None or p.get("is_current_user"):
            return
        if was and (was != ssrc or not p.get("order")):
            chat.room.forget(voicesetup.unsigned(was))
        if ssrc and p.get("order") and (was != ssrc or loud(p) != loud(old)):
            chat.room.volume(voicesetup.unsigned(ssrc), loud(p))

    def about_me(self, chat, old, p):
        """An admin lets you speak, or not any more; or switched your
        microphone off, and you can switch it on again."""
        off = (not chat.muted and bool(p.get("is_muted_for_all_users")) and not old.get("is_muted_for_all_users"))
        if off or may_speak(old) and not may_speak(p):
            chat.muted = True
            if chat.room is not None:
                chat.room.mute(True)
            self.app.tell("%s %s" % ("An admin has switched your microphone off." if off else
                                     "You may only listen now.", self.key_words(chat)))
        elif may_speak(p) and not may_speak(old):
            self.app.tell("You may speak now. %s switches your microphone on." % keys.shortcut("mute_call"))

    def count_known(self, chat):
        """Telegram tells of the people who are there one after the other
        when you come in."""
        there = self.told(chat).get("participant_count") or 0
        chat.complete = chat.complete or 0 < there <= len(chat.people)

    def comes_or_goes(self, chat, p):
        """Said a moment later, together with others."""
        if (chat.state != "in" or time.monotonic() < chat.settled or not chat.complete
                or max(self.told(chat).get("participant_count") or 0, len(chat.people)) > FEW
                or not self.app.settings["voice_people"] or self.app.closed_to_others()):
            return
        name = self.name(chat, p)
        now, before = (chat.came, chat.went) if p.get("order") else (chat.went, chat.came)
        if name in before:
            before.remove(name)
        else:
            now.append(name)
        if not chat.news_timer:
            chat.news_timer = GLib.timeout_add(TOGETHER, self.say_who, chat)

    def say_who(self, chat):
        chat.news_timer = 0
        came, chat.came, went, chat.went = chat.came, [], chat.went, []
        if chat is self.now:
            words = wording.sentences([came and wording.names_words(came, MANY) + " came",
                                       went and wording.names_words(went, MANY) + " left"])
            self.app.tell(words and words + ".")
        return False

    def message(self, account, number, m):
        """Somebody wrote something to everybody who is there."""
        chat = self.now
        if chat is None or chat.account is not account or chat.number != number:
            return
        key, words = key_of(m.get("sender_id")), wording.text_of(m.get("text"))
        name, mine = account.model.sender(m.get("sender_id")), key == key_of(chat.me().get("participant_id"))
        if not words:
            return
        chat.messages = (chat.messages + [(m.get("message_id"), name, m.get("date"), words)])[-KEPT:]
        if not mine and self.app.settings["voice_messages"] and not self.app.closed_to_others():
            self.app.tell("%s: %s" % (name, words))
        self.changed()

    def not_sent(self, account, number, message_id, error):
        chat = self.now
        if chat is not None and chat.account is account and chat.number == number:
            chat.messages = [m for m in chat.messages if m[0] != message_id]
            self.app.tell("Your message was not sent. " + wording.error_words(error))
            self.changed()

    # ----- the window, and the end -----
    def becomes(self, state):
        self.now.state = state
        notices.test_log("VOICE", state)
        self.changed()

    def changed(self, person=None):
        """Its window, and the row for it in the window with the chats.
        person: only something about this one is new."""
        chat = self.now
        if chat is not None and chat.window is not None:
            chat.window.update(person)
        if self.app.window is not None and (person is None or person == key_of(chat.me().get("participant_id"))):
            self.app.window.call_changed()

    def show(self):
        """Its window, in front."""
        chat = self.now
        if chat.window is None:
            from .voicewindow import VoiceWindow
            chat.window = VoiceWindow(self, chat)
        chat.window.come()

    def close_room(self, chat):
        room, chat.room = chat.room, None
        if room is not None:
            room.stop()

    def end(self, words="", sound="ended"):
        """You are out; words: how, said when the keyboard is back where it
        was."""
        chat, self.now = self.now, None
        notices.test_log("VOICE", "over")
        for timer in (chat.timer, chat.news_timer):
            if timer:
                GLib.source_remove(timer)
        chat.timer = chat.news_timer = 0
        self.awake.off()
        self.close_room(chat)
        if sound:
            self.sounds.play(sound)
        else:
            self.sounds.stop()
        if chat.window is not None:
            chat.window.destroy()
        self.changed()
        if self.app.window is not None and chat.account.shown():
            self.app.window.voice_known(chat.number)
        if words:
            GLib.timeout_add(TELL_AFTER, lambda: self.app.tell(words) and False)

    def account_gone(self, account):
        """It is logged out: with it goes its voice chat."""
        if self.now is not None and self.now.account is account:
            self.end()
        self.known = {key: told for key, told in self.known.items() if key[0] != account.number}

    def stop(self):
        """The program ends. Whether you were in one."""
        if self.now is None:
            return False
        self.leave(self.now)
        self.end(sound="")
        return True
