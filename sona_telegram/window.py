# Sona Telegram: the window, laid out like Unigram's: your chats on the
# left, the open chat or a page on the right. In a narrow window only one
# of the two is there at a time.
#
# This file puts the parts together and says which of them has the
# keyboard; each part is a module of its own (chatlist.py, chatview.py,
# writing.py...), and keys.py says which key does what. What is said goes
# through the window's accessibility "announcement", so the screen reader
# says it in its own voice.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import os
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, GLib, GObject, Gtk  # noqa: E402

from . import __version__, config, keys, menus, notices, wording  # noqa: E402
from .accounts import Accounts  # noqa: E402
from .actions import Actions  # noqa: E402
from .chatlist import ChatList  # noqa: E402
from .chatview import ChatView  # noqa: E402
from .dialogs import Dialogs  # noqa: E402
from .inline import InlineBots  # noqa: E402
from .links import Links  # noqa: E402
from .login import TITLE, Login  # noqa: E402
from .manage import Manage  # noqa: E402
from .model import ARCHIVE, MAIN  # noqa: E402
from .pages import PageList, Pages  # noqa: E402
from .people import People  # noqa: E402
from .playing import Playing  # noqa: E402
from .screens import SharedScreens  # noqa: E402
from .sending import Sending  # noqa: E402
from .settings import SettingsPages  # noqa: E402
from .stories import Stories  # noqa: E402
from .topics import Topics  # noqa: E402
from .widgets import (Buttons, Tabs, button, button_row, enter, focus_list, label, tab_stops,  # noqa: E402
                      visible_rows)
from .writing import Writing  # noqa: E402

CAN_ANNOUNCE = "announcement" in GObject.signal_list_names(Atk.Object)
OUTSIDE = ("wait", "missing", "login", "locked")    # the pages without the chats
NARROW = 780            # a window narrower than this shows one side at a time
CONNECTION_WORDS = {
    "connectionStateWaitingForNetwork": "Waiting for the network.",
    "connectionStateConnectingToProxy": "Connecting to the proxy.",
    "connectionStateConnecting": "Connecting to Telegram.",
    "connectionStateUpdating": "Getting new messages.",
    "connectionStateReady": "",
}


def bring_forward(window):
    """Shows a window opened by a program running in the background, and
    gives it the keyboard so the screen reader reads it. Without the time
    of right now, the desktop leaves it behind what is in front."""
    window.show()
    try:
        gi.require_version("GdkX11", "3.0")
        from gi.repository import GdkX11
        window.present_with_time(GdkX11.x11_get_server_time(window.get_window()))
    except Exception:  # noqa: BLE001  (not X11)
        window.present()


def key_parts(event):
    name = Gdk.keyval_name(event.keyval) or ""
    ctrl, shift, alt = (bool(event.state & m) for m in (
        Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK, Gdk.ModifierType.MOD1_MASK))
    if ctrl and shift:
        # The digit keys type other signs with Shift, on most keyboards.
        known, plain, *_ = Gdk.Keymap.get_for_display(Gdk.Display.get_default()).translate_keyboard_state(
            event.hardware_keycode, 0, event.group)
        if known and 48 <= plain <= 57:
            name = chr(plain)
    return name, ctrl, shift, alt


class Window(ChatList, ChatView, Writing, InlineBots, Sending, Playing, Actions, Links, Pages, People, Topics,
             Stories, Manage, SettingsPages, SharedScreens, Accounts, Login, Dialogs, Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=TITLE)
        self.app = app
        self.set_default_size(980, 640)
        self.set_icon_name("sona-telegram")
        self.step = None
        self.key_char = ""
        self.told_background = False
        self.narrow = False
        self.side = "left"
        self.locked = bool(app.settings["passcode"])
        self.last_used = time.monotonic()
        self.waiting_link = ""
        self.put_back = None        # see switched() in pages.py
        self.account_list = None    # on the page with your accounts

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.outer = Gtk.Stack()
        self.outer.set_vexpand(True)
        for name, page in (("wait", self.wait_page()), ("missing", self.missing_page()),
                           ("login", self.login_page()), ("locked", self.locked_page()),
                           ("main", self.main_page())):
            self.outer.add_named(page, name)
        box.pack_start(self.outer, True, True, 0)
        self.status = label("")
        self.status.set_margin_start(8)
        self.status.set_margin_bottom(4)
        self.status.set_no_show_all(True)
        box.pack_start(self.status, False, False, 0)
        self.add(box)

        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", self.on_close)
        self.connect("set-focus", self.on_focus)
        self.connect("notify::is-active", self.on_active)
        self.connect("size-allocate", self.sized)
        self.connect("destroy", self.gone)
        box.show_all()
        self.screens_shown()
        self.update_cancel()
        self.update_send_button()
        self.lock_button.set_visible(bool(app.settings["passcode"]))
        self.lock_timer = GLib.timeout_add_seconds(20, self.lock_when_away)

    @property
    def model(self):
        """What is known about the account that the window shows."""
        return self.app.model

    def gone(self, *_):
        GLib.source_remove(self.lock_timer)
        self.app.window = None

    def main_page(self):
        self.paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.paned.set_can_focus(False)
        self.right_place = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.right_place.pack_start(self.player_bar(), False, False, 0)
        self.stack = Gtk.Stack()
        nothing = label("Choose a chat to open it.")
        nothing.set_xalign(0.5)
        for name, page in (("none", nothing), ("chat", self.chat_page()), ("media", self.media_page()),
                           ("info", self.info_page()), ("page", self.pages_part())):
            self.stack.add_named(page, name)
        self.right_place.pack_start(self.stack, True, True, 0)
        self.paned.pack1(self.left_side(), False, False)
        self.paned.pack2(self.right_place, True, False)
        self.paned.set_position(340)
        return self.paned

    # ---------- telling, and asking Telegram ----------
    def announce(self, text):
        """Said by the screen reader, in its own voice."""
        if not text:
            return
        notices.test_log("SAY", text)
        if CAN_ANNOUNCE:
            self.get_accessible().emit("announcement", text)
        else:
            notices.speak(text)

    def ask(self, query, then=None, done="", fail=True):
        """Sends a request. When it worked, done is said and then(answer)
        is called; when not, what Telegram says is said, unless fail is
        False. A box on a page that asked for it goes back then."""
        back = self.put_back

        def answer(result):
            if result.get("@type") == "error":
                if back:
                    back()
                if fail:
                    self.announce(wording.error_words(result))
                return
            if done:
                self.announce(done)
            if then:
                then(result)
        self.app.client.request(query, answer)

    def on_focus(self, _window, widget):
        if widget is not None and os.environ.get("SONA_TELEGRAM_TEST_LOG"):
            acc = widget.get_accessible()
            line = "%s|%s" % (acc.get_role().value_nick.replace("-", " "), acc.get_name() or "")
            if widget.get_tooltip_text():
                line += "|" + widget.get_tooltip_text()
            notices.test_log("FOCUS", line)

    # ---------- which part is there ----------
    def page(self):
        """What is on the right side, or the page without the chats."""
        outer = self.outer.get_visible_child_name()
        return (self.stack.get_visible_child_name() or "none") if outer == "main" else outer

    def leave_focus(self, inside):
        """Takes the keyboard out of what is about to go. Else GTK puts it
        on the next best thing for a moment, and a screen reader says
        that before the right one."""
        focus = self.get_focus()
        if focus is not None and (focus is inside or focus.is_ancestor(inside)):
            self.set_focus(None)

    def show_page(self, name):
        if name not in OUTSIDE:
            self.show_outer("main")
            self.show_right(name)
            return
        self.show_outer(name)

    def show_outer(self, name):
        if self.outer.get_visible_child_name() != name:
            self.leave_focus(self.outer)
            self.outer.set_visible_child_name(name)
            notices.test_log("PAGE", name)

    def show_right(self, name):
        if self.stack.get_visible_child_name() != name:
            self.leave_focus(self.stack)
            self.stack.set_visible_child_name(name)
            notices.test_log("PAGE", name)
        if name in ("chat", "none"):
            self.under = []
        if name != "none":
            self.show_side("right")

    def show_side(self, side):
        """The side that is there when the window is narrow."""
        self.side = side
        for w, name in ((self.left_place, "left"), (self.right_place, "right")):
            on = not self.narrow or side == name
            if w.get_visible() != on:
                if not on:
                    self.leave_focus(w)
                w.set_visible(on)

    def sized(self, _w, allocation):
        narrow = allocation.width < NARROW
        if narrow != self.narrow:
            self.narrow = narrow
            focus = self.get_focus()
            if focus is not None:
                self.side = "right" if focus.is_ancestor(self.right_place) else "left"
            GLib.idle_add(lambda: self.show_side(self.side) and False)

    def focus_right(self):
        """The keyboard to what is on the right side."""
        page = self.page()
        if page == "chat":
            self.focus_messages()
        elif page == "media":
            focus_list(self.media_list if visible_rows(self.media_list) else self.kind_list)
        elif page == "info":
            self.info_text.grab_focus()
        elif page == "page" and self.page_body is not None:
            self.focus_in(self.page_body)
        else:
            self.back_to_left()

    def back_to_left(self, at_current=True):
        """The keyboard to what is on the left side: its list, at the open
        chat, or at the row where it was."""
        self.show_side("left")
        lst = {"settings": self.settings_list, "results": self.results}.get(self.left_stack.get_visible_child_name())
        if lst is not None and visible_rows(lst):
            focus_list(lst)
        else:
            self.show_chats(focus=True, chat_id=self.current_chat if at_current else 0)

    def chat_here(self):
        """The chat that a key is for: the one you are on, or in."""
        if self.place() == "chats":
            return self.selected_chat()
        return {"media": self.media_chat, "info": self.info_chat}.get(self.page(), self.current_chat)

    # ---------- where the keyboard is ----------
    def place(self):
        """A place, as keys.py names them."""
        page = self.page()
        if page in OUTSIDE:
            return page
        focus = self.get_focus()
        if focus is None:
            return {"chat": "right", "none": "left"}.get(page, page)

        def inside(w):
            return focus is w or focus.is_ancestor(w)
        for w, name in ((self.filter, "search"), (self.chat_list, "chats"), (self.results, "results"),
                        (self.settings_list, "settings"), (self.folder_tabs, "tabs"), (self.bottom_tabs, "tabs"),
                        (self.choosing_buttons, "left_buttons"), (self.left_place, "left"),
                        (self.message_list, "messages"), (self.composer, "composer"),
                        (self.search_entry, "chat_search")):
            if inside(w):
                return name
        parent = focus.get_parent()
        while parent is not None and parent is not self.right_place:
            if isinstance(parent, Buttons):
                return "buttons"
            if isinstance(parent, Gtk.ListBox) and isinstance(parent.get_ancestor(PageList), PageList):
                return "page_list"
            parent = parent.get_parent()
        if page == "chat":
            return "right"
        if isinstance(focus, Gtk.ListBox) and focus.get_ancestor(PageList) is not None:
            return "page_list"
        return self.screens_place(focus) or page

    def on_key(self, _window, event):
        name, ctrl, shift, alt = key_parts(event)
        letter = name if name.isdigit() else chr(Gdk.keyval_to_unicode(event.keyval) or 32)
        self.key_char = letter.strip()
        self.last_used = time.monotonic()
        place = self.place()
        what = keys.action(place, name, ctrl, shift, alt)
        if what is None:
            if place == "messages" and self.key_char and letter.isprintable() and not (ctrl or alt):
                self.type_letter(letter)
                return True
            return False
        if what in ("escape", "media_back", "info_back") and self.stop_first():
            return True
        handler = getattr(self, "key_" + what, None)
        if handler is None:
            return False
        return handler() is not False

    def stop_first(self):
        """The first Escape stops a recording, or what plays."""
        if self.stop_recording():
            return True
        if self.app.player.playing:
            self.stop_playing()
            self.announce("Stopped.")
            return True
        return False

    # ---------- Tab, and the arrows in a row of buttons ----------
    def key_tab_out(self):
        return self.tab_from(1)

    def key_tab_back(self):
        return self.tab_from(-1)

    def tab_from(self, step):
        """Tab out of a list: to the next part, in the order they are on
        the screen."""
        focus = self.get_focus()
        stops = tab_stops(self.paned)
        here = next((i for i, w in enumerate(stops) if focus is w or focus is not None and focus.is_ancestor(w)), None)
        if here is None:
            return False
        for n in range(1, len(stops)):
            if enter(stops[(here + step * n) % len(stops)]):
                return True
        return True

    def step_button(self, by):
        row = self.get_focus()
        while row is not None and not isinstance(row, Buttons):
            row = row.get_parent()
        if row is not None:
            row.step(by)
        return True

    def key_button_left(self):
        return self.step_button(-1)

    def key_button_right(self):
        return self.step_button(1)

    def step_tab(self, by):
        """To the next tab of the row the keyboard is in, which shows it."""
        row = self.get_focus()
        while row is not None and not isinstance(row, Tabs):
            row = row.get_parent()
        if row is not None:
            row.step(by)
        return True

    def key_tab_left(self):
        return self.step_tab(-1)

    def key_tab_right(self):
        return self.step_tab(1)

    # ---------- Escape, back and forward ----------
    def key_escape(self):
        place, page = self.place(), self.page()
        if place in keys.LEFT_PLACES:
            return self.escape_left(place)
        if page == "page":
            self.page_back()
        elif page == "chat":
            self.escape_chat()
        elif page in ("media", "info"):
            self.key_media_back() if page == "media" else self.key_info_back()
        else:
            self.back_to_left()
        return True

    def escape_left(self, place):
        shown = self.left_stack.get_visible_child_name()
        if self.chosen_chats is not None:
            self.stop_choosing_chats()
        elif self.filter.get_text():
            self.clear_search()
            self.announce("Search cleared.")
            self.to_chats()
        elif shown != "chats":
            self.show_left("chats")
            self.to_chats()
        elif self.list_key != MAIN:
            self.announce("All chats.")
            self.show_list(MAIN, focus=True)
        elif place != "chats":
            self.to_chats()
        else:
            return False
        return True

    def escape_chat(self):
        """What is going on in the chat stops first; then the chat closes."""
        focus = self.get_focus()
        if self.search_bar.get_visible():
            self.close_search()
        elif self.chosen_messages is not None:
            self.stop_choosing_messages()
        elif self.suggestions:
            self.forget_suggestions()
            self.announce("Suggestions closed.")
        elif focus is not None and focus.is_ancestor(self.keyboard_buttons):
            self.composer.grab_focus()
        elif self.reply_to or self.editing:
            self.stop_reply_edit()
        elif (self.model.open_topic or {}).get("@type") == "messageTopicForum":
            self.open_topics(self.current_chat, leave=True)
        elif self.model.saved_open():
            self.open_saved(leave=True)
        elif self.model.open_topic and self.trail_at > 0:
            self.key_back()
        else:
            self.close_chat()

    def key_back(self):
        page = self.page()
        if page == "page":
            self.page_back()
        elif page == "media":
            self.key_media_back()
        elif page == "info":
            self.key_info_back()
        elif page == "chat" and self.trail_at > 0:
            self.trail_at -= 1
            self.go_trail()
        elif page == "chat":
            self.close_chat()
        else:
            self.announce("There is nothing to go back to.")

    def key_forward(self):
        if not self.current_chat and self.trail:
            self.go_trail()
        elif self.trail_at + 1 < len(self.trail):
            self.trail_at += 1
            self.go_trail()
        else:
            self.announce("There is nothing to go forward to.")

    def go_trail(self):
        """Opens the chat of the trail that you are at now."""
        chat_id, topic = self.trail[self.trail_at]
        self.on_trail = True
        self.open_chat(chat_id, topic=topic)
        self.on_trail = False

    # ---------- the main menu, help ----------
    def key_main_menu(self):
        archived = self.model.listed(ARCHIVE)
        at = self.menu_button if self.menu_button.get_mapped() else self.title_button \
            if self.title_button.get_mapped() else self.outer
        menus.popup([
            ("My profile", lambda: self.open_settings("profile")), None] + self.account_entries() + [None,
            ("New message", self.key_new_chat, keys.shortcut("new_chat")),
            ("New group...", self.new_group), ("New channel...", self.new_channel),
            ("New secret chat...", self.new_secret_chat), ("Contacts", self.open_contacts),
            ("Stories", self.open_stories), None,
            ("Saved Messages", self.key_saved_messages, keys.shortcut("saved_messages")),
            archived and ("Archived chats", self.key_archive, keys.shortcut("archive")),
            ("Downloads", self.key_downloads, keys.shortcut("downloads")), None,
            ("Settings", self.key_settings, keys.shortcut("settings")),
            self.app.settings["passcode"] and ("Lock", self.key_lock, keys.shortcut("lock")),
            ("Keys", self.key_help, "F1"), ("About Sona Telegram", self.about), None,
            ("Log out...", self.log_out), ("Quit", self.key_quit, keys.shortcut("quit"))], at)

    def key_help(self):
        text = {"login": keys.HELP_LOGIN, "media": keys.HELP_MEDIA, "info": keys.HELP_INFO}.get(self.page(), keys.HELP)
        self.text_dialog("Keys", text)

    def about(self):
        self.text_dialog("About Sona Telegram", (
            "Sona Telegram %s.\nTelegram, made for screen readers, laid out like Unigram.\n"
            "By Chase and the Sona team. Free software under the GNU General Public License, "
            "version 3 or later.\nIt uses TDLib, Telegram's own library, for all of Telegram's work.\n"
            "Sona Telegram uses the Telegram API. It is not made by Telegram, nor by the makers of Unigram.\n"
            "Its own files: settings in %s, Telegram's data in %s, which only you can read."
        ) % (__version__, config.config_dir(), config.data_dir()))

    # ---------- the lock ----------
    def locked_page(self):
        box, _ = self.page_box("Sona Telegram is locked")
        row = Gtk.Box(spacing=8)
        self.lock_entry = Gtk.Entry()
        self.lock_entry.set_visibility(False)
        self.lock_entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.lock_entry.get_accessible().set_name("Passcode")
        self.lock_entry.get_accessible().set_description(
            "Sona Telegram is locked. Type your passcode, and press Enter.")
        self.lock_entry.connect("activate", lambda *_: self.unlock())
        lab = label("Passcode:", wrap=False)
        lab.set_mnemonic_widget(self.lock_entry)
        row.pack_start(lab, False, False, 0)
        row.pack_start(self.lock_entry, True, True, 0)
        box.pack_start(row, False, False, 0)
        self.lock_error = label("")
        box.pack_start(self.lock_error, False, False, 0)
        box.pack_start(button_row(button("Unlock", self.unlock, "Enter"),
                                  button("I forgot the passcode...", self.forgot_passcode)), False, False, 0)
        return box

    def key_lock(self):
        if self.app.settings["passcode"]:
            self.lock()
        else:
            self.announce("Sona Telegram has no passcode. You set one in the settings, Privacy and security.")

    def lock(self):
        self.locked = True
        self.stop_playing()
        self.save_draft()
        self.show_locked()

    def show_locked(self):
        self.update_title()
        self.lock_entry.set_text("")
        self.lock_error.set_text("")
        self.show_outer("locked")
        self.lock_entry.grab_focus()

    def unlock(self):
        if not config.passcode_right(self.lock_entry.get_text(), self.app.settings["passcode"]):
            self.lock_entry.set_text("")
            self.lock_error.set_text("That is not the passcode.")
            self.announce("That is not the passcode.")
            self.lock_entry.grab_focus()
            return
        self.locked = False
        self.last_used = time.monotonic()
        self.lock_entry.set_text("")
        self.update_title()
        self.show_auth(self.model.auth)

    def forgot_passcode(self):
        several = len(self.app.accounts) > 1
        if self.question("Log out of %s on this computer?" % ("all your accounts" if several else "Telegram"),
                         "Nobody can look up your passcode, you neither. When you log out and in again, with your phone "
                         "number, Sona Telegram has none any more. Your chats stay on Telegram.", (("_Log out", 1),)):
            self.app.log_out_all()

    def lock_when_away(self):
        minutes = self.app.settings["lock_after"]
        if (minutes and self.app.settings["passcode"] and not self.locked and not self.app.player.playing
                and not self.app.recorder.recording and Gtk.grab_get_current() is None
                and (self.outer.get_visible_child_name() == "main" or self.app.account.adding)
                and time.monotonic() - self.last_used > minutes * 60):
            self.lock()
        return True

    # ---------- being logged in ----------
    def logged_in(self):
        """The chats are there (login.py's show_auth, and unlock)."""
        if self.locked and self.app.settings["passcode"]:
            self.show_locked()
            return
        self.locked = False
        if self.outer.get_visible_child_name() == "main":
            return
        self.show_outer("main")
        if self.stack.get_visible_child_name() in (None, "none") or not self.current_chat:
            self.show_right("none")
            self.show_chats(focus=True)
        else:
            self.focus_right()
        if self.waiting_link:
            link, self.waiting_link = self.waiting_link, ""
            self.follow_url(link)

    def open_link_address(self, address):
        """A tg: address that another program gave us."""
        if self.app.account.ready() and not self.locked:
            self.follow_url(address)
        else:
            self.waiting_link = address

    def fill(self):
        """The window is new, the program ran before: what it knows."""
        self.folders_changed()
        self.update_special()
        for chat_id in self.model.listed(self.list_key):
            self.update_chat(chat_id, resort=True)
        self.came_connection(self.model.connection)
        self.update_title()
        self.show_auth(self.model.auth)

    def clear(self):
        """After logging out, and before another account is shown: nothing of
        this one stays in the window."""
        self.leave_chat()
        self.stop_playing()             # a story, or a sound of the shared media
        self.screens_clear()
        self.login_clear()
        self.inline_part()
        self.wanted_words, self.said_reply = set(), None
        self.filter.set_text("")
        for lst in (self.chat_list, self.results, self.message_list):
            for row in lst.get_children():
                lst.remove(row)
        self.chat_rows, self.message_rows, self.day_rows = {}, {}, {}
        self.list_key, self.chosen_chats = MAIN, None
        self.recent_chats, self.trail, self.trail_at = [], [], -1
        self.pages, self.under = [], []
        self.page_clear()
        self.stories_clear()
        self.folder_tabs.fill([], None)
        self.folder_tabs.hide()
        self.show_left("chats")
        self.stack.set_visible_child_name("none")
        if not self.app.settings["passcode"]:
            self.lock_button.hide()
            self.locked = False

    # ---------- what comes from Telegram ----------
    def events(self, events):
        """What the model says that changed; see model.py."""
        for event in events:
            handler = getattr(self, "came_" + event[0], None)
            if handler is not None:
                handler(*event[1:])

    def came_auth(self, state):
        if self.app.api:
            self.show_auth(state)

    def came_connection(self, state):
        words = CONNECTION_WORDS.get(state, "")
        self.status.set_text(words)
        self.status.set_visible(bool(words))

    def came_chat(self, chat_id):
        self.update_chat(chat_id)
        if chat_id == self.current_chat and self.rights != self.model.rights_in(chat_id):
            # You may do more there now, or less: also with its messages.
            self.properties, self.rights = {}, self.model.rights_in(chat_id)
            m = self.selected_message()
            if m is not None:
                self.want_properties(m["id"])
        if self.page() == "info" and chat_id == self.info_chat:
            self.update_info_buttons()

    def came_order(self, chat_id):
        self.update_chat(chat_id, resort=True)

    def came_folders(self):
        self.folders_changed()

    def came_unread(self, _key):
        self.folders_changed()

    def came_topic(self, chat_id, topic_id):
        self.topic_changed(chat_id, topic_id)
        if chat_id == self.current_chat and self.model.open_topic:
            self.update_header()

    def came_saved(self, topic_id):
        self.saved_changed(topic_id)

    def came_bar(self, chat_id):
        if chat_id == self.current_chat:
            self.update_bars()

    def came_pinned(self, chat_id):
        if chat_id == self.current_chat:
            self.load_pinned()

    def came_keyboard(self, chat_id, message):
        if chat_id == self.current_chat:
            self.show_keyboard(message)

    def came_new(self, m):
        if not self.model.in_open(m) or m["id"] in self.message_rows:
            return
        if self.newer_done:
            self.add_message_row(m)
            return
        # You are further up in the chat: it would stand beside messages it
        # does not follow. What you send yourself brings you to the end.
        self.model.messages.pop(m["id"], None)
        if m.get("is_outgoing"):
            self.load_newest(focus=False)

    def came_changed(self, chat_id, message_id):
        if chat_id != self.current_chat:
            return
        self.refresh_message(message_id)
        self.properties.pop(message_id, None)
        m = self.model.find(message_id)
        if m is not None:
            self.words_came(m)
            if (self.selected_message() or {}).get("id") == message_id:
                self.want_properties(message_id)
                self.update_message_buttons()
                if self.reading(m) and self.model.has_news(m):
                    self.mark_read(message_id)      # you are on it: a reaction to it is seen

    def came_seen(self, chat_id):
        if chat_id == self.current_chat:
            self.refresh_all()

    def came_deleted(self, chat_id, ids):
        self.media_deleted(chat_id, ids)
        if chat_id == self.current_chat:
            self.remove_messages(ids)
            if any(m["id"] in ids for m in self.pinned):
                self.pinned = [m for m in self.pinned if m["id"] not in ids]
                self.show_pinned()

    def came_sent(self, chat_id, old, m):
        """A message on its way has arrived, and has its final number."""
        if chat_id != self.current_chat:
            return
        row = self.message_rows.pop(old, None)
        self.properties.pop(old, None)
        if row is None:
            return
        row.key, row.place = m["id"], (m["id"], 0)
        self.message_rows[m["id"]] = row
        if self.chosen_messages and old in self.chosen_messages:
            self.chosen_messages = (self.chosen_messages - {old}) | {m["id"]}
        if self.reply_to == old and not self.reply_chat:
            self.reply_to = m["id"]
        row.set_text(self.words_of(m))
        self.message_list.invalidate_sort()
        self.update_lines()
        if self.message_list.get_selected_row() is row:
            self.want_properties(m["id"])
            self.update_message_buttons()

    def came_failed(self, chat_id, old, m, error):
        self.came_sent(chat_id, old, m)
        where = "" if chat_id == self.current_chat else " in " + self.model.chat(chat_id)
        self.announce("Your message%s was not sent. %s" % (where, wording.error_words(error)))

    def service_notice(self, words, not_safe):
        """What Telegram wants to be shown at once. With not_safe it says
        that somebody else may have this login: then you can end it."""
        account = self.app.account
        if not not_safe:
            self.text_dialog("Telegram says", words)
        elif self.question("Telegram says", words, (("_Log out", 1),)):
            account.destroy()
        return False

    # ---------- in front, closing ----------
    def on_active(self, *_):
        self.last_used = time.monotonic()
        self.app.check_online()
        if self.is_active():
            # A screen reader says where the keyboard is again.
            self.on_focus(self, self.get_focus())
        if self.is_active() and self.current_chat and self.page() == "chat":
            row = self.message_list.get_selected_row()
            if row is not None and row.key:
                self.mark_read(row.key)

    def key_close_window(self):
        self.close()

    def key_quit(self):
        self.app.quit_all()

    def on_close(self, *_):
        if self.app.account.adding:
            self.app.stop_adding()          # it goes on with the ones that are there
        if not self.app.account.ready():
            return False
        self.stop_recording()
        self.stop_playing()
        self.save_draft()
        self.hide()
        if not self.told_background:
            self.told_background = True
            notices.speak("Sona Telegram keeps running, so you hear new messages. "
                          "Control+Q in its window quits it.")
        return True
