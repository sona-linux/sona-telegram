# Sona Telegram: the program that runs while you are logged in.
#
#   sona-telegram               open the window (or bring it to the front)
#   sona-telegram ADDRESS       ... and follow a tg: or t.me address
#   sona-telegram --background  start without a window, for new message
#                               notices (the login entry does this). It
#                               stops at once if you never logged in.
#
# One copy runs at a time (org.sona.Telegram on the session bus); the
# second start only asks the first one to show its window. Closing the
# window keeps it running while you are logged in; Control+Q quits.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import glob
import os
import sys
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import __version__, config, links, notices, td, wording  # noqa: E402
from .audio import Player, Recorder  # noqa: E402
from .model import ARCHIVE, MAIN, Model, list_of  # noqa: E402

READY = "authorizationStateReady"
OLD = 120               # a new message older than this many seconds was missed, not just sent
MISSED_AFTER = 2500     # milliseconds after the last missed message, how many there are is said
AGAIN_AFTER = 8         # seconds after an error, the list of chats is asked for again
BURST = 4               # this many notices in BURST_SECONDS, then a count instead
BURST_SECONDS = 10


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=config.APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.client = None
        self.api = None
        self.fetching = False
        self.held = False
        self.quitting = False
        self.logging_out = False
        self.recent = []
        self.held_back = 0
        self.away = {}              # (chat, number): a message that was missed, whether to speak
        self.away_timer = 0
        self.topics_asked = {}      # group: messages that wait for the settings of its topics
        self.loaded = set()         # the lists of chats that are asked for
        self.online = False
        self.online_timer = 0

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.model = Model()
        self.settings = config.Settings()
        self.positions = config.Positions()
        self.downloads = config.Downloads()
        self.player = Player()
        self.recorder = Recorder()
        self.clean_cache()

    def do_command_line(self, line):
        args = line.get_arguments()[1:]
        if "--background" in args:
            if self.window is None:
                self.start_background()
        else:
            self.show_window()
            for address in args:
                if links.OURS.match(address):
                    self.window.open_link_address(address)
        return 0

    # ----- starting -----
    def has_session(self):
        folder = os.path.join(config.data_dir(), "database")
        return os.path.isdir(folder) and bool(os.listdir(folder))

    def start_background(self):
        if not self.has_session():
            return      # nothing to listen for: stop again
        self.api, _problem, _fetched = config.get_api()
        if not self.api:
            return
        self.hold_on()
        self.start_telegram()

    def show_window(self):
        from .window import Window, bring_forward
        made = self.window is None
        if made:
            self.window = Window(self)
        bring_forward(self.window)
        if self.client is None:
            self.check_api()
        elif made:
            # Running in the background until now: what it knows.
            self.window.fill()

    def check_api(self):
        if self.fetching:
            return
        self.api, problem = config.find_api()
        if not self.api and not os.path.exists(config.own_api_path()):
            # Sona's shared API ID, fetched away from the window's thread.
            self.fetching = True
            if self.window:
                self.window.wait("Getting Sona's Telegram API ID.")

            def fetch():
                api, why, fetched = config.get_api()
                GLib.idle_add(self.api_fetched, api, why, fetched)
            threading.Thread(target=fetch, daemon=True).start()
            return
        self.api_fetched(self.api, problem, False)

    def api_fetched(self, api, problem, fetched):
        self.fetching = False
        self.api = api
        if not self.api:
            if self.window:
                self.window.show_missing(problem, fetched)
            return
        if self.client is None:
            if self.window:
                self.window.wait("Starting Telegram.")
            self.start_telegram()
        elif self.window:
            self.window.show_auth(self.model.auth)

    def start_telegram(self):
        data = config.private_dir(config.data_dir())
        for sub in ("database", "files"):
            config.private_dir(os.path.join(data, sub))
        try:
            transport = td.transport()
        except OSError as e:
            words = "TDLib, Telegram's library, could not be loaded: %s" % e
            print("sona-telegram: " + words, file=sys.stderr)
            if self.window:
                self.window.wait(words, speak=True)
            return
        self.client = td.Client(transport, self.on_update,
                                dispatch=lambda f, *a: GLib.idle_add(f, *a))
        self.client.quiet_logs(verbose=bool(os.environ.get("SONA_TELEGRAM_DEBUG")))
        self.client.start()

    def parameters(self):
        data = config.data_dir()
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
            "api_id": self.api["api_id"],
            "api_hash": self.api["api_hash"],
            "system_language_code": (os.environ.get("LANG") or "en").split("_")[0].split(".")[0] or "en",
            "device_model": config.system_name(),
            "system_version": os.uname().sysname + " " + os.uname().release,
            "application_version": __version__,
        }

    def hold_on(self):
        if not self.held:
            self.held = True
            self.hold()

    def let_go(self):
        if self.held:
            self.held = False
            self.release()

    # ----- Telegram's updates -----
    def on_update(self, update):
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
        if self.settings["asked_to_join"] and update.get("@type") in (
                "updateSupergroup", "updateBasicGroup", "updateNewChat"):
            for chat_id in {event[1] for event in events}:
                self.look_let_in(chat_id)
        if self.window is not None:
            self.window.events(events)

    def auth_changed(self, state):
        kind = state.get("@type", "")
        if kind == "authorizationStateWaitTdlibParameters":
            def answer(result):
                if result.get("@type") == "error" and self.window:
                    self.window.wait(wording.error_words(result), speak=True)
            self.client.request(self.parameters(), answer)
        elif kind == READY:
            self.hold_on()
            self.loaded = set()
            self.load_list(MAIN)
            self.load_list(ARCHIVE)
            self.load_stories()
            self.check_online()
        elif kind in ("authorizationStateWaitPhoneNumber", "authorizationStateWaitCode",
                      "authorizationStateWaitPassword"):
            if self.window is None:
                # Started for notices, but not logged in (any more).
                self.quit_all()
        elif kind == "authorizationStateClosed":
            self.closed()

    def closed(self):
        """TDLib has ended: this program is quitting, or this computer is
        logged out, by you or from another device. TDLib has then deleted
        what it had, and has to be started anew."""
        if self.quitting:
            self.quit()
            return
        mine, self.logging_out = self.logging_out, False
        self.away, self.topics_asked, self.loaded, self.online = {}, {}, set(), False
        if self.window is not None:
            self.window.clear()
        self.settings["asked_to_join"] = []
        if not mine:
            self.tell("Telegram logged this computer out. Log in again to use it here.")
        self.let_go()
        if self.window is None:
            self.quit()             # nothing to listen for any more
        else:
            self.client.restart()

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

    # ----- online, or not -----
    def check_online(self):
        """Others see you online while a window of ours is in front, as
        with every Telegram program. A moment later: a dialog that opens
        takes the place of the window first."""
        if not self.online_timer:
            self.online_timer = GLib.timeout_add(1500, self.tell_online)

    def tell_online(self):
        self.online_timer = 0
        on = any(w.is_active() for w in Gtk.Window.list_toplevels())
        if on != self.online and (self.model.auth or {}).get("@type") == READY:
            self.online = on
            self.client.request({"@type": "setOption", "name": "online", "value": {
                "@type": "optionValueBoolean", "value": on}})
        return False

    # ----- notices -----
    def new_message(self, m):
        old = m.get("date", 0) < time.time() - OLD
        if m.get("is_outgoing"):
            if not old and self.model.from_schedule(m):
                self.scheduled_went(m)
            return
        if not old and self.window is not None and self.window.reading(m):
            self.window.message_arrived(m)
            return
        if not self.model.topic_known(m):
            self.want_topics(m)
            return
        sound, speak = self.model.notice(m, self.settings["speak"])
        if not sound:
            return
        if old or self.model.connection == "connectionStateUpdating":
            self.away[m["chat_id"], m["id"]] = speak
            self.missed_soon()
            return
        now = time.monotonic()
        self.recent = [t for t in self.recent if now - t < BURST_SECONDS] + [now]
        if len(self.recent) > BURST:
            if not self.held_back:
                GLib.timeout_add_seconds(BURST_SECONDS, self.say_burst)
            self.held_back += 1
            return
        if self.settings["sound"]:
            notices.play_sound()
        if speak:
            # Locked: that there is one, not what it says.
            self.tell("A new message on Telegram." if self.closed_to_others() else self.model.notice_words(m))

    def new_story(self, chat_id):
        """Somebody posted a story, and you want to hear of theirs."""
        if not self.model.tells_stories(chat_id):
            return
        if self.settings["sound"]:
            notices.play_sound()
        if self.settings["speak"] != "off":
            self.tell("There is a new story on Telegram." if self.closed_to_others()
                      else "%s has a new story." % self.model.chat(chat_id))

    def closed_to_others(self):
        """Whether a passcode keeps others from your messages now."""
        return self.window.locked if self.window is not None else bool(self.settings["passcode"])

    def tell(self, text):
        if self.window is not None and self.window.is_active():
            self.window.announce(text)
        else:
            notices.speak(text)

    def say_burst(self):
        n, self.held_back = self.held_back, 0
        if n:
            self.tell("And %d more new messages on Telegram." % n if n != 1
                      else "And 1 more new message on Telegram.")
        return False

    def missed_soon(self):
        """What came while the computer was off, or had no internet, is
        only counted. That is said a moment after the last of them: those
        of groups come after the others."""
        if self.away_timer:
            GLib.source_remove(self.away_timer)
        self.away_timer = GLib.timeout_add(MISSED_AFTER, self.say_missed)

    def say_missed(self):
        if self.model.connection != "connectionStateReady":
            return True             # still catching up
        self.away_timer = 0
        away, self.away = self.away, {}
        # Not what you read on another device meanwhile.
        left = [(chat_id, speak) for (chat_id, number), speak in away.items()
                if not self.model.is_read({"chat_id": chat_id, "id": number})]
        if left and self.settings["sound"]:
            notices.play_sound()
        said = [chat_id for chat_id, speak in left if speak]
        if said:
            n, chats = len(said), len(set(said))
            self.tell("%d new %s on Telegram, in %d %s." % (
                n, "message" if n == 1 else "messages", chats, "chat" if chats == 1 else "chats"))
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
        if self.model.is_muted(chat_id) or (
                not mine and self.model.options.get("disable_sent_scheduled_message_notifications")):
            return
        if self.settings["sound"]:
            notices.play_sound()
        if self.settings["speak"] != "off":
            self.tell(("A reminder on Telegram." if mine else "Your scheduled message on Telegram was sent.")
                      if self.closed_to_others() else self.model.sent_words(m))

    # ----- groups that have to let you in -----
    def asked_to_join(self, chat_id, name):
        """The admins of a group decide whether you come in. Telegram does
        not say when they did, so it is remembered what you asked for."""
        self.settings["asked_to_join"] = self.settings["asked_to_join"][-20:] + [[chat_id, name, int(time.time())]]

    def look_let_in(self, chat_id):
        group = self.model.group_of(chat_id)
        if not group or self.model.outside(chat_id):
            return
        for one in self.settings["asked_to_join"]:
            number, name, when = one
            # In since then, and not in another one of the same name. (The
            # clocks of Telegram and of this computer may differ.)
            if (number == chat_id if number else name == self.model.chat(chat_id)) and \
                    group.get("date", when) > when - 600:
                self.settings["asked_to_join"] = [x for x in self.settings["asked_to_join"] if x != one]
                if self.settings["sound"]:
                    notices.play_sound()
                self.tell("You were let in to %s." % self.model.chat(chat_id))
                return

    # ----- what Telegram itself has to say -----
    def service_notice(self, u):
        """Something that Telegram wants every program to show you."""
        words = wording.content_words(u.get("content"), self.model)
        shown = self.window is not None and self.window.get_visible() and not self.window.locked
        if not shown or not self.window.is_active():
            self.tell("Telegram says: " + words)
        if shown:
            GLib.idle_add(self.window.service_notice, words, u.get("type", "").startswith("AUTH_KEY_DROP_"))

    # ----- the end -----
    def log_out(self):
        self.logging_out = True
        self.client.request({"@type": "logOut"})

    def quit_all(self):
        self.quitting = True
        self.recorder.cancel()
        self.player.stop()
        if self.window is not None:
            self.window.leave_chat()
        if self.client is None:
            self.quit()
            return

        def close():
            self.client.request({"@type": "close"})
            # If TDLib does not say it closed, quit all the same.
            GLib.timeout_add_seconds(3, lambda: self.quit() and False)
            return False
        if not self.online:
            close()
            return
        # Others should not see you online until Telegram notices that you
        # are gone: that is told first, and has a moment to go out.
        self.online = False
        self.client.request({"@type": "setOption", "name": "online", "value": {
            "@type": "optionValueBoolean", "value": False}})
        if self.window is not None:
            self.window.hide()
        GLib.timeout_add(400, close)

    def do_shutdown(self):
        if self.client is not None:
            self.client.stop()
        Gtk.Application.do_shutdown(self)

    def clean_cache(self):
        """What was made to be sent, more than a week ago: voice messages,
        photos made smaller, pictures from the clipboard."""
        for name in ("voice-*.ogg", "photo-*.jpg", "picture-*.png"):
            for path in glob.glob(os.path.join(config.cache_dir(), name)):
                try:
                    if os.path.getmtime(path) < time.time() - 7 * 86400:
                        os.remove(path)
                except OSError:
                    pass


def main():
    # Answered before anything needs a screen.
    if "--version" in sys.argv[1:]:
        print("sona-telegram " + __version__)
        return 0
    # The name the desktop and the screen reader know the program by. On
    # Wayland it is also how GNOME finds its name and icon.
    GLib.set_prgname("sona-telegram")
    GLib.set_application_name("Sona Telegram")
    return App().run(sys.argv)
