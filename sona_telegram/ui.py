# Sona Telegram: the window.
#
# Plain GTK 3 parts that a screen reader reads: a list of chats, a list
# of messages, labelled boxes and buttons. What is said goes through the
# window's accessibility "announcement", so the screen reader says it in
# its own voice. keys.py says which key does what.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import os
import shutil
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, GLib, GObject, Gtk  # noqa: E402

from . import __version__, autostart, config, keys, notices, wording  # noqa: E402
from .model import attachment, editable_text, is_voice  # noqa: E402
from .screens import SharedScreens  # noqa: E402
from .shared import can_play  # noqa: E402
from .widgets import (TextRow, button, button_row, choice_box, describe, framed,  # noqa: E402
                      label, read_only_text)

TITLE = "Sona Telegram"
CAN_ANNOUNCE = "announcement" in GObject.signal_list_names(Atk.Object)

AUTH_WORDS = {
    "authorizationStateWaitTdlibParameters": "Starting Telegram.",
    "authorizationStateLoggingOut": "Logging out.",
    "authorizationStateClosing": "Closing.",
    "authorizationStateClosed": "Closed.",
}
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
    state = event.state
    return (name, bool(state & Gdk.ModifierType.CONTROL_MASK),
            bool(state & Gdk.ModifierType.SHIFT_MASK), bool(state & Gdk.ModifierType.MOD1_MASK))


class Window(SharedScreens, Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=TITLE)
        self.app = app
        self.model = app.model
        self.set_default_size(760, 560)
        self.set_icon_name("sona-telegram")
        self.chat_rows = {}
        self.message_rows = {}
        self.current_chat = 0
        self.reply_to = 0
        self.editing = 0
        self.matches = []
        self.match_index = 0
        self.loading = False
        self.no_older = False
        self.sort_waiting = False
        self.step = None
        self.told_background = False
        self.record_pending = False
        self.waiting_for_chats = False

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(self.menubar(), False, False, 0)
        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        box.pack_start(self.stack, True, True, 0)
        self.status = label("")
        self.status.set_margin_start(8)
        self.status.set_margin_bottom(4)
        box.pack_start(self.status, False, False, 0)
        self.add(box)

        self.stack.add_named(self.wait_page(), "wait")
        self.stack.add_named(self.missing_page(), "missing")
        self.stack.add_named(self.login_page(), "login")
        self.stack.add_named(self.chats_page(), "chats")
        self.stack.add_named(self.chat_page(), "chat")
        self.stack.add_named(self.media_page(), "media")
        self.stack.add_named(self.info_page(), "info")
        self.target = 0
        self.key_char = ""

        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", self.on_close)
        self.connect("set-focus", self.on_focus)
        self.connect("notify::is-active", self.on_active)
        self.connect("destroy", lambda *_: setattr(app, "window", None))
        box.show_all()
        self.search_bar.hide()
        self.state_label.hide()
        self.cancel_button.hide()
        self.screens_shown()

    # ---------- telling ----------
    def announce(self, text):
        """Said by the screen reader, in its own voice."""
        if not text:
            return
        notices.test_log("SAY", text)
        if CAN_ANNOUNCE:
            self.get_accessible().emit("announcement", text)
        else:
            notices.speak(text)

    def on_focus(self, _window, widget):
        if widget is not None and os.environ.get("SONA_TELEGRAM_TEST_LOG"):
            acc = widget.get_accessible()
            line = "%s|%s" % (acc.get_role().value_nick.replace("-", " "), acc.get_name() or "")
            if widget.get_tooltip_text():
                line += "|" + widget.get_tooltip_text()
            notices.test_log("FOCUS", line)

    def show_page(self, name):
        if self.stack.get_visible_child_name() != name:
            # Else GTK puts the keyboard on the new page's first part for a
            # moment, and a screen reader says that before the right one.
            self.set_focus(None)
            self.stack.set_visible_child_name(name)
            notices.test_log("PAGE", name)

    # ---------- menus ----------
    def menubar(self):
        bar = Gtk.MenuBar()

        def menu(title, items):
            top = Gtk.MenuItem.new_with_mnemonic(title)
            sub = Gtk.Menu()
            for entry in items:
                if entry is None:
                    sub.append(Gtk.SeparatorMenuItem())
                    continue
                text, callback = entry[:2]
                item = Gtk.MenuItem.new_with_mnemonic(text)
                item.connect("activate", lambda _i, cb=callback: cb())
                if len(entry) > 2:
                    # Shown and read with the item; the key itself is
                    # keys.py's, so it works where it should.
                    key, mods = Gtk.accelerator_parse(entry[2])
                    item.get_child().set_accel(key, mods)
                sub.append(item)
            top.set_submenu(sub)
            bar.append(top)
        menu("_Telegram", [("Shared _media", self.key_shared_media, "<Control>m"),
                           ("Chat _info", self.key_chat_info, "<Control>i"), None,
                           ("_Settings", self.settings_dialog), ("_Log out", self.log_out),
                           ("_Quit", self.app.quit_all, "<Control>q")])
        menu("_Help", [("_Keys", self.help, "F1"), ("_About", self.about)])
        return bar

    # ---------- pages ----------
    def page_box(self, heading):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)
        h = label("")
        h.set_markup("<span size='x-large' weight='bold'>%s</span>" % GLib.markup_escape_text(heading))
        box.pack_start(h, False, False, 0)
        return box, h

    def wait_page(self):
        box, _ = self.page_box(TITLE)
        self.wait_label = label("Starting Telegram.")
        box.pack_start(self.wait_label, False, False, 0)
        return box

    def missing_page(self):
        box, _ = self.page_box("A Telegram API ID is needed")
        self.missing_text, sc = read_only_text("What is missing", "")
        box.pack_start(sc, True, True, 0)
        row = Gtk.Box(spacing=8)
        again = Gtk.Button.new_with_mnemonic("T_ry again")
        again.connect("clicked", lambda *_: self.app.check_api())
        folder = Gtk.Button.new_with_mnemonic("Open the _folder")
        folder.connect("clicked", lambda *_: self.open_config_folder())
        row.pack_start(again, False, False, 0)
        row.pack_start(folder, False, False, 0)
        box.pack_start(row, False, False, 0)
        return box

    def show_missing(self, problem, fetched=False):
        self.missing_text.get_buffer().set_text(config.missing_api_words(problem, fetched))
        self.show_page("missing")
        notices.test_log("MISSING", "fetch failed" if fetched else "no API ID")
        self.missing_text.grab_focus()

    def open_config_folder(self):
        folder = config.private_dir(config.config_dir())
        notices.start(["xdg-open", folder])

    def login_page(self):
        box, _ = self.page_box("Log in to Telegram")
        self.login_info = label("")
        box.pack_start(self.login_info, False, False, 0)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        self.login_rows = {}
        steps = [
            ("phone", "_Phone number:", "Your phone number with its country code, like +1 555 123 4567"),
            ("code", "_Code from Telegram:", ""),
            ("password", "Two-step _password:", ""),
            ("email", "_Email address:", "Telegram asks for an email address for logging in"),
            ("email_code", "Code from the _email:", ""),
        ]
        for n, (step, text, hint) in enumerate(steps):
            lab = label(text, mnemonic=True, wrap=False)
            entry = Gtk.Entry()
            entry.set_hexpand(True)
            entry.set_activates_default(True)
            entry.get_accessible().set_name(text.replace("_", "").rstrip(":"))
            if hint:
                entry.set_placeholder_text(hint)
                entry.get_accessible().set_description(hint)
            if step == "password":
                entry.set_visibility(False)
                entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            elif step in ("phone",):
                entry.set_input_purpose(Gtk.InputPurpose.PHONE)
            elif step in ("code", "email_code"):
                entry.set_input_purpose(Gtk.InputPurpose.DIGITS)
            lab.set_mnemonic_widget(entry)
            grid.attach(lab, 0, n, 1, 1)
            grid.attach(entry, 1, n, 1, 1)
            self.login_rows[step] = (lab, entry)
        box.pack_start(grid, False, False, 0)
        self.login_error = label("")
        box.pack_start(self.login_error, False, False, 0)
        row = Gtk.Box(spacing=8)
        self.next_button = Gtk.Button.new_with_mnemonic("_Next")
        self.next_button.set_can_default(True)
        self.next_button.connect("clicked", lambda *_: self.login_next())
        self.resend_button = Gtk.Button.new_with_mnemonic("Send the code a_gain")
        self.resend_button.connect("clicked", lambda *_: self.resend_code())
        self.other_number = Gtk.Button.new_with_mnemonic("Use _another number")
        self.other_number.connect("clicked", lambda *_: self.show_step("phone", ""))
        for b in (self.next_button, self.resend_button, self.other_number):
            row.pack_start(b, False, False, 0)
        box.pack_start(row, False, False, 0)
        return box

    def show_step(self, step, info):
        self.step = step
        self.show_page("login")
        for name, (lab, entry) in self.login_rows.items():
            lab.set_visible(name == step)
            entry.set_visible(name == step)
        self.resend_button.set_visible(step == "code")
        self.other_number.set_visible(step in ("code", "password", "email", "email_code"))
        self.login_info.set_text(info)
        self.login_error.set_text("")
        entry = self.login_rows[step][1]
        # What the step is about is read with the box, as its description.
        hint = info or entry.get_placeholder_text() or ""
        entry.get_accessible().set_description(hint)
        notices.test_log("INFO", hint)
        self.next_button.grab_default()
        entry.grab_focus()

    def login_next(self):
        if not self.step:
            return
        entry = self.login_rows[self.step][1]
        value = entry.get_text().strip()
        if not value:
            self.login_failed({"message": "", "code": 0, "@empty": True})
            return
        queries = {
            "phone": {"@type": "setAuthenticationPhoneNumber", "phone_number": value},
            "code": {"@type": "checkAuthenticationCode", "code": value},
            "password": {"@type": "checkAuthenticationPassword", "password": value},
            "email": {"@type": "setAuthenticationEmailAddress", "email_address": value},
            "email_code": {"@type": "checkAuthenticationEmailCode", "code": {
                "@type": "emailAddressAuthenticationCode", "code": value}},
        }
        self.login_error.set_text("")
        self.next_button.set_sensitive(False)

        def answer(result):
            self.next_button.set_sensitive(True)
            if result.get("@type") == "error":
                self.login_failed(result)
        self.app.client.request(queries[self.step], answer)
        if self.step in ("password", "code", "email_code"):
            entry.set_text("")

    def login_failed(self, error):
        words = ("Type something first." if error.get("@empty")
                 else wording.error_words(error))
        self.login_error.set_text(words)
        self.announce(words)
        entry = self.login_rows[self.step][1]
        entry.grab_focus()

    def resend_code(self):
        def answer(result):
            words = (wording.error_words(result) if result.get("@type") == "error"
                     else "Telegram is sending the code again.")
            self.login_error.set_text(words)
            self.announce(words)
        self.app.client.request({"@type": "resendAuthenticationCode",
                                 "reason": {"@type": "resendCodeReasonUserRequest"}}, answer)

    def show_auth(self, state):
        kind = state.get("@type", "")
        if kind == "authorizationStateWaitPhoneNumber":
            self.show_step("phone", "Type your phone number with its country code, and press Enter.")
        elif kind == "authorizationStateWaitCode":
            self.show_step("code", wording.code_type_words(state.get("code_info"), self.app.client.td.execute)
                           + " Type the code, and press Enter.")
        elif kind == "authorizationStateWaitPassword":
            hint = state.get("password_hint")
            self.show_step("password", "Your account has a two-step verification password. Type it, "
                           "and press Enter." + (" Its hint: %s." % hint if hint else ""))
        elif kind == "authorizationStateWaitEmailAddress":
            self.show_step("email", "Telegram asks for an email address for logging in. Type it, "
                           "and press Enter.")
        elif kind == "authorizationStateWaitEmailCode":
            self.show_step("email_code", "Telegram sent a code to your email. Type it, and press Enter.")
        elif kind == "authorizationStateWaitRegistration":
            self.wait(
                "This phone number has no Telegram account yet. Make one with the Telegram app "
                "on a phone first, then log in here.", speak=True)
        elif kind == "authorizationStateWaitOtherDeviceConfirmation":
            self.wait("Telegram asks you to confirm this login on another device.", speak=True)
        elif kind == "authorizationStateReady":
            self.step = None
            self.show_chats(focus=True)
        else:
            self.wait(AUTH_WORDS.get(kind, "Starting Telegram."))

    def wait(self, text, speak=False):
        self.wait_label.set_text(text)
        self.show_page("wait")
        if speak:
            self.announce(text)

    # ---------- chats ----------
    def chats_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        row = Gtk.Box(spacing=8)
        lab = label("_Search chats:", mnemonic=True, wrap=False)
        self.filter = Gtk.SearchEntry()
        self.filter.get_accessible().set_name("Search chats")
        self.filter.set_hexpand(True)
        lab.set_mnemonic_widget(self.filter)
        self.filter.connect("search-changed", lambda *_: self.filter_changed())
        self.filter.connect("activate", lambda *_: self.to_chats())
        row.pack_start(lab, False, False, 0)
        row.pack_start(self.filter, True, True, 0)
        box.pack_start(row, False, False, 0)
        self.chat_list = Gtk.ListBox()
        self.chat_list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.chat_list.get_accessible().set_name("Chats")
        ph = label("No chats yet.")
        ph.show()
        self.chat_list.set_placeholder(ph)
        self.chat_list.set_sort_func(self.chat_sort)
        self.chat_list.set_filter_func(self.chat_filter)
        self.chat_list.connect("row-activated", lambda _l, r: self.open_chat(r.key))
        self.chat_list.connect("focus-out-event", lambda *_: self.sort_now() and False)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_vexpand(True)
        sc.set_can_focus(False)
        sc.add(self.chat_list)
        box.pack_start(sc, True, True, 0)
        self.open_chat_button = button("_Open chat", self.open_selected_chat, "Enter, in the list of chats")
        box.pack_start(button_row(
            self.open_chat_button,
            button("Shared _media", self.key_shared_media, "Control+M",
                   "The photos, files, links, music and more of the selected chat."),
            button("Chat _info", self.key_chat_info, "Control+I",
                   "What the selected chat is about, its link and its members.")), False, False, 0)
        return box

    def open_selected_chat(self):
        row = self.chat_list.get_selected_row()
        if row is None or not row.get_child_visible():
            self.announce("Choose a chat first.")
            return
        self.open_chat(row.key)

    def chat_sort(self, a, b):
        oa, ob = self.model.order(a.key), self.model.order(b.key)
        return (ob > oa) - (ob < oa)

    def chat_filter(self, row):
        words = self.filter.get_text().strip().lower()
        return not words or words in (self.model.chat(row.key) or "").lower()

    def filter_changed(self):
        self.chat_list.invalidate_filter()
        if self.filter.get_text().strip():
            shown = sum(1 for r in self.chat_list.get_children() if self.chat_filter(r))
            self.announce(wording.plural(shown, "chat") + " found.")

    def to_chats(self):
        row = self.chat_list.get_selected_row()
        if row is None or not row.get_child_visible() or not self.chat_filter(row):
            row = next((r for r in self.chat_list.get_children() if self.chat_filter(r)), None)
        if row is not None:
            self.chat_list.select_row(row)
            row.grab_focus()
        else:
            self.chat_list.grab_focus()

    def sort_now(self):
        if self.sort_waiting:
            self.sort_waiting = False
            self.chat_list.invalidate_sort()
        return False

    def update_chat(self, chat_id, resort=False):
        order = self.model.order(chat_id)
        row = self.chat_rows.get(chat_id)
        if order <= 0:
            if row is not None:
                self.chat_list.remove(row)
                del self.chat_rows[chat_id]
            return
        words = self.model.chat_words(chat_id)
        if row is None:
            row = TextRow(chat_id, words)
            row.show_all()
            self.chat_rows[chat_id] = row
            self.chat_list.add(row)
            if self.waiting_for_chats:
                # A moment, so that the first few chats are all there.
                GLib.timeout_add(300, self.first_chat_came)
        elif row.text != words:
            row.set_text(words)
        if resort:
            # Not while you go through the list: the chat under you would move.
            if self.chat_list.get_focus_child() is not None:
                self.sort_waiting = True
            else:
                self.chat_list.invalidate_sort()
        if chat_id == self.current_chat:
            self.chat_heading.set_text(self.model.chat(chat_id))

    def show_chats(self, focus=False, chat_id=0):
        self.show_page("chats")
        self.sort_now()
        if not focus:
            return
        row = self.chat_rows.get(chat_id)
        if row is None:
            row = self.chat_list.get_selected_row() or self.chat_list.get_row_at_index(0)
        if row is not None:
            self.chat_list.select_row(row)
            row.grab_focus()
        else:
            # The chats are still coming: the first one gets the keyboard
            # when it is there (first_chat_came).
            self.waiting_for_chats = True
            self.chat_list.set_can_focus(True)
            self.chat_list.grab_focus()

    def first_chat_came(self):
        if not self.waiting_for_chats:
            return False
        self.waiting_for_chats = False
        here = self.get_focus() is self.chat_list
        self.chat_list.set_can_focus(False)
        if here:
            self.chat_list.invalidate_sort()
            row = self.chat_list.get_row_at_index(0)
            if row is not None:
                self.chat_list.select_row(row)
                row.grab_focus()
        return False

    # ---------- a chat ----------
    def chat_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        self.chat_heading = label("")
        box.pack_start(self.chat_heading, False, False, 0)
        self.search_bar = Gtk.Box(spacing=8)
        lab = label("Search this _chat:", mnemonic=True, wrap=False)
        self.search_entry = Gtk.Entry()
        self.search_entry.get_accessible().set_name("Search this chat")
        self.search_entry.set_hexpand(True)
        lab.set_mnemonic_widget(self.search_entry)
        self.search_bar.pack_start(lab, False, False, 0)
        self.search_bar.pack_start(self.search_entry, True, True, 0)
        for b in (button("Find", self.key_find_in_chat, "Enter, in the search box"),
                  button("Next older match", self.key_next_match, "F3"),
                  button("Next newer match", self.key_previous_match, "Shift+F3"),
                  button("Close search", self.key_close_search, "Escape")):
            self.search_bar.pack_start(b, False, False, 0)
        box.pack_start(self.search_bar, False, False, 0)

        self.message_list = Gtk.ListBox()
        self.message_list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        # Linda searches a GTK 3 list box by first letter, and would take
        # R and E for that. With the plain role "list" it reads the list
        # the same, and leaves its letter keys to this window.
        self.message_list.get_accessible().set_role(Atk.Role.LIST)
        self.message_list.get_accessible().set_name("Messages")
        self.message_list.set_sort_func(lambda a, b: (a.key > b.key) - (a.key < b.key))
        self.message_list.connect("row-selected", self.message_selected)
        self.message_placeholder = label("Loading messages.")
        self.message_placeholder.show()
        self.message_list.set_placeholder(self.message_placeholder)
        self.message_scroll = Gtk.ScrolledWindow()
        self.message_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.message_scroll.set_vexpand(True)
        self.message_scroll.set_can_focus(False)
        self.message_scroll.add(self.message_list)
        box.pack_start(self.message_scroll, True, True, 0)

        self.state_label = label("")
        self.state_label.set_hexpand(True)
        # Stops a reply, an edit or a recording, as Escape does.
        self.cancel_button = button("Stop", self.cancel_clicked, "Escape")
        row = Gtk.Box(spacing=8)
        row.pack_start(self.state_label, True, True, 0)
        row.pack_start(self.cancel_button, False, False, 0)
        box.pack_start(row, False, False, 0)
        lab = label("_Message:", mnemonic=True, wrap=False)
        self.composer = Gtk.TextView()
        self.composer.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.composer.set_accepts_tab(False)
        self.composer.get_accessible().set_name("Message")
        lab.set_mnemonic_widget(self.composer)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(60)
        sc.add(self.composer)
        box.pack_start(lab, False, False, 0)
        box.pack_start(sc, False, False, 0)
        self.send_button = button("_Send", self.send, "Enter, in the message box")
        self.voice_button = button("_Voice message", self.record, "Control+R",
                                   "Records a voice message. Press it again to send it.")
        box.pack_start(button_row(self.send_button, self.voice_button), False, False, 0)
        self.play_button = button("_Play", self.play_clicked, "Space or Enter, on a voice message",
                                  "Plays the selected voice message or music. Press it again to stop.")
        box.pack_start(framed("The selected message", button_row(
            button("_Reply", self.key_reply, "R, in the list of messages"),
            button("_Edit", self.key_edit, "E, in the list of messages", "Edits your own message."),
            button("_Delete", self.key_delete, "Delete, in the list of messages"),
            self.play_button,
            button("_Open attachment", self.key_open_attachment, "Control+O"),
            button("Save _attachment", self.key_save_attachment, "Control+S",
                   "Saves it in your Downloads folder."),
            button("Say a_gain", self.key_repeat, "F2"))), False, False, 0)
        self.back_button = button("_Back to chats", self.back, "Escape")
        box.pack_start(button_row(
            button("O_lder messages", self.load_older, "Up, on the first message"),
            button("Ne_west message", self.key_newest, "Control+End"),
            button("_Find in this chat", self.key_search, "Control+F"),
            button("Shared media", self.key_shared_media, "Control+M",
                   "This chat's photos, files, links, music and more."),
            button("Chat _info", self.key_chat_info, "Control+I",
                   "What this chat is about, its link and its members."),
            self.back_button), False, False, 0)
        return box

    def open_chat(self, chat_id, target=0):
        """Opens a chat; at the message target, when it is given (from
        Shared media)."""
        self.target = target
        if self.current_chat and self.current_chat != chat_id:
            self.leave_chat()
        self.current_chat = chat_id
        self.model.open_chat = chat_id
        self.model.messages = {}
        for row in self.message_list.get_children():
            self.message_list.remove(row)
        self.message_rows = {}
        self.stop_reply_edit(quiet=True)
        self.composer.get_buffer().set_text("")
        self.no_older = False
        self.matches = []
        self.search_bar.hide()
        title = self.model.chat(chat_id)
        self.chat_heading.set_text(title)
        self.message_list.get_accessible().set_name("Messages in " + title)
        self.message_placeholder.set_text("Loading messages.")
        self.show_page("chat")
        # The list has the keyboard while its messages load.
        self.message_list.grab_focus()
        self.app.client.request({"@type": "openChat", "chat_id": chat_id})
        self.load_history(first=True)

    def leave_chat(self):
        if not self.current_chat:
            return
        self.app.recorder.cancel()
        self.record_pending = False
        self.recording_ended()
        self.stop_playing()
        self.app.client.request({"@type": "closeChat", "chat_id": self.current_chat})
        self.current_chat = 0
        self.model.open_chat = 0
        self.model.messages = {}

    def load_history(self, first=False, rounds=0, older=False):
        chat_id = self.current_chat
        oldest = min(self.model.messages) if self.model.messages else 0
        self.loading = True

        def answer(result):
            if chat_id != self.current_chat:
                return
            self.loading = False
            if result.get("@type") == "error":
                self.message_placeholder.set_text(wording.error_words(result))
                self.announce(wording.error_words(result))
                return
            got = result.get("messages") or []
            added = self.model.add_history(chat_id, got)
            for m in added:
                self.add_message_row(m)
            if not got:
                self.no_older = True
            if first:
                chat = self.model.chats.get(chat_id) or {}
                want_back_to = chat.get("last_read_inbox_message_id", 0)
                # Keep loading until the first unread message is there
                # (TDLib gives a few at a time), within reason.
                if got and rounds < 6 and (len(self.model.messages) < 30 or (
                        chat.get("unread_count") and self.model.messages
                        and min(self.model.messages) > want_back_to)):
                    self.load_history(first=True, rounds=rounds + 1)
                    return
                self.history_ready()
            elif older:
                if added:
                    self.announce(wording.plural(len(added), "older message") + " loaded.")
                else:
                    self.announce("This is the first message of the chat.")
        self.app.client.request({"@type": "getChatHistory", "chat_id": chat_id,
                                 "from_message_id": oldest, "offset": 0, "limit": 50,
                                 "only_local": False}, answer)

    def history_ready(self):
        if self.target:
            target, self.target = self.target, 0
            self.go_to_message(target)
            return
        if not self.model.messages:
            self.message_placeholder.set_text("No messages yet.")
            self.composer.grab_focus()
            return
        target = self.model.first_unread(self.current_chat)
        if target is None:
            saved = self.app.positions.get(self.current_chat)
            target = self.model.find(saved)
        if target is None:
            target = self.model.sorted_messages()[-1]
        self.focus_message(target["id"])

    def focus_message(self, message_id):
        row = self.message_rows.get(message_id)
        if row is None:
            return False
        self.message_list.select_row(row)
        row.grab_focus()
        return True

    def add_message_row(self, message):
        row = TextRow(message["id"], self.model.message_words(message))
        row.show_all()
        self.message_rows[message["id"]] = row
        self.message_list.add(row)
        # Replies to this one say what they reply to now.
        for other in self.model.messages.values():
            r = (other.get("reply_to") or {})
            if r.get("message_id") == message["id"] and other["id"] in self.message_rows:
                self.refresh_message(other["id"])
        return row

    def refresh_message(self, message_id):
        row = self.message_rows.get(message_id)
        m = self.model.find(message_id)
        if row is not None and m is not None:
            row.set_text(self.model.message_words(m))

    def selected_message(self):
        row = self.message_list.get_selected_row()
        return self.model.find(row.key) if row is not None else None

    def message_selected(self, _list, row):
        if row is None or not self.current_chat:
            return
        self.app.positions.put(self.current_chat, row.key)
        if self.is_active():
            self.mark_read(row.key)

    def mark_read(self, message_id):
        ids = self.model.unread_up_to(self.current_chat, message_id)
        if ids:
            self.app.client.request({"@type": "viewMessages", "chat_id": self.current_chat,
                                     "message_ids": ids,
                                     "source": {"@type": "messageSourceChatHistory"},
                                     "force_read": True})
            chat = self.model.chats.get(self.current_chat)
            if chat is not None:
                chat["last_read_inbox_message_id"] = max(ids)

    def on_active(self, *_):
        if self.is_active() and self.current_chat and self.stack.get_visible_child_name() == "chat":
            row = self.message_list.get_selected_row()
            if row is not None:
                self.mark_read(row.key)

    def reading(self, chat_id):
        """Whether you are in this chat, with this window in front."""
        return (self.is_active() and chat_id == self.current_chat
                and self.stack.get_visible_child_name() == "chat")

    def message_arrived(self, m):
        """A new message in the chat you have open, window in front."""
        if m.get("is_outgoing"):
            return
        if self.app.settings["speak"] != "off":
            self.announce(self.model.message_words(m))
        self.mark_read(m["id"])

    # ---------- updates from Telegram ----------
    def events(self, events):
        for event in events:
            kind = event[0]
            if kind == "deleted":
                self.media_deleted(event[1], event[2])
            if kind in ("chat", "order"):
                self.update_chat(event[1], resort=kind == "order")
            elif kind == "auth":
                if not self.app.api:
                    continue
                self.show_auth(event[1])
            elif kind == "connection":
                self.status.set_text(CONNECTION_WORDS.get(event[1], ""))
            elif kind == "new":
                m = event[1]
                if m.get("chat_id") == self.current_chat and m["id"] not in self.message_rows:
                    self.add_message_row(m)
                    self.message_placeholder.set_text("No messages yet.")
            elif kind == "changed" and event[1] == self.current_chat:
                self.refresh_message(event[2])
            elif kind == "deleted" and event[1] == self.current_chat:
                self.remove_messages(event[2])
            elif kind in ("sent", "failed") and event[1] == self.current_chat:
                old, m = event[2], event[3]
                row = self.message_rows.pop(old, None)
                if row is not None:
                    row.key = m["id"]
                    self.message_rows[m["id"]] = row
                    row.set_text(self.model.message_words(m))
                    self.message_list.invalidate_sort()
                if kind == "failed":
                    self.announce("Your message was not sent. " + wording.error_words(event[4]))

    def remove_messages(self, ids):
        selected = self.message_list.get_selected_row()
        # is_focus, not has_focus: the question "Delete this message?" may
        # still be in front when Telegram has deleted it.
        had_focus = selected is not None and selected.is_focus()
        for i in ids:
            row = self.message_rows.pop(i, None)
            if row is None:
                continue
            if row is selected:
                index = row.get_index()
                self.message_list.remove(row)
                nxt = (self.message_list.get_row_at_index(index)
                       or self.message_list.get_row_at_index(index - 1))
                if nxt is not None:
                    self.message_list.select_row(nxt)
                    if had_focus:
                        nxt.grab_focus()
                elif had_focus:
                    self.composer.grab_focus()
                selected = nxt
            else:
                self.message_list.remove(row)
        if not self.message_rows:
            self.message_placeholder.set_text("No messages yet.")

    # ---------- keys ----------
    def place(self):
        focus = self.get_focus()
        page = self.stack.get_visible_child_name()
        if focus is None:
            return page
        if focus is self.filter:
            return "filter"
        if focus is self.chat_list or focus.is_ancestor(self.chat_list):
            return "chats"
        if focus is self.message_list or focus.is_ancestor(self.message_list):
            return "messages"
        if focus is self.composer:
            return "composer"
        if focus is self.search_entry:
            return "search"
        if focus.is_ancestor(self.search_bar):
            return "search_buttons"
        if page == "chats":
            return "chats_page"
        return self.screens_place(focus) or page

    def on_key(self, _window, event):
        name, ctrl, shift, alt = key_parts(event)
        self.key_char = chr(Gdk.keyval_to_unicode(event.keyval) or 32).strip()
        place = self.place()
        what = keys.action(place, name, ctrl, shift, alt)
        if what is None:
            return False
        if what in ("back", "leave_composer", "close_search", "media_back", "info_back"):
            # The first Escape stops what is going on.
            if self.app.recorder.recording or self.record_pending:
                self.app.recorder.cancel()
                self.recording_ended()
                self.announce("Voice message thrown away.")
                return True
            if self.stop_playing():
                self.announce("Stopped.")
                return True
        handler = getattr(self, "key_" + what, None)
        if handler is None:
            return False
        return handler() is not False

    def key_tab_out(self):
        if self.screens_tab(1):
            return
        if self.place() == "chats":
            self.open_chat_button.grab_focus()
        else:
            self.composer.grab_focus()

    def key_tab_back(self):
        if self.screens_tab(-1):
            return
        if self.place() == "chats":
            self.filter.grab_focus()
        elif self.search_bar.get_visible():
            self.search_entry.grab_focus()
        else:
            self.back_button.grab_focus()

    def key_help(self):
        self.help()

    def key_quit(self):
        self.app.quit_all()

    def key_find_chat(self):
        self.filter.grab_focus()

    def key_clear_filter(self):
        if self.filter.get_text():
            self.filter.set_text("")
            self.announce("Search cleared.")
        self.to_chats()

    def key_to_chats(self):
        self.to_chats()

    def key_open_chat(self):
        row = self.chat_list.get_selected_row()
        if row is None:
            return False
        self.open_chat(row.key)

    def key_compose(self):
        self.composer.grab_focus()

    def key_back(self):
        chat_id = self.current_chat
        self.leave_chat()
        self.show_chats(focus=True, chat_id=chat_id)

    def back(self):
        self.key_back()

    def key_leave_composer(self):
        if self.reply_to or self.editing:
            self.stop_reply_edit()
            return
        if not self.focus_message(getattr(self.message_list.get_selected_row(), "key", 0)):
            if self.message_rows:
                self.message_list.grab_focus()
            else:
                # No messages to go back to: back to the chats.
                self.key_back()

    def key_maybe_older(self):
        row = self.message_list.get_selected_row()
        if row is None or row.get_index() != 0:
            return False
        if self.no_older:
            self.announce("This is the first message of the chat.")
        elif not self.loading:
            self.announce("Loading older messages.")
            self.load_history(older=True)
        return True

    def key_newest(self):
        rows = self.message_list.get_children()
        if rows:
            last = max(rows, key=lambda r: r.key)
            self.focus_message(last.key)
        else:
            self.announce(self.message_placeholder.get_text())

    def load_older(self):
        """The Older messages button: as Up on the first message."""
        if not self.current_chat:
            return
        if self.no_older:
            self.announce("This is the first message of the chat.")
        elif not self.loading:
            self.announce("Loading older messages.")
            self.load_history(older=True)

    def need_message(self):
        """The selected message, for a button; None, and said, if none is."""
        m = self.selected_message()
        if m is None:
            self.announce("Choose a message first.")
        return m

    def key_repeat(self):
        m = self.need_message()
        if m is not None:
            self.announce(self.model.message_words(m))

    def key_reply(self):
        m = self.need_message()
        if m is None:
            return
        self.stop_reply_edit(quiet=True)
        self.reply_to = m["id"]
        who = wording.sender_words(m, self.model)
        said = wording.shorten(wording.content_words(m.get("content"), self.model, who), 60)
        self.set_composer_state("Replying to %s: %s" % (who, said), "Message, replying to " + who)
        self.composer.grab_focus()

    def key_edit(self):
        m = self.need_message()
        if m is None:
            return
        text = editable_text(m)
        if text is None:
            self.announce("You can only edit your own text messages.")
            return
        self.stop_reply_edit(quiet=True)
        self.editing = m["id"]
        buf = self.composer.get_buffer()
        buf.set_text(text)
        buf.place_cursor(buf.get_end_iter())
        self.set_composer_state("Editing your message. Enter saves it, Escape stops editing.",
                                "Message, editing your message")
        self.composer.grab_focus()

    def set_composer_state(self, shown, name):
        self.state_label.set_text(shown + " Escape stops it." if "Escape" not in shown else shown)
        self.state_label.show()
        self.composer.get_accessible().set_name(name)
        self.update_cancel()

    def update_cancel(self):
        """The button beside what is going on: it stops a recording, an
        edit or a reply, as Escape does."""
        if self.app.recorder.recording or self.record_pending:
            text = "Throw away the voice message"
        elif self.editing:
            text = "Stop editing"
        elif self.reply_to:
            text = "Stop replying"
        else:
            self.cancel_button.hide()
            return
        self.cancel_button.set_label(text)
        self.cancel_button.show()

    def cancel_clicked(self):
        if self.app.recorder.recording or self.record_pending:
            self.app.recorder.cancel()
            self.recording_ended()
            self.announce("Voice message thrown away.")
        elif self.reply_to or self.editing:
            self.stop_reply_edit()
        self.composer.grab_focus()

    def stop_reply_edit(self, quiet=False):
        was = "Reply stopped." if self.reply_to else "Edit stopped." if self.editing else ""
        if self.editing:
            self.composer.get_buffer().set_text("")
        self.reply_to = 0
        self.editing = 0
        if not self.app.recorder.recording:
            self.state_label.hide()
        self.composer.get_accessible().set_name("Message")
        self.update_cancel()
        if was and not quiet:
            self.announce(was)

    def key_send(self):
        self.send()

    def send(self):
        if not self.current_chat:
            return
        buf = self.composer.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
        if not text:
            self.announce("The message box is empty.")
            return
        content = {"@type": "inputMessageText",
                   "text": {"@type": "formattedText", "text": text}}
        chat_id = self.current_chat
        if self.editing:
            query = {"@type": "editMessageText", "chat_id": chat_id, "message_id": self.editing,
                     "input_message_content": content}
            done = "Saved."
        else:
            query = {"@type": "sendMessage", "chat_id": chat_id, "input_message_content": content}
            if self.reply_to:
                query["reply_to"] = {"@type": "inputMessageReplyToMessage",
                                     "message_id": self.reply_to}
            done = "Sent."
        buf.set_text("")
        self.stop_reply_edit(quiet=True)

        def answer(result):
            if result.get("@type") == "error":
                if chat_id == self.current_chat and not self.composer_text():
                    self.composer.get_buffer().set_text(text)
                self.announce("Not sent. " + wording.error_words(result))
            else:
                self.announce(done)
        self.app.client.request(query, answer)

    def composer_text(self):
        buf = self.composer.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)

    def key_newline(self):
        self.composer.get_buffer().insert_at_cursor("\n")

    def key_delete(self):
        m = self.need_message()
        if m is None:
            return
        d = self.dialog(Gtk.MessageDialog(transient_for=self, modal=True,
                                          message_type=Gtk.MessageType.QUESTION,
                                          text="Delete this message?"))
        d.format_secondary_text(wording.shorten(self.model.message_words(m), 200))
        d.add_button("Delete for _everyone", 1)
        d.add_button("Delete for _me only", 2)
        d.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        d.set_default_response(Gtk.ResponseType.CANCEL)
        answer = d.run()
        d.destroy()
        if answer not in (1, 2):
            return

        def done(result):
            if result.get("@type") == "error":
                self.announce(wording.error_words(result))
            else:
                self.announce("Message deleted.")
        self.app.client.request({"@type": "deleteMessages", "chat_id": m["chat_id"],
                                 "message_ids": [m["id"]], "revoke": answer == 1}, done)

    def key_activate(self):
        m = self.selected_message()
        if m is None:
            return
        if is_voice(m):
            self.play_voice(m)
        elif attachment(m)[0]:
            self.announce("Control+O opens it. Control+S saves it in Downloads.")
        else:
            self.key_repeat()

    # ---------- attachments ----------
    def with_file(self, m, then):
        f, name = attachment(m)
        if not f:
            self.announce("This message has no attachment.")
            return
        local = f.get("local") or {}
        if local.get("is_downloading_completed") and os.path.exists(local.get("path", "")):
            then(local["path"], name)
            return
        self.announce("Downloading.")

        def answer(result):
            if result.get("@type") == "error":
                self.announce("It could not be downloaded. " + wording.error_words(result))
                return
            path = (result.get("local") or {}).get("path", "")
            if path and os.path.exists(path):
                then(path, name)
            else:
                self.announce("It could not be downloaded.")
        self.app.client.request({"@type": "downloadFile", "file_id": f.get("id"), "priority": 16,
                                 "offset": 0, "limit": 0, "synchronous": True}, answer)

    def play_voice(self, m):
        """A voice message, or music, played here."""
        chat_id = m["chat_id"]
        what = "voice message" if is_voice(m) else "music"

        def ended():
            self.playing_changed()
            self.announce("End of the %s." % what)

        def play(path, _name):
            if self.app.player.play(path, ended):
                notices.test_log("PLAY", path)
                self.playing_changed()
                self.announce("Playing. Escape stops.")
                self.app.client.request({"@type": "openMessageContent", "chat_id": chat_id,
                                         "message_id": m["id"]})
            else:
                self.announce("The %s can't be played: GStreamer is missing." % what)
        self.with_file(m, play)

    def stop_playing(self):
        """Stops what plays; whether something did."""
        stopped = self.app.player.stop()
        self.playing_changed()
        return stopped

    def playing_changed(self):
        """The Play buttons say Stop playing while something plays."""
        text = "Stop _playing" if self.app.player.playing else "_Play"
        for b in (self.play_button, getattr(self, "media_play_button", None)):
            if b is not None and b.get_label() != text:
                b.set_label(text)
                b.set_use_underline(True)

    def play_clicked(self):
        """The Play button of a chat: plays the selected voice message or
        music, or stops it."""
        if self.stop_playing():
            self.announce("Stopped.")
            return
        m = self.need_message()
        if m is None:
            return
        if can_play(m):
            self.play_voice(m)
        else:
            self.announce("Only voice messages and music play here.")

    def key_open_attachment(self):
        m = self.need_message()
        if m is not None:
            self.open_attachment(m)

    def open_attachment(self, m):
        def opened(path, name):
            notices.test_log("OPEN", name)
            if notices.start(["xdg-open", path]):
                self.announce("Opening %s." % name)
            else:
                self.announce("There is no program to open it.")
        self.with_file(m, opened)

    def key_save_attachment(self):
        m = self.need_message()
        if m is not None:
            self.save_attachment(m)

    def save_attachment(self, m):
        def save(path, name):
            folder = config.downloads_dir()
            try:
                os.makedirs(folder, exist_ok=True)
                base, ext = os.path.splitext(os.path.basename(name) or "file")
                target = os.path.join(folder, base + ext)
                n = 2
                while os.path.exists(target):
                    target = os.path.join(folder, "%s (%d)%s" % (base, n, ext))
                    n += 1
                shutil.copyfile(path, target)
            except OSError as e:
                self.announce("It could not be saved: %s." % e.strerror)
                return
            notices.test_log("SAVED", target)
            self.announce("Saved in %s as %s." % (os.path.basename(folder) or folder,
                                                    os.path.basename(target)))
        self.with_file(m, save)

    # ---------- voice messages ----------
    def key_record(self):
        self.record()

    def record(self):
        rec = self.app.recorder
        if not self.current_chat:
            return
        if self.record_pending:
            self.record_pending = False
            self.recording_ended()
            self.announce("Nothing was recorded.")
            return
        if rec.recording:
            path, seconds = rec.finish()
            self.recording_ended()
            if not path or not os.path.exists(path):
                self.announce("Nothing was recorded.")
                return
            query = {"@type": "sendMessage", "chat_id": self.current_chat,
                     "input_message_content": {
                         "@type": "inputMessageVoiceNote",
                         "voice_note": {"@type": "inputVoiceNote",
                                        "voice_note": {"@type": "inputFileLocal", "path": path},
                                        "duration": seconds, "waveform": ""}}}
            if self.reply_to:
                query["reply_to"] = {"@type": "inputMessageReplyToMessage", "message_id": self.reply_to}
                self.stop_reply_edit(quiet=True)

            def answer(result):
                if result.get("@type") == "error":
                    self.announce("The voice message was not sent. " + wording.error_words(result))
                else:
                    self.announce("Voice message sent, %s." % wording.duration_words(seconds))
            self.app.client.request(query, answer)
            return
        folder = config.private_dir(config.cache_dir())
        path = os.path.join(folder, "voice-%d.ogg" % int(time.time() * 1000))
        self.announce("Recording. Control+R sends it, Escape throws it away.")
        self.voice_button.set_label("Stop and send the _voice message")
        self.voice_button.set_use_underline(True)
        self.state_label.set_text("Recording a voice message.")
        self.state_label.show()

        # The microphone opens a moment later, so the words just said are
        # not in the recording.
        self.record_pending = True
        self.update_cancel()

        def begin():
            if self.record_pending:
                self.record_pending = False
                try:
                    rec.start(path)
                except (RuntimeError, OSError, GLib.Error) as e:
                    self.recording_ended()
                    self.announce("Recording did not start. %s" % e)
                    return False
                notices.test_log("RECORDING", "started")
                GLib.timeout_add_seconds(1, self.recording_tick)
            return False
        GLib.timeout_add(1200, begin)

    def recording_tick(self):
        if not self.app.recorder.recording:
            return False
        self.state_label.set_text("Recording a voice message: %s. Control+R sends it, "
                                  "Escape throws it away."
                                  % wording.duration_words(self.app.recorder.seconds()))
        return True

    def recording_ended(self):
        self.record_pending = False
        self.voice_button.set_label("_Voice message")
        self.voice_button.set_use_underline(True)
        self.update_cancel()
        if self.reply_to or self.editing:
            return
        self.state_label.hide()

    # ---------- search in a chat ----------
    def key_search(self):
        self.search_bar.show()
        self.search_entry.grab_focus()

    def key_close_search(self):
        self.search_bar.hide()
        self.matches = []
        if not self.focus_message(getattr(self.message_list.get_selected_row(), "key", 0)):
            self.message_list.grab_focus()

    def key_find_in_chat(self):
        words = self.search_entry.get_text().strip()
        if not words:
            self.announce("Type what to look for.")
            return
        chat_id = self.current_chat

        def answer(result):
            if chat_id != self.current_chat:
                return
            if result.get("@type") == "error":
                self.announce(wording.error_words(result))
                return
            self.matches = [m["id"] for m in result.get("messages") or []]
            self.match_index = 0
            if not self.matches:
                self.announce("Nothing found.")
                return
            self.announce(wording.plural(len(self.matches), "message") + " found. F3 goes to the next.")
            self.go_to_match()
        self.app.client.request({"@type": "searchChatMessages", "chat_id": chat_id, "query": words,
                                 "from_message_id": 0, "offset": 0, "limit": 100}, answer)

    def key_next_match(self):
        return self.step_match(1)

    def key_previous_match(self):
        return self.step_match(-1)

    def step_match(self, step):
        if not self.matches:
            self.announce("Search first, with Control+F.")
            return
        new = self.match_index + step
        if not 0 <= new < len(self.matches):
            self.announce("No more found.")
            return
        self.match_index = new
        self.go_to_match()

    def go_to_match(self):
        self.go_to_message(self.matches[self.match_index])

    def go_to_message(self, mid):
        if self.focus_message(mid):
            return
        chat_id = self.current_chat

        # Not loaded yet: load the messages around it.
        def answer(result):
            if chat_id != self.current_chat:
                return
            if result.get("@type") == "error":
                self.announce(wording.error_words(result))
                return
            for m in self.model.add_history(chat_id, result.get("messages") or []):
                self.add_message_row(m)
            if not self.focus_message(mid):
                self.announce("That message is not in the chat any more.")
                if self.message_rows and not self.message_list.get_selected_row():
                    self.focus_message(max(self.message_rows))
        self.app.client.request({"@type": "getChatHistory", "chat_id": chat_id,
                                 "from_message_id": mid, "offset": -10, "limit": 25,
                                 "only_local": False}, answer)

    # ---------- dialogs ----------
    def dialog(self, d):
        d.connect("set-focus", self.on_focus)
        return d

    def help(self):
        page = self.stack.get_visible_child_name()
        text = {"chat": keys.HELP_CHAT, "login": keys.HELP_LOGIN, "media": keys.HELP_MEDIA,
                "info": keys.HELP_INFO}.get(page, keys.HELP_CHATS)
        self.text_dialog("Keys", text)

    def about(self):
        self.text_dialog("About Sona Telegram", (
            "Sona Telegram %s.\nTelegram, made for screen readers.\n"
            "By Chase and the Sona team. Free software under the GNU General Public License, "
            "version 3 or later.\nIt uses TDLib, Telegram's own library, for all of Telegram's work.\n"
            "Sona Telegram uses the Telegram API. It is not made by Telegram.\n"
            "Its own files: settings in %s, Telegram's data in %s, which only you can read."
        ) % (__version__, config.config_dir(), config.data_dir()))

    def text_dialog(self, title, text):
        d = self.dialog(Gtk.Dialog(title=title, transient_for=self, modal=True))
        d.add_button("_Close", Gtk.ResponseType.CLOSE)
        d.set_default_size(560, 420)
        tv, sc = read_only_text(title, text)
        d.get_content_area().pack_start(sc, True, True, 0)
        d.show_all()
        tv.grab_focus()
        d.run()
        d.destroy()

    def settings_dialog(self):
        d = self.dialog(Gtk.Dialog(title="Settings", transient_for=self, modal=True))
        d.add_button("_Close", Gtk.ResponseType.CLOSE)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        grid.set_border_width(12)
        lab = label("Speak new _messages:", mnemonic=True, wrap=False)
        combo = choice_box("Speak new messages", config.SPEAK_CHOICES, self.app.settings["speak"])
        lab.set_mnemonic_widget(combo)
        sound = Gtk.CheckButton.new_with_mnemonic("Play a _sound for new messages")
        sound.set_active(self.app.settings["sound"])
        login = Gtk.CheckButton.new_with_mnemonic("Start when you _log in")
        login.set_active(autostart.is_on())
        about = ("Then you hear new messages with the window closed. It starts without a window, "
                 "and only when you are logged in to Telegram.")
        if autostart.fixed():
            login.set_sensitive(False)
            about = "Your own system settings decide this, so it can't be switched here."
        describe(login, about=about)
        note = label("Muted chats stay quiet. " + about)
        grid.attach(lab, 0, 0, 1, 1)
        grid.attach(combo, 1, 0, 1, 1)
        grid.attach(sound, 0, 1, 2, 1)
        grid.attach(login, 0, 2, 2, 1)
        grid.attach(note, 0, 3, 2, 1)
        d.get_content_area().pack_start(grid, True, True, 0)
        d.show_all()
        combo.grab_focus()
        d.run()
        self.app.settings["speak"] = combo.get_active_id() or "all"
        self.app.settings["sound"] = sound.get_active()
        want = login.get_active()
        d.destroy()
        if want != autostart.is_on() and not autostart.fixed():
            try:
                autostart.switch(want)
            except OSError as e:
                self.announce("That could not be saved: %s." % (e.strerror or e))
                return
            self.announce("Sona Telegram starts when you log in." if want
                          else "Sona Telegram does not start when you log in any more.")

    def log_out(self):
        if (self.model.auth or {}).get("@type") != "authorizationStateReady":
            self.announce("You are not logged in.")
            return
        d = self.dialog(Gtk.MessageDialog(transient_for=self, modal=True,
                                          message_type=Gtk.MessageType.QUESTION,
                                          text="Log out of Telegram on this computer?"))
        d.format_secondary_text("Your chats stay on Telegram, and on your other devices. "
                                "To use Telegram here again, you log in again.")
        d.add_button("_Log out", 1)
        d.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        d.set_default_response(Gtk.ResponseType.CANCEL)
        answer = d.run()
        d.destroy()
        if answer == 1:
            self.leave_chat()
            self.app.log_out()

    def fill(self):
        for chat_id in self.model.listed():
            self.update_chat(chat_id, resort=True)
        self.show_auth(self.model.auth)

    def clear(self):
        """After logging out: nothing of the account stays in the window."""
        self.leave_chat()
        self.screens_clear()
        for row in self.chat_list.get_children():
            self.chat_list.remove(row)
        self.chat_rows = {}
        for row in self.message_list.get_children():
            self.message_list.remove(row)
        self.message_rows = {}

    # ---------- closing ----------
    def on_close(self, *_):
        if (self.model.auth or {}).get("@type") == "authorizationStateReady":
            self.app.recorder.cancel()
            self.recording_ended()
            self.stop_playing()
            self.hide()
            if not self.told_background:
                self.told_background = True
                notices.speak("Sona Telegram keeps running, so you hear new messages. "
                              "Control+Q in its window quits it.")
            return True
        return False
