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

from . import __version__, config, links, notices, td  # noqa: E402
from .audio import Player, Recorder  # noqa: E402
from .model import ARCHIVE, MAIN, Model, list_of  # noqa: E402

READY = "authorizationStateReady"
OLD = 120               # a "new" message older than this many seconds is not news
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
        self.away = {}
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
            elif event[0] == "connection" and event[1] == "connectionStateReady":
                self.say_held_back()
        if self.window is not None:
            self.window.events(events)

    def auth_changed(self, state):
        kind = state.get("@type", "")
        if kind == "authorizationStateWaitTdlibParameters":
            def answer(result):
                if result.get("@type") == "error" and self.window:
                    from . import wording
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
            if self.quitting:
                self.quit()
            elif self.logging_out:
                self.logging_out = False
                if self.window:
                    self.window.clear()
                self.let_go()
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
            if result.get("@type") == "ok" and key in self.loaded:
                GLib.timeout_add(300, lambda: self.client.request(query, answer) and False)
        self.client.request(query, answer)

    def load_stories(self, *lists):
        """Who has stories now, a few at a time, until all are there; then
        the hidden ones."""
        which, *more = lists or ("storyListMain", "storyListArchive")

        def answer(result):
            if result.get("@type") == "ok":
                GLib.timeout_add(300, lambda: self.load_stories(which, *more) and False)
            elif more:
                self.load_stories(*more)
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
        if m.get("is_outgoing") or m.get("date", 0) < time.time() - OLD:
            return
        chat_id = m.get("chat_id")
        if self.window is not None and self.window.reading(m):
            self.window.message_arrived(m)
            return
        sound, speak = self.model.notice(m, self.settings["speak"])
        if not sound:
            return
        if self.model.connection == "connectionStateUpdating":
            # Catching up after being away: one count at the end.
            self.away[chat_id] = self.away.get(chat_id, 0) + 1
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
            self.tell("A new message on Telegram." if self.hides_names() else self.model.notice_words(m))

    def new_story(self, chat_id):
        """Somebody posted a story, and you want to hear of theirs."""
        if not self.model.tells_stories(chat_id):
            return
        if self.settings["sound"]:
            notices.play_sound()
        if self.settings["speak"] != "off":
            self.tell("There is a new story on Telegram." if self.hides_names()
                      else "%s has a new story." % self.model.chat(chat_id))

    def hides_names(self):
        """Locked: that there is something new, not from whom."""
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

    def say_held_back(self):
        away, self.away = self.away, {}
        n = sum(away.values())
        if not n:
            return
        if self.settings["sound"]:
            notices.play_sound()
        if self.settings["speak"] != "off":
            chats = len(away)
            self.tell("%d new %s on Telegram, in %d %s." % (
                n, "message" if n == 1 else "messages", chats, "chat" if chats == 1 else "chats"))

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
        self.client.request({"@type": "close"})
        # If TDLib does not say it closed, quit all the same.
        GLib.timeout_add_seconds(3, lambda: self.quit() and False)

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
