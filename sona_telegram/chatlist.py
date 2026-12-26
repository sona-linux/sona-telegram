# Sona Telegram: the left side of the window, as in Unigram: the button
# of the main menu, the Search box, New message, the chat folders, your
# chats with Stories and Archived chats on top, and Chats and Settings at
# the bottom.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import keys, menus, wording  # noqa: E402
from .model import ARCHIVE, MAIN, list_of  # noqa: E402
from .widgets import (Buttons, Tabs, TextRow, button, button_row, focus_list, icon_button, label,  # noqa: E402
                      scrolled, strip)

STORIES_ROW, ARCHIVE_ROW, BACK_ROW = "stories", "archive", "back"
ON_TOP = (BACK_ROW, STORIES_ROW, ARCHIVE_ROW)       # the rows above the chats, in their order
HOUR = 3600
FOREVER = 366 * 24 * HOUR


class ChatList:
    """The left side (a part of window.Window)."""

    def left_side(self):
        self.chat_rows = {}
        self.list_key = MAIN
        self.chosen_chats = None        # a set, while you choose several
        self.archive_shown = set()      # the chats that the archive's row counts
        self.sort_waiting = False
        self.waiting_for_chats = False
        self.recent_chats = []
        self.found_waiting = 0
        self.search_turn = 0
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(6)

        row = Gtk.Box(spacing=6)
        self.menu_button = icon_button("open-menu-symbolic", "Open menu", self.key_main_menu,
                                       keys.shortcut("main_menu"))
        self.filter = Gtk.SearchEntry()
        self.filter.set_placeholder_text("Search")
        self.filter.get_accessible().set_name("Search")
        self.filter.set_tooltip_text("Your chats, people and messages. Shortcut: %s." % keys.shortcut("search_chats"))
        self.filter.set_hexpand(True)
        self.filter.connect("search-changed", lambda *_: self.search_typed())
        self.new_button = icon_button("document-edit-symbolic", "New message", self.key_new_chat,
                                      keys.shortcut("new_chat"), "Writes to somebody, or makes a group or a channel.")
        self.lock_button = icon_button("changes-prevent-symbolic", "Lock", self.key_lock, keys.shortcut("lock"))
        self.lock_button.set_no_show_all(True)
        for w in (self.menu_button, self.filter, self.new_button, self.lock_button):
            row.pack_start(w, w is self.filter, w is self.filter, 0)
        box.pack_start(row, False, False, 0)

        self.folder_tabs = Tabs("Chat folders", self.folder_chosen)
        self.folder_tabs.set_no_show_all(True)
        folders = Gtk.ScrolledWindow()
        folders.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        folders.set_can_focus(False)
        folders.add(self.folder_tabs)
        box.pack_start(folders, False, False, 0)

        self.left_stack = Gtk.Stack()
        self.chat_list = Gtk.ListBox()
        self.chat_list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.chat_list.get_accessible().set_name("Chats")
        ph = label("No chats yet.")
        ph.show()
        self.chat_list.set_placeholder(ph)
        self.chat_list.set_sort_func(self.chat_sort)
        self.chat_list.connect("row-activated", lambda _l, r: self.chat_activated(r))
        self.chat_list.connect("focus-out-event", lambda *_: self.sort_now() and False)
        menus.on_menu_key(self.chat_list, self.selected_chat_menu)
        self.left_stack.add_named(scrolled(self.chat_list), "chats")
        self.results = Gtk.ListBox()
        self.results.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.results.get_accessible().set_name("Found")
        nothing = label("Nothing found.")
        nothing.show()
        self.results.set_placeholder(nothing)
        self.results.connect("row-activated", lambda _l, r: self.open_found(r))
        self.left_stack.add_named(scrolled(self.results), "results")
        self.left_stack.add_named(self.settings_list_page(), "settings")
        box.pack_start(self.left_stack, True, True, 0)

        self.choosing_bar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.choosing_words = label("")
        self.choosing_bar.pack_start(self.choosing_words, False, False, 0)
        self.choosing_buttons = Buttons("The chosen chats")
        for b in (button("Mark as read", lambda: self.with_chosen_chats(self.mark_chat_read, "marked as read")),
                  button("Mute", lambda: self.with_chosen_chats(lambda c: self.mute(c, FOREVER, quiet=True), "muted")),
                  button("Archive", lambda: self.with_chosen_chats(self.archive, "archived")),
                  button("Delete...", self.delete_chosen_chats, keys.shortcut("delete_chat")),
                  button("Stop choosing", self.stop_choosing_chats, "Escape")):
            self.choosing_buttons.put(b)
        self.choosing_bar.pack_start(strip(self.choosing_buttons), False, False, 0)
        self.choosing_bar.set_no_show_all(True)
        box.pack_start(self.choosing_bar, False, False, 0)

        self.chat_buttons = button_row(
            button("Open chat", self.open_selected_chat, "Enter, in the list of chats"),
            button("Chat options", self.chat_options, "The menu key or Shift+F10, in the list of chats",
                   "Everything you can do with the selected chat."))
        self.open_chat_button, self.chat_options_button = self.chat_buttons.get_children()
        box.pack_start(self.chat_buttons, False, False, 0)
        self.bottom_tabs = Tabs("Sona Telegram", self.bottom_chosen)
        self.bottom_tabs.fill([("chats", "Chats"), ("settings", "Settings")], "chats")
        box.pack_start(self.bottom_tabs, False, False, 0)
        self.left_place = box
        return box

    # ----- the list -----
    def chat_sort(self, a, b):
        def order(row):
            if isinstance(row.key, str):
                return 1, -ON_TOP.index(row.key)
            return 0, self.model.order(row.key, self.list_key)
        oa, ob = order(a), order(b)
        return (ob > oa) - (ob < oa)

    def sort_now(self):
        if self.sort_waiting:
            self.sort_waiting = False
            self.chat_list.invalidate_sort()
        return False

    def row_words(self, chat_id):
        words = self.model.chat_words(chat_id, self.list_key)
        if self.chosen_chats is not None and chat_id in self.chosen_chats:
            words = "Chosen: " + words
        return words

    def special_row(self, key, words):
        """Stories, Archived chats, or the way back from them, on top of the
        list."""
        row = self.chat_rows.get(key)
        if not words:
            if row is not None:
                self.take_row(row)
            return
        if row is None:
            row = self.chat_rows[key] = TextRow(key, words)
            row.show_all()
            self.chat_list.add(row)
        elif row.text != words:
            row.set_text(words)

    def take_row(self, row):
        """Takes a chat's row away; the keyboard goes to the one beside."""
        had = row.is_focus()
        index = row.get_index()
        chosen = self.chat_list.get_selected_row() is row
        self.chat_list.remove(row)
        self.chat_rows.pop(row.key, None)
        if chosen or had:
            other = self.chat_list.get_row_at_index(index) or self.chat_list.get_row_at_index(index - 1)
            if other is not None:
                self.chat_list.select_row(other)
                if had:
                    other.grab_focus()

    def update_special(self):
        archived = self.model.listed(ARCHIVE) if self.list_key == MAIN else []
        self.archive_shown = set(archived)
        words = ""
        if archived:
            unread = sum(1 for i in archived if self.model.unread_count(i))
            words = "Archived chats, %s" % wording.plural(len(archived), "chat")
            if unread:
                words += ", %d with new messages" % unread
        self.special_row(ARCHIVE_ROW, words)
        self.special_row(BACK_ROW, "Back to all chats" if self.list_key == ARCHIVE else "")
        self.update_stories_row()

    def update_stories_row(self):
        """Who has stories; in the archive, those that you hid."""
        m, there = self.model, []
        if self.list_key in (MAIN, ARCHIVE):
            there = m.with_stories(hidden=self.list_key == ARCHIVE)
        self.special_row(STORIES_ROW, wording.stories_words(
            len(there), sum(1 for i in there if m.new_stories(i)), there == [m.me], self.list_key == ARCHIVE))

    def update_chat(self, chat_id, resort=False):
        if chat_id == self.current_chat:
            self.update_header()
        if self.model.order(chat_id, ARCHIVE) or chat_id in self.archive_shown or self.list_key == ARCHIVE:
            self.update_special()
        row = self.chat_rows.get(chat_id)
        if self.model.order(chat_id, self.list_key) <= 0:
            if row is not None:
                self.take_row(row)
            return
        words = self.row_words(chat_id)
        if row is None:
            row = self.chat_rows[chat_id] = TextRow(chat_id, words)
            row.show_all()
            self.chat_list.add(row)
            if chat_id == self.current_chat and self.chat_list.get_focus_child() is None:
                self.chat_list.select_row(row)      # one you have just made, and are in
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

    def show_list(self, key, focus=False):
        """Another list of chats: a folder, the archive, or all."""
        self.stop_choosing_chats(quiet=True)
        if key != self.list_key:
            self.list_key = key
            for row in self.chat_list.get_children():
                self.chat_list.remove(row)
            self.chat_rows = {}
            self.update_special()
            for chat_id in self.model.listed(key):
                self.update_chat(chat_id)
            self.chat_list.invalidate_sort()
            self.app.account.load_list(key)
        name = "Archived chats" if key == ARCHIVE else dict(self.model.lists()).get(key, "Chats")
        self.chat_list.get_accessible().set_name("Chats" if key == MAIN else name)
        if key in self.folder_tabs.tabs:
            self.folder_tabs.choose(key)
        self.show_left("chats")
        if focus:
            self.to_chats()

    def show_left(self, name):
        """The chats, what the search found, or the settings."""
        if self.left_stack.get_visible_child_name() != name:
            focus = self.get_focus()
            if focus is not None and focus.is_ancestor(self.left_stack):
                self.set_focus(None)
            self.left_stack.set_visible_child_name(name)
        self.chat_buttons.set_visible(name == "chats" and self.chosen_chats is None)
        self.folder_tabs.set_visible(name == "chats" and len(self.folder_tabs.tabs) > 1)
        want = "settings" if name == "settings" else "chats"
        if self.bottom_tabs.active() != want:
            self.bottom_tabs.choose(want)

    def first_chat_came(self):
        if not self.waiting_for_chats:
            return False
        self.waiting_for_chats = False
        here = self.get_focus() is self.chat_list
        self.chat_list.set_can_focus(False)
        if here:
            self.chat_list.invalidate_sort()
            row = next((r for r in self.chat_list.get_children() if not isinstance(r.key, str)), None)
            if row is not None:
                self.chat_list.select_row(row)
                row.grab_focus()
        return False

    def show_chats(self, focus=False, chat_id=0):
        """The keyboard to the chats, at this one."""
        self.show_side("left")
        self.sort_now()
        if not focus:
            return
        if self.left_stack.get_visible_child_name() == "results":
            focus_list(self.results)
            return
        self.show_left("chats")
        row = self.chat_rows.get(chat_id) or self.chat_list.get_selected_row()
        if row is None:
            rows = self.chat_list.get_children()
            row = next((r for r in rows if not isinstance(r.key, str)), rows[0] if rows else None)
        if row is not None:
            self.chat_list.select_row(row)
            row.grab_focus()
        else:
            # The chats are still coming: the first one gets the keyboard
            # when it is there (first_chat_came).
            self.waiting_for_chats = True
            self.chat_list.set_can_focus(True)
            self.chat_list.grab_focus()

    def to_chats(self):
        self.show_chats(focus=True, chat_id=self.current_chat)

    def key_to_chats(self):
        self.show_chats(focus=True)

    # ----- folders -----
    def folders_changed(self):
        gone = self.list_key.startswith("folder:") and self.list_key not in dict(self.model.lists())
        focus = self.get_focus()
        on_tabs = focus is not None and focus.is_ancestor(self.folder_tabs)
        inside = gone and focus is not None and focus.is_ancestor(self.chat_list)
        entries = []
        for key, name in self.model.lists():
            unread = self.model.unread.get(key, 0)
            entries.append((key, "%s, %s" % (name, wording.plural(unread, "unread chat")) if unread else name))
        self.folder_tabs.fill(entries, self.list_key)
        self.folder_tabs.set_visible(len(entries) > 1 and self.left_stack.get_visible_child_name() == "chats")
        for key, b in self.folder_tabs.tabs.items():
            if not getattr(b, "has_menu", False):
                b.has_menu = True
                menus.on_menu_key(b, lambda k=key: self.folder_menu(k))
        if gone:
            # Deleted, here or on another device, while it was shown.
            if on_tabs or inside:
                self.announce("That folder is not there any more. All chats.")
            self.show_list(MAIN)
        if inside or on_tabs and not (self.folder_tabs.get_visible() and self.folder_tabs.focus()):
            self.to_chats()

    def folder_chosen(self, key):
        self.show_list(key)

    def folder_by_step(self, by):
        names = [k for k, _n in self.model.lists()]
        if len(names) < 2:
            self.announce("You have no chat folders. Settings, Chat folders, makes one.")
            return
        here = names.index(self.list_key) if self.list_key in names else 0
        new = here + by
        if not 0 <= new < len(names):
            self.announce("No more folders.")
            return
        self.to_folder(names[new])

    def to_folder(self, key):
        self.announce("Archived chats." if key == ARCHIVE else dict(self.model.lists()).get(key, "") + ".")
        self.show_list(key, focus=True)

    def key_next_folder(self):
        self.folder_by_step(1)

    def key_previous_folder(self):
        self.folder_by_step(-1)

    def key_folder_number(self):
        names = [k for k, _n in self.model.lists()]
        n = int(self.key_char or 1) - 1
        if n < len(names):
            self.to_folder(names[n])
        else:
            self.announce("There is no folder %d." % (n + 1))

    def key_to_folders(self):
        if len(self.folder_tabs.tabs) < 2:
            self.announce("You have no chat folders. Settings, Chat folders, makes one.")
            return
        self.show_side("left")
        self.show_left("chats")
        self.folder_tabs.focus()

    def key_archive(self):
        if not self.model.listed(ARCHIVE):
            self.announce("You have no archived chats.")
            return
        self.show_side("left")
        self.to_folder(ARCHIVE)

    def key_saved_messages(self):
        self.ask({"@type": "createPrivateChat", "user_id": self.model.me, "force": False},
                 lambda chat: self.open_chat(chat["id"]))

    def folder_menu(self, key):
        if key == MAIN:
            return [("Mark all as read", lambda: self.read_list(key)),
                    ("Change the folders...", lambda: self.open_settings("folders"))]
        number = int(key[7:])
        return [("Edit the folder...", lambda: self.edit_folder(number)),
                ("Mark all as read", lambda: self.read_list(key)),
                ("Add chats...", lambda: self.add_to_folder(number)), None,
                ("Delete the folder...", lambda: self.delete_folder(number))]

    def read_list(self, key):
        self.ask({"@type": "readChatList", "chat_list": list_of(key)}, done="All marked as read.")

    # ----- opening -----
    def selected_chat(self):
        """The chat the keyboard is on in the list, or 0."""
        row = self.chat_list.get_selected_row()
        return row.key if row is not None and not isinstance(row.key, str) else 0

    def chat_activated(self, row):
        if row.key == STORIES_ROW:
            self.open_stories(hidden=self.list_key == ARCHIVE)
        elif row.key == ARCHIVE_ROW:
            self.to_folder(ARCHIVE)
        elif row.key == BACK_ROW:
            self.show_list(MAIN, focus=True)
        elif self.chosen_chats is not None:
            self.choose_chat(row.key)
        else:
            self.open_chat(row.key)

    def key_open_chat(self):
        lst = self.results if self.place() == "results" else self.chat_list
        row = lst.get_selected_row()
        if row is None:
            return
        if lst is self.results:
            self.open_found(row)
        else:
            self.chat_activated(row)

    def open_selected_chat(self):
        row = self.chat_list.get_selected_row()
        if row is None:
            self.announce("Choose a chat first.")
            return
        self.chat_activated(row)

    def chat_beside(self, by):
        ids = [r.key for r in self.chat_list.get_children() if not isinstance(r.key, str)]
        if not ids:
            return
        if self.current_chat in ids:
            new = ids.index(self.current_chat) + by
            if not 0 <= new < len(ids):
                self.announce("No more chats.")
                return
        else:
            new = 0
        self.open_chat(ids[new])

    def key_next_chat(self):
        self.chat_beside(1)

    def key_previous_chat(self):
        self.chat_beside(-1)

    def key_recent_chat(self):
        other = next((i for i in reversed(self.recent_chats) if i != self.current_chat and i in self.model.chats), 0)
        if not other:
            self.announce("There is no other chat to go back to.")
            return
        self.open_chat(other)

    # ----- the menu of a chat -----
    def chat_options(self):
        entries = self.selected_chat_menu()
        if entries:
            menus.popup(entries, self.chat_options_button)

    def selected_chat_menu(self):
        row = self.chat_list.get_selected_row()
        if row is None:
            self.announce("Choose a chat first.")
            return []
        if row.key == STORIES_ROW:
            return [("Open", lambda: self.chat_activated(row)), ("New story...", self.new_story)]
        if row.key == ARCHIVE_ROW:
            return [("Open", lambda: self.to_folder(ARCHIVE)),
                    ("Mark all as read", lambda: self.read_list(ARCHIVE))]
        if row.key == BACK_ROW:
            return [("Back to all chats", lambda: self.show_list(MAIN, focus=True))]
        return self.chat_menu(row.key)

    def chat_menu(self, chat_id):
        """What you can do with a chat, in Unigram's order."""
        m = self.model
        c = m.chats.get(chat_id) or {}
        key = self.list_key
        archived = m.in_list(chat_id, ARCHIVE)
        listed = archived or m.in_list(chat_id, MAIN)
        me = m.user_of(chat_id) == m.me and m.is_private(chat_id)
        pinned = m.pinned(chat_id, key)
        inside = [k for k, _n in m.lists() if k != MAIN and m.in_list(chat_id, k)]
        others = [(n, lambda k=k: self.put_in_list(chat_id, k)) for k, n in m.lists() if k != MAIN and k not in inside]
        shown = [("Open", lambda: self.open_chat(chat_id)), None] if chat_id != self.current_chat else []
        return shown + [
            listed and not me and ("Take out of the archive" if archived else "Archive",
                                   lambda: self.archive(chat_id, not archived)),
            m.order(chat_id, key) and ("Unpin" if pinned else "Pin", lambda: self.pin_chat(chat_id, not pinned)),
            ("Add to a folder", others + [None, ("New folder...", lambda: self.edit_folder(0, [chat_id]))]),
            ("Take out of a folder", [(n, lambda k=k: self.take_from_folder(chat_id, int(k[7:])))
                                      for k, n in m.lists() if k in inside]),
            m.my_status(chat_id).get("@type") == "chatMemberStatusLeft" and ("Join", lambda: self.join_chat(chat_id)),
            not me and self.mute_menu(chat_id),
            m.unread_count(chat_id) and ("Mark as read", lambda: self.mark_chat_read(chat_id, say=True))
            or ("Mark as unread", lambda: self.mark_unread(chat_id)), None,
            self.may_call(chat_id, True) and ("Call", lambda: self.call_chat(chat_id), keys.shortcut("call")),
            self.may_video_call(chat_id) and ("Video call", lambda: self.call_chat(chat_id, True),
                                              keys.shortcut("video_call")),
            self.voice_entry(chat_id),
            ("Shared media", lambda: self.open_media(chat_id), keys.shortcut("shared_media")),
            ("Chat info", lambda: self.open_info(chat_id), keys.shortcut("chat_info")),
            *self.ways_to_stories(chat_id), None,
            m.is_private(chat_id) and not me and (
                "Unblock" if c.get("block_list") else "Block...", lambda: self.block(chat_id)),
            (m.kind(chat_id) != "channel" and not m.type_of(chat_id).get("is_channel")) and (
                "Clear the history...", lambda: self.clear_history(chat_id)),
            (self.delete_words(chat_id) + "...", lambda: self.delete_chat(chat_id), keys.shortcut("delete_chat")),
            None, ("Choose several", lambda: self.choose_chat(chat_id), keys.shortcut("select_chat"))]

    def mute_menu(self, chat_id):
        if self.model.is_muted(chat_id):
            return ("Unmute", lambda: self.mute(chat_id, 0))
        return ("Mute", [("For 1 hour", lambda: self.mute(chat_id, HOUR)),
                         ("For 8 hours", lambda: self.mute(chat_id, 8 * HOUR)),
                         ("For 2 days", lambda: self.mute(chat_id, 48 * HOUR)),
                         ("Until a time...", lambda: self.mute_until(chat_id)),
                         ("Forever", lambda: self.mute(chat_id, FOREVER))])

    def mute(self, chat_id, seconds, quiet=False, until=0):
        settings = dict((self.model.chats.get(chat_id) or {}).get("notification_settings") or {})
        settings.update({"@type": "chatNotificationSettings", "use_default_mute_for": False, "mute_for": seconds})
        words = "Unmuted." if not seconds else "Muted until %s." % wording.time_words(until) if until else \
            "Muted." if seconds >= FOREVER else "Muted for %s." % wording.duration_words(seconds)
        self.ask({"@type": "setChatNotificationSettings", "chat_id": chat_id, "notification_settings": settings},
                 done="" if quiet else words)

    def mute_until(self, chat_id):
        when = self.choose_time("Mute until", "_Mute")
        if when:
            self.mute(chat_id, max(60, int(when - GLib.get_real_time() / 1e6)), until=when)

    def archive(self, chat_id, on=True):
        self.ask({"@type": "addChatToList", "chat_id": chat_id, "chat_list": list_of(ARCHIVE if on else MAIN)},
                 done="" if self.chosen_chats is not None else "Archived." if on else "Back in all chats.")

    def pin_chat(self, chat_id, on):
        self.ask({"@type": "toggleChatIsPinned", "chat_list": list_of(self.list_key), "chat_id": chat_id,
                  "is_pinned": on}, done="Pinned." if on else "Unpinned.")

    def put_in_list(self, chat_id, key):
        name = dict(self.model.lists()).get(key, "")
        self.ask({"@type": "addChatToList", "chat_id": chat_id, "chat_list": list_of(key)},
                 done="Added to %s." % name)

    def mark_chat_read(self, chat_id, say=False):
        c = self.model.chats.get(chat_id) or {}
        last = (c.get("last_message") or {}).get("id")
        if c.get("is_marked_as_unread"):
            self.ask({"@type": "toggleChatIsMarkedAsUnread", "chat_id": chat_id, "is_marked_as_unread": False})
        if last and c.get("unread_count"):
            self.ask({"@type": "viewMessages", "chat_id": chat_id, "message_ids": [last],
                      "source": {"@type": "messageSourceChatList"}, "force_read": True})
        if c.get("unread_mention_count"):
            self.ask({"@type": "readAllChatMentions", "chat_id": chat_id})
        if c.get("unread_reaction_count"):
            self.ask({"@type": "readAllChatReactions", "chat_id": chat_id})
        if c.get("unread_poll_vote_count"):
            self.ask({"@type": "readAllChatPollVotes", "chat_id": chat_id})
        if self.model.is_forum(chat_id):
            self.topics_seen(chat_id)
        if say:
            self.announce("Marked as read.")

    def key_mark_read(self):
        chat_id = self.chat_here()
        if not chat_id:
            self.announce("Choose a chat first.")
            return
        self.mark_chat_read(chat_id, say=True)

    def mark_unread(self, chat_id):
        self.ask({"@type": "toggleChatIsMarkedAsUnread", "chat_id": chat_id, "is_marked_as_unread": True},
                 done="Marked as unread.")

    def block(self, chat_id, asked=False):
        c = self.model.chats.get(chat_id) or {}
        sender = {"@type": "messageSenderUser", "user_id": self.model.user_of(chat_id)}
        if c.get("block_list"):
            self.ask({"@type": "setMessageSenderBlockList", "sender_id": sender, "block_list": None},
                     done="Unblocked.")
            return
        name = self.model.chat(chat_id)
        if not asked and not self.question("Block %s?" % name, "They can't write to you or call you any more, "
                                           "and don't hear about it.", (("_Block", 1),)):
            return
        self.ask({"@type": "setMessageSenderBlockList", "sender_id": sender,
                  "block_list": {"@type": "blockListMain"}}, done="%s is blocked." % name)

    def fresh_rights(self, chat_id):
        """A chat's record, with what you may delete for everyone. Of a
        group or channel, Telegram knows it only together with its full
        info."""
        c = self.model.chats.get(chat_id) or {}
        number = self.model.type_of(chat_id).get("supergroup_id")
        if number and self.model.my_status(chat_id).get("@type") == "chatMemberStatusCreator" and self.ask_now(
                {"@type": "getSupergroupFullInfo", "supergroup_id": number}):
            new = self.ask_now({"@type": "getChat", "chat_id": chat_id}) or {}
            c.update({k: new[k] for k in ("can_be_deleted_for_all_users", "can_be_deleted_only_for_self") if k in new})
        return c

    def clear_history(self, chat_id):
        c = self.fresh_rights(chat_id)
        name = self.model.chat(chat_id)
        buttons = []
        if c.get("can_be_deleted_for_all_users"):
            buttons.append(("Clear for _everyone", 2))
        if c.get("can_be_deleted_only_for_self", True):
            buttons.append(("Clear for _me only", 1))
        answer = self.question("Clear all messages with %s?" % name, "The chat stays, but it is empty. "
                               "This can't be undone.", buttons or (("_Clear", 1),))
        if answer:
            self.ask({"@type": "deleteChatHistory", "chat_id": chat_id, "remove_from_chat_list": False,
                      "revoke": answer == 2}, done="Cleared.")

    def delete_words(self, chat_id):
        kind = self.model.kind(chat_id)
        if kind == "private":
            return "Delete the chat"
        left = self.model.my_status(chat_id).get("@type") in ("chatMemberStatusLeft", "chatMemberStatusBanned")
        return "Delete the chat" if left else "Leave the " + kind

    def key_delete_chat(self):
        if self.chosen_chats:
            self.delete_chosen_chats()
            return
        chat_id = self.selected_chat()
        if chat_id:
            self.delete_chat(chat_id)

    def delete_chat(self, chat_id):
        m = self.model
        c = self.fresh_rights(chat_id)
        name, kind = m.chat(chat_id), m.kind(chat_id)
        if kind == "private":
            buttons = [("Delete for _me only", 1)]
            if c.get("can_be_deleted_for_all_users") and m.user_of(chat_id) != m.me:
                buttons.insert(0, ("Delete for _both of us", 2))
            answer = self.question("Delete the chat with %s?" % name, "All its messages go. This can't be undone.",
                                   buttons)
        else:
            owner = m.my_status(chat_id).get("@type") == "chatMemberStatusCreator"
            buttons = [("_" + self.delete_words(chat_id), 1)]
            if owner and c.get("can_be_deleted_for_all_users"):
                buttons.append(("Delete the %s for _everyone" % kind, 3))
            answer = self.question("%s %s?" % (self.delete_words(chat_id), name),
                                   "You run this %s." % kind if owner else "", buttons)
        if answer:
            self.delete_now(chat_id, answer)

    def delete_now(self, chat_id, how=1, quiet=False):
        m = self.model
        if chat_id == self.current_chat:
            self.close_chat()
        done = "" if quiet else "Deleted."
        history = {"@type": "deleteChatHistory", "chat_id": chat_id, "remove_from_chat_list": True,
                   "revoke": how == 2}
        secret = m.type_of(chat_id).get("secret_chat_id")
        open_still = secret and ((m.secret.get(secret) or {}).get("state") or {}).get(
            "@type") != "secretChatStateClosed"
        if how == 3 or how == 2 and open_still:
            self.ask({"@type": "deleteChat", "chat_id": chat_id}, done=done)
        elif open_still:
            # Its messages can go from here alone only once it has ended.
            self.ask({"@type": "closeSecretChat", "secret_chat_id": secret},
                     lambda _r: self.ask(history, done=done))
        elif m.is_private(chat_id):
            self.ask(history, done=done)
        else:
            left = m.my_status(chat_id).get("@type") in ("chatMemberStatusLeft", "chatMemberStatusBanned")

            def gone(_result):
                if m.type_of(chat_id).get("@type") == "chatTypeBasicGroup" or left:
                    self.ask(dict(history, revoke=False), fail=False)
            if left:
                gone(None)
            else:
                self.ask({"@type": "leaveChat", "chat_id": chat_id}, gone,
                         done="" if quiet else "You left %s." % m.chat(chat_id))

    # ----- several chats at once -----
    def key_select_chat(self):
        chat_id = self.selected_chat()
        if chat_id:
            self.choose_chat(chat_id)

    def choose_chat(self, chat_id):
        if self.chosen_chats is None:
            self.chosen_chats = set()
        self.chosen_chats.symmetric_difference_update({chat_id})
        on = chat_id in self.chosen_chats
        count = len(self.chosen_chats)
        if not count:
            self.stop_choosing_chats()
            return
        self.update_chat(chat_id)
        self.chat_buttons.hide()
        self.choosing_words.set_text(wording.plural(count, "chat") + " chosen")
        for w in self.choosing_bar.get_children():
            w.show_all()
        self.choosing_bar.show()
        self.announce(("Chosen. " if on else "Not chosen. ") + "%s in all." % wording.plural(count, "chat"))

    def stop_choosing_chats(self, quiet=False):
        chosen, self.chosen_chats = self.chosen_chats, None
        if chosen is None:
            return
        for chat_id in chosen:
            self.update_chat(chat_id)
        focus = self.get_focus()
        inside = focus is not None and focus.is_ancestor(self.choosing_bar)
        self.choosing_bar.hide()
        self.chat_buttons.show()
        if inside:
            self.to_chats()
        if not quiet:
            self.announce("No chats chosen.")

    def with_chosen_chats(self, do, words):
        chosen = list(self.chosen_chats or [])
        for chat_id in chosen:
            do(chat_id)
        self.stop_choosing_chats(quiet=True)
        self.announce("%s %s." % (wording.plural(len(chosen), "chat"), words))

    def delete_chosen_chats(self):
        count = wording.plural(len(self.chosen_chats or []), "chat")
        if self.question("Delete %s?" % count, "Groups and channels are left. For the people in private chats, "
                         "the messages stay. This can't be undone.", (("_Delete", 1),)):
            self.with_chosen_chats(lambda c: self.delete_now(c, quiet=True), "deleted")

    # ----- the search -----
    def key_search_chats(self):
        self.show_side("left")
        self.filter.grab_focus()

    def clear_search(self):
        self.filter.set_text("")
        self.search_turn += 1
        self.show_left("chats")

    def search_typed(self):
        words = self.filter.get_text().strip()
        self.search_turn += 1
        turn = self.search_turn
        for row in self.results.get_children():
            self.results.remove(row)
        if not words:
            if self.left_stack.get_visible_child_name() == "results":
                self.show_left("chats")
            return
        self.show_left("results")
        m = self.model
        low = words.lower().lstrip("@")
        seen = set()
        for chat_id in m.listed(MAIN) + m.listed(ARCHIVE):
            if low in m.chat(chat_id).lower():
                seen.add(chat_id)
                self.found_row(("chat", chat_id), m.chat_words(chat_id))
        self.found_waiting = 0

        def look(query, then):
            self.found_waiting += 1

            def answer(result):
                if turn != self.search_turn:
                    return
                self.found_waiting -= 1
                if result.get("@type") != "error":
                    then(result)
                if not self.found_waiting:
                    self.say_found()
            self.app.client.request(query, answer)

        def chats(result, public=False):
            for chat_id in result.get("chat_ids") or []:
                if chat_id not in seen and chat_id in m.chats:
                    seen.add(chat_id)
                    self.found_row(("chat", chat_id), self.public_words(chat_id) if public
                                   else m.chat_words(chat_id))

        def users(result):
            mine = {m.user_of(i) for i in seen}
            for user_id in result.get("user_ids") or []:
                if user_id not in mine:
                    self.found_row(("user", user_id), "%s, contact, %s" % (
                        m.user(user_id), wording.status_words((m.users.get(user_id) or {}).get("status"))))

        def messages(result):
            for msg in result.get("messages") or []:
                self.found_row(("message", msg["chat_id"], msg["id"]), "Message in %s. %s" % (
                    m.chat(msg["chat_id"]), wording.message_words(msg, m)))
        look({"@type": "searchChatsOnServer", "query": words, "limit": 20}, chats)
        look({"@type": "searchContacts", "query": words, "limit": 20}, users)
        if len(low) >= 4:
            look({"@type": "searchPublicChats", "query": low}, lambda r: chats(r, True))
        look({"@type": "searchMessages", "query": words, "offset": "", "limit": 50,
              "min_date": 0, "max_date": 0}, messages)

    def public_words(self, chat_id):
        """A chat found on Telegram that you are not in."""
        m = self.model
        record = m.user_info(chat_id) if m.is_private(chat_id) else m.group_of(chat_id)
        names = (record.get("usernames") or {}).get("active_usernames") or []
        parts = [m.chat(chat_id), m.kind_words(chat_id)] + m.about(chat_id)
        parts += ["@" + names[0] if names else "", "" if m.is_private(chat_id) else m.status_words(chat_id)]
        return "Found on Telegram: " + ", ".join(p for p in parts if p)

    def found_row(self, key, words):
        row = TextRow(key, words)
        row.show_all()
        self.results.add(row)

    def say_found(self):
        kinds = [r.key[0] for r in self.results.get_children()]
        chats, messages = len(kinds) - kinds.count("message"), kinds.count("message")
        if not kinds:
            self.announce("Nothing found.")
            return
        self.announce(" and ".join(x for x in (wording.plural(chats, "chat") if chats else "",
                                               wording.plural(messages, "message") if messages else "") if x)
                      + " found.")

    def key_to_results(self):
        if self.left_stack.get_visible_child_name() == "results" and self.results.get_children():
            self.results.select_row(self.results.get_row_at_index(0))
            focus_list(self.results)
        elif self.filter.get_text().strip():
            self.announce("Nothing found.")
        else:
            self.to_chats()

    def open_found(self, row):
        kind = row.key[0]
        if kind == "chat":
            self.open_chat(row.key[1])
        elif kind == "user":
            self.write_to(row.key[1])
        else:
            self.open_chat(row.key[1], target=row.key[2])

    def write_to(self, user_id):
        """The private chat with somebody."""
        self.ask({"@type": "createPrivateChat", "user_id": user_id, "force": False},
                 lambda chat: self.open_chat(chat["id"]))

    # ----- Chats and Settings at the bottom -----
    def bottom_chosen(self, key):
        if key == "settings":
            self.show_left("settings")
        elif self.left_stack.get_visible_child_name() == "settings":
            self.show_left("results" if self.filter.get_text().strip() else "chats")

    def key_settings(self):
        self.show_side("left")
        self.show_left("settings")
        focus_list(self.settings_list)
