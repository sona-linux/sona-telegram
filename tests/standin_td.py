#!/usr/bin/env python3
"""A stand-in for TDLib, so Sona Telegram can be tested with no network
and no Telegram account.

    python3 tests/standin_td.py        (Sona Telegram starts it itself when
                                        SONA_TELEGRAM_TD_STANDIN names it)

It reads TDLib's JSON requests on standard input, one per line, and
writes made-up answers and updates on standard output, the way TDLib's
td_json_client would. Its world is in standin_world.py; what it answers
is in standin_chats.py, standin_messages.py, standin_people.py,
standin_stories.py, standin_calls.py, standin_voice.py and
standin_account.py: a method do_REQUEST for each request that needs more
than "ok".

Every request is checked against Telegram's own list of them (tl.py):
one that does not exist, a wrong or missing field, or one that nobody
taught the stand-in, is a problem. So is an answer of the stand-in itself
that the real TDLib could not give. The tests ask for the problems.

  STANDIN_LOG=FILE       every request it got is written there, one per line
  STANDIN_PROBLEMS=FILE  the problems, one per line
  STANDIN_INJECT=FILE    lines of JSON put in this file later are sent on as
                         updates; or they are for the stand-in itself: a new
                         message arrives (standinNewMessage), the next request
                         of a kind goes wrong (standinFail), what may be done
                         with a message (standinCan), a part of its world is
                         another (standinSet), or it takes its time with a
                         kind of request until it is told to go on
                         (standinHold), or gives this answer to the next one
                         of a kind (standinAnswer), the time of a scheduled
                         message has come (standinGoesOut), somebody reacts
                         to a message or votes in a poll (standinNews),
                         somebody posts a story (standinStory), calls you
                         (standinCall) or does something in a voice chat
                         (standinVoice), or you log this computer out from
                         another one (standinLogOut)

Sona Telegram starts one of these for each account. The one whose folder
is accounts/2 is another person, Sam Work, with other chats; its requests
have "@account": 2 in the log, and the lines that are for it have that too.

Nothing here ever connects anywhere.
"""

import copy
import json
import os
import re
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import standin_world as world  # noqa: E402
import tl  # noqa: E402
from standin_account import Account  # noqa: E402
from standin_calls import Calls  # noqa: E402
from standin_chats import Chats  # noqa: E402
from standin_messages import Messages  # noqa: E402
from standin_people import People  # noqa: E402
from standin_stories import Stories  # noqa: E402
from standin_voice import VoiceChats  # noqa: E402
from standin_world import API_ID, CODE, ME, PASSWORD, PHONE, RECOVERY  # noqa: E402

READY = "authorizationStateReady"
SCHEMA = tl.read()
# What may be asked before you are logged in.
BEFORE = ("getOption", "setTdlibParameters", "logOut", "close", "destroy", "setOption", "addProxy")


class TdError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Standin(Chats, Messages, People, Stories, Calls, VoiceChats, Account):
    def __init__(self, out):
        self.out = out
        self.lock = threading.Lock()
        self.state = "authorizationStateWaitTdlibParameters"
        self.db_dir = self.files_dir = ""
        self.problems = []
        self.later = []         # updates that follow the answer
        self.failing = {}       # request: the errors that the next ones of it get
        self.can = {}           # message: what may be done with it, unlike the others
        self.held = {}          # request: those of it that wait for their answers
        self.answers = {}       # request: what the next ones of it get
        self.next_id = world.M(900)
        self.number, self.phone = 1, PHONE      # which of your accounts this is
        self.premium = False
        self.users = world.users()
        self.start_chats()
        self.start_messages()
        self.start_people()
        self.start_stories()
        self.start_calls()
        self.start_voice()
        self.start_account()

    # ----- saying things -----
    def problem(self, words):
        self.problems.append(words)
        path = os.environ.get("STANDIN_PROBLEMS")
        if path:
            with open(path, "a", encoding="utf-8") as f:
                f.write(words + "\n")

    def say(self, obj, extra=None):
        obj = SCHEMA.complete(copy.deepcopy(obj))
        for words in SCHEMA.answer_problems(obj):
            self.problem("the stand-in's answer: " + words)
        if extra is not None:
            obj["@extra"] = extra
        self.out(obj)

    def send(self, update, **fields):
        """An update, now: before the answer to what is being asked."""
        self.say(dict({"@type": update}, **fields))

    def after(self, update, **fields):
        """An update that comes after the answer."""
        self.later.append(copy.deepcopy(dict({"@type": update}, **fields)))

    @staticmethod
    def error(code, message):
        return TdError(code, message)

    # ----- requests -----
    def handle(self, q):
        with self.lock:
            if q.get("@type") in self.held:
                self.held[q["@type"]].append(q)
            else:
                self.answer(q)

    def answer(self, q):
        kind, extra = q.get("@type"), q.get("@extra")
        log = os.environ.get("STANDIN_LOG")
        if log:
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps(q if self.number == 1 else dict(q, **{"@account": self.number})) + "\n")
        for words in SCHEMA.request_problems(q):
            self.problem("a request: " + words)
        handler = getattr(self, "do_" + str(kind), None)
        self.later = []
        try:
            if self.state != READY and kind not in BEFORE and "uthentication" not in kind:
                raise TdError(401, "Unauthorized")
            if self.failing.get(kind):
                raise TdError(*self.failing[kind].pop(0))
            if self.answers.get(kind):
                result = self.answers[kind].pop(0)
            elif handler is not None:
                result = handler(q)
            elif SCHEMA.functions.get(kind, ({}, ""))[1] == "Ok":
                result = None
            else:
                self.problem("the stand-in does not know the request %s" % kind)
                raise TdError(400, "The stand-in does not know " + str(kind))
        except TdError as e:
            self.say({"@type": "error", "code": e.code, "message": str(e)}, extra)
        else:
            if result is not world.LATER:
                self.say(result or {"@type": "ok"}, extra)
        for update in self.later:
            self.say(update)
        self.later = []

    # ----- logging in -----
    def auth(self, state, **fields):
        self.state = state
        self.after("updateAuthorizationState", authorization_state=dict({"@type": state}, **fields))

    def marker(self):
        """Its file says that somebody is logged in."""
        return os.path.join(self.db_dir, "standin-logged-in") if self.db_dir else ""

    def do_getOption(self, q):
        if self.state == "authorizationStateWaitTdlibParameters":
            self.auth(self.state)
        if q["name"] == "unix_time":
            return {"@type": "optionValueInteger", "value": int(time.time())}
        return {"@type": "optionValueString", "value": "standin"}

    def do_setTdlibParameters(self, q):
        if q.get("api_id") != API_ID or len(q.get("api_hash", "")) != 32:
            raise TdError(400, "API_ID_INVALID")
        self.db_dir = q.get("database_directory", "")
        self.files_dir = q.get("files_directory", "") or self.db_dir
        found = re.search(r"/accounts/(\d+)/", self.db_dir)
        if found:
            self.somebody_else(int(found.group(1)))
        if self.marker() and os.path.exists(self.marker()):
            self.ready()
        else:
            self.auth("authorizationStateWaitPhoneNumber")

    def somebody_else(self, number):
        """Another account of yours: its name, its phone number, its chats."""
        self.number, self.phone = number, world.phone_of(number)
        self.users[ME].update(first_name="Sam", last_name={2: "Work"}.get(number, "Tester"), phone_number=self.phone,
                              usernames=None)
        self.other_chats()
        self.stories, self.active = {}, {}

    def do_setAuthenticationPhoneNumber(self, q):
        if "".join(ch for ch in q.get("phone_number", "") if ch.isdigit()) != self.phone:
            raise TdError(400, "PHONE_NUMBER_INVALID")
        self.auth("authorizationStateWaitCode", code_info={
            "@type": "authenticationCodeInfo", "phone_number": "+" + self.phone,
            "type": {"@type": "authenticationCodeTypeSms", "length": 5}, "timeout": 60})

    def do_resendAuthenticationCode(self, q):
        self.auth("authorizationStateWaitCode", code_info={
            "@type": "authenticationCodeInfo", "phone_number": "+" + self.phone,
            "type": {"@type": "authenticationCodeTypeCall", "length": 5}, "timeout": 60})

    def do_checkAuthenticationCode(self, q):
        if q.get("code") != CODE:
            raise TdError(400, "PHONE_CODE_INVALID")
        self.wait_password()

    def wait_password(self, pattern=""):
        self.auth("authorizationStateWaitPassword", password_hint="a fruit", has_recovery_email_address=True,
                  has_passport_data=False, recovery_email_address_pattern=pattern)

    def do_requestAuthenticationPasswordRecovery(self, q):
        self.wait_password("s***@example.com")

    def do_recoverAuthenticationPassword(self, q):
        if q.get("recovery_code") != RECOVERY:
            raise TdError(400, "CODE_INVALID")
        if self.marker():
            open(self.marker(), "w").close()
        self.ready()

    def do_checkAuthenticationPassword(self, q):
        if q.get("password") != PASSWORD:
            raise TdError(400, "PASSWORD_HASH_INVALID")
        if self.marker():
            open(self.marker(), "w").close()
        self.ready()

    def do_logOut(self, q):
        self.opened = set()
        if self.marker() and os.path.exists(self.marker()):
            os.remove(self.marker())
        self.auth("authorizationStateLoggingOut")
        self.auth("authorizationStateClosed")

    def do_close(self, q):
        self.auth("authorizationStateClosing")
        self.auth("authorizationStateClosed")

    def do_destroy(self, q):
        self.do_logOut(q)

    def ready(self):
        """Logged in: what TDLib says about the account by itself."""
        self.auth(READY)
        for name, value in (("my_id", str(ME)), ("message_text_length_max", "4096"),
                            ("message_reply_quote_length_max", "1024"), ("bio_length_max", "70")):
            self.after("updateOption", name=name, value={"@type": "optionValueInteger", "value": value})
        self.after("updateOption", name="is_premium", value={"@type": "optionValueBoolean", "value": self.premium})
        self.after("updateActiveEmojiReactions", emojis=list(world.REACTIONS))
        self.after("updateOption", name="animation_search_bot_username",
                   value={"@type": "optionValueString", "value": "gif"})
        self.after("updateConnectionState", state={"@type": "connectionStateReady"})
        self.ready_account()
        for user in self.users.values():
            self.after("updateUser", user=user)
        self.ready_chats()

    # ----- the test's own updates -----
    def inject(self, obj):
        """An update from the test: a new message arriving, or anything."""
        if obj.pop("@account", 1) != self.number:
            return
        with self.lock:
            self.later = []
            if obj.get("@type") == "standinNewMessage":
                content = obj.get("content") or world.plain(obj["text"])
                extra = dict({"date": int(time.time())}, **(obj.get("more") or {}))
                extra.update({k: obj[k] for k in ("topic_id", "reply_to") if obj.get(k)})
                self.arrived(world.msg(obj["id"], obj["chat_id"], obj.get("sender", world.ALICE), content, 0, **extra))
            elif obj.get("@type") == "standinFail":
                # The next request of this kind goes wrong.
                self.failing.setdefault(obj["kind"], []).append((obj.get("code", 400), obj["message"]))
            elif obj.get("@type") == "standinAnswer":
                self.answers.setdefault(obj["kind"], []).append(obj["answer"])
            elif obj.get("@type") == "standinHold":
                if obj["on"]:
                    self.held[obj["kind"]] = []
                for q in [] if obj["on"] else self.held.pop(obj["kind"], []):
                    self.answer(q)
            elif obj.get("@type") == "standinGoesOut":
                self.goes_out(obj["chat_id"], obj.get("id") or self.scheduled[obj["chat_id"]][-1]["id"])
            elif obj.get("@type") == "standinNews":
                self.has_news(self.find(obj["chat_id"], obj["id"]), obj["what"])
            elif obj.get("@type") == "standinCall":
                self.their_side(obj)
            elif obj.get("@type") == "standinVoice":
                self.voice_news(obj)
            elif obj.get("@type") == "standinStory":
                self.new_story(obj["story"])
            elif obj.get("@type") == "standinLogOut":
                self.do_logOut(obj)
            elif obj.get("@type") == "standinCan":
                self.can[obj["id"]] = obj["can"]
            elif obj.get("@type") == "standinSet":
                # A part of its world, changed without a word.
                if "key" in obj:
                    key = tuple(obj["key"]) if isinstance(obj["key"], list) else obj["key"]
                    getattr(self, obj["what"])[key] = obj["value"]
                else:
                    old = getattr(self, obj["what"])
                    setattr(self, obj["what"], set(obj["value"]) if isinstance(old, set) else obj["value"])
            else:
                if obj.get("@type") == "updateSupergroup":
                    self.supergroups[obj["supergroup"]["id"]] = obj["supergroup"]
                elif obj.get("@type") == "updateSecretChat":
                    self.secret_chats[obj["secret_chat"]["id"]] = obj["secret_chat"]["state"]["@type"]
                elif obj.get("@type") == "updateDeleteMessages":
                    self.messages[obj["chat_id"]] = [m for m in self.messages[obj["chat_id"]]
                                                     if m["id"] not in obj["message_ids"]]
                elif obj.get("@type") == "updateOption" and obj["name"] == "is_premium":
                    self.premium = obj["value"]["value"]
                self.say(obj)
            for update in self.later:
                self.say(update)
            self.later = []


def main():
    lock = threading.Lock()

    def out(obj):
        with lock:
            sys.stdout.write(json.dumps(obj) + "\n")
            sys.stdout.flush()
    s = Standin(out)
    inject = os.environ.get("STANDIN_INJECT")
    if inject:
        def lines_now():
            try:
                with open(inject, encoding="utf-8") as f:
                    return len(f.read().splitlines())
            except OSError:
                return 0
        start = lines_now()     # what was there before this start is old news
        taken = "%s.taken-%d" % (inject, os.getpid())       # how many lines it has dealt with

        def watch():
            seen = start
            while True:
                try:
                    with open(inject, encoding="utf-8") as f:
                        lines = f.read().splitlines()
                except OSError:
                    lines = []
                for line in lines[seen:]:
                    if line.strip():
                        try:
                            s.inject(json.loads(line))
                        except Exception as e:      # a mistake in the test; the next lines still count
                            s.problem("this line of the test makes no sense now: %s (%r)" % (line, e))
                if len(lines) > seen or not os.path.exists(taken):
                    seen = max(seen, len(lines))
                    with open(taken, "w") as f:
                        f.write(str(seen))
                time.sleep(0.05)
        threading.Thread(target=watch, daemon=True).start()
    for line in sys.stdin:
        line = line.strip()
        if line:
            s.handle(json.loads(line))


if __name__ == "__main__":
    main()
