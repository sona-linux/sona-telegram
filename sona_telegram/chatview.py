# Sona Telegram: an open chat, the right side of the window, as in
# Unigram: its name and buttons, what is pinned, the messages with a line
# for each day and one before the unread ones, the buttons of the selected
# message, and the message box.
#
# Opening a chat puts the keyboard on the first unread message, or on the
# last one. What you type there goes into the message box.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, GLib, Gtk  # noqa: E402

from . import keys, menus, wording  # noqa: E402
from .model import same_topic  # noqa: E402
from .widgets import Buttons, TextRow, button, icon_button, label, strip  # noqa: E402

PAGE = 40           # how many messages are asked for at a time
NEAR = 6            # this close to the end of what is loaded, more is loaded


class ChatView:
    """The open chat (a part of window.Window)."""

    def chat_page(self):
        self.current_chat = 0
        self.message_rows = {}
        self.day_rows = {}
        self.unread_row = None
        self.unread_from = 0
        self.turn = 0               # goes up with every chat that is opened
        self.viewed = set()         # the messages of the open chat that you were on
        self.older_done = self.newer_done = False
        self.loading_older = self.loading_newer = False
        self.then_step = self.then_down = 0
        self.chosen_messages = None
        self.properties = {}        # message: what may be done with it
        self.rights = None          # what the chat's rights were when these were asked for
        self.matches, self.match_index = [], 0      # what the search in the chat found
        self.more_matches = None    # asks for the ones after them
        self.pinned = []
        self.pinned_at = 0
        self.said_reply, self.said_reply_at = None, 0.0     # see key_say_replied
        self.wanted_words = set()   # voice messages Telegram writes down
        self.downloading = {}       # (account, file): how many percent of a large one were told
        self.trail, self.trail_at = [], -1      # the chats you went through
        self.on_trail = False
        self.target = self.resume = 0
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(6)

        head = Gtk.Box(spacing=6)
        self.back_button = icon_button("go-previous-symbolic", "Back to chats", self.key_escape, "Escape")
        self.title_button = Gtk.Button()
        self.title_button.set_relief(Gtk.ReliefStyle.NONE)
        self.title_words = label("", wrap=False)
        self.title_words.set_ellipsize(3)
        self.title_button.add(self.title_words)
        self.title_button.connect("clicked", lambda *_: self.key_chat_info())
        self.topics_button = button("Topics", self.key_to_topics, keys.shortcut("to_topics"),
                                    "The topics of this group.")
        self.call_button = icon_button("call-start-symbolic", "Call", lambda: self.call_chat(self.current_chat),
                                       keys.shortcut("call"))
        self.video_button = icon_button("camera-web-symbolic", "Video call",
                                        lambda: self.call_chat(self.current_chat, True), keys.shortcut("video_call"))
        self.search_button = icon_button("system-search-symbolic", "Search this chat", self.key_find,
                                         keys.shortcut("find"))
        self.options_button = icon_button("view-more-symbolic", "Actions menu", self.header_menu)
        head.pack_start(self.back_button, False, False, 0)
        head.pack_start(self.title_button, True, True, 0)
        for b in (self.topics_button, self.call_button, self.video_button, self.voice_top(), self.search_button,
                  self.options_button):
            head.pack_start(b, False, False, 0)
        for b in (self.topics_button, self.call_button, self.video_button):
            b.set_no_show_all(True)
        box.pack_start(head, False, False, 0)

        self.bars = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.pinned_button = button("Pinned message", self.next_pinned, about="Goes to it, and next to the one before.")
        self.pinned_button.set_no_show_all(True)
        self.bar_shown = None
        self.action_bar = Gtk.Box(spacing=6)
        self.action_bar.set_no_show_all(True)
        self.bars.pack_start(self.voice_bar(), False, False, 0)
        self.bars.pack_start(self.pinned_button, False, False, 0)
        self.bars.pack_start(self.action_bar, False, False, 0)
        box.pack_start(self.bars, False, False, 0)

        self.search_bar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.search_entry = Gtk.Entry()
        self.search_entry.set_placeholder_text("Search this chat")
        self.search_entry.get_accessible().set_name("Search this chat")
        self.search_entry.set_hexpand(True)
        self.search_bar.pack_start(self.search_entry, False, False, 0)
        found = Buttons("Search")
        for b in (button("Find", self.key_find_in_chat, "Enter, in the search box"),
                  button("Next older match", self.key_next_match, "F3"),
                  button("Next newer match", self.key_previous_match, "Shift+F3"),
                  button("Close search", self.close_search, "Escape")):
            found.put(b)
        self.search_bar.pack_start(strip(found), False, False, 0)
        self.search_bar.show_all()
        self.search_bar.set_no_show_all(True)
        box.pack_start(self.search_bar, False, False, 0)

        self.message_list = Gtk.ListBox()
        self.message_list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        # Linda searches a GTK 3 list box by first letter. With the plain
        # role "list" it reads the list the same, and leaves the letters to
        # this window: what you type goes into the message box.
        self.message_list.get_accessible().set_role(Atk.Role.LIST)
        self.message_list.get_accessible().set_name("Messages")
        self.message_list.set_sort_func(lambda a, b: (a.place > b.place) - (a.place < b.place))
        self.message_list.connect("row-selected", self.message_selected)
        self.message_list.connect("row-activated", lambda *_: None)
        self.message_placeholder = label("Loading messages.")
        self.message_placeholder.show()
        self.message_list.set_placeholder(self.message_placeholder)
        menus.on_menu_key(self.message_list, self.selected_message_menu)
        self.message_scroll = Gtk.ScrolledWindow()
        self.message_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.message_scroll.set_vexpand(True)
        self.message_scroll.set_can_focus(False)
        self.message_scroll.add(self.message_list)
        box.pack_start(self.message_scroll, True, True, 0)

        self.message_buttons = Buttons("The selected message")
        put = self.message_buttons.put
        self.reply_button = put(button("Reply", self.key_reply, keys.shortcut("reply")))
        self.forward_button = put(button("Forward", self.key_forward_message, keys.shortcut("forward_message")))
        self.react_button = put(button("React", self.react_clicked,
                                       about="Adds an emoji to the message, or takes it away."))
        self.copy_button = put(button("Copy", self.key_copy, keys.shortcut("copy")))
        self.edit_button = put(button("Edit", self.key_edit, keys.shortcut("edit"), "Edits your own message."))
        self.delete_button = put(button("Delete", self.key_delete, keys.shortcut("delete")))
        self.play_button = put(button("Play", self.play_clicked, "Space, on a voice message, music or a video",
                                      "Plays the sound of it."))
        self.open_button = put(button("Open", self.key_open_attachment, "Space, on a photo or a file"))
        self.save_button = put(button("Save", self.key_save, keys.shortcut("save"),
                                      "Saves its photo or file in your Downloads folder."))
        self.call_again_button = put(button("Call them", lambda: self.call_chat(self.current_chat),
                                            keys.shortcut("call")))
        self.more_button = put(button("Message options", self.message_options, "The menu key or Shift+F10"))
        # What a bot put under the selected message.
        self.inline_buttons = Buttons("The message's own buttons")
        self.inline_buttons.set_no_show_all(True)
        self.inline_shown = None
        box.pack_start(strip(self.inline_buttons), False, False, 0)
        box.pack_start(strip(self.message_buttons), False, False, 0)
        self.message_choosing = Gtk.Box(spacing=6)
        self.message_choosing_words = label("", wrap=False)
        self.message_choosing.pack_start(self.message_choosing_words, False, False, 0)
        self.message_choosing_buttons = Buttons("The chosen messages")
        for text, do in (("Forward", self.key_forward_message), ("Copy", self.key_copy), ("Save", self.key_save),
                         ("Delete", self.key_delete)):
            self.message_choosing_buttons.put(button(text, do))
        self.message_choosing_buttons.put(button("Stop choosing", self.stop_choosing_messages, "Escape"))
        self.message_choosing.pack_start(strip(self.message_choosing_buttons), True, True, 0)
        self.message_choosing.show_all()
        self.message_choosing.set_no_show_all(True)
        self.message_choosing.hide()
        box.pack_start(self.message_choosing, False, False, 0)

        self.jump_buttons = Buttons("Go to")
        self.mention_button = self.jump_buttons.put(button("Next mention", self.next_mention))
        self.reaction_button = self.jump_buttons.put(button("Next reaction", self.next_reaction))
        self.vote_button = self.jump_buttons.put(button("Next vote", self.next_vote))
        self.newest_button = self.jump_buttons.put(button("Newest message", self.key_newest, keys.shortcut("newest")))
        for b in (self.mention_button, self.reaction_button, self.vote_button):
            b.set_no_show_all(True)
        box.pack_start(strip(self.jump_buttons), False, False, 0)
        box.pack_start(self.writing_part(), False, False, 0)
        self.search_bar.hide()
        return box

    # ----- the top -----
    def title_of_chat(self):
        chat_id = self.current_chat
        if self.model.open_topic:
            name = self.topic_name(self.model.open_topic)
            return name, "in " + self.model.chat(chat_id)
        return self.model.chat(chat_id), self.model.status_words(chat_id)

    def update_header(self):
        if not self.current_chat:
            return
        name, status = self.title_of_chat()
        words = ", ".join(x for x in (name, status) if x)
        if self.title_words.get_text() != words:
            self.title_words.set_text(words)
            self.title_button.get_accessible().set_name(words)
            self.title_button.get_accessible().set_description(
                "Opens the chat's info. Shortcut: %s." % keys.shortcut("chat_info"))
        self.topics_button.set_visible(self.model.is_forum(self.current_chat))
        self.call_button.set_visible(self.may_call(self.current_chat))
        self.video_button.set_visible(self.may_video_call(self.current_chat))
        c = self.model.counts(self.current_chat)
        before = self.jump_buttons.usable()
        for b, field, what in ((self.mention_button, "unread_mention_count", "mention"),
                               (self.reaction_button, "unread_reaction_count", "reaction"),
                               (self.vote_button, "unread_poll_vote_count", "vote")):
            n = c.get(field) or 0
            b.set_visible(bool(n))
            b.set_label("Next %s, %d new" % (what, n))
        jumps, focus = self.jump_buttons.usable(), self.get_focus()
        if jumps != before and not (focus is not None and focus.is_ancestor(self.jump_buttons)):
            self.jump_buttons.stop_at(jumps[0])         # Tab comes to what is new
        unread = c.get("unread_count") or 0
        self.newest_button.set_label("Newest message" + (", %d unread" % unread if unread else ""))

    def update_bars(self):
        """What is above the messages: its voice chat, what is pinned, and
        what Telegram asks about a chat (add to contacts, report spam, join
        requests)."""
        chat_id = self.current_chat
        if not chat_id:
            return
        self.update_voice()
        words, entries = self.bar_words(chat_id)
        shown = (chat_id, words, [text for text, _do in entries])
        if shown != self.bar_shown:
            self.bar_shown = shown
            focus = self.get_focus()
            inside = focus is not None and focus.is_ancestor(self.action_bar)
            for w in self.action_bar.get_children():
                self.action_bar.remove(w)
            if words:
                self.action_bar.pack_start(label(words), False, False, 0)
            for text, do in entries:
                self.action_bar.pack_start(button(text, do), False, False, 0)
            for w in self.action_bar.get_children():
                w.show_all()
            self.action_bar.set_visible(bool(words or entries))
            if inside:
                self.focus_messages()       # the button you were on is gone
        self.update_writing()

    def bar_words(self, chat_id):
        c = self.model.chats.get(chat_id) or {}
        bar = c.get("action_bar") or {}
        kind = bar.get("@type", "")
        name = self.model.chat(chat_id)
        close = ("Hide this", lambda: self.ask({"@type": "removeChatActionBar", "chat_id": chat_id}))
        report = ("Report spam", lambda: self.report_chat(chat_id))
        if kind == "chatActionBarReportAddBlock":
            return "%s is not in your contacts." % name, [
                ("Add to contacts", lambda: self.edit_contact(self.model.user_of(chat_id))),
                ("Block", lambda: self.block(chat_id)), report, close]
        if kind == "chatActionBarAddContact":
            return "", [("Add %s to contacts" % name, lambda: self.edit_contact(self.model.user_of(chat_id))), close]
        if kind == "chatActionBarReportSpam":
            return "", [report, close]
        if kind == "chatActionBarSharePhoneNumber":
            return "", [("Share my phone number", lambda: self.ask(
                {"@type": "sharePhoneNumber", "user_id": self.model.user_of(chat_id)}, done="Shared.")), close]
        if kind == "chatActionBarInviteMembers":
            return "", [("Invite members", lambda: self.add_members(chat_id)), close]
        requests = (c.get("pending_join_requests") or {}).get("total_count", 0)
        if requests:
            return "", [("%s to join" % wording.plural(requests, "request"), lambda: self.join_requests(chat_id))]
        return "", []

    def key_say_chat(self):
        if not self.current_chat:
            self.announce("No chat is open.")
            return
        self.announce(", ".join(x for x in self.title_of_chat() if x))

    def key_to_title(self):
        if not self.need_chat():
            return
        self.show_side("right")
        self.show_right("chat")
        self.title_button.grab_focus()

    # ----- opening and leaving -----
    def open_chat(self, chat_id, target=0, topic=None, focus=True, info=None):
        """Opens a chat, or one topic of it; at the message target, when it
        is given. info: what Telegram knows of these comments (a
        messageThreadInfo), when that was asked for already."""
        first = self.asked_first(chat_id, topic) if info is None else None
        if first is not None:
            turn, on_trail = self.turn, self.on_trail

            def got(result):
                if turn != self.turn:
                    return                      # you opened another one meanwhile
                if first["@type"] == "getChat" and result.get("@type") == "error":
                    self.announce(wording.error_words(result))
                    return
                if result.get("@type") == "forumTopic":
                    self.model.keep_topic(chat_id, result)
                elif result.get("@type") == "chat":
                    self.model.chats.setdefault(chat_id, result)
                self.on_trail = on_trail
                self.open_chat(chat_id, target, topic, focus, result if first["@type"] != "getChat" else None)
                self.on_trail = False
            self.app.client.request(first, got)
            return
        if self.model.is_forum(chat_id) and topic is None and not target:
            c = self.model.chats[chat_id]
            if c.get("view_as_topics", True):
                self.open_topics(chat_id)
                return
        same = chat_id == self.current_chat and same_topic(topic or None, self.model.open_topic)
        if same and self.message_rows:
            self.show_right("chat")
            if target:
                self.go_to_message(target)
            elif focus:
                self.focus_messages()
            return
        kept = chat_id == self.current_chat
        if self.current_chat:
            self.leave_chat(keep_open=kept)
        self.turn += 1
        self.current_chat = chat_id
        self.viewed = set()
        if chat_id in self.recent_chats:
            self.recent_chats.remove(chat_id)
        self.recent_chats.append(chat_id)
        if not self.on_trail:
            self.trail = (self.trail[:self.trail_at + 1] + [(chat_id, topic)])[-50:]
            self.trail_at = len(self.trail) - 1
        m = self.model
        # An empty topic: all messages of a group that has topics.
        m.open_chat, m.open_topic, m.messages, m.shown = chat_id, topic or None, {}, set()
        m.thread = info if m.thread_open() and (info or {}).get("@type") == "messageThreadInfo" else {}
        self.clear_messages()
        self.properties, self.rights = {}, m.rights_in(chat_id)
        self.older_done = self.newer_done = False
        self.loading_older = self.loading_newer = False
        self.matches, self.more_matches = [], None
        self.pinned, self.pinned_at = [], 0
        self.pinned_button.hide()
        self.search_bar.hide()
        self.target = target
        name, _status = self.title_of_chat()
        self.message_list.get_accessible().set_name(name)
        self.message_placeholder.set_text("Loading messages.")
        self.update_header()
        self.show_right("chat")
        # The list has the keyboard while its messages load.
        self.message_list.set_can_focus(True)
        self.inline_shown = None
        self.show_inline_buttons(None)
        if focus:
            self.message_list.grab_focus()
        if not kept:                # TDLib counts how often it was opened
            self.app.client.request({"@type": "openChat", "chat_id": chat_id})
        self.not_marked(chat_id)
        self.writing_opened()
        self.update_bars()
        self.load_start(target)
        self.load_pinned()
        row = self.chat_rows.get(chat_id)
        if row is not None and self.chat_list.get_selected_row() is not row:
            self.chat_list.select_row(row)
        self.update_chat(chat_id)

    def asked_first(self, chat_id, topic):
        """What Telegram has to say before a chat can be opened: the chat;
        how far you read these comments, or this topic."""
        kind = (topic or {}).get("@type")
        if chat_id not in self.model.chats:
            return {"@type": "getChat", "chat_id": chat_id}
        if chat_id == self.current_chat and same_topic(topic or None, self.model.open_topic):
            return None
        if kind == "messageTopicThread":
            return {"@type": "getMessageThread", "chat_id": chat_id, "message_id": topic["message_thread_id"]}
        if kind == "messageTopicForum" and "last_read_inbox_message_id" not in self.model.topic_record(
                chat_id, topic["forum_topic_id"]):
            return {"@type": "getForumTopic", "chat_id": chat_id, "forum_topic_id": topic["forum_topic_id"]}
        return None

    def not_marked(self, chat_id):
        """A chat that you marked as unread is not so any more once you
        opened it."""
        if (self.model.chats.get(chat_id) or {}).get("is_marked_as_unread"):
            self.app.client.request({"@type": "toggleChatIsMarkedAsUnread", "chat_id": chat_id,
                                     "is_marked_as_unread": False})

    def leave_chat(self, keep_open=False):
        """What has to be put away when a chat is left."""
        chat_id = self.current_chat
        if not chat_id:
            return
        row = self.message_list.get_selected_row()
        if row is not None and row.key and not self.model.open_topic:
            self.app.positions.put(chat_id, row.key)
        self.writing_left()
        self.stop_playing()
        self.stop_choosing_messages(quiet=True)
        if not keep_open:
            self.app.client.request({"@type": "closeChat", "chat_id": chat_id})
        self.current_chat = 0
        self.turn += 1
        m = self.model
        m.open_chat, m.open_topic, m.messages, m.shown, m.thread = 0, None, {}, set(), {}
        self.clear_messages()
        self.update_chat(chat_id)

    def close_chat(self):
        """Back to the chats, at the one you were in."""
        chat_id = self.current_chat
        self.leave_chat()
        self.show_right("none")
        self.show_chats(focus=True, chat_id=chat_id)

    def clear_messages(self):
        for row in self.message_list.get_children():
            self.message_list.remove(row)
        self.message_rows, self.day_rows = {}, {}
        self.unread_row, self.unread_from = None, 0

    # ----- loading -----
    def history_query(self, from_id, offset, limit):
        """The messages of what is open: a chat, a topic, or comments."""
        topic = self.model.open_topic or {}
        q = {"from_message_id": from_id, "offset": offset, "limit": limit}
        kind = topic.get("@type")
        if kind == "messageTopicForum":
            return dict(q, **{"@type": "getForumTopicHistory", "chat_id": self.current_chat,
                              "forum_topic_id": topic["forum_topic_id"]})
        if kind == "messageTopicThread":
            return dict(q, **{"@type": "getMessageThreadHistory", "chat_id": self.current_chat,
                              "message_id": topic["message_thread_id"]})
        if kind == "messageTopicSavedMessages":
            return dict(q, **{"@type": "getSavedMessagesTopicHistory",
                              "saved_messages_topic_id": topic["saved_messages_topic_id"]})
        return dict(q, **{"@type": "getChatHistory", "chat_id": self.current_chat, "only_local": False})

    def load(self, from_id, offset, limit, then):
        """Asks for messages; then(new ones, how many came), while the same
        chat is open."""
        turn, chat_id = self.turn, self.current_chat

        def answer(result):
            if turn != self.turn:
                return
            if result.get("@type") == "error":
                self.message_placeholder.set_text(wording.error_words(result))
                self.announce(wording.error_words(result))
                self.loading_older = self.loading_newer = False
                return
            got = [m for m in result.get("messages") or [] if m]
            if not got and not offset:
                # Above the first comment stands what they are about.
                got = [m for m in self.model.thread.get("messages") or [] if m and m["id"] not in self.model.messages]
            added = self.model.add_history(chat_id, got)
            for m in added:
                self.add_message_row(m, lines=False)
            if added:
                self.update_lines()
            then(added, len(got))
        self.app.client.request(self.history_query(from_id, offset, limit), answer)

    def load_start(self, target):
        """The first messages: around the target, around the first unread
        one, or the newest."""
        c = self.model.chats.get(self.current_chat) or {}
        unread = self.model.counts(self.current_chat).get("unread_count")
        read = self.model.last_read(self.current_chat)
        # Nothing new: back to where you were, when that was further up.
        self.resume = 0 if self.model.open_topic or unread else self.app.positions.get(self.current_chat)
        if self.resume >= (c.get("last_message") or {}).get("id", 0):
            self.resume = 0
        around = target or (read if unread and read else self.resume)
        rounds = []

        def first(_added, got):
            rounds.append(got)
            ids = self.model.messages
            if got and len(ids) < 20 and len(rounds) < 6:
                # TDLib gives a few at a time.
                self.load(min(ids), 0, PAGE, first)
                return
            if not got and len(rounds) == 1 and around:
                self.load(0, 0, PAGE, first)
                return
            if not got:
                self.older_done = True
            self.newer_done = self.has_newest()
            self.history_ready()
        if around:
            self.load(around, -PAGE + 10, PAGE, first)
        else:
            self.load(0, 0, PAGE, first)

    def has_newest(self):
        """Whether the newest message of what is open is loaded."""
        if self.model.open_topic:
            return self.newer_done
        last = ((self.model.chats.get(self.current_chat) or {}).get("last_message") or {}).get("id", 0)
        return not last or bool(self.model.messages) and max(self.model.messages) >= last

    def history_ready(self):
        self.message_list.set_can_focus(False)
        here = self.get_focus() in (None, self.message_list)
        target, self.target = self.target, 0
        if not self.model.messages:
            self.newer_done = True
            self.message_placeholder.set_text("No messages yet.")
            if here:
                self.focus_no_messages()
                self.announce("No messages yet.")
            return
        first = self.model.first_unread(self.current_chat)
        if first is not None:
            self.unread_from = first["id"]
            self.update_lines()
        if target:
            self.go_to_message(target)
        elif here:
            if first is None and not self.newer_done and self.resume not in self.message_rows:
                self.load_newest()
                return
            self.focus_message(first["id"] if first is not None else self.resume if self.resume in self.message_rows
                               else max(self.model.messages))

    def load_older(self, step=0):
        """step: -1 when the Up key waits for the message above."""
        self.then_step = step
        if self.loading_older or self.older_done or not self.model.messages:
            return
        self.loading_older = True
        oldest = min(self.model.messages)

        def loaded(added, got):
            self.loading_older = False
            if not got or not added:
                self.older_done = True
            row = self.message_list.get_selected_row()
            if added and row is not None and not row.key and row.place[0] < oldest:
                # You were on the line of a day, which went up to that day's
                # first message: you stay where you were.
                here = self.message_rows[oldest]
                self.message_list.select_row(here)
                if row.is_focus():
                    here.grab_focus()
            step, self.then_step = self.then_step, 0
            if step and added:
                self.row_step(step)
            elif step:
                self.announce("This is the first message of the chat.")
        self.load(oldest, 0, PAGE, loaded)

    def load_newer(self, step=0):
        """step: 1 when the Down key waits for the message below."""
        self.then_down = step
        if self.loading_newer or self.newer_done or not self.model.messages:
            return
        self.loading_newer = True
        newest = max(self.model.messages)

        def loaded(added, _got):
            self.loading_newer = False
            if not added or self.has_newest():
                self.newer_done = True
            step, self.then_down = self.then_down, 0
            if step and added:
                self.row_step(step)
        self.load(newest, -PAGE, PAGE, loaded)

    def load_newest(self, focus=True):
        """From somewhere in the past to the end of the chat."""
        self.turn += 1
        self.model.messages = {}
        self.clear_messages()
        self.older_done, self.loading_older, self.loading_newer = False, False, False
        if focus:
            self.message_list.set_can_focus(True)
            self.message_list.grab_focus()

        def loaded(_added, _got):
            self.newer_done = True
            self.message_list.set_can_focus(False)
            if self.model.messages and focus:
                self.focus_message(max(self.model.messages))
        self.load(0, 0, PAGE, loaded)

    # ----- rows -----
    def words_of(self, message, when=True):
        always = self.app.settings["senders"] != "groups"
        chat_id = message.get("chat_id")
        words = self.model.message_words(message, sender=always or not self.model.is_private(chat_id), when=when)
        if self.chosen_messages is not None and message["id"] in self.chosen_messages:
            words = "Chosen: " + words
        return words

    def add_message_row(self, message, lines=True):
        row = TextRow(message["id"], self.words_of(message))
        row.place = (message["id"], 0)
        row.show_all()
        self.message_rows[message["id"]] = row
        self.message_list.add(row)
        if lines:
            self.update_lines()
        # Replies to this one say whom they reply to now.
        for other in self.model.messages.values():
            if (other.get("reply_to") or {}).get("message_id") == message["id"] and other["id"] in self.message_rows:
                self.refresh_message(other["id"])
        return row

    def update_lines(self):
        """The line before each day, and the one before the unread ones."""
        days = {}
        for i in sorted(self.message_rows):
            m = self.model.find(i)
            if m is not None:
                days.setdefault(wording.day_of(m.get("date")), (i, m.get("date")))
        moved = False
        for day in [d for d in self.day_rows if d not in days]:
            self.message_list.remove(self.day_rows.pop(day))
        for day, (first, stamp) in days.items():
            row = self.day_rows.get(day)
            if row is None:
                row = self.day_rows[day] = self.line_row(wording.day_words(stamp), (first, -2))
            elif row.place != (first, -2):
                row.place = (first, -2)
                moved = True
        if self.unread_from and self.unread_row is None and self.unread_from in self.message_rows:
            self.unread_row = self.line_row("Unread messages", (self.unread_from, -1))
        if moved:
            self.message_list.invalidate_sort()

    def line_row(self, words, place):
        row = TextRow(None, words)
        row.lab.set_xalign(0.5)
        row.lab.get_style_context().add_class("dim-label")
        row.place = place
        row.show_all()
        self.message_list.add(row)
        return row

    def refresh_message(self, message_id):
        row = self.message_rows.get(message_id)
        m = self.model.find(message_id)
        if row is not None and m is not None:
            words = self.words_of(m)
            if row.text != words:
                row.set_text(words)

    def refresh_all(self):
        for i in list(self.message_rows):
            self.refresh_message(i)

    def remove_messages(self, ids):
        selected = self.message_list.get_selected_row()
        # is_focus, not has_focus: the question "Delete this message?" may
        # still be in front when Telegram has deleted it.
        had_focus = selected is not None and selected.is_focus()
        for i in ids:
            row = self.message_rows.pop(i, None)
            self.properties.pop(i, None)
            if row is None:
                continue
            index = row.get_index()
            self.message_list.remove(row)
            if row is not selected:
                continue
            nxt = self.message_row_near(index)
            if nxt is not None:
                self.message_list.select_row(nxt)
                if had_focus:
                    nxt.grab_focus()
            elif had_focus:
                self.focus_no_messages()
            selected = nxt
        self.update_lines()
        if not self.message_rows:
            self.message_placeholder.set_text("No messages yet.")

    def message_row_near(self, index):
        """The message at or beside a place in the list, not a day's line."""
        rows = self.message_list.get_children()
        for i in list(range(index, len(rows))) + list(range(min(index, len(rows)) - 1, -1, -1)):
            if rows[i].key:
                return rows[i]
        return None

    # ----- the keyboard in the messages -----
    def selected_message(self):
        row = self.message_list.get_selected_row()
        return self.model.find(row.key) if row is not None and row.key else None

    def focus_message(self, message_id):
        row = self.message_rows.get(message_id)
        if row is None:
            return False
        self.message_list.select_row(row)
        row.grab_focus()
        return True

    def focus_messages(self):
        """The keyboard to the messages, where it was."""
        self.show_side("right")
        self.show_right("chat")
        row = self.message_list.get_selected_row()
        if row is None and self.message_rows:
            row = self.message_rows[max(self.message_rows)]
        if row is None:
            self.focus_no_messages()
            return
        self.message_list.select_row(row)
        row.grab_focus()

    def focus_no_messages(self):
        """A chat with no messages: the message box, or the chat's name
        where you may not write."""
        (self.composer if self.composer.is_visible() else self.title_button).grab_focus()

    def say_here(self, words):
        """Says why a key goes nowhere in the chat. When it was pressed on
        a page over the chat, that page is gone: the messages have the
        keyboard then."""
        self.announce(words)
        if self.get_focus() is None:
            self.focus_messages()

    def row_step(self, by):
        row = self.message_list.get_selected_row()
        nxt = self.message_list.get_row_at_index(row.get_index() + by) if row is not None else None
        if nxt is not None:
            self.message_list.select_row(nxt)
            nxt.grab_focus()

    def message_selected(self, _list, row):
        if row is None or not self.current_chat:
            return
        if row.key:
            if self.is_active():
                self.mark_read(row.key)
            self.want_properties(row.key)
        self.update_message_buttons()
        index = row.get_index()
        if index < NEAR:
            GLib.idle_add(lambda: self.load_older(self.then_step) and False)
        if index >= len(self.message_list.get_children()) - NEAR:
            GLib.idle_add(lambda: self.load_newer(self.then_down) and False)

    def key_maybe_older(self):
        row = self.message_list.get_selected_row()
        if row is None or row.get_index() != 0:
            return False
        if self.older_done:
            self.announce("This is the first message of the chat.")
        else:
            self.load_older(-1)
        return True

    def key_maybe_newer(self):
        row = self.message_list.get_selected_row()
        if row is None or row.get_index() != len(self.message_list.get_children()) - 1 or self.newer_done:
            return False
        self.load_newer(1)
        return True

    def key_newest(self):
        if not self.need_chat():
            return
        if not self.newer_done:
            self.load_newest()
        elif self.message_rows:
            self.focus_message(max(self.message_rows))
        else:
            self.say_here(self.message_placeholder.get_text())

    def key_to_last_message(self):
        if self.need_chat():
            self.show_side("right")
            self.show_right("chat")
            self.key_newest()

    def key_to_unread(self):
        if not self.need_chat():
            return
        self.show_side("right")
        self.show_right("chat")
        first = self.model.first_unread(self.current_chat)
        if first is not None and self.focus_message(first["id"]):
            return
        if self.unread_from and self.focus_message(self.unread_from):
            return
        self.say_here("There are no unread messages here.")

    def need_chat(self):
        if not self.current_chat:
            self.announce("No chat is open.")
        return self.current_chat

    def need_message(self):
        """The selected message, for a button; None, and said, if none is."""
        m = self.selected_message()
        if m is None:
            self.announce("Choose a message first.")
        return m

    # ----- read, and new ones -----
    def mark_read(self, message_id):
        """You are on a message. Telegram counts everything up to it as
        read then; but a mention of you, a reaction or a vote as seen only
        in the message that is named."""
        m = self.model.find(message_id)
        unread = self.model.unread_up_to(self.current_chat, message_id)
        if m is None or not (unread or self.model.has_news(m) or message_id not in self.viewed):
            return
        self.viewed.add(message_id)
        # One that is still on its way is no place to read up to.
        ids = unread[-1:] if m.get("sending_state") else [message_id]
        if not ids:
            return
        self.app.client.request({"@type": "viewMessages", "chat_id": self.current_chat, "message_ids": ids,
                                 "source": {"@type": {
                                     "messageTopicForum": "messageSourceForumTopicHistory",
                                     "messageTopicThread": "messageSourceMessageThreadHistory"}.get(
                                         (self.model.open_topic or {}).get("@type"), "messageSourceChatHistory")},
                                 "force_read": True})
        if unread:
            self.model.read_to(self.current_chat, message_id)
            self.update_header()

    def reading(self, message):
        """Whether you are where this message is, with the window in front."""
        return (self.is_active() and self.model.in_open(message) and self.outer.get_visible_child_name() == "main"
                and self.page() == "chat")

    def message_arrived(self, m):
        """A new message in the chat you have open, window in front. Once
        it is read out, it counts as read; but not while older ones wait
        for you, for they would then count as read too."""
        if self.model.me and self.model.user_of(m["chat_id"]) == self.model.me:
            return                  # you put it there yourself, on another device
        if not self.app.settings["read_open"] or self.app.settings["speak"] == "off":
            return
        self.announce(self.words_of(m, when=False))
        if self.newer_done and (self.model.first_unread(self.current_chat) or {}).get("id") == m["id"]:
            self.mark_read(m["id"])

    def key_auto_read(self):
        on = not self.app.settings["read_open"]
        self.app.settings["read_open"] = on
        self.announce("New messages of the open chat are read out." if on
                      else "New messages of the open chat are not read out.")

    # ----- pinned messages -----
    def load_pinned(self):
        turn, chat_id = self.turn, self.current_chat

        def answer(result):
            if turn != self.turn:
                return
            self.pinned = [m for m in result.get("messages") or [] if m]
            self.pinned_at = 0
            self.show_pinned()
        self.app.client.request({"@type": "searchChatMessages", "chat_id": chat_id, "topic_id": self.model.open_topic,
                                 "query": "", "from_message_id": 0, "offset": 0, "limit": 50,
                                 "filter": {"@type": "searchMessagesFilterPinned"}}, answer)

    def show_pinned(self):
        if not self.pinned:
            self.pinned_button.hide()
            return
        m = self.pinned[self.pinned_at % len(self.pinned)]
        words = "Pinned message"
        if len(self.pinned) > 1:
            words += " %d of %d" % (self.pinned_at % len(self.pinned) + 1, len(self.pinned))
        self.pinned_button.set_label("%s: %s" % (words, wording.shorten(
            wording.content_words(m.get("content"), self.model, wording.sender_words(m, self.model)), 60)))
        self.pinned_button.show()

    def next_pinned(self):
        if self.pinned:
            m = self.pinned[self.pinned_at % len(self.pinned)]
            self.pinned_at += 1
            self.show_pinned()
            self.go_to_message(m["id"])

    # ----- going to a message -----
    def go_to_message(self, message_id, since=0):
        """The keyboard to a message, which is loaded first if need be.
        With since, to the first message from that moment on instead:
        message_id is the last one before it."""
        if not since and self.focus_message(message_id):
            return
        # Not loaded yet: what is loaded goes, and the messages around it come.
        self.turn += 1
        self.model.messages = {}
        self.clear_messages()
        self.older_done = self.newer_done = self.loading_older = self.loading_newer = False
        self.message_list.set_can_focus(True)
        self.message_list.grab_focus()

        def loaded(_added, _got):
            self.message_list.set_can_focus(False)
            self.newer_done = self.has_newest()
            if since and self.message_rows:
                after = [m["id"] for m in self.model.sorted_messages() if m.get("date", 0) >= since]
                self.focus_message(after[0] if after else max(self.message_rows))
                if not after:
                    self.announce("There is nothing from that day on. This is the last message before it.")
                return
            if not self.focus_message(message_id):
                self.announce("That message is not in the chat any more.")
                if self.message_rows:
                    near = min(self.message_rows, key=lambda i: abs(i - message_id))
                    self.focus_message(near)
                else:
                    self.load_newest()
        self.load(message_id, -PAGE // 2, PAGE, loaded)

    def jump(self, query):
        """To the next message of a search with one result (a mention)."""
        def answer(result):
            found = [m for m in result.get("messages") or [] if m]
            if found:
                self.go_to_message(found[-1]["id"])
            else:
                self.announce("There are no more.")
        self.ask(dict(query, **{"@type": "searchChatMessages", "chat_id": self.current_chat, "query": "",
                                "topic_id": self.model.open_topic, "from_message_id": 0, "offset": 0, "limit": 20}),
                 answer)

    def next_mention(self):
        self.jump({"filter": {"@type": "searchMessagesFilterUnreadMention"}})

    def next_reaction(self):
        self.jump({"filter": {"@type": "searchMessagesFilterUnreadReaction"}})

    def next_vote(self):
        self.jump({"filter": {"@type": "searchMessagesFilterUnreadPollVote"}})

    # ----- search in a chat -----
    def key_find(self):
        if self.page() != "chat":
            self.key_search_chats()
            return
        self.search_bar.show()
        self.search_entry.grab_focus()

    def close_search(self):
        self.search_bar.hide()
        self.matches, self.more_matches = [], None
        self.focus_messages()

    def key_find_in_chat(self):
        words = self.search_entry.get_text().strip()
        if not words:
            self.announce("Type what to look for.")
            return
        self.matches, self.match_index, self.more_matches = [], 0, None

        def first(result):
            if not self.matches:
                self.announce("Nothing found.")
                return
            total = max(result.get("total_count", 0), len(self.matches))
            self.announce(wording.plural(total, "message") + " found. F3 goes to the next.")
            self.go_to_message(self.matches[0])
        self.find_from(self.current_chat, words, None, first)

    def find_from(self, chat_id, words, place, then):
        """Looks for words in the chat, from a place that Telegram named
        on. It finds a hundred at most at a time; those of secret chats,
        which it does not have, are found by TDLib itself."""
        if self.model.is_secret(chat_id):
            query, on = {"@type": "searchSecretMessages", "offset": place or "", "limit": 100}, "next_offset"
        else:
            query, on = {"@type": "searchChatMessages", "topic_id": self.model.open_topic,
                         "from_message_id": place or 0, "offset": 0, "limit": 100}, "next_from_message_id"

        found = self.matches

        def answer(result):
            if found is not self.matches:
                return                  # you look for something else now, or are elsewhere
            found.extend(m["id"] for m in result.get("messages") or [] if m and m["id"] not in found)
            place = result.get(on)
            self.more_matches = (lambda then: self.find_from(chat_id, words, place, then)) if place else None
            then(result)
        self.ask(dict(query, chat_id=chat_id, query=words), answer)

    def key_next_match(self):
        return self.step_match(1)

    def key_previous_match(self):
        return self.step_match(-1)

    def step_match(self, step):
        if not self.matches:
            self.announce("Search first, with Control+F.")
            return
        new = self.match_index + step
        if new >= len(self.matches) and self.more_matches:
            more, self.more_matches = self.more_matches, None
            more(lambda _result: self.step_match(step))
            return
        if not 0 <= new < len(self.matches):
            self.announce("No more found.")
            return
        self.match_index = new
        self.go_to_message(self.matches[new])

    # ----- several messages at once -----
    def key_select_message(self):
        m = self.need_message()
        if m is not None:
            self.choose_message(m["id"])

    def choose_message(self, message_id):
        if self.chosen_messages is None:
            self.chosen_messages = set()
        self.chosen_messages.symmetric_difference_update({message_id})
        self.refresh_message(message_id)
        count = len(self.chosen_messages)
        if not count:
            self.stop_choosing_messages()
            return
        self.message_buttons.hide()
        self.message_choosing_words.set_text(wording.plural(count, "message") + " chosen.")
        self.message_choosing.show()
        self.announce(("Chosen. " if message_id in self.chosen_messages else "Not chosen. ")
                      + "%s in all." % wording.plural(count, "message"))

    def stop_choosing_messages(self, quiet=False):
        chosen, self.chosen_messages = self.chosen_messages, None
        if chosen is None:
            return
        for i in chosen:
            self.refresh_message(i)
        focus = self.get_focus()
        inside = focus is not None and focus.is_ancestor(self.message_choosing)
        self.message_choosing.hide()
        self.message_buttons.show()
        if inside:
            self.focus_messages()
        if not quiet:
            self.announce("No messages chosen.")

    def acted_on(self):
        """The messages an action is for: the chosen ones, or the selected."""
        if self.chosen_messages:
            return [self.model.find(i) for i in sorted(self.chosen_messages) if self.model.find(i)]
        m = self.need_message()
        return [m] if m is not None else []

