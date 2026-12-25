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
gi.require_version("Gdk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, GLib, Gtk  # noqa: E402

from . import notices, shared, wording  # noqa: E402
from .model import attachment  # noqa: E402
from .widgets import (TextRow, button, button_row, describe, focus_list, framed, label,  # noqa: E402
                      read_only_text, scrolled, visible_rows)

PREFETCH = 5        # this near the end of the list, the next page is asked for
KIND_COLUMNS = 4    # the buttons of the kinds, this many in a row


class SharedScreens:
    """Mixed into the Window (ui.py)."""

    # ---------- building ----------
    def media_page(self):
        self.media_chat = 0
        self.media_from = "chats"
        self.media_all = False
        self.media_counts = {}
        self.media = None
        self.media_rows = {}
        self.media_want_next = False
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
            describe(b, about="Shows the %s." % kind[1].lower())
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
        self.media_placeholder = label("Loading.")
        self.media_placeholder.show()
        self.media_list.set_placeholder(self.media_placeholder)
        box.pack_start(scrolled(self.media_list), True, True, 0)

        self.media_play_button = button("_Play", self.media_play_clicked, "Enter, on a voice message or music",
                                        "Plays the selected voice message or music. Press it again to stop.")
        self.item_buttons = [
            button("_Open", self.key_media_open, "Control+O", "Opens it with the usual program."),
            self.media_play_button,
            button("_Save", self.key_media_save, "Control+S", "Saves it in your Downloads folder."),
            button("Copy _link", self.key_media_copy_link, "Control+L"),
            button("_Go to the message", self.key_media_go, "Control+G"),
            button("Say agai_n", self.key_media_repeat, "F2"),
            button("_More", self.media_more_clicked, "Down, at the end of the list",
                   "Loads more of this kind."),
        ]
        box.pack_start(framed("The selected item", button_row(*self.item_buttons)), False, False, 0)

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
        self.info_from = "chats"
        self.info_link = ""
        self.member_rows = {}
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
        self.info_copy = button("Copy the _link", self.key_info_copy_link, "Control+L",
                                "Copies the chat's link, to give to someone.")
        self.info_media = button("Shared _media", self.key_shared_media, "Control+M")
        box.pack_start(button_row(self.info_copy, self.info_media), False, False, 0)
        self.members_label = label("Members:", wrap=False)
        box.pack_start(self.members_label, False, False, 0)
        self.member_list = Gtk.ListBox()
        self.member_list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.member_list.get_accessible().set_name("Members")
        self.member_list.connect("row-selected", self.member_selected)
        self.member_list.connect("row-activated", lambda *_: self.key_member_open())
        self.member_list.connect("focus-in-event", self.empty_list_focused)
        self.member_placeholder = label("Loading the members.")
        self.member_placeholder.show()
        self.member_list.set_placeholder(self.member_placeholder)
        self.members_scroll = scrolled(self.member_list)
        box.pack_start(self.members_scroll, True, True, 0)
        self.member_open = button("_Open a chat with this member", self.key_member_open,
                                  "Enter, in the list of members")
        self.member_more = button("Mo_re members", self.members_more_clicked, "Down, at the end of the list")
        self.member_buttons = button_row(self.member_open, self.member_more)
        box.pack_start(self.member_buttons, False, False, 0)
        self.info_back_button = button("_Back", self.key_info_back, "Escape")
        box.pack_start(button_row(self.info_back_button), False, False, 0)
        return box

    def screens_shown(self):
        """After show_all: what is hidden until it is needed."""
        self.info_copy.hide()
        self.member_buttons.hide()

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

    def screens_tab(self, step):
        """Tab and Shift+Tab out of a list on these screens: to the next
        or previous part, in the order they are on the screen."""
        page = self.stack.get_visible_child_name()
        place = self.place()
        if page == "media":
            chain = [self.kind_list, self.kind_grid, self.media_search, self.media_clear,
                     self.media_list] + self.item_buttons + [
                     self.all_chats, self.media_info_button, self.media_back_button]
            here = {"media_types": self.kind_list, "kind_buttons": self.kind_grid,
                    "media_items": self.media_list}.get(place)
        elif page == "info":
            chain = [self.info_text, self.info_copy, self.info_media, self.member_list,
                     self.member_open, self.member_more, self.info_back_button]
            here = self.member_list if place == "members" else None
        else:
            return False
        if here is None:
            return False
        i = chain.index(here)
        while True:
            i = (i + step) % len(chain)
            widget = chain[i]
            if widget is self.kind_grid and not self.kind_laid_out:
                continue
            if widget.get_visible() and widget.get_sensitive() and widget.get_mapped():
                break
        if isinstance(widget, Gtk.ListBox):
            focus_list(widget)
        elif widget is self.kind_grid:
            self.focus_kind_button()
        else:
            widget.grab_focus()
        return True

    def screens_clear(self):
        self.media = None
        self.media_chat = 0
        self.info_chat = 0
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
        """(chat, where it was opened from) for Control+M and Control+I."""
        page = self.stack.get_visible_child_name()
        if page == "chats":
            row = self.chat_list.get_selected_row()
            return (row.key, "chats") if row is not None else (0, "chats")
        if page == "chat":
            return self.current_chat, "chat"
        if page == "media":
            return self.media_chat, self.media_from
        if page == "info":
            return self.info_chat, self.info_from
        return 0, None

    def key_shared_media(self):
        chat_id, where = self.screens_chat()
        if not chat_id:
            self.announce("Choose a chat first.")
            return
        self.open_media(chat_id, where)

    def key_chat_info(self):
        chat_id, where = self.screens_chat()
        if not chat_id:
            self.announce("Choose a chat first.")
            return
        self.open_info(chat_id, where)

    def back_from(self, where, chat_id):
        if where == "chat" and self.current_chat == chat_id:
            self.show_page("chat")
            if not self.focus_message(getattr(self.message_list.get_selected_row(), "key", 0)):
                self.message_list.grab_focus()
        else:
            self.show_chats(focus=True, chat_id=chat_id)

    # ---------- Shared media ----------
    def open_media(self, chat_id, where):
        self.media_chat = chat_id
        self.media_from = where
        self.media_all = False
        self.all_chats.handler_block(self.all_chats_handler)
        self.all_chats.set_active(False)
        self.all_chats.handler_unblock(self.all_chats_handler)
        self.media_search.set_text("")
        self.media = None
        self.media_counts = {k[0]: -1 for k in shared.KINDS}
        self.kind_placeholder.set_text("Counting.")
        self.fill_kinds()
        self.media_heading_words()
        self.show_page("media")
        focus_list(self.kind_list)
        self.load_media()
        self.count_media(chat_id)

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
        return self.media_all or self.media_counts.get(row.key) != 0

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
        self.announce("Showing %s." % shared.kind_name(kind).lower())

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
            self.media = shared.MediaList(0 if self.media_all else self.media_chat, kind, query)
            for row in self.media_list.get_children():
                self.media_list.remove(row)
            self.media_rows = {}
            self.media_want_next = False
            name = shared.kind_name(kind)
            where = "all chats" if self.media_all else self.model.chat(self.media_chat)
            self.media_list.get_accessible().set_name("%s in %s" % (name, where))
            self.media_search.get_accessible().set_name("Search %s" % name.lower())
            self.media_placeholder.set_text("Loading %s." % name.lower())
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
                self.media_want_next = False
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
        self.app.client.request(media.next_query(), answer)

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
        for mid in ids:
            row = self.media_rows.pop((chat_id, mid), None)
            if row is not None:
                self.media_list.remove(row)
                if self.media is not None:
                    self.media.items = [m for m in self.media.items
                                        if (m.get("chat_id"), m.get("id")) != (chat_id, mid)]

    # ----- its keys -----
    def key_to_media_items(self):
        if self.media is not None and not self.media_list.get_children():
            self.announce(self.media_placeholder.get_text())
        focus_list(self.media_list)

    def key_media_back(self):
        if self.kind_timer:
            GLib.source_remove(self.kind_timer)
            self.kind_timer = 0
        self.media = None
        self.back_from(self.media_from, self.media_chat)

    def key_media_find(self):
        self.media_search.grab_focus()

    def key_clear_media_search(self):
        if self.media_search.get_text():
            self.media_search.set_text("")
            self.announce("Search cleared.")
        else:
            self.key_to_media_items()

    def clear_media_search(self):
        """The Clear search button."""
        if self.media_search.get_text():
            self.media_search.set_text("")
            self.announce("Search cleared.")
        else:
            self.announce("The search box is empty.")

    def media_play_clicked(self):
        """The Play button: plays the selected voice message or music, or
        stops it."""
        if self.stop_playing():
            self.announce("Stopped.")
            return
        m = self.need_item()
        if m is None:
            return
        if shared.can_play(m):
            self.play_voice(m)
        else:
            self.announce("Only voice messages and music play here. Open opens it with the usual program.")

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
            self.play_voice(m)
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
        url = shared.link_url(m)
        notices.test_log("OPEN", url)
        if notices.start(["xdg-open", url]):
            self.announce("Opening %s." % url)
        else:
            self.announce("There is no program to open it.")

    def key_media_save(self):
        m = self.need_item()
        if m is None:
            return
        if attachment(m)[0]:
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

    def copy(self, text):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_text(text, -1)
        clip.store()
        notices.test_log("COPIED", text)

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

    # ---------- Chat info ----------
    def open_info(self, chat_id, where):
        self.info_gen += 1
        self.info_chat = chat_id
        self.info_from = where
        self.info_link = ""
        title = self.model.chat(chat_id)
        self.info_heading.set_text("About " + title)
        self.info_text.get_accessible().set_name("About " + title)
        self.info_text.get_buffer().set_text("Loading the chat's info.")
        self.info_copy.hide()
        for row in self.member_list.get_children():
            self.member_list.remove(row)
        self.member_rows = {}
        self.members_done = True
        self.members_loading = False
        self.members_want_next = False
        self.member_list.get_accessible().set_name("Members of " + title)
        self.members_label.hide()
        self.members_scroll.hide()
        self.member_buttons.hide()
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
        elif kind == "chatTypeSupergroup":
            self.supergroup_info(gen, chat_id, t.get("supergroup_id"))
        else:
            self.show_info(gen, shared.info_words(title, shared.chat_type_words(self.model, chat_id)))

    def info_failed(self, gen, result):
        if gen != self.info_gen:
            return
        words = "The chat's info could not be loaded. " + wording.error_words(result)
        self.info_text.get_buffer().set_text(words)
        self.announce(words)

    def show_info(self, gen, text, link=""):
        if gen != self.info_gen:
            return
        self.info_text.get_buffer().set_text(text)
        self.info_link = link
        self.info_copy.set_visible(bool(link))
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
            bio = wording.text_of(result.get("bio"))
            if not bio:
                bio = (((result.get("bot_info") or {}).get("short_description")) or "")
            self.show_info(gen, shared.info_words(title, kind, bio, link,
                                                  extra=["Phone: " + wording.phone_words(phone, self.app.client.td.execute)
                                                         if phone else ""]),
                           link)
        self.app.client.request({"@type": "getUserFullInfo", "user_id": user_id}, answer)

    def basic_group_info(self, gen, chat_id, group_id):
        title = self.model.chat(chat_id)

        def answer(result):
            if result.get("@type") == "error":
                return self.info_failed(gen, result)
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
            self.members_total = count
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

    def load_members(self):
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
            if self.members_want_next:
                self.members_want_next = False
                if added:
                    self.member_list.select_row(added[0])
                    added[0].grab_focus()
                else:
                    self.announce("That is the end of the list of %s." % self.member_word(2))
        self.app.client.request({"@type": "getSupergroupMembers", "supergroup_id": self.members_group,
                                 "filter": {"@type": "supergroupMembersFilterRecent"},
                                 "offset": self.members_offset, "limit": shared.PAGE}, answer)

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

    # ----- its keys -----
    def key_info_back(self):
        self.info_gen += 1
        self.back_from(self.info_from, self.info_chat)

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
