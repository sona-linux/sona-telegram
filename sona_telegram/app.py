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
# You can be logged in to several accounts (account.py): the window shows
# one of them, and new messages of all are told.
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
from .account import Account  # noqa: E402
from .audio import Player, Recorder  # noqa: E402
from .calls import Calls  # noqa: E402
from .dialogs import Dialogs  # noqa: E402
from .voicechat import Voice  # noqa: E402

BURST = 4               # this many notices in BURST_SECONDS, then a count instead
BURST_SECONDS = 10
MOMENT = 200            # milliseconds: so long no window may be in front when a dialog has closed
# How many accounts there can be, as in Telegram's own programs: three,
# and one more for each that has Premium.
ACCOUNTS, ACCOUNTS_MOST = 3, 6


class Line:
    """How the window asks Telegram, for the account that it shows. When it
    shows another one, the answers for the one before don't come any more."""

    def __init__(self, app):
        self.app = app

    def request(self, query, callback=None):
        turn = self.app.turn

        def answer(result):
            if self.app.turn == turn:
                callback(result)
        return self.app.account.client.request(query, callback and answer)

    def execute(self, query):
        return self.app.library.execute(query)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=config.APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.library = None
        self.client = Line(self)
        self.accounts = []      # by their numbers
        self.account = None     # the one that the window shows
        self.turn = 0           # goes up when it shows another one
        self.api = None
        self.fetching = False
        self.held = False
        self.quitting = False
        self.recent = []
        self.held_back = 0
        self.online_timer = 0

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.settings = config.Settings()
        self.downloads = config.Downloads()
        self.player = Player()
        self.recorder = Recorder()
        self.calls, self.voice = self.talks = Calls(self), Voice(self)
        self.accounts = [Account(self, n) for n in config.accounts_here() or [1]]
        self.account = next((a for a in self.accounts if a.number == self.settings["account"]), self.accounts[0])
        self.clean_cache()

    @property
    def model(self):
        return self.account.model

    @property
    def positions(self):
        return self.account.positions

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
    def start_background(self):
        if not config.accounts_here():
            return      # nothing to listen for: stop again
        self.api, _problem, _fetched = config.get_api()
        if not self.api:
            return
        self.hold_on()
        self.start_telegram()

    def show_window(self):
        from .widgets import bring_forward
        from .window import Window
        made = self.window is None
        if made:
            self.window = Window(self)
        bring_forward(self.window)
        if self.library is None:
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
        if self.library is None:
            if self.window:
                self.window.wait("Starting Telegram.")
            self.start_telegram()
        elif self.window:
            self.window.show_auth(self.model.auth)

    def start_telegram(self):
        config.private_dir(config.data_dir())
        try:
            transport = td.transport()
        except OSError as e:
            words = "TDLib, Telegram's library, could not be loaded: %s" % e
            print("sona-telegram: " + words, file=sys.stderr)
            if self.window:
                self.window.wait(words, speak=True)
            return
        self.library = td.Library(transport, dispatch=lambda f, *a: GLib.idle_add(f, *a))
        self.library.quiet_logs(verbose=bool(os.environ.get("SONA_TELEGRAM_DEBUG")))
        for account in self.accounts:
            account.start(self.library)

    def hold_on(self):
        if not self.held:
            self.held = True
            self.hold()

    def let_go(self):
        if self.held:
            self.held = False
            self.release()

    # ----- the accounts -----
    def others(self):
        """The accounts besides the one that the window shows."""
        return [a for a in self.accounts if a is not self.account]

    def room_for_more(self):
        """Whether there can be one more account."""
        premium = sum(1 for a in self.accounts if a.model.options.get("is_premium"))
        return len(self.accounts) < min(ACCOUNTS + premium, ACCOUNTS_MOST)

    def logged_in(self, account):
        self.hold_on()
        account.adding = False
        if account is self.account:
            self.settings["account"] = account.number
        self.check_online()
        self.names_changed()

    def names_changed(self):
        """An account has its name now, or another one, or more messages."""
        if self.window is not None:
            self.window.accounts_changed()

    def not_logged_in(self, account):
        """It asks for a phone number, a code or a password."""
        if account.adding or account.leaving:
            return
        if len(self.accounts) > 1:
            # Its login ended while this program did not run.
            account.leaving = True
            account.destroy()
        elif self.window is None:
            # Started for notices, but not logged in (any more).
            self.quit_all()

    def closed(self, account):
        """TDLib has ended for it: this program is quitting, or the account
        is logged out, by you or from another device. TDLib has then deleted
        what it had, and has to be started anew."""
        account.is_closed = True
        if self.quitting:
            if account.adding or account.leaving or account.logging_out:
                config.remove_account(account.number)       # nothing is left of it but empty folders
            if all(a.is_closed for a in self.accounts):
                self.quit()
            return
        mine, account.logging_out = account.logging_out, False
        several = len(self.accounts) > 1
        if not mine:
            self.tell("Telegram logged this computer out%s." % (" of the account " + account.last_name if several
                                                                else "") + " Log in again to use it here.")
        elif several and account.last_name and not account.leaving:
            self.tell("Logged out of %s." % account.last_name)
        self.settings["asked_to_join"] = [x for x in self.settings["asked_to_join"]
                                          if (x[3:] or [1])[0] != account.number]
        if several:
            self.when_free(lambda: self.take(account))
        else:
            self.last_one_gone(account)

    def last_one_gone(self, account):
        """No account is left: the login page, for a new one."""
        self.settings["passcode"] = ""
        if self.window is not None:
            self.window.clear()
        self.let_go()
        if self.window is None:
            self.quit()             # nothing to listen for any more
        else:
            account.adding = account.leaving = False
            account.start(self.library)

    def when_free(self, then):
        """Does something that changes whose window it is, when no question
        and no menu is open: the answer is for the account that it is of."""
        def look():
            if Gtk.grab_get_current() is not None:
                return True
            then()
            return False
        if look():
            GLib.timeout_add(200, look)

    def take(self, account):
        """An account that is gone from here; the window shows another."""
        if account not in self.accounts:
            return
        if len(self.accounts) == 1:
            self.last_one_gone(account)     # the others went before it
            return
        at = self.accounts.index(account)
        self.accounts.remove(account)
        account.client.stop()
        config.remove_account(account.number)
        now = self.account
        if account is now:
            self.show_account(account.before if account.before in self.accounts
                              else self.accounts[min(at, len(self.accounts) - 1)])
            return
        if now.adding and now.before is account:
            # What Escape on the login page goes back to.
            now.before = next(iter(self.others()), None)
            now.adding = now.before is not None
        self.names_changed()

    def show_account(self, account):
        """The window shows this one from now on."""
        if account is self.account:
            return
        if self.window is not None:
            self.window.clear()
        self.account.tell_online(False)
        self.turn += 1
        self.account = account
        if account.ready():
            self.settings["account"] = account.number
        self.check_online()
        if self.window is not None:
            self.window.other_account()

    def add_account(self):
        """One more: its login page."""
        account = Account(self, config.free_number([a.number for a in self.accounts]))
        account.adding, account.before = True, self.account
        self.accounts = sorted(self.accounts + [account], key=lambda a: a.number)
        account.start(self.library)
        self.show_account(account)

    def stop_adding(self, instead=None):
        """You don't want to log in to one more after all: back to the one
        before, or to another."""
        account = self.account
        if account.adding and not account.leaving:
            account.leaving = True
            self.show_account(instead or account.before)
            account.destroy()

    # ----- online, or not -----
    def check_online(self):
        """Others see you online while a window of ours is in front, as
        with every Telegram program. A moment later: a dialog that opens
        takes the place of the window first."""
        if not self.online_timer:
            self.online_timer = GLib.timeout_add(1500, self.tell_online)

    def tell_online(self):
        self.online_timer = 0
        self.account.tell_online(any(w.is_active() for w in Gtk.Window.list_toplevels()))
        return False

    # ----- notices -----
    def one_more_notice(self):
        """Whether one more is said now. When many come at once, the others
        are only counted."""
        now = time.monotonic()
        self.recent = [t for t in self.recent if now - t < BURST_SECONDS] + [now]
        if len(self.recent) <= BURST:
            return True
        if not self.held_back:
            GLib.timeout_add_seconds(BURST_SECONDS, self.say_burst)
        self.held_back += 1
        return False

    def say_burst(self):
        n, self.held_back = self.held_back, 0
        if n:
            self.tell("And %d more new messages on Telegram." % n if n != 1
                      else "And 1 more new message on Telegram.")
        return False

    def sound(self):
        if self.settings["sound"]:
            notices.play_sound()

    def closed_to_others(self):
        """Whether a passcode keeps others from your messages now."""
        return self.window.locked if self.window is not None else bool(self.settings["passcode"])

    def going_on(self):
        """The call that goes on (calls), or the voice chat that you are in
        (voice); or None."""
        return next((part for part in self.talks if part.now is not None), None)

    def use_sound(self, what, name):
        """Another "microphone" or "speaker", for calls and voice chats,
        from now on."""
        self.settings[what] = name
        for part in self.talks:
            part.use(what, name)

    def used(self):
        """You do something: it is not locked by itself yet."""
        if self.window is not None:
            self.window.last_used = time.monotonic()

    def in_front(self):
        """The window of ours that is in front, or that the dialog in front
        belongs to; or None. And whether there is any window of ours."""
        shown = [w for w in Gtk.Window.list_toplevels() if w.get_mapped()]
        for w in shown:
            if w.is_active():
                while w is not None and not isinstance(w, Dialogs):
                    w = w.get_transient_for()
                return w, True
        return None, bool(shown)

    def tell(self, text, waited=False):
        """Said by the screen reader where you are in one of our windows, or
        else aloud. When a dialog has just closed, no window is in front for
        a moment."""
        window, any_shown = self.in_front()
        if window is not None:
            window.announce(text)
        elif any_shown and not waited:
            GLib.timeout_add(MOMENT, lambda: self.tell(text, True) and False)
        else:
            notices.speak(text)

    # ----- the end -----
    def log_out_all(self):
        for account in self.accounts:
            account.log_out()

    def quit_all(self):
        self.quitting = True
        talked = any([part.stop() for part in self.talks])
        self.recorder.cancel()
        self.player.stop()
        if self.window is not None:
            self.window.leave_chat()
        if self.library is None:
            self.quit()
            return

        def close():
            for account in self.accounts:
                account.client.request({"@type": "destroy" if account.adding else "close"})
            # If TDLib does not say it closed, quit all the same.
            GLib.timeout_add_seconds(3, lambda: self.quit() and False)
            return False
        if not self.account.online and not talked:
            close()
            return
        # Others should not see you online until Telegram notices that you
        # are gone, and whom you talk with should hear that you hang up:
        # that is told first, and has a moment to go out.
        if self.account.online:
            self.account.tell_online(False)
        if self.window is not None:
            self.window.hide()
        GLib.timeout_add(400, close)

    def do_shutdown(self):
        if self.library is not None:
            self.library.stop()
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
