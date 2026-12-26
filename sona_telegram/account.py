# Sona Telegram: one account that is logged in here: what Telegram says to
# it, and what follows from that: notices of new messages, being online,
# the lists of its chats. app.py has all of them; the window shows one.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import os
import time

from gi.repository import GLib

from . import __version__, calls, config, td, wording
from .model import ARCHIVE, MAIN, Model, list_of

READY = "authorizationStateReady"
LOGIN = ("authorizationStateWaitPhoneNumber", "authorizationStateWaitCode", "authorizationStateWaitPassword")
OLD = 120               # a new message older than this many seconds was missed, not just sent
MISSED_AFTER = 2500     # milliseconds after the last missed message, how many there are is said
AGAIN_AFTER = 8         # seconds after an error, the list of chats is asked for again


class Account:
    def __init__(self, app, number):
        self.app = app
        self.number = number
        self.model = Model()
        self.client = None
        self.positions = config.Positions(config.positions_path(number))
        self.adding = False         # its login page is open for the first time
        self.before = None          # ... and this one was shown before
        self.leaving = False        # not wanted any more: it goes
        self.logging_out = False    # by you, here
        self.is_closed = False      # TDLib said goodbye to it
        self.last_name = ""         # its name, also when TDLib has forgotten it
        self.forget()

    def forget(self):
        """What is only true while it is logged in."""
        self.away = {}              # (chat, number): a message that was missed, whether to speak
        self.away_timer = 0
        self.topics_asked = {}      # group: messages that wait for the settings of its topics
        self.loaded = set()         # the lists of chats that are asked for
        self.online = False

    # ----- starting -----
    def start(self, library):
        for sub in ("database", "files"):
            config.private_dir(os.path.join(config.account_dir(self.number), sub))
        self.is_closed = False
        self.client = self.client or td.Client(library, self.on_update)
        self.client.start()

    def parameters(self):
        data = config.account_dir(self.number)
        return {
            "@type": "setTdlibParameters",
            "use_test_dc": bool(os.environ.get("SONA_TELEGRAM_TEST_DC")),
            "database_directory": os.path.join(data, "database"),
            "files_directory": os.path.join(data, "files"),
            "database_encryption_key": "",
            "use_file_database": True,
            "use_chat_info_database": True,
            "use_message_database": True,
            "use_secret_chats": True,
            "api_id": self.app.api["api_id"],
            "api_hash": self.app.api["api_hash"],
            "system_language_code": (os.environ.get("LANG") or "en").split("_")[0].split(".")[0] or "en",
            "device_model": config.system_name(),
            "system_version": os.uname().sysname + " " + os.uname().release,
            "application_version": __version__,
        }

    def ready(self):
        return (self.model.auth or {}).get("@type") == READY

    def shown(self):
        """Whether the window shows this one (or would, if it were open)."""
        return self.app.account is self

    def window(self):
        """The window, when it shows this account."""
        return self.app.window if self.shown() else None

    # ----- Telegram's updates -----
    def on_update(self, update):
        kind, name = update.get("@type"), self.model.my_name()
        if kind == "updateAuthorizationState" and self.has_name():
            self.last_name = name
        elif kind == "updateCall":
            self.app.calls.update(self, update["call"])
        elif kind == "updateNewCallSignalingData":
            self.app.calls.signal(self, update["call_id"], update["data"])
        elif kind == "updateGroupCall":
            self.app.voice.update(self, update["group_call"])
        elif kind == "updateGroupCallParticipant":
            self.app.voice.person(self, update["group_call_id"], update["participant"])
        elif kind == "updateNewGroupCallMessage":
            self.app.voice.message(self, update["group_call_id"], update["message"])
        elif kind == "updateGroupCallMessageSendFailed":
            self.app.voice.not_sent(self, update["group_call_id"], update["message_id"], update["error"])
        events = self.model.apply(update)
        for event in events:
            if event[0] == "auth":
                self.auth_changed(event[1])
            elif event[0] == "new":
                self.new_message(event[1])
            elif event[0] == "story_new":
                self.new_story(event[1])
            elif event[0] == "scheduled":
                self.want_scheduled(event[1])
            elif event[0] == "service":
                self.service_notice(event[1])
            elif event[0] == "failed" and self.app.window is not None and not self.shown():
                # (Of the one that it shows, the window says it.)
                self.tell("Your message in %s was not sent. %s" % (self.model.chat(event[1]),
                                                                   wording.error_words(event[4])))
        if self.app.settings["asked_to_join"] and kind in ("updateSupergroup", "updateBasicGroup", "updateNewChat"):
            for chat_id in {event[1] for event in events}:
                self.look_let_in(chat_id)
        if self.window() is not None:
            self.window().events(events)
        if len(self.app.accounts) > 1 and (any(e[0] == "unread" for e in events) or self.model.my_name() != name):
            self.app.names_changed()

    def auth_changed(self, state):
        kind = state.get("@type", "")
        if kind == "authorizationStateWaitTdlibParameters":
            def answer(result):
                if result.get("@type") == "error" and self.window():
                    self.window().wait(wording.error_words(result), speak=True)
                elif self.adding:
                    self.same_way()
            self.client.request(self.parameters(), answer)
        elif kind == READY:
            self.loaded = set()
            self.load_list(MAIN)
            self.load_list(ARCHIVE)
            self.load_stories()
            self.app.logged_in(self)
        elif kind in LOGIN:
            self.app.not_logged_in(self)
        elif kind == "authorizationStateClosed":
            if self.away_timer:
                GLib.source_remove(self.away_timer)
            self.forget()
            for part in self.app.talks:
                part.account_gone(self)
            self.app.closed(self)

    def same_way(self):
        """One more account goes to Telegram the way that the one before it
        does: where Telegram is blocked, through its proxy."""
        def got(result):
            for one in result.get("proxies") or []:
                if one.get("is_enabled"):
                    self.client.request({"@type": "addProxy", "proxy": one["proxy"], "enable": True,
                                         "comment": one.get("comment", "")})
        self.before.client.request({"@type": "getProxies"}, got)

    def load_list(self, key):
        """A list of chats, a hundred at a time, until all are there."""
        if key in self.loaded:
            return
        self.loaded.add(key)
        query = {"@type": "loadChats", "chat_list": list_of(key), "limit": 100}

        def answer(result):
            if key == MAIN and self.model.me and "me" not in self.loaded:
                # Saved Messages: to forward to, also before its first use.
                self.loaded.add("me")
                self.client.request({"@type": "createPrivateChat", "user_id": self.model.me, "force": False},
                                    lambda _r: None)
                self.client.request({"@type": "getContacts"}, self.model.keep_contacts)
            if key not in self.loaded:
                return                      # logged out meanwhile
            if result.get("@type") == "ok":
                GLib.timeout_add(300, more)
            elif result.get("code") != 404:
                # Not the end, which is 404: no internet, or too much at once.
                GLib.timeout_add_seconds(AGAIN_AFTER, more)

        def more():
            if key in self.loaded:
                self.client.request(query, answer)
            return False
        more()

    def load_stories(self, *lists):
        """Who has stories now, a few at a time, until all are there; then
        the hidden ones."""
        which, *more = lists or ("storyListMain", "storyListArchive")
        self.loaded.add(which)

        def answer(result):
            if which not in self.loaded:
                return                      # logged out meanwhile
            if result.get("@type") == "ok":
                GLib.timeout_add(300, again)
            elif result.get("code") != 404:
                GLib.timeout_add_seconds(AGAIN_AFTER, again)    # as with the chats
            elif more:
                self.load_stories(*more)

        def again():
            if which in self.loaded:
                self.load_stories(which, *more)
            return False
        self.client.request({"@type": "loadActiveStories", "story_list": {"@type": which}}, answer)

    def tell_online(self, on):
        """Whether others see you online."""
        if on != self.online and self.ready():
            self.online = on
            self.client.request({"@type": "setOption", "name": "online", "value": {
                "@type": "optionValueBoolean", "value": on}})

    # ----- its name -----
    def has_name(self):
        return self.model.me in self.model.users

    def name(self):
        """The name of whose account it is. When two have the same name,
        the phone number comes with it."""
        name = self.model.my_name() if self.has_name() else self.last_name or "The other account"
        if any(a is not self and a.ready() and a.model.my_name() == name for a in self.app.accounts):
            phone = (self.model.users.get(self.model.me) or {}).get("phone_number")
            if phone:
                name += ", " + wording.phone_words(phone, self.app.library.execute)
        return name

    def words(self):
        """Its name, and how many of its chats have new messages."""
        unread = self.model.unread.get(MAIN, 0)
        return self.name() + (", " + wording.plural(unread, "unread chat") if unread else "")

    # ----- notices -----
    def tell(self, text):
        """Says something, and of which account it is when that is not the
        one you look at (and nobody else may be listening)."""
        if not self.shown() and len(self.app.accounts) > 1 and not self.app.closed_to_others():
            text = "For %s. %s" % (self.name(), text)
        self.app.tell(text)

    def new_message(self, m):
        settings, old = self.app.settings, m.get("date", 0) < time.time() - OLD
        if m.get("is_outgoing"):
            if not old and self.model.from_schedule(m):
                self.scheduled_went(m)
            return
        missed = wording.missed_call(m)
        if (m.get("content") or {}).get("@type") == "messageCall" and not missed:
            return                  # you were there: nothing new
        if not old and self.window() is not None and self.window().reading(m):
            self.window().message_arrived(m)
            return
        if not self.model.topic_known(m):
            self.want_topics(m)
            return
        sound, speak = self.model.notice(m, settings["speak"])
        if missed:                  # it rang, also if the chat is muted
            sound, speak = not self.model.is_read(m), settings["speak"] != "off"
        if not sound or not self.wanted():
            return
        talking = self.app.calls.now is not None
        if old or talking or self.model.connection == "connectionStateUpdating":
            # While you talk with somebody, only the sound: how many there
            # are is said after it.
            if talking and not old and self.app.one_more_notice():
                self.app.sound()
            self.away[m["chat_id"], m["id"]] = speak
            self.missed_soon()
            return
        if not self.app.one_more_notice():
            return
        self.app.sound()
        if not speak:
            return
        # Locked: that there is one, not what it says.
        words = "A new message on Telegram." if self.app.closed_to_others() else self.model.notice_words(m)
        if missed:                  # when its window has gone, and the keyboard is back where it was
            GLib.timeout_add(calls.TELL_AFTER, lambda: self.tell(words) and False)
        else:
            self.tell(words)

    def wanted(self):
        """Whether you want notices of this account: of the others than the
        one you look at only when you did not switch that off."""
        return self.shown() or self.app.settings["all_accounts"]

    def new_story(self, chat_id):
        """Somebody posted a story, and you want to hear of theirs."""
        if not self.model.tells_stories(chat_id) or not self.wanted():
            return
        self.app.sound()
        if self.app.settings["speak"] != "off":
            self.tell("There is a new story on Telegram." if self.app.closed_to_others()
                      else "%s has a new story." % self.model.chat(chat_id))

    def missed_soon(self):
        """What came while the computer was off, or had no internet, is
        only counted. That is said a moment after the last of them: those
        of groups come after the others."""
        if self.away_timer:
            GLib.source_remove(self.away_timer)
        self.away_timer = GLib.timeout_add(MISSED_AFTER, self.say_missed)

    def say_missed(self):
        if self.model.connection != "connectionStateReady" or self.app.calls.now is not None:
            return True             # still catching up, or in a call
        self.away_timer = 0
        away, self.away = self.away, {}
        # Not what you read on another device meanwhile.
        left = [(chat_id, speak) for (chat_id, number), speak in away.items()
                if not self.model.is_read({"chat_id": chat_id, "id": number})]
        if left:
            self.app.sound()
        said = [chat_id for chat_id, speak in left if speak]
        if said:
            self.tell("%s on Telegram, in %s." % (wording.plural(len(said), "new message"),
                                                  wording.plural(len(set(said)), "chat")))
        return False

    def want_topics(self, m):
        """A message in a topic whose settings are not known: whether it is
        muted. They are asked for once, for all topics of the group, and
        the messages wait."""
        chat_id, topic_id = m["chat_id"], m["topic_id"]["forum_topic_id"]
        waiting = self.topics_asked.get(chat_id)
        if waiting is not None:
            waiting.append(m)
            return
        self.topics_asked[chat_id] = [m]

        def go_on():
            for one in self.topics_asked.pop(chat_id, []):
                number = one["topic_id"]["forum_topic_id"]
                # One that Telegram said nothing about is like the group.
                self.model.topics.setdefault(chat_id, {}).setdefault(number, {}).setdefault(
                    "notification_settings", {})
                self.new_message(one)

        def one_topic(result):
            if result.get("@type") == "forumTopic":
                self.model.keep_topic(chat_id, result)
            go_on()

        def topics(result):
            for topic in result.get("topics") or []:
                self.model.keep_topic(chat_id, topic)
            if result.get("@type") == "error" or self.model.topic_known(m):
                go_on()
            else:
                self.client.request({"@type": "getForumTopic", "chat_id": chat_id, "forum_topic_id": topic_id},
                                    one_topic)
        self.client.request({"@type": "getForumTopics", "chat_id": chat_id, "query": "", "offset_date": 0,
                             "offset_message_id": 0, "offset_forum_topic_id": 0, "limit": 100}, topics)

    # ----- messages for later -----
    def want_scheduled(self, chat_id):
        """What is planned in a chat, to tell you when it went out."""
        self.client.request({"@type": "getChatScheduledMessages", "chat_id": chat_id},
                            lambda result: self.model.keep_scheduled(chat_id, result.get("messages") or []))

    def scheduled_went(self, m):
        """A reminder; or a message of yours went out when it should."""
        chat_id = m["chat_id"]
        mine = self.model.user_of(chat_id) == self.model.me
        if self.model.is_muted(chat_id) or not self.wanted() or (
                not mine and self.model.options.get("disable_sent_scheduled_message_notifications")):
            return
        self.app.sound()
        if self.app.settings["speak"] != "off":
            self.tell(("A reminder on Telegram." if mine else "Your scheduled message on Telegram was sent.")
                      if self.app.closed_to_others() else self.model.sent_words(m))

    # ----- groups that have to let you in -----
    def asked_to_join(self, chat_id, name):
        """The admins of a group decide whether you come in. Telegram does
        not say when they did, so it is remembered what you asked for."""
        asked = self.app.settings["asked_to_join"]
        self.app.settings["asked_to_join"] = asked[-20:] + [[chat_id, name, int(time.time()), self.number]]

    def look_let_in(self, chat_id):
        group = self.model.group_of(chat_id)
        if not group or self.model.outside(chat_id):
            return
        asked = self.app.settings["asked_to_join"]
        for one in asked:
            number, name, when, *whose = one
            if (whose or [1])[0] != self.number:
                continue            # (before there were several, it was the first one)
            # In since then, and not in another one of the same name. (The
            # clocks of Telegram and of this computer may differ.)
            if (number == chat_id if number else name == self.model.chat(chat_id)) and \
                    group.get("date", when) > when - 600:
                self.app.settings["asked_to_join"] = [x for x in asked if x != one]
                self.app.sound()
                self.tell("You were let in to %s." % self.model.chat(chat_id))
                return

    # ----- what Telegram itself has to say -----
    def service_notice(self, u):
        """Something that Telegram wants every program to show you."""
        words, window = wording.content_words(u.get("content"), self.model), self.window()
        shown = window is not None and window.get_visible() and not window.locked
        if not shown or not window.is_active():
            self.tell("Telegram says: " + words)
        if shown:
            GLib.idle_add(window.service_notice, words, u.get("type", "").startswith("AUTH_KEY_DROP_"))

    # ----- the end -----
    def log_out(self):
        self.logging_out = True
        self.client.request({"@type": "logOut"})

    def destroy(self):
        """Its data here goes, without asking Telegram."""
        self.logging_out = True
        self.client.request({"@type": "destroy"})
