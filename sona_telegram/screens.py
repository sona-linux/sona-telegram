# Sona Telegram: the Shared media and Chat info screens of the window.
#
# Shared media lists what was shared in a chat by kind, the way the
# official Telegram apps do in a chat's info: a list of kinds with their
# counts, a Search box, and the items of the chosen kind, loaded a page
# at a time as you go down. Search all chats does the same for all your
# chats. Chat info says what a chat is, its link, and its members.
# shared.py has the requests and the words; keys.py the keys.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, GLib, Gtk  # noqa: E402

from . import keys, menus, shared, widgets, wording  # noqa: E402
from .model import attachment  # noqa: E402
from .pages import PageList  # noqa: E402
from .settings import SettingsPages  # noqa: E402
from .widgets import (Buttons, TextRow, button_row, describe, focus_list, framed, label,  # noqa: E402
                      put_text, read_only_text, scrolled, strip, take_row, visible_rows)

PREFETCH = 5        # this near the end of the list, the next page is asked for
KIND_COLUMNS = 3    # the buttons of the kinds, this many in a row
# What is kept of these pages when another page comes on top of them.
MEDIA_KEPT = ("media_chat", "media_all", "media_counts", "media", "counting")
INFO_KEPT = ("info_chat", "info_link", "info_loading", "members_group", "members_offset", "members_done",
             "members_words")


def button(text, callback, shortcut="", about=""):
    """On these pages, Alt and the underlined letter presses a button."""
    return widgets.button(text, callback, shortcut, about, mnemonic=True)


def chosen_key(listbox):
    row = listbox.get_selected_row()
    return row.key if row is not None else None


class SharedScreens:
    """Shared media and Chat info (a part of window.Window)."""

    # ---------- building ----------
    def media_page(self):
        self.media_chat = 0
        self.media_all = False
        self.media_counts = {}
        self.kind_stays = None      # you deleted the last one of this kind: it stays while you are here
        self.media = None
        self.media_rows = {}
        self.media_want_next = False
        self.media_want_first = False
        self.kind_timer = 0
        self.counting = 0

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        self.media_heading = label("")
        box.pack_start(self.media_heading, False, False, 0)
        lab = label("_Kinds of media:", mnemonic=True, wrap=False)
        self.kind_list = Gtk.ListBox()
        self.kind_list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.kind_list.get_accessible().set_name("Kinds of media")
        self.kind_list.set_filter_func(self.kind_shown)
        self.kind_placeholder = label("Counting.")
        self.kind_placeholder.show()
        self.kind_list.set_placeholder(self.kind_placeholder)
        self.kind_list.connect("row-selected", self.kind_selected)
        self.kind_list.connect("row-activated", lambda *_: self.key_to_media_items())
        lab.set_mnemonic_widget(self.kind_list)
        # Alt+K: to the chosen kind, not to the list as a whole.
        self.kind_list.connect("mnemonic-activate", lambda lst, _cycle: focus_list(lst) or True)
        box.pack_start(lab, False, False, 0)
        box.pack_start(scrolled(self.kind_list, expand=False, height=150), False, False, 0)

        # The same kinds as buttons, one for each. They are one Tab stop:
        # the arrow keys go from one to the next, Enter or Space shows that
        # kind, and the one shown says it is pressed.
        self.kind_grid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
        self.kind_grid.get_accessible().set_name("Show a kind")
        self.kind_buttons = {}
        self.kind_handlers = {}
        self.kind_laid_out = None
        self.kind_roving = None
        for kind in shared.KINDS:
            b = Gtk.ToggleButton(label=kind[1])
            describe(b, about="Shows the %s." % wording.small(kind[1]))
            b.key = kind[0]
            self.kind_handlers[kind[0]] = b.connect("clicked", lambda btn: self.kind_button_clicked(btn.key))
            self.kind_buttons[kind[0]] = b
        box.pack_start(framed("Show a kind", self.kind_grid), False, False, 0)

        row = Gtk.Box(spacing=8)
        lab = label("_Find:", mnemonic=True, wrap=False)
        self.media_search = Gtk.SearchEntry()
        self.media_search.set_hexpand(True)
        self.media_search.get_accessible().set_name("Search")
        self.media_search.connect("search-changed", lambda *_: self.media_search_changed())
        lab.set_mnemonic_widget(self.media_search)
        row.pack_start(lab, False, False, 0)
        row.pack_start(self.media_search, True, True, 0)
        self.media_clear = button("_Clear search", self.clear_media_search, "Escape, in the search box")
        row.pack_start(self.media_clear, False, False, 0)
        box.pack_start(row, False, False, 0)

        self.media_list = Gtk.ListBox()
        self.media_list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        # As with the messages: the plain role "list" keeps Linda's first
        # letter search away, so a typed letter starts a search here.
        self.media_list.get_accessible().set_role(Atk.Role.LIST)
        self.media_list.get_accessible().set_name("Shared media")
        self.media_list.connect("row-selected", self.media_selected)
        self.media_list.connect("row-activated", lambda *_: self.key_media_activate())
        self.media_list.connect("focus-in-event", self.empty_list_focused)
        menus.on_menu_key(self.media_list, self.media_menu)
        self.media_placeholder = label("Loading.")
        self.media_placeholder.show()
        self.media_list.set_placeholder(self.media_placeholder)
        box.pack_start(scrolled(self.media_list), True, True, 0)

        self.media_play_button = button("_Play", self.media_play_clicked, "Enter, on a voice message, music or a video",
                                        "Plays the sound of the selected one. Press it again to stop.")
        self.item_buttons = [
            button("_Open", self.key_media_open, "Control+O", "Opens it with the usual program, a video with its picture."),
            self.media_play_button,
            button("_Save", self.key_media_save, "Control+S", "Saves it in your Downloads folder."),
            button("Copy _link", self.key_media_copy_link, "Control+L"),
            button("_Go to the message", self.key_media_go, "Control+G"),
            button("Fo_rward...", self.media_forward, "Alt+R", "To another chat."),
            button("D_elete...", self.key_media_delete, "Delete"),
            button("Say agai_n", self.key_media_repeat, "F2"),
            button("_More", self.media_more_clicked, "Down, at the end of the list",
                   "Loads more of this kind."),
        ]
        box.pack_start(framed("The selected item", strip(button_row(*self.item_buttons))), False, False, 0)

        row = Gtk.Box(spacing=8)
        self.all_chats = Gtk.CheckButton.new_with_mnemonic("Search _all chats")
        describe(self.all_chats, "Alt+A")
        self.all_chats_handler = self.all_chats.connect("toggled", lambda *_: self.all_chats_toggled())
        self.media_info_button = button("Chat _info", self.key_chat_info, "Control+I")
        self.media_back_button = button("_Back", self.key_media_back, "Escape")
        for b in (self.all_chats, self.media_info_button, self.media_back_button):
            row.pack_start(b, False, False, 0)
        box.pack_start(row, False, False, 0)
        return box

    def info_page(self):
        self.info_chat = 0
        self.info_link = ""
        self.info_loading = False
        self.member_rows = {}
        self.members_group = 0
        self.members_words = ""     # what the members were searched for
        self.members_offset = 0
        self.members_done = True
        self.members_loading = False
        self.members_want_next = False
        self.info_gen = 0

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        self.info_heading = label("")
        box.pack_start(self.info_heading, False, False, 0)
        self.info_text, sc = read_only_text("About this chat", "")
        self.info_text.set_accepts_tab(False)
        sc.set_vexpand(False)
        sc.set_min_content_height(130)
        box.pack_start(sc, False, False, 0)
        self.info_buttons = Buttons("This chat")
        put = self.info_buttons.put
        self.info_open = put(button("_Open the chat", self.info_open_chat))
        self.info_call = put(button("_Call", lambda: self.call_chat(self.info_chat), keys.shortcut("call")))
        self.info_mute = put(button("M_ute", self.info_mute_clicked))
        self.info_media = put(button("Shared _media", self.key_shared_media, keys.shortcut("shared_media")))
        self.info_copy = put(button("Copy the _link", self.key_info_copy_link, "Control+L",
                                    "Copies the chat's link, to give to someone."))
        self.info_contact = put(button("_Add to contacts",
                                       lambda: self.edit_contact(self.model.user_of(self.info_chat))))
        self.info_manage = put(button("Mana_ge", lambda: self.open_manage(self.info_chat),
                                      about="Its name, its link, what members may do, its admins."))
        self.info_stories = put(button("_Stories", self.info_stories_clicked))
        self.info_add = put(button("A_dd members...", lambda: self.add_members(self.info_chat, self.members_added)))
        self.info_common = put(button("_Groups you share", self.groups_in_common))
        self.info_more = put(button("Mo_re", self.info_options, about="Everything you can do with this chat."))
        box.pack_start(strip(self.info_buttons), False, False, 0)
        self.members_label = label("Members:", wrap=False)
        box.pack_start(self.members_label, False, False, 0)
        self.member_search = Gtk.SearchEntry()
        self.member_search.set_placeholder_text("Search the members")
        self.member_search.get_accessible().set_name("Search the members")
        self.member_search.connect("search-changed", lambda *_: self.members_searched())
        self.member_search.connect("activate", lambda *_: focus_list(self.member_list))
        self.member_search.set_no_show_all(True)
        box.pack_start(self.member_search, False, False, 0)
        self.member_list = Gtk.ListBox()
        self.member_list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.member_list.get_accessible().set_name("Members")
        self.member_list.connect("row-selected", self.member_selected)
        self.member_list.connect("row-activated", lambda *_: self.key_member_open())
        self.member_list.connect("focus-in-event", self.empty_list_focused)
        menus.on_menu_key(self.member_list, self.member_entries)
        self.member_placeholder = label("Loading the members.")
        self.member_placeholder.show()
        self.member_list.set_placeholder(self.member_placeholder)
        self.members_scroll = scrolled(self.member_list)
        box.pack_start(self.members_scroll, True, True, 0)
        self.member_open = button("Open a _chat with this member", self.key_member_open,
                                  "Enter, in the list of members")
        self.member_options = button("_What you can do with them", self.member_options_clicked,
                                     "The menu key or Shift+F10")
        self.member_more = button("More m_embers", self.members_more_clicked, "Down, at the end of the list")
        self.member_buttons = button_row(self.member_open, self.member_options, self.member_more)
        box.pack_start(strip(self.member_buttons), False, False, 0)
        self.info_back_button = button("_Back", self.key_info_back, "Escape")
        box.pack_start(button_row(self.info_back_button), False, False, 0)
        return box

    def screens_shown(self):
        """After show_all: what is hidden until it is needed."""
        for b in (self.info_copy, self.info_contact, self.info_manage, self.info_add, self.info_stories,
                  self.info_common, self.member_buttons):
            b.hide()

    def screens_place(self, focus):
        """Where the keyboard is, for keys.py; None when not here."""
        if focus is self.kind_list or focus.is_ancestor(self.kind_list):
            return "media_types"
        if focus.is_ancestor(self.kind_grid):
            return "kind_buttons"
        if focus is self.media_list or focus.is_ancestor(self.media_list):
            return "media_items"
        if focus is self.media_search:
            return "media_search"
        if focus is self.member_list or focus.is_ancestor(self.member_list):
            return "members"
        return None

    def screens_clear(self):
        self.media = None
        self.media_chat = self.counting = 0
        self.info_chat = 0
        self.info_gen += 1
        self.info_loading = self.members_loading = False
        for lst in (self.kind_list, self.media_list, self.member_list):
            for row in lst.get_children():
                lst.remove(row)
        self.media_rows = {}
        self.member_rows = {}

    def empty_list_focused(self, lst, _event):
        # An empty list says why, as the screen reader reads no row.
        if not lst.get_children():
            ph = self.media_placeholder if lst is self.media_list else self.member_placeholder
            self.announce(ph.get_text())
        return False

    # ---------- which chat ----------
    def screens_chat(self):
        """The chat for Control+M and Control+I."""
        if self.place() in keys.LEFT_PLACES and self.selected_chat():
            return self.selected_chat()
        return {"media": self.media_chat, "info": self.info_chat}.get(self.page(), self.current_chat)

    def key_shared_media(self):
        chat_id = self.screens_chat()
        if not chat_id:
            self.announce("Choose a chat first.")
            return
        self.open_media(chat_id)

    def key_chat_info(self):
        chat_id = self.screens_chat()
        if not chat_id:
            self.announce("Choose a chat first.")
            return
        self.open_info(chat_id)

    def comes_up(self, page, chat_id, now):
        """One of these pages is asked for. True: it is under the one that
        is shown, so Escape's way back is the way. now: the chat that this
        page is of now; the same again needs nothing to go back to."""
        if self.is_under(page, chat_id):
            self.back_right()
            return True
        if self.page() != page or chat_id != now or self.place() in keys.LEFT_PLACES:
            self.put_under()
        return False

    # ---------- Shared media ----------
    def open_media(self, chat_id):
        if self.comes_up("media", chat_id, self.media_chat):
            return
        self.media_chat = chat_id
        self.media_all = False
        self.show_all_chats()
        self.media = None
        self.media_search.set_text("")
        self.media_counts = {k[0]: -1 for k in shared.KINDS}
        self.kind_stays = None
        self.kind_placeholder.set_text("Counting.")
        self.fill_kinds()
        self.media_heading_words()
        self.show_page("media")
        focus_list(self.kind_list)
        self.load_media()
        self.count_media(chat_id)

    def keep_media(self):
        """Shared media as it is now, to come back to it."""
        return dict({n: getattr(self, n) for n in MEDIA_KEPT}, chat=self.media_chat, kind=self.selected_kind(),
                    words=self.media_search.get_text(), row=chosen_key(self.media_list), at=self.keyboard_at())

    def bring_media(self, kept):
        for n in MEDIA_KEPT:
            setattr(self, n, kept[n])
        self.show_all_chats()
        self.media_search.set_text(kept["words"])
        self.fill_kinds(kept["kind"])
        self.media_heading_words()
        self.show_page("media")
        self.announce(self.media_heading.get_text())
        if self.media is None or self.media.loading or self.media.kind != kept["kind"]:
            self.media = None
            self.load_media()
        else:
            self.empty_media_list()
            for m in self.media.items:
                self.add_media_row(m)
            self.media_list.select_row(self.media_rows.get(kept["row"]))
            if not self.media.items:
                self.media_placeholder.set_text(shared.none_words(self.media.kind, self.media_all, self.media.query))
        if self.counting:
            self.count_media(self.media_chat)
        self.keyboard_to(kept["at"])

    def show_all_chats(self):
        """The check box says what is so."""
        self.all_chats.handler_block(self.all_chats_handler)
        self.all_chats.set_active(self.media_all)
        self.all_chats.handler_unblock(self.all_chats_handler)

    def media_heading_words(self):
        title = self.model.chat(self.media_chat)
        where = "all chats" if self.media_all else title
        self.media_heading.set_text("Shared media in " + where)
        self.kind_list.get_accessible().set_name("Kinds of media in " + where)

    def fill_kinds(self, keep=None):
        for row in self.kind_list.get_children():
            self.kind_list.remove(row)
        for kind in shared.kinds(self.media_all):
            row = TextRow(kind[0], self.kind_row_words(kind[0]))
            row.show_all()
            self.kind_list.add(row)
        self.kind_list.invalidate_filter()
        rows = visible_rows(self.kind_list)
        want = next((r for r in rows if r.key == keep), rows[0] if rows else None)
        if want is not None:
            self.kind_list.select_row(want)
        self.layout_kind_buttons()

    def kind_row_words(self, kind):
        return shared.kind_words(kind, None if self.media_all else self.media_counts.get(kind))

    def kind_shown(self, row):
        return self.media_all or self.media_counts.get(row.key) != 0 or row.key == self.kind_stays

    def selected_kind(self):
        row = self.kind_list.get_selected_row()
        return row.key if row is not None else None

    # ----- the buttons of the kinds -----
    def layout_kind_buttons(self):
        """One button for each kind the list shows, in the same order."""
        keys = [r.key for r in visible_rows(self.kind_list)]
        if keys != self.kind_laid_out:
            focus = self.get_focus()
            had = getattr(focus, "key", None) if focus is not None and focus.is_ancestor(self.kind_grid) else None
            for child in self.kind_grid.get_children():
                self.kind_grid.remove(child)
            for n, key in enumerate(keys):
                b = self.kind_buttons[key]
                self.kind_grid.attach(b, n % KIND_COLUMNS, n // KIND_COLUMNS, 1, 1)
                b.show()
            self.kind_laid_out = keys
            if had is not None:
                self.kind_roving = had if had in keys else None
                self.sync_kind_buttons()
                self.focus_kind_button()
                return
        self.sync_kind_buttons()

    def sync_kind_buttons(self):
        """Their words, which one is pressed, and which one Tab comes to."""
        active = self.selected_kind()
        focus = self.get_focus()
        in_grid = focus is not None and focus.is_ancestor(self.kind_grid)
        for key, b in self.kind_buttons.items():
            words = self.kind_row_words(key)
            if b.get_label() != words:
                b.set_label(words)
            if b.get_active() != (key == active):
                b.handler_block(self.kind_handlers[key])
                b.set_active(key == active)
                b.handler_unblock(self.kind_handlers[key])
        if not in_grid or self.kind_roving not in (self.kind_laid_out or []):
            self.kind_roving = active if active in (self.kind_laid_out or []) else \
                (self.kind_laid_out[0] if self.kind_laid_out else None)
        for key, b in self.kind_buttons.items():
            b.set_can_focus(key == self.kind_roving)

    def focus_kind_button(self):
        b = self.kind_buttons.get(self.kind_roving)
        if b is not None:
            b.set_can_focus(True)
            b.grab_focus()

    def kind_button_step(self, step):
        keys = self.kind_laid_out or []
        focus = self.get_focus()
        here = getattr(focus, "key", None)
        if here not in keys:
            return
        i = keys.index(here) + step
        if not 0 <= i < len(keys):
            return
        self.kind_roving = keys[i]
        for key, b in self.kind_buttons.items():
            b.set_can_focus(key == self.kind_roving)
        self.focus_kind_button()

    def key_kind_button_next(self):
        self.kind_button_step(1)

    def key_kind_button_previous(self):
        self.kind_button_step(-1)

    def kind_button_clicked(self, kind):
        """A kind's button: that kind is shown, at once."""
        row = next((r for r in visible_rows(self.kind_list) if r.key == kind), None)
        if row is None:
            return
        self.kind_list.select_row(row)
        if self.kind_timer:
            GLib.source_remove(self.kind_timer)
            self.kind_timer = 0
        if self.media is None or self.media.kind != kind or self.media.query != self.media_search.get_text().strip():
            self.load_media()
        self.kind_roving = kind
        self.sync_kind_buttons()
        self.announce("Showing %s." % wording.small(shared.kind_name(kind)))

    def count_media(self, chat_id):
        self.counting = len(shared.KINDS)
        for kind in [k[0] for k in shared.KINDS]:
            def answer(result, kind=kind):
                if chat_id != self.media_chat:
                    return
                if result.get("@type") == "count":
                    self.media_counts[kind] = int(result.get("count", 0))
                else:
                    self.media_counts[kind] = None     # not known: shown, with no number
                for row in self.kind_list.get_children():
                    if row.key == kind and not self.media_all:
                        row.set_text(self.kind_row_words(kind))
                self.sync_kind_buttons()
                self.counting -= 1
                if self.counting == 0:
                    self.counted()
            self.app.client.request(shared.count_query(chat_id, kind), answer)

    def counted(self):
        """All counted: the kinds with none go."""
        if self.media_all:
            return
        had_focus = self.kind_list.get_focus_child() is not None
        before = self.selected_kind()
        self.kind_list.invalidate_filter()
        rows = visible_rows(self.kind_list)
        self.layout_kind_buttons()
        if not rows:
            words = "Nothing has been shared in %s yet." % self.model.chat(self.media_chat)
            self.kind_placeholder.set_text(words)
            self.media_placeholder.set_text(words)
            for row in self.media_list.get_children():
                self.media_list.remove(row)
            self.media = None
            if self.stack.get_visible_child_name() == "media":
                self.announce(words)
                if had_focus:
                    self.media_search.grab_focus()
            return
        sel = self.kind_list.get_selected_row()
        if sel is None or sel not in rows:
            self.kind_list.select_row(rows[0])
            if had_focus:
                rows[0].grab_focus()
        self.sync_kind_buttons()
        if self.selected_kind() != before:
            self.load_media()

    def kind_selected(self, _list, row):
        self.sync_kind_buttons()
        if row is None or self.stack.get_visible_child_name() != "media":
            return
        if self.media is not None and self.media.kind == row.key:
            return
        # A moment, so going through the kinds does not ask for each.
        if self.kind_timer:
            GLib.source_remove(self.kind_timer)
        self.kind_timer = GLib.timeout_add(250, self.kind_settled)

    def kind_settled(self):
        self.kind_timer = 0
        if self.stack.get_visible_child_name() == "media":
            kind = self.selected_kind()
            if kind and (self.media is None or self.media.kind != kind):
                self.load_media()
        return False

    def all_chats_toggled(self):
        self.media_all = self.all_chats.get_active()
        keep = self.selected_kind()
        self.fill_kinds(keep)
        self.media_heading_words()
        self.media = None
        self.load_media()
        self.announce("Searching all your chats." if self.media_all
                      else "Only %s." % self.model.chat(self.media_chat))

    def media_search_changed(self):
        if self.stack.get_visible_child_name() != "media":
            return
        query = self.media_search.get_text().strip()
        if self.media is not None and self.media.query == query:
            return
        self.load_media(say_found=bool(query))

    def load_media(self, more=False, say_found=False):
        """The first page of the chosen kind (with what is in the Search
        box), or with more, the next page."""
        kind = self.selected_kind()
        if kind is None:
            return
        if not more or self.media is None:
            query = self.media_search.get_text().strip()
            self.media = shared.MediaList(0 if self.media_all else self.media_chat, kind, query,
                                          not self.media_all and self.model.is_secret(self.media_chat))
            self.empty_media_list()
            self.media_placeholder.set_text("Loading %s." % wording.small(shared.kind_name(kind)))
        media = self.media
        if media.done:
            return
        media.loading = True

        def answer(result):
            if media is not self.media:
                return
            media.loading = False
            if result.get("@type") == "error":
                words = wording.error_words(result)
                if not media.items:
                    self.media_placeholder.set_text(words)
                if self.stack.get_visible_child_name() == "media":
                    self.announce(words)
                self.media_want_next = self.media_want_first = False
                return
            added = media.add(result)
            for m in added:
                self.add_media_row(m)
            if not media.items:
                self.media_placeholder.set_text(shared.none_words(kind, media.all_chats, media.query))
            if say_found and self.stack.get_visible_child_name() == "media":
                if media.items:
                    n = max(media.total or 0, len(media.items))
                    self.announce(wording.plural(n, "item") + " found.")
                else:
                    self.announce(shared.none_words(kind, media.all_chats, media.query))
            if self.media_want_next:
                self.media_want_next = False
                if added:
                    self.media_rows[(added[0]["chat_id"], added[0]["id"])].grab_focus()
                    self.media_list.select_row(self.media_rows[(added[0]["chat_id"], added[0]["id"])])
                else:
                    self.announce(shared.end_words(media))
            if self.media_want_first:
                self.media_want_first = False
                if media.items:
                    focus_list(self.media_list)
                else:
                    self.announce(self.media_placeholder.get_text())
        self.app.client.request(media.next_query(), answer)

    def empty_media_list(self):
        """The list of items with nothing in it, and the names for what
        comes."""
        for row in self.media_list.get_children():
            self.media_list.remove(row)
        self.media_rows = {}
        self.media_want_next = self.media_want_first = False
        name = shared.kind_name(self.media.kind)
        where = "all chats" if self.media_all else self.model.chat(self.media_chat)
        self.media_list.get_accessible().set_name("%s in %s" % (name, where))
        self.media_search.get_accessible().set_name("Search %s" % wording.small(name))

    def add_media_row(self, m):
        row = TextRow((m["chat_id"], m["id"]),
                      shared.item_words(self.media.kind, m, self.model, self.media.all_chats))
        row.show_all()
        self.media_rows[row.key] = row
        self.media_list.add(row)

    def selected_media(self):
        row = self.media_list.get_selected_row()
        if row is None or self.media is None:
            return None
        return self.media.find(*row.key)

    def media_selected(self, _list, row):
        # Near the end, the next page comes, so going down does not wait.
        if row is None or self.media is None or self.media.done or self.media.loading:
            return
        if row.get_index() >= len(self.media_list.get_children()) - PREFETCH:
            self.load_media(more=True)

    def media_deleted(self, chat_id, ids):
        media = self.media
        for one in [kept["media"] for what, kept in self.under if what == "media"]:
            if one is not None:
                one.forget(chat_id, ids)
        if media is not None and media.forget(chat_id, ids):
            self.kind_stays = media.kind
            if not media.items and media.done:
                self.media_placeholder.set_text(shared.none_words(media.kind, media.all_chats, media.query))
            elif not media.items and not media.loading:
                self.load_media(more=True)
            if not media.all_chats and not self.counting:
                self.count_media(chat_id)
        for mid in ids:
            row = self.media_rows.pop((chat_id, mid), None)
            if row is not None:
                take_row(self.media_list, row)

    # ----- its keys -----
    def key_to_media_items(self):
        if self.kind_timer:
            # Enter right after an arrow key: what that kind has, not what
            # the one before had.
            GLib.source_remove(self.kind_timer)
            self.kind_settled()
        if not self.media_list.get_children():
            self.announce(self.media_placeholder.get_text())
            # It gets the keyboard when it is there.
            self.media_want_first = self.media is not None and self.media.loading
            return
        focus_list(self.media_list)

    def key_media_back(self):
        if self.kind_timer:
            GLib.source_remove(self.kind_timer)
            self.kind_timer = 0
        self.media = None
        self.back_right()

    def key_media_find(self):
        self.media_search.grab_focus()

    def key_clear_media_search(self):
        if self.media_search.get_text():
            self.media_search.set_text("")
            self.announce("Search cleared.")
        elif self.media_list.get_children():
            self.key_to_media_items()
        else:
            self.key_media_back()       # there is nothing here to go to

    def clear_media_search(self):
        """The Clear search button."""
        if self.media_search.get_text():
            self.media_search.set_text("")
            self.announce("Search cleared.")
        else:
            self.announce("The search box is empty.")

    def media_play_clicked(self):
        """The Play button: plays the selected voice message, music or
        video, or stops it."""
        if self.stop_playing():
            self.announce("Stopped.")
            return
        m = self.need_item()
        if m is None:
            return
        if shared.can_play(m):
            self.play_here(m)
        else:
            self.announce("Only voice messages, music and the sound of videos play here. Open opens it with the "
                          "usual program.")

    def media_more_clicked(self):
        """The More button: the next page, and the keyboard to its first."""
        media = self.media
        if media is None:
            self.announce(self.media_placeholder.get_text())
            return
        if media.done:
            self.announce(shared.end_words(media))
            return
        self.media_want_next = True
        self.announce("Loading more.")
        if not media.loading:
            self.load_media(more=True)

    def key_media_type_letter(self):
        if not self.key_char:
            return False
        self.media_search.grab_focus()
        self.media_search.set_text(self.media_search.get_text() + self.key_char)
        self.media_search.set_position(-1)

    def key_media_maybe_more(self):
        row = self.media_list.get_selected_row()
        rows = self.media_list.get_children()
        if row is None or not rows or row is not rows[-1]:
            return False        # GTK moves on
        media = self.media
        if media is None or media.done:
            self.announce(shared.end_words(media) if media else "Nothing here.")
            return True
        self.media_want_next = True
        self.announce("Loading more.")
        if not media.loading:
            self.load_media(more=True)
        return True

    def key_media_repeat(self):
        row = self.media_list.get_selected_row()
        if row is not None:
            self.announce(row.text)
        else:
            self.announce("Choose something in the list first.")

    def need_item(self):
        m = self.selected_media()
        if m is None:
            self.announce("Choose something in the list first.")
        return m

    def key_media_activate(self):
        m = self.need_item()
        if m is None:
            return
        if shared.can_play(m):
            self.play_here(m)
        elif self.media.kind == "link" and shared.link_url(m):
            self.open_link(m)
        elif attachment(m)[0]:
            self.open_attachment(m)
        elif shared.link_url(m):
            self.open_link(m)
        else:
            self.key_media_go()

    def key_media_open(self):
        m = self.need_item()
        if m is None:
            return
        if attachment(m)[0]:
            self.open_attachment(m)
        elif shared.link_url(m):
            self.open_link(m)
        else:
            self.announce("This has nothing to open. Control+G goes to the message.")

    def open_link(self, m):
        self.follow_url(shared.link_url(m))

    def key_media_save(self):
        m = self.need_item()
        if m is None:
            return
        if attachment(m)[0] and not m.get("can_be_saved", True):
            self.announce("This can't be saved: whoever sent it, or this chat, does not allow it.")
        elif attachment(m)[0]:
            self.save_attachment(m)
        elif shared.link_url(m):
            self.announce("A link has no file to save. Control+L copies it.")
        else:
            self.announce("This has no file to save.")

    def key_media_copy_link(self):
        m = self.need_item()
        if m is None:
            return
        url = shared.link_url(m)
        if not url:
            self.announce("This has no link.")
            return
        self.copy(url)
        self.announce("Link copied: %s" % url)

    def key_media_go(self):
        m = self.need_item()
        if m is None:
            return
        self.media = None
        chat_id, mid = m["chat_id"], m["id"]
        if chat_id == self.current_chat:
            self.show_page("chat")
            self.go_to_message(mid)
        else:
            self.open_chat(chat_id, target=mid)

    def media_forward(self):
        m = self.need_item()
        if m is not None:
            self.forward([m])

    def key_media_delete(self):
        m = self.need_item()
        if m is not None:
            self.delete([m])

    def media_menu(self):
        """What can be done with the selected item."""
        m = self.need_item()
        if m is None:
            return []
        can, file, link = self.allowed(m), attachment(m)[0], shared.link_url(m)
        return [
            shared.can_play(m) and ("Play", lambda: self.play_voice(m), "Enter"),
            (file or link) and ("Open", self.key_media_open, "Control+O"),
            file and m.get("can_be_saved", True) and ("Save", self.key_media_save, "Control+S"),
            link and ("Copy link", self.key_media_copy_link, "Control+L"),
            ("Go to the message", self.key_media_go, "Control+G"),
            can.get("can_be_forwarded") and ("Forward...", self.media_forward),
            (can.get("can_be_deleted_only_for_self") or can.get("can_be_deleted_for_all_users")) and (
                "Delete...", self.key_media_delete, "Delete")]

    # ---------- Chat info ----------
    def open_info(self, chat_id):
        if not self.comes_up("info", chat_id, self.info_chat):
            self.load_info(chat_id)

    def empty_info(self, chat_id, words):
        """The page for this chat, with nothing but these words."""
        self.info_gen += 1
        self.info_chat = chat_id
        self.info_link = ""
        title = self.model.chat(chat_id)
        self.info_heading.set_text("About " + title)
        self.info_text.get_accessible().set_name("About " + title)
        put_text(self.info_text, words)
        self.members_words = ""
        self.member_search.set_text("")
        for row in self.member_list.get_children():
            self.member_list.remove(row)
        self.member_rows = {}
        self.members_done = True
        self.members_loading = False
        self.members_want_next = False
        self.member_list.get_accessible().set_name("Members of " + title)
        for w in self.members_parts():
            w.hide()

    def members_parts(self):
        return self.members_label, self.member_search, self.members_scroll, self.member_buttons

    def keep_info(self):
        """Chat info as it is now, to come back to it."""
        buffer = self.info_text.get_buffer()
        return dict({n: getattr(self, n) for n in INFO_KEPT}, chat=self.info_chat, text=buffer.get_text(
            buffer.get_start_iter(), buffer.get_end_iter(), True), above=self.members_label.get_text(),
            shown=[w.get_visible() for w in self.members_parts()],
            members=[r.member for r in self.member_list.get_children()], row=chosen_key(self.member_list),
            at=self.keyboard_at())

    def bring_info(self, kept):
        if kept["info_loading"]:
            self.load_info(kept["chat"])
            return
        self.empty_info(kept["chat"], kept["text"])
        self.show_members(kept["members"], kept["members_done"])
        for n in INFO_KEPT:
            setattr(self, n, kept[n])
        self.member_list.select_row(self.member_rows.get(kept["row"]))
        self.member_search.set_text(self.members_words)
        self.members_label.set_text(kept["above"])
        for w, shown in zip(self.members_parts(), kept["shown"]):
            w.set_visible(shown)
        self.update_info_buttons()
        self.show_page("info")
        self.announce(self.info_heading.get_text())
        if self.member_list.is_visible() and not kept["members"]:
            self.load_members()     # they were still on their way
        self.keyboard_to(kept["at"])

    def load_info(self, chat_id):
        self.empty_info(chat_id, "Loading the chat's info.")
        self.info_loading = True
        self.update_info_buttons()
        self.show_page("info")
        self.info_text.grab_focus()
        self.announce("Loading the chat's info.")
        chat = self.model.chats.get(chat_id) or {}
        t = chat.get("type") or {}
        kind = t.get("@type", "")
        gen = self.info_gen
        if kind in ("chatTypePrivate", "chatTypeSecret"):
            self.private_info(gen, chat_id, t.get("user_id"))
        elif kind == "chatTypeBasicGroup":
            self.basic_group_info(gen, chat_id, t.get("basic_group_id"))
        else:
            self.supergroup_info(gen, chat_id, t.get("supergroup_id"))

    def info_failed(self, gen, result):
        if gen != self.info_gen:
            return
        self.info_loading = False
        words = "The chat's info could not be loaded. " + wording.error_words(result)
        put_text(self.info_text, words)
        self.announce(words)

    def show_info(self, gen, text, link=""):
        if gen != self.info_gen:
            return
        self.info_loading = False
        put_text(self.info_text, text)
        self.info_link = link
        self.update_info_buttons()
        if self.stack.get_visible_child_name() == "info":
            self.announce(text)

    def private_info(self, gen, chat_id, user_id):
        title = self.model.chat(chat_id)
        kind = shared.chat_type_words(self.model, chat_id)
        if user_id and user_id == self.model.me:
            self.show_info(gen, shared.info_words(
                title, kind, "Your own messages, notes and files, kept for you on all your devices."))
            return
        user = self.model.users.get(user_id) or {}
        link = shared.public_link(user.get("usernames"))
        phone = user.get("phone_number")

        def answer(result):
            if result.get("@type") == "error":
                return self.info_failed(gen, result)
            self.model.keep_full(chat_id, result)
            bio = wording.text_of(result.get("bio"))
            if not bio:
                bio = (((result.get("bot_info") or {}).get("short_description")) or "")
            names = (user.get("usernames") or {}).get("active_usernames") or []
            born = SettingsPages.birthday_words(result.get("birthdate") or {})
            extra = ["Username: " + ", ".join("@" + n for n in names) if names else "",
                     "Phone: " + wording.phone_words(phone, self.app.client.execute) if phone else "",
                     "Birthday: " + born if born else "",
                     "" if self.model.is_bot(chat_id) else wording.big(wording.status_words(user.get("status"))),
                     "Blocked" if (self.model.chats.get(chat_id) or {}).get("block_list") else ""]
            self.show_info(gen, shared.info_words(title, kind, bio, link, extra=extra), link)
        self.app.client.request({"@type": "getUserFullInfo", "user_id": user_id}, answer)

    def basic_group_info(self, gen, chat_id, group_id):
        title = self.model.chat(chat_id)

        def answer(result):
            if result.get("@type") == "error":
                return self.info_failed(gen, result)
            self.model.keep_full(chat_id, result)
            link = (result.get("invite_link") or {}).get("invite_link", "")
            members = result.get("members") or []
            self.show_info(gen, shared.info_words(title, "A group", result.get("description", ""),
                                                  link, len(members)), link)
            if gen == self.info_gen:
                self.show_members(members, done=True)
        self.app.client.request({"@type": "getBasicGroupFullInfo", "basic_group_id": group_id}, answer)

    def supergroup_info(self, gen, chat_id, group_id):
        title = self.model.chat(chat_id)
        kind = shared.chat_type_words(self.model, chat_id)
        got = {}

        def both():
            if "group" not in got or "full" not in got:
                return
            group, full = got["group"], got["full"]
            self.model.keep_full(chat_id, full)
            link = shared.public_link(group.get("usernames")) or \
                (full.get("invite_link") or {}).get("invite_link", "")
            count = full.get("member_count") or group.get("member_count")
            self.show_info(gen, shared.info_words(title, kind, full.get("description", ""), link, count),
                           link)
            if gen != self.info_gen:
                return
            why = shared.members_hidden_words(kind, full)
            if why:
                self.members_label.set_text(why)
                self.members_label.show()
                return
            self.members_offset = 0
            self.members_done = False
            self.members_group = group_id
            self.member_search.show()
            self.members_label.set_text("Members:" if kind != "A channel" else "Subscribers:")
            self.members_label.show()
            self.members_scroll.show()
            self.member_buttons.show()
            self.member_placeholder.set_text("Loading the members.")
            self.load_members()

        def group(result):
            if result.get("@type") == "error":
                return self.info_failed(gen, result)
            got["group"] = result
            both()

        def full(result):
            if result.get("@type") == "error":
                return self.info_failed(gen, result)
            got["full"] = result
            both()
        self.app.client.request({"@type": "getSupergroup", "supergroup_id": group_id}, group)
        self.app.client.request({"@type": "getSupergroupFullInfo", "supergroup_id": group_id}, full)

    def load_members(self, then=None):
        """The next page of the members; then(how many there are)."""
        if self.members_done or self.members_loading:
            return
        gen = self.info_gen
        self.members_loading = True

        def answer(result):
            if gen != self.info_gen:
                return
            self.members_loading = False
            if result.get("@type") == "error":
                words = "The members could not be loaded. " + wording.error_words(result)
                if not self.member_rows:
                    self.member_placeholder.set_text(words)
                self.announce(words)
                self.members_want_next = False
                return
            got = result.get("members") or []
            self.members_offset += len(got)
            total = result.get("total_count", 0)
            done = not got or self.members_offset >= total
            added = self.show_members(got, done)
            if then:
                then(max(total, len(got)))
            if self.members_want_next:
                self.members_want_next = False
                if added:
                    self.member_list.select_row(added[0])
                    added[0].grab_focus()
                else:
                    self.announce("That is the end of the list of %s." % self.member_word(2))
        words = self.members_words
        self.app.client.request({"@type": "getSupergroupMembers", "supergroup_id": self.members_group,
                                 "filter": {"@type": "supergroupMembersFilterSearch", "query": words} if words
                                 else {"@type": "supergroupMembersFilterRecent"},
                                 "offset": self.members_offset, "limit": shared.PAGE}, answer)

    def members_searched(self):
        """Another word in the search box of the members: they are asked
        for again, from the start."""
        words = self.member_search.get_text().strip()
        if self.page() != "info" or not self.member_search.get_visible() or words == self.members_words:
            return
        self.members_words = words
        self.members_offset, self.members_done, self.members_loading = 0, False, False
        self.info_gen += 1
        for row in self.member_list.get_children():
            self.member_list.remove(row)
        self.member_rows = {}
        self.member_placeholder.set_text("Loading the members.")

        def found(total):
            if words:
                self.announce("%s found." % wording.plural(total, self.member_word(1), self.member_word(2)))
        self.load_members(found)

    def show_members(self, members, done):
        self.members_done = done
        self.members_label.show()
        self.members_scroll.show()
        self.member_buttons.show()
        added = []
        for member in members:
            sender = member.get("member_id") or {}
            key = sender.get("user_id") or ("chat", sender.get("chat_id"))
            if key in self.member_rows:
                continue
            row = TextRow(key, shared.member_words(member, self.model))
            row.member = member
            row.show_all()
            self.member_rows[key] = row
            self.member_list.add(row)
            added.append(row)
        if not self.member_rows:
            self.member_placeholder.set_text("No members to show.")
        elif self.member_list.is_focus():
            focus_list(self.member_list)        # you were waiting for them
        return added

    def member_selected(self, _list, row):
        if row is None or self.members_done or self.members_loading:
            return
        if row.get_index() >= len(self.member_list.get_children()) - PREFETCH:
            self.load_members()

    def member_word(self, n):
        """A channel has subscribers, a group members."""
        channel = shared.chat_type_words(self.model, self.info_chat) == "A channel"
        word = "subscriber" if channel else "member"
        return word if n == 1 else word + "s"

    # ----- its buttons -----
    def update_info_buttons(self):
        """The buttons of Chat info: the ones this chat has use for."""
        m, chat_id = self.model, self.info_chat
        user_id = m.user_of(chat_id)
        me = bool(user_id) and user_id == m.me
        person = m.is_private(chat_id) and not me and not m.is_bot(chat_id)
        common = m.full_of(chat_id).get("group_in_common_count") if person else 0
        runs = m.my_status(chat_id).get("@type") in ("chatMemberStatusCreator", "chatMemberStatusAdministrator")
        for b, on in ((self.info_open, True), (self.info_call, person and self.may_call(chat_id)),
                      (self.info_mute, not me), (self.info_copy, bool(self.info_link)),
                      (self.info_contact, person), (self.info_manage, runs),
                      (self.info_add, not m.is_private(chat_id) and m.may_invite(chat_id)),
                      (self.info_common, bool(common)),
                      (self.info_stories, any(self.ways_to_stories(chat_id)))):
            b.set_visible(on)
        for b, words in ((self.info_mute, "_Unmute" if m.is_muted(chat_id) else "M_ute"),
                         (self.info_contact, "Ch_ange the contact" if m.user_info(chat_id).get("is_contact")
                          else "_Add to contacts"), (self.info_common, "%s you s_hare" % wording.plural(
                              common or 0, "group"))):
            b.set_label(words)

    def info_open_chat(self):
        self.open_chat(self.info_chat)

    def info_mute_clicked(self):
        _words, what = self.mute_menu(self.info_chat)
        if isinstance(what, list):
            menus.popup(what, self.info_mute)
        else:
            what()

    def info_stories_clicked(self):
        """The stories of now and the ones on the profile, when there are
        both; otherwise at once."""
        ways = [w for w in self.ways_to_stories(self.info_chat) if w]
        if len(ways) == 1:
            ways[0][1]()
        else:
            menus.popup(ways, self.info_stories)

    def info_options(self):
        menus.popup(self.chat_menu(self.info_chat), self.info_more)

    def groups_in_common(self):
        chat_id = self.info_chat

        def got(result):
            ids = result.get("chat_ids") or []

            def fill(box):
                box.pack_start(PageList(self, "Groups", [(i, self.model.chat(i)) for i in ids],
                                        open_row=self.open_chat, buttons=(("Open", self.open_chat, "Enter"),)),
                               True, True, 0)
            self.open_page("Groups you share with " + self.model.chat(chat_id), fill)
        self.ask({"@type": "getGroupsInCommon", "user_id": self.model.user_of(chat_id), "offset_chat_id": 0,
                  "limit": 100}, got)

    # ----- a member -----
    def selected_member(self):
        """The number of the person who is selected, or 0."""
        row = self.member_list.get_selected_row()
        return row.key if row is not None and not isinstance(row.key, tuple) else 0

    def member_options_clicked(self):
        entries = self.member_entries()
        if entries:
            menus.popup(entries, self.member_options)

    def member_entries(self):
        user_id, chat_id = self.selected_member(), self.info_chat
        if not user_id:
            self.announce("Choose a member first.")
            return []
        m = self.model
        row = self.member_list.get_selected_row()
        status = (row.member.get("status") or {}).get("@type", "")
        me = user_id == m.me
        may = m.may(chat_id, "can_restrict_members") and not me and status != "chatMemberStatusCreator"
        again = lambda _r=None: self.member_again(chat_id, user_id)  # noqa: E731
        return [
            not me and ("Write to " + m.user(user_id), self.key_member_open, "Enter"),
            ("Info", lambda: self.open_user_info(user_id)), None,
            m.may(chat_id, "can_promote_members") and not me and status != "chatMemberStatusCreator" and (
                "Admin rights..." if status == "chatMemberStatusAdministrator" else "Make them an admin...",
                lambda: self.edit_rights(chat_id, user_id)),
            # (An admin's rights are what counts for them: this would take them away.)
            may and status != "chatMemberStatusAdministrator" and m.kind(chat_id) == "group"
            and m.type_of(chat_id).get("supergroup_id") and (
                "What they may do...", lambda: self.restrict_member(chat_id, user_id, row.member, again)),
            may and ("Remove...", lambda: self.remove_member(chat_id, user_id, again))]

    def members_added(self, ids):
        """People who came in by the button on this page: into the list."""
        gen = self.info_gen

        def got(member):
            if gen == self.info_gen and self.page() == "info" and (member.get("status") or {}).get("@type") not in (
                    "chatMemberStatusLeft", "chatMemberStatusBanned"):
                self.show_members([member], self.members_done)
        for user_id in ids:
            self.ask({"@type": "getChatMember", "chat_id": self.info_chat,
                      "member_id": {"@type": "messageSenderUser", "user_id": user_id}}, got, fail=False)

    def member_again(self, chat_id, user_id):
        """After something was done with a member: what their row says
        now, or no row any more. The keyboard stays there."""
        gen = self.info_gen

        def got(member):
            row = self.member_rows.get(user_id)
            if gen != self.info_gen or row is None:
                return
            if (member.get("status") or {}).get("@type") in ("chatMemberStatusLeft", "chatMemberStatusBanned"):
                del self.member_rows[user_id]
                take_row(self.member_list, row)
            else:
                row.member = member
                row.set_text(shared.member_words(member, self.model))
        if self.page() == "info" and chat_id == self.info_chat:
            self.ask({"@type": "getChatMember", "chat_id": chat_id,
                      "member_id": {"@type": "messageSenderUser", "user_id": user_id}}, got)

    # ----- its keys -----
    def key_info_back(self):
        self.info_gen += 1
        self.back_right()

    def key_info_copy_link(self):
        if not self.info_link:
            self.announce("This chat has no link.")
            return
        self.copy(self.info_link)
        self.announce("Link copied: %s" % self.info_link)

    def members_more_clicked(self):
        """The More members button: the next page, and the keyboard to
        its first."""
        if self.members_done:
            n = len(self.member_list.get_children())
            self.announce("That is the end of the list, %s."
                          % wording.plural(n, self.member_word(1), self.member_word(2)))
            return
        self.members_want_next = True
        self.announce("Loading more.")
        self.load_members()

    def key_members_maybe_more(self):
        row = self.member_list.get_selected_row()
        rows = self.member_list.get_children()
        if row is None or not rows or row is not rows[-1]:
            return False
        if self.members_done:
            self.announce("That is the end of the list, %s."
                          % wording.plural(len(rows), self.member_word(1), self.member_word(2)))
            return True
        self.members_want_next = True
        self.announce("Loading more.")
        self.load_members()
        return True

    def key_member_open(self):
        row = self.member_list.get_selected_row()
        if row is None:
            self.announce("Choose a member first.")
            return
        key = row.key
        if isinstance(key, tuple):
            self.open_chat(key[1])
            return
        if key == self.model.me:
            self.announce("That is you.")
            return

        def answer(result):
            if result.get("@type") == "error":
                self.announce("The chat could not be opened. " + wording.error_words(result))
                return
            self.open_chat(result["id"])
        self.app.client.request({"@type": "createPrivateChat", "user_id": key, "force": False}, answer)
