# SPDX-License-Identifier: GPL-3.0-or-later
"""Calls: who calls whom, and how far it is.

There is one call at a time, for all accounts that are logged in here. This
part hears from Telegram what becomes of it (through account.py). The sound
is in callengine.py, the ringing in callsounds.py, the window of the call in
callwindow.py, and callpages.py has what the window with the chats shows of
it.
"""

import base64
import importlib
import importlib.util
import json
import os
import time

from gi.repository import GLib

from . import awake, callsetup, callsounds, notices, quiet, wording

PROTOCOL = {"@type": "callProtocol", "udp_p2p": True, "udp_reflector": True, "min_layer": 65, "max_layer": 92,
            "library_versions": list(callsetup.VERSIONS)}
NO_ANSWER = 4005000     # the error when the other side took too long
TELL_AFTER = 600        # milliseconds after its window has closed, how a call ended is said
IN_FRONT_AFTER = 800    # ... and after which a window that is not in front is told of


def engine(name="callengine"):
    """The sound of calls, which is only loaded for one (that of voice chats
    is voiceengine); or a stand-in, for the tests."""
    path = os.environ.get("SONA_TELEGRAM_CALL_STANDIN")
    if not path:
        return importlib.import_module("." + name, __package__)
    if engine.standin is None:
        spec = importlib.util.spec_from_file_location("standin_engine", path)
        engine.standin = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine.standin)
    return engine.standin


engine.standin = None


class Call:
    """state is one of
        "ringing"       they call you
        "calling"       you call, and their Telegram does not know it yet
        "rings"         ... it rings there
        "connecting"    somebody answered
        "talking"       you hear each other
        "trouble"       not at the moment"""

    def __init__(self, account, user_id, outgoing, number=0, video=False):
        self.account, self.user_id, self.outgoing, self.video = account, user_id, outgoing, video
        self.number = number        # Telegram's, or 0 as long as it has none
        self.state = "calling" if outgoing else "ringing"
        self.engine = None
        self.early = []             # what the other program said before ours could listen
        self.since = 0.0            # when you heard each other first
        self.length = 0             # seconds, when it is over
        self.muted = self.their_muted = False
        self.shows = self.they_show = False     # whose camera is on
        self.emoji = []             # both sides see the same four
        self.window = None
        self.words = ""             # how it ended, until that is said
        self.here = False           # whether you were in Sona Telegram when it ended

    def seconds(self):
        return int(time.monotonic() - self.since) if self.since else 0


class Calls:
    def __init__(self, app):
        self.app = app
        self.now = None             # the Call that goes on
        self.over = {}              # (account's number, call's number): the Call, of those that ended
        self.sounds = callsounds.Sounds()
        self.awake = awake.Awake(app)

    # ----- in words -----
    def who(self, call):
        """The other person; but not while a passcode keeps others from
        what is yours."""
        return "Somebody" if self.app.closed_to_others() else call.account.model.user(call.user_id)

    def title(self, call):
        """What the window of the call is called."""
        who = self.who(call)
        if call.state == "ringing":
            words = who + " is calling you"
            if not call.account.shown() and not self.app.closed_to_others():
                words += ", for " + call.account.name()
            return words
        return ("Calling " if call.outgoing and call.state in ("calling", "rings") else "Call with ") + who

    def state_words(self, call):
        return {
            "ringing": "It is a video call. Answer leaves your camera off." if call.video else "",
            "calling": "Waiting for their Telegram.", "rings": "It rings there.", "connecting": "Connecting.",
            "talking": wording.big(wording.duration_words(call.seconds())) + ".",
            "trouble": "The connection is gone. Trying to get it back."}[call.state]

    def row_words(self, call):
        """The row for it in the window with the chats."""
        return self.title(call) + (", your microphone is off" if call.muted else "")

    @staticmethod
    def mute_words(call):
        return "Unmute" if call.muted else "Mute"

    @staticmethod
    def end_words(call):
        return "Decline" if call.state == "ringing" else "Hang up"

    @staticmethod
    def what(_call):
        return "call"

    def all_words(self, call):
        """Everything about it, for who asks."""
        words = [self.title(call), self.state_words(call)]
        if call.state != "ringing":
            words.append("Your microphone is %s" % ("off" if call.muted else "on"))
            if call.shows:
                words.append("Your camera is on")
        if call.their_muted:
            words.append("The microphone of %s is off" % self.who(call))
        if call.they_show:
            words.append("The camera of %s is on" % self.who(call))
        return wording.sentences(words).rstrip(".") + "."

    # ----- what you do -----
    @staticmethod
    def lacking(what="Calls"):
        """What this computer lacks for calls, in words, or nothing."""
        lacks = engine().missing()
        return "%s need parts of GStreamer that this computer does not have: %s." % (
            what, ", ".join(lacks)) if lacks else ""

    def call(self, account, user_id, video=False):
        """You call somebody. video: with your camera on."""
        if self.now is not None:
            self.show()
            self.app.tell("You are in a call already.")
            return
        lacks = self.lacking()
        if lacks:
            self.app.tell(lacks)
            return
        if video and not self.may_show():
            return
        call = self.now = Call(account, user_id, True, video=video)
        call.shows = video
        self.begin()

        def answer(result):
            if result.get("@type") == "error":
                self.failed(call, result)
                return
            call.number = result["id"]
            if call is not self.now:            # you thought better of it meanwhile
                self.keep(call)
                self.drop(call)
        account.client.request({"@type": "createCall", "user_id": user_id, "protocol": PROTOCOL, "is_video": video},
                               answer)

    def answer(self, shows=False):
        """You take the call that rings here, and leave a voice chat. shows:
        with your camera on."""
        call = self.now
        call.shows = shows and self.may_show()
        self.sounds.stop()
        self.app.voice.stop()
        self.becomes("connecting")
        call.account.client.request({"@type": "acceptCall", "call_id": call.number, "protocol": PROTOCOL}, lambda r: (
            r.get("@type") == "error" and self.failed(call, r)))

    def hang_up(self):
        """You end it, or don't take it."""
        call = self.now
        talked = bool(call.since)
        self.drop(call)
        self.end(self.length_words(call) if talked else "", "ended" if call.outgoing or talked else "")

    def mute(self):
        """Your microphone off, or on again."""
        call = self.now
        call.muted = not call.muted
        if call.engine is not None:
            call.engine.mute(call.muted)
        self.changed()
        self.app.tell("Microphone off." if call.muted else "Microphone on.")

    def may_show(self):
        """Whether this computer can send a picture; if not, that is said."""
        if engine().sees():
            return True
        self.app.tell("Pictures need parts of GStreamer that this computer does not have.")
        return False

    def show_camera(self):
        """Your camera on, or off again."""
        call = self.now
        if not call.shows and not self.may_show():
            return
        call.shows = not call.shows
        if call.engine is not None:
            call.engine.show(call.shows)
        self.changed()
        self.app.tell("Camera on." if call.shows else "Camera off.")

    def use(self, what, name):
        """Another "microphone", "speaker" or "camera", from now on."""
        if self.now is not None and self.now.engine is not None:
            self.now.engine.use(what, name)

    # ----- from Telegram -----
    def update(self, account, told):
        """Something has become of a call."""
        state = told.get("state") or {}
        kind, number, now = state.get("@type", ""), told["id"], self.now
        done = self.over.get((account.number, number))
        if done is not None:
            if state.get("need_rating"):
                self.rate(done)
        elif now is not None and now.account is account and (
                now.number == number or not now.number and told.get("is_outgoing") and now.user_id == told["user_id"]):
            now.number = number
            self.became(now, kind, state)
        elif kind == "callStatePending" and not told.get("is_outgoing"):
            self.they_call(Call(account, told["user_id"], False, number, bool(told.get("is_video"))))

    def they_call(self, call):
        account = call.account
        if self.now is not None:
            self.keep(call)
            self.drop(call)
            account.tell("%s called you while you were in a call." % self.who(call))
            return
        if not account.wanted():
            return
        lacks = self.lacking()
        if lacks:
            self.keep(call)
            account.tell("%s is calling you on Telegram. %s" % (self.who(call), lacks))
            return
        self.now = call
        self.begin()

    def became(self, call, kind, state):
        if kind == "callStatePending":
            if call.outgoing and state.get("is_received") and call.state == "calling":
                self.becomes("rings")
                self.sounds.play("calling", again=True)
        elif kind == "callStateExchangingKeys":
            self.sounds.stop()
            self.becomes("connecting")
        elif kind == "callStateReady" and call.engine is None:
            self.sounds.stop()
            self.connect(call, state)
        elif kind == "callStateDiscarded":
            self.ended_there(call, (state.get("reason") or {}).get("@type", ""))
            if state.get("need_rating"):
                self.rate(call)
        elif kind == "callStateError":
            self.failed(call, state.get("error") or {})

    def connect(self, call, state):
        """Both programs may talk with each other now."""
        try:
            settings = json.loads(state.get("custom_parameters") or "{}")
        except ValueError:
            settings = {}
        mine = self.app.settings
        call.emoji = state.get("emojis") or []

        def send(data):
            call.account.client.request({"@type": "sendCallSignalingData", "call_id": call.number,
                                         "data": base64.b64encode(data).decode()}, lambda _r: None)
        self.becomes("connecting")
        try:
            call.engine = engine().Engine(
                base64.b64decode(state.get("encryption_key") or ""), call.outgoing, send,
                lambda what, value: self.heard(call, what, value), servers=state.get("servers") or [],
                p2p=bool(state.get("allow_p2p")), settings=settings if isinstance(settings, dict) else {},
                microphone=mine["microphone"], speaker=mine["speaker"], clean=mine["clean_sound"],
                camera=mine["camera"])
            call.engine.start()
        except (GLib.Error, ValueError, TypeError, AttributeError) as e:
            self.drop(call, lost=True)
            self.end("The sound of the call could not start: %s." % str(e).rstrip("."))
            return
        self.awake.on(call.window or self.app.window, "You are in a call")
        call.engine.mute(call.muted)
        if call.shows:
            call.engine.show(True)
        early, call.early = call.early, []
        for data in early:
            call.engine.take(data)

    def signal(self, account, number, data):
        """What the program at the other side says to ours."""
        call = self.now
        if call is None or call.account is not account or call.number != number:
            return
        data = base64.b64decode(data)
        if call.engine is None:
            call.early.append(data)
        else:
            call.engine.take(data)

    def heard(self, call, what, value):
        """What the sound says."""
        if call is not self.now:
            return
        if what == "sound":
            self.app.tell(value)
        elif what == "picture":
            if call.window is not None and call.they_show:
                call.window.picture(value)
        elif what == "no camera":
            call.shows = False
            self.changed()
            self.app.tell(value)
        elif what == "their camera":
            call.they_show = value
            self.changed()
            self.app.tell("The camera of %s is %s." % (self.who(call), "on" if value else "off"))
        elif what == "muted" and value != call.their_muted:
            call.their_muted = value
            self.changed()
            self.app.tell("The microphone of %s is %s." % (self.who(call), "off" if value else "on"))
        elif what == "state" and value == "connected":
            first = not call.since
            call.since = call.since or time.monotonic()
            self.becomes("talking")
            if first:
                self.sounds.play("connected")
                if call.shows:
                    self.app.tell("Your camera is on.")
            else:
                self.app.tell("The connection is back.")
        elif what == "state" and value == "trouble" and call.since:
            self.becomes("trouble")
            self.app.tell("The connection is gone. Trying to get it back.")
        elif what == "state" and value == "wrong":
            self.drop(call, lost=True)
            self.end("The call was ended, so that nobody can listen: who answered was not the Telegram of %s." %
                     self.who(call))
        elif what == "state" and value == "lost":
            who = self.who(call)
            self.drop(call, lost=True)
            self.end("The connection to %s was lost. %s" % (who, self.length_words(call)) if call.since else
                     "The call with %s could not be connected." % who)

    # ----- the beginning and the end -----
    def begin(self):
        """A call has come, or you call: what plays stops for it."""
        call, alone = self.now, quiet.quiet()
        notices.test_log("CALL", self.title(call))
        if self.app.window is not None:
            self.app.window.make_quiet()
        if call.state == "ringing" and alone:
            self.changed()              # not to be disturbed: only the window with the chats shows it
            return
        if call.state == "ringing" and self.app.settings["ring"]:
            self.sounds.play("ring", again=True)
        self.show()
        self.changed()

        def look():
            """Some desktops let no window come in front by itself."""
            if call is self.now and call.state == "ringing" and not call.window.is_active():
                notices.speak(self.title(call) + " on Telegram.")
            return False
        if call.state == "ringing":
            GLib.timeout_add(IN_FRONT_AFTER, look)

    def becomes(self, state):
        if self.now.state != state:
            self.now.state = state
            notices.test_log("CALL", state)
        self.changed()

    def changed(self):
        """Its window, and the row for it in the window with the chats."""
        if self.now is not None and self.now.window is not None:
            self.now.window.update()
        if self.app.window is not None:
            self.app.window.call_changed()

    def show(self):
        """The window of the call, in front."""
        call = self.now
        if call.window is None:
            from .callwindow import CallWindow
            call.window = CallWindow(self, call)
        call.window.come()

    def drop(self, call, lost=False):
        """Telegram is told that it is over."""
        if call.number:
            call.account.client.request({
                "@type": "discardCall", "call_id": call.number, "is_disconnected": lost, "invite_link": "",
                "duration": call.seconds(), "is_video": call.video, "connection_id": "0"}, lambda _r: None)

    def keep(self, call):
        """It is over: what Telegram still says of it is not for the next."""
        if call.number:
            self.over[call.account.number, call.number] = call

    def end(self, words="", sound="ended"):
        """The call is over; words: how, said when the keyboard is back
        where it was."""
        call, self.now = self.now, None
        call.length, call.words = call.seconds(), words
        call.here = any(w is not None and w.is_active() for w in (self.app.window, call.window))
        self.keep(call)
        notices.test_log("CALL", "over")
        self.awake.off()
        if call.engine is not None:
            call.engine.stop()
        if sound:
            self.sounds.play(sound)
        else:
            self.sounds.stop()
        if call.window is not None:
            call.window.destroy()
        self.changed()
        GLib.timeout_add(TELL_AFTER, self.say_end, call)

    @staticmethod
    def say_end(call):
        words, call.words = call.words, ""
        if words:
            call.account.tell(words)
        return False

    @staticmethod
    def length_words(call):
        return "The call took %s." % wording.duration_words(call.length or call.seconds())

    def ended_there(self, call, reason):
        """Not by you, here."""
        who, kind = self.who(call), reason[len("callDiscardReason"):]
        if kind == "UpgradeToGroupCall":
            self.end("%s made a group call of it. Sona Telegram can't take part in those yet." % who)
        elif call.since:
            self.end(("The connection to %s was lost. " % who if kind == "Disconnected" else "%s hung up. " % who) +
                     self.length_words(call))
        elif call.outgoing:
            self.end({"Declined": "%s does not take the call now." % who, "Missed": "%s did not answer." % who}.get(
                kind, "The call has ended."), "busy" if kind == "Declined" else "ended")
        elif call.state != "ringing":
            self.end("The call has ended before it was connected.")
        else:
            # Of a missed one a message comes, which is told like others.
            self.end({"Missed": ""}.get(kind, "You %s the call on another device." % (
                "declined" if kind == "Declined" else "took")), "")

    def failed(self, call, error):
        """Telegram says that there can't be a call."""
        if call is not self.now:
            return
        who, message = self.who(call), error.get("message") or ""
        if error.get("code") == NO_ANSWER:
            words = {"rings": "%s did not answer.", "calling": "The Telegram of %s can't be reached now."}.get(
                call.state, "The call with %s could not be connected.") % who
        elif "USER_PRIVACY_RESTRICTED" in message:
            words = "%s does not want to be called: that is what their privacy settings say." % who
        elif "PARTICIPANT_VERSION_OUTDATED" in message:
            words = "The Telegram of %s is too old for calls." % who
        elif "PROTOCOL" in message:
            words = "The Telegram of %s has other calls than this one, like the ones in a web browser." % who
        else:
            words = "The call did not work. " + wording.error_words(error)
        self.end(words)

    def rate(self, call):
        """Now and then Telegram wants to know how a call was. That is no
        reason to take you out of another program."""
        if call.length and call.here and self.app.window is not None:
            GLib.idle_add(self.app.window.rate_call, call)

    def account_gone(self, account):
        """It is logged out: with it goes its call."""
        if self.now is not None and self.now.account is account:
            self.end()
        self.over = {key: call for key, call in self.over.items() if call.account is not account}

    def stop(self):
        """The program ends. Whether there was a call."""
        if self.now is None:
            return False
        self.drop(self.now)
        self.end(sound="")
        return True
