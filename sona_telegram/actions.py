# Sona Telegram: what can be done with a message: the menu that the menu
# key opens, in Unigram's order, and the keys and buttons for the same.
#
# TDLib says what is allowed with each message (messageProperties). It is
# asked when a message is selected, so that the menu is there at once.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import config, emoji, entities, keys, languages, menus, notices, wording  # noqa: E402
from .model import attachment, editable  # noqa: E402
from .shared import can_play, has_picture  # noqa: E402
from .widgets import button, read_only_text  # noqa: E402

TWICE = 1.0         # Left again within so many seconds goes to the message
AT_ONCE = 100       # Telegram forwards so many messages at a time
VOTERS = 50         # it tells so many who voted for a choice at a time,
MOST_VOTERS = 200   # and so many names of them are enough


class Actions:
    """What can be done with a message (a part of window.Window)."""

    # ----- what is allowed -----
    def want_properties(self, message_id, then=None):
        """Asks what may be done with a message; then(properties)."""
        got = self.properties.get(message_id)
        if got is not None:
            if then:
                then(got)
            return
        turn, chat_id = self.turn, self.current_chat

        def answer(result):
            if turn != self.turn:
                return
            if result.get("@type") == "messageProperties":
                self.properties[message_id] = result
                if (self.selected_message() or {}).get("id") == message_id:
                    self.update_message_buttons()
            if then:
                then(result if result.get("@type") == "messageProperties" else {})
        self.app.client.request({"@type": "getMessageProperties", "chat_id": chat_id, "message_id": message_id}, answer)

    def ask_now(self, query, seconds=1.5):
        """Asks Telegram, and waits a moment for the answer: for menus
        that need it before they open. None when it takes longer."""
        got = []
        self.app.client.request(query, got.append)
        deadline = time.monotonic() + seconds
        while not got and time.monotonic() < deadline:
            if not Gtk.main_iteration_do(False):
                time.sleep(0.002)
        return got[0] if got and got[0].get("@type") != "error" else None

    def allowed(self, m):
        """The properties of a message, waited for when they are not here."""
        here = m["chat_id"] == self.current_chat        # (they are kept for the open chat only)
        got = self.properties.get(m["id"]) if here else None
        if got is None:
            got = self.ask_now({"@type": "getMessageProperties", "chat_id": m["chat_id"], "message_id": m["id"]})
            if got is not None and here:
                self.properties[m["id"]] = got
        return got or {}

    def update_message_buttons(self):
        """The buttons of the selected message: only those that do
        something with it are there."""
        m = self.selected_message()
        can = self.properties.get(m["id"], {}) if m else {}
        focus = self.get_focus()
        row = next((r for r in (self.message_buttons, self.inline_buttons)
                    if focus is not None and focus.is_ancestor(r)), None)
        service = m is None or wording.is_service(m)
        plays = m is not None and can_play(m)
        for b, on in (
                (self.reply_button, not service and self.write_row.get_visible()),
                (self.forward_button, not service and can.get("can_be_forwarded", True)),
                (self.react_button, not service and not self.model.is_secret(self.current_chat)),
                (self.copy_button, not service and m.get("can_be_saved", True)),
                (self.edit_button, m is not None and bool(editable(m, can)[0])),
                (self.delete_button, m is not None and (can.get("can_be_deleted_only_for_self", True)
                                                        or can.get("can_be_deleted_for_all_users", True))),
                (self.play_button, plays or self.app.player.playing),
                (self.open_button, m is not None and (not plays or has_picture(m)) and bool(self.opens(m))),
                (self.save_button, m is not None and bool(attachment(m)[0]) and m.get("can_be_saved", True)),
                (self.call_again_button, is_call(m)),
                (self.more_button, m is not None)):
            if b.get_visible() != bool(on):
                b.set_visible(bool(on))
        words = self.opens(m) if m is not None else ""
        self.open_button.set_label({"vote": "Vote", "link": "Open the link", "map": "Show on a map",
                                    "contact": "Write to them", "story": "Show the story"}.get(words, "Open"))
        self.show_inline_buttons(m)
        if row is not None and self.get_focus() is None and not (row.get_visible() and row.focus()):
            self.focus_messages()       # the button you were on is gone

    @staticmethod
    def opens(m):
        """What Open does with a message: "vote", "link", "file"... or ""."""
        content = m.get("content") or {}
        kind = content.get("@type", "")
        if kind == "messagePoll":
            return "" if (content.get("poll") or {}).get("is_closed") else "vote"
        if kind == "messageChecklist":
            return "tasks"
        if kind in ("messageLocation", "messageVenue", "messageLiveLocation"):
            return "map"
        if kind == "messageContact":
            return "contact"
        if kind == "messageStory":
            return "story"
        if attachment(m)[0]:
            return "file"
        return "link" if message_links(m) else ""

    def show_inline_buttons(self, m):
        """The buttons a bot put under the selected message."""
        found = wording.buttons_of(m)
        marks = (m or {}).get("id"), [b.get("text") for b in found]
        if self.inline_shown == marks:
            return
        # A bot often changes them after a press: Next stays under the keyboard.
        same = self.inline_shown is not None and self.inline_shown[0] == marks[0]
        old = self.inline_buttons.get_children()
        at = old.index(self.inline_buttons.current) if same and self.inline_buttons.current in old else 0
        self.inline_shown = marks
        for b in old:
            self.inline_buttons.remove(b)
        self.inline_buttons.settle()
        for one in found:
            self.inline_buttons.put(button(one.get("text", ""), lambda o=one, m=m: self.press_button(m, o))).show()
        if found:
            self.inline_buttons.stop_at(self.inline_buttons.get_children()[min(at, len(found) - 1)])
        self.inline_buttons.set_visible(bool(found))

    # ----- the menu -----
    def message_options(self):
        entries = self.selected_message_menu()
        if entries:
            menus.popup(entries, self.more_button)

    def selected_message_menu(self):
        row = self.message_list.get_selected_row()
        if row is not None and not row.key:
            return [("Say this again", lambda: self.announce(row.text))]
        m = self.need_message()
        if m is None:
            return []
        if self.chosen_messages:
            n = wording.plural(len(self.chosen_messages), "message")
            return [("Forward %s..." % n, self.key_forward_message, keys.shortcut("forward_message")),
                    ("Copy %s" % n, self.key_copy, keys.shortcut("copy")), ("Save the files", self.key_save),
                    ("Delete %s..." % n, self.key_delete, keys.shortcut("delete")), None,
                    ("Choose this one too, or not", self.key_select_message, keys.shortcut("select_message")),
                    ("Stop choosing", self.stop_choosing_messages, "Escape")]
        return self.message_menu(m)

    def message_menu(self, m):
        can = self.allowed(m)
        service = wording.is_service(m)
        writes = self.write_row.get_visible()
        content = m.get("content") or {}
        kind = content.get("@type", "")
        state = m.get("sending_state") or {}
        if state.get("@type") == "messageSendingStateFailed":
            # Some can't go out again as they are (and Telegram Stars, that
            # some people want for a message, can't be paid here).
            again = state.get("can_retry") and not state.get("required_paid_message_star_count")
            return [again and ("Send again", lambda: self.resend(m)),
                    ("Copy", self.key_copy, keys.shortcut("copy")),
                    ("Delete...", self.key_delete, keys.shortcut("delete"))]
        poll = content.get("poll") or {}
        voted = any(o.get("is_chosen") for o in poll.get("options") or [])
        links = [(words, lambda k=k, v=v: self.follow(k, v)) for words, k, v in message_links(m)]
        buttons = [(b.get("text", ""), lambda b=b: self.press_button(m, b)) for b in wording.buttons_of(m)]
        post = m.get("is_channel_post")
        text = bool(wording.text_of(content.get("text")) or wording.text_of(content.get("caption")))
        secret = self.model.is_secret(m["chat_id"])
        marks = can.get("can_mark_tasks_as_done") and self.model.options.get("is_premium")
        return [
            not service and not secret and ("React...", self.react_clicked),
            (can.get("can_get_viewers") or can.get("can_get_read_date")) and ("Seen by...", lambda: self.seen_by(m)),
            is_call(m) and ("Call them", lambda: self.call_chat(m["chat_id"]), keys.shortcut("call")), None,
            not service and writes and ("Reply", self.key_reply, keys.shortcut("reply")),
            text and writes and not secret and can.get("can_be_replied", True) and (
                "Quote part of it...", lambda: self.quote_part(m)),
            can.get("can_be_replied_in_another_chat") and ("Reply in another chat...", lambda: self.reply_elsewhere(m)),
            can.get("can_be_edited") and editable(m, can)[0] and ("Edit", self.key_edit, keys.shortcut("edit")),
            can.get("can_get_message_thread") and ("Show the comments" if post else "Show the replies",
                                                   lambda: self.open_thread(m)),
            None,
            can.get("can_be_pinned") and ("Unpin" if m.get("is_pinned") else "Pin...", lambda: self.pin_message(m)),
            can.get("can_get_link") and ("Copy its link", lambda: self.copy_message_link(m)),
            can.get("can_be_forwarded") and ("Forward...", self.key_forward_message, keys.shortcut("forward_message")),
            can.get("can_report_chat") and ("Report...", lambda: self.report_chat(m["chat_id"], [m["id"]])),
            ("Who sent it", self.sender_entries(m)), None,
            self.opens(m) == "vote" and not voted and ("Vote...", lambda: self.vote(m)),
            voted and not poll.get("is_closed") and poll.get("allows_revoting", True) and (
                "Take back your vote", lambda: self.send_vote(m, [])),
            kind == "messagePoll" and can.get("can_be_edited") and not poll.get("is_closed") and (
                "Stop the poll...", lambda: self.stop_poll(m)),
            kind == "messagePoll" and poll.get("can_get_voters") and ("Who voted...", lambda: self.poll_voters(m)),
            kind == "messageChecklist" and marks and ("Tasks...", lambda: self.tick_tasks(m)),
            None,
            can_play(m) and ("Play", lambda: self.play_here(m), "Space"),
            attachment(m)[0] and (("Open in another program", lambda: self.open_attachment(m)) if can_play(m)
                                  else ("Open", lambda: self.open_attachment(m), "Space")),
            attachment(m)[0] and m.get("can_be_saved", True) and ("Save", self.key_save, keys.shortcut("save")),
            can.get("can_recognize_speech") and ("Write down what it says", lambda: self.to_words(m)),
            kind == "messageAnimation" and ("Add to your GIFs", lambda: self.keep_gif(m)),
            kind == "messageSticker" and ("Add to your favorite stickers", lambda: self.keep_sticker(m)),
            kind == "messageSticker" and str((content.get("sticker") or {}).get("set_id", "0")) != "0" and (
                "Its sticker set...", lambda: self.sticker_set_of(m)),
            self.opens(m) == "map" and ("Show on a map", lambda: self.open_message(m)),
            self.opens(m) == "contact" and ("Write to them", lambda: self.open_message(m)),
            self.opens(m) == "story" and ("Show the story", lambda: self.open_message(m), "Space"),
            len(links) == 1 and ("Open the link: " + wording.shorten(links[0][0], 50), links[0][1], "Space"),
            len(links) > 1 and ("Links", links), ("Buttons", buttons), None,
            text and m.get("can_be_saved", True) and ("Copy", self.key_copy, keys.shortcut("copy")),
            text and not secret and ("Translate", lambda: self.translate(m)),
            has_hidden(m) and m["id"] not in self.model.shown and ("Show what is hidden", lambda: self.reveal(m)),
            ("Select", self.key_select_message, keys.shortcut("select_message")),
            ("Say when, and who has seen it", self.key_say_details, keys.shortcut("say_details")),
            text and ("Read it in a window", self.key_text_window, keys.shortcut("text_window")), None,
            (can.get("can_be_deleted_only_for_self") or can.get("can_be_deleted_for_all_users")) and (
                "Delete...", self.key_delete, keys.shortcut("delete"))]

    def sender_entries(self, m):
        """In a group: the person who sent it."""
        chat_id = m["chat_id"]
        user_id = (m.get("sender_id") or {}).get("user_id")
        if not user_id or user_id == self.model.me or self.model.kind(chat_id) != "group":
            return []
        name = self.model.user(user_id)
        runs = self.model.may(chat_id, "can_restrict_members")
        clean = self.model.may(chat_id, "can_delete_messages") and self.model.type_of(chat_id).get("supergroup_id")
        return [("Write to " + name, lambda: self.write_to(user_id)),
                (name + "'s info", lambda: self.open_user_info(user_id)), None,
                runs and ("Remove %s from the group..." % name, lambda: self.remove_member(chat_id, user_id)),
                clean and ("Delete all messages from %s..." % name, lambda: self.delete_all_from(chat_id, user_id))]

    def delete_all_from(self, chat_id, user_id):
        name = self.model.user(user_id)
        if self.question("Delete all messages from %s?" % name, "They go for everyone. This can't be undone.",
                         (("_Delete them", 1),)):
            self.ask({"@type": "deleteChatMessagesBySender", "chat_id": chat_id, "sender_id": {
                "@type": "messageSenderUser", "user_id": user_id}}, done="Deleted.")

    # ----- Enter, Space and the reading keys -----
    def key_activate(self):
        m = self.selected_message()
        if m is None:
            return
        if self.chosen_messages is not None:
            self.choose_message(m["id"])
        elif has_hidden(m) and m["id"] not in self.model.shown:
            self.reveal(m)
        elif can_play(m) or self.opens(m):
            self.open_message(m)
        else:
            self.key_repeat()

    def open_message(self, m):
        """What Space and Open do: play, open, vote, follow the link."""
        if can_play(m):
            self.play_here(m)
            return
        what = self.opens(m)
        content = m.get("content") or {}
        if what == "vote":
            self.vote(m)
        elif what == "tasks":
            self.tick_tasks(m)
        elif what == "map":
            place = (content.get("venue") or {}).get("location") or content.get("location") or {}
            self.open_map(place.get("location") or place)
        elif what == "story":
            self.open_story(content.get("story_poster_chat_id"), content.get("story_id"))
        elif what == "contact":
            user_id = (content.get("contact") or {}).get("user_id")
            if user_id:
                self.write_to(user_id)
            else:
                self.follow("phone", (content.get("contact") or {}).get("phone_number", ""))
        elif what == "file":
            self.open_attachment(m)
        elif what == "link":
            found = message_links(m)
            if len(found) == 1:
                self.follow(found[0][1], found[0][2])
            else:
                got = self.choose("Links", [((k, v), words if k != "url" or words == v else "%s: %s" % (words, v))
                                            for words, k, v in found], "_Open", name="Links")
                if got:
                    self.follow(*got[0])
        else:
            self.announce("This message has nothing to open.")

    def open_map(self, place):
        self.open_url("https://www.openstreetmap.org/?mlat=%s&mlon=%s#map=17/%s/%s" % (
            (place.get("latitude"), place.get("longitude")) * 2))

    def key_repeat(self):
        row = self.message_list.get_selected_row()
        if row is None:
            self.announce("Choose a message first.")
        else:
            self.announce(row.text)

    def key_say_replied(self):
        """Left: the message it replies to; Left again goes there."""
        m = self.need_message()
        if m is None:
            return
        reply = m.get("reply_to") or {}
        if reply.get("@type") not in ("messageReplyToMessage", "messageReplyToStory"):
            self.announce("This message replies to nothing.")
            return
        now = time.monotonic()
        again = self.said_reply == (m["id"], True) and now - self.said_reply_at < TWICE
        self.said_reply, self.said_reply_at = (m["id"], True), now
        if reply["@type"] == "messageReplyToStory":
            (self.open_story if again else self.say_story)(reply.get("story_poster_chat_id"), reply.get("story_id"))
            return
        other_chat = reply.get("chat_id") or m["chat_id"]
        if again and reply.get("message_id"):
            if other_chat == self.current_chat:
                self.go_to_message(reply["message_id"])
            else:
                self.open_chat(other_chat, target=reply["message_id"])
            return
        found = self.model.find(reply.get("message_id")) if other_chat == self.current_chat else None
        if found is not None:
            self.announce(self.words_of(found))
            return

        def answer(result):
            if result.get("@type") == "message":
                self.announce(self.model.message_words(result))
            elif reply.get("content"):
                self.announce("%s: %s" % (wording.origin_words(reply.get("origin"), self.model),
                                          wording.content_words(reply["content"], self.model)))
            else:
                self.announce("The message it replies to is not there any more.")
        self.app.client.request({"@type": "getRepliedMessage", "chat_id": m["chat_id"], "message_id": m["id"]}, answer)

    def key_text_window(self):
        m = self.need_message()
        if m is None:
            return
        self.text_dialog("Message", self.full_text(m))

    def full_text(self, m, alone=True):
        """Its words alone; without any, all that is said of it (or, not
        alone, what it is: who sent it, and when, is written already)."""
        content = m.get("content") or {}
        return (wording.text_of(content.get("text")) or wording.text_of(content.get("caption"))
                or (self.model.message_words(m) if alone
                    else wording.content_words(content, self.model, wording.sender_words(m, self.model))))

    def key_say_details(self):
        """When exactly, who has seen it, whose reactions."""
        m = self.need_message()
        if m is None:
            return
        parts = [wording.when_words(m)]
        if m.get("sending_state") or m.get("scheduling_state"):
            # On its way: how far it is, and nobody can have seen it.
            self.announce(wording.sentences(parts + [self.model.progress(m)]))
            return
        if m.get("edit_date"):
            parts.append("Edited " + wording.time_words(m["edit_date"]))
        info = m.get("interaction_info") or {}
        if info.get("view_count"):
            parts.append(wording.plural(info["view_count"], "view"))
        if info.get("forward_count"):
            parts.append("Forwarded %s" % wording.plural(info["forward_count"], "time"))
        can = self.allowed(m)
        seen = self.seen_words(m, can)
        if seen:
            parts.append(seen)
        if ((info.get("reactions") or {}).get("reactions")) and (info["reactions"].get("can_get_added_reactions")):
            got = self.ask_now({"@type": "getMessageAddedReactions", "chat_id": m["chat_id"], "message_id": m["id"],
                                "offset": "", "limit": 50}) or {}
            said = ["%s %s" % (self.sender_name(r.get("sender_id")), wording.reaction_kind(r.get("type")))
                    for r in got.get("reactions") or []]
            if said:
                parts.append("Reactions: " + ", ".join(said))
        elif wording.reaction_words(m):
            parts.append(wording.reaction_words(m))
        going = self.model.progress(m)
        if going:
            parts.append(going)
        self.announce(wording.sentences(parts))

    def sender_name(self, sender):
        sender = sender or {}
        return self.model.user(sender["user_id"]) if sender.get("user_id") else self.model.chat(sender.get("chat_id"))

    def seen_words(self, m, can):
        if can.get("can_get_viewers"):
            got = self.ask_now({"@type": "getMessageViewers", "chat_id": m["chat_id"], "message_id": m["id"]})
            if got is None:
                return "Telegram did not say who has seen it"
            viewers = got.get("viewers") or []
            if not viewers:
                return "Nobody has seen it yet"
            return "Seen by " + ", ".join("%s %s" % (self.model.user(v.get("user_id")), wording.time_words(
                v["view_date"]) if v.get("view_date") else "") for v in viewers).strip()
        if can.get("can_get_read_date"):
            got = self.ask_now({"@type": "getMessageReadDate", "chat_id": m["chat_id"], "message_id": m["id"]}) or {}
            if got.get("@type") == "messageReadDateRead":
                return "Seen " + wording.time_words(got.get("read_date"))
        seen = self.model.seen(m)
        return "Seen" if seen else "Not seen yet" if seen is False else ""

    def seen_by(self, m):
        self.announce(self.seen_words(m, self.allowed(m)) or "Telegram does not say who has seen it.")

    # ----- copying -----
    def key_copy(self):
        found = self.acted_on()
        if not found:
            return
        if not all(m.get("can_be_saved", True) for m in found):
            self.announce("This can't be copied: whoever wrote it, or this chat, does not allow it.")
            return
        if len(found) == 1:
            text = self.full_text(found[0])
        else:
            text = "\n\n".join("%s, %s:\n%s" % (wording.sender_words(m, self.model), wording.time_words(m.get("date")),
                                                self.full_text(m, alone=False)) for m in found)
        self.copy(text)
        self.announce("Copied." if len(found) == 1 else "%s copied." % wording.plural(len(found), "message"))
        self.stop_choosing_messages(quiet=True)

    def copy(self, text):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_text(text, -1)
        clip.store()
        notices.test_log("COPIED", text)

    def copy_message_link(self, m):
        def got(result):
            self.copy(result.get("link", ""))
            self.announce("Link copied." if result.get("is_public")
                          else "Link copied. Only members of this chat can open it.")
        self.ask({"@type": "getMessageLink", "chat_id": m["chat_id"], "message_id": m["id"], "media_timestamp": 0,
                  "for_album": bool(int(m.get("media_album_id") or 0)),
                  "in_message_thread": bool(self.model.open_topic)}, got)

    # ----- reactions -----
    def react_clicked(self):
        m = self.need_message()
        if m is None:
            return
        got = self.ask_now({"@type": "getMessageAvailableReactions", "chat_id": m["chat_id"], "message_id": m["id"],
                            "row_size": 8})
        mine = [r["type"] for r in (((m.get("interaction_info") or {}).get("reactions") or {}).get("reactions") or [])
                if r.get("is_chosen")]
        at = self.react_button if self.get_focus() is self.react_button else self.message_list.get_selected_row()
        self.reaction_menu(got, mine, lambda kind, on: self.react(m, kind, on), at or self.react_button)

    def reaction_menu(self, got, mine, react, at):
        """The menu of reactions to a message or a story. got: what Telegram
        allows there (availableReactions); mine: yours now; react(kind, on);
        at: what the menu opens on."""
        found, seen = [], set()
        for part in ("top_reactions", "recent_reactions", "popular_reactions"):
            for r in (got or {}).get(part) or []:
                e = (r.get("type") or {}).get("emoji")
                if e and e not in seen and not (r.get("needs_premium") and not self.model.options.get("is_premium")):
                    seen.add(e)
                    found.append(e)
        if not found and not mine:
            self.announce("You can't react here.")
            return
        def put(e):
            react({"@type": "reactionTypeEmoji", "emoji": e}, True)

        def other():
            e = self.choose_emoji("React", "_React", [(e, emoji.words(e)) for e in found])
            if e:
                put(e)
        entries = [("Take back %s" % self.reaction_name(t), lambda t=t: react(t, False)) for t in mine]
        entries += [None] + [(emoji.words(e), lambda e=e: put(e))
                             for e in found[:8] if e not in [t.get("emoji") for t in mine]]
        menus.popup(entries + [None, len(found) > 8 and ("Others...", other)], at)

    def reaction_name(self, kind):
        e = kind.get("emoji")
        return emoji.name_of(e) or e if e else wording.reaction_kind(kind)

    def react(self, m, kind, on):
        if on:
            self.ask({"@type": "addMessageReaction", "chat_id": m["chat_id"], "message_id": m["id"],
                      "reaction_type": kind, "is_big": False, "update_recent_reactions": True},
                     done="Your reaction: %s." % self.reaction_name(kind))
        else:
            self.ask({"@type": "removeMessageReaction", "chat_id": m["chat_id"], "message_id": m["id"],
                      "reaction_type": kind}, done="Taken back.")

    # ----- replying in other ways -----
    def quote_part(self, m):
        """Choose the words to quote, in a window with the message."""
        content = m.get("content") or {}
        formatted = content.get("text") if wording.text_of(content.get("text")) else content.get("caption")
        text = wording.text_of(formatted)
        d, box = self.new_dialog("Quote", "_Quote")
        d.set_default_size(560, 360)
        tv, sc = read_only_text("Select the words to quote", text)
        tv.set_accepts_tab(False)
        box.pack_start(sc, True, True, 0)
        d.show_all()
        tv.grab_focus()
        self.announce("Select the words with Shift and the arrow keys, then press Tab and Enter.")
        buf = tv.get_buffer()
        answer = self.answer_of(d)
        bounds = buf.get_selection_bounds()
        start, end = (bounds[0].get_offset(), bounds[1].get_offset()) if bounds else (0, len(text))
        d.destroy()
        if answer != Gtk.ResponseType.OK:
            self.focus_messages()
            return
        limit = int(self.model.options.get("message_reply_quote_length_max") or 1024)
        end = min(end, start + limit)
        self.reply_with(m, {"@type": "inputTextQuote", "text": entities.cut(formatted, start, end),
                            "position": entities.units(text[:start])})

    def reply_elsewhere(self, m):
        def go(chats, *_):
            who = wording.sender_words(m, self.model)
            self.open_chat(chats[0])
            self.reply_to = m["id"]
            self.reply_chat = m["chat_id"]
            self.show_state("Replying to %s: %s" % (who, wording.shorten(self.full_text(m), 60)),
                           "Message, replying to " + who)
            GLib.idle_add(lambda: self.composer.grab_focus() and False)
        self.where_to("Reply in another chat", "_Choose", go)

    def open_thread(self, m):
        """The comments of a post, or the replies to a message."""
        def got(info):
            topic = {"@type": "messageTopicThread", "message_thread_id": info.get("message_thread_id", 0)}
            self.open_chat(info["chat_id"], topic=topic, info=info)
        self.ask({"@type": "getMessageThread", "chat_id": m["chat_id"], "message_id": m["id"]}, got)

    # ----- pinning, forwarding, deleting, reporting -----
    def pin_message(self, m):
        q = {"chat_id": m["chat_id"], "message_id": m["id"]}
        if m.get("is_pinned"):
            self.ask(dict(q, **{"@type": "unpinChatMessage"}), done="Unpinned.")
            return
        private = self.model.is_private(m["chat_id"])
        if private and self.model.user_of(m["chat_id"]) == self.model.me:
            answer = 1
        elif private:
            answer = self.question("Pin this message?", buttons=(("Pin for _both of us", 1), ("Pin for _me only", 2)))
        elif self.model.kind(m["chat_id"]) == "channel":
            answer = self.question("Pin this message?", "Everybody sees it above the messages. Nobody is told.",
                                   (("_Pin it", 3),))
        else:
            answer = self.question("Pin this message?", buttons=(("Pin, and _tell everybody", 1), ("_Pin quietly", 3)))
        if answer:
            self.ask(dict(q, **{"@type": "pinChatMessage", "disable_notification": answer == 3,
                                "only_for_self": answer == 2}), done="Pinned.")

    def key_forward_message(self):
        found = [m for m in self.acted_on() if not wording.is_service(m)]
        went = self.forward(found) if found else None
        if went:
            self.stop_choosing_messages(quiet=True)
        if went is not None:
            self.focus_messages()

    def forward(self, found):
        """Asks where these messages of one chat go. None: they may not be
        forwarded; False: you chose no chat."""
        if any(not self.allowed(m).get("can_be_forwarded", True) for m in found[:20]):
            self.announce("This chat does not let its messages be forwarded.")
            return None

        ids = sorted(m["id"] for m in found)
        parts = [ids[n:n + AT_ONCE] for n in range(0, len(ids), AT_ONCE)]

        def go(chats, said, checks):
            waiting = [len(chats) * len(parts)]
            problems, went = [], [0]

            def answer(result):
                """Said when Telegram has taken, or refused, all of them."""
                if result.get("@type") == "error":
                    problems.append(wording.error_words(result))
                went[0] += len([m for m in result.get("messages") or [] if m])
                waiting[0] -= 1
                if waiting[0]:
                    return
                missing = len(ids) * len(chats) - went[0]
                if went[0]:
                    self.announce("Forwarded to %s." % (self.model.chat(chats[0]) if len(chats) == 1
                                                        else wording.plural(len(chats), "chat")))
                if missing:
                    self.announce(problems[0] if problems else "%s could not be forwarded." % wording.plural(
                        missing, "message"))
            for chat_id in chats:
                if said:
                    self.app.client.request({"@type": "sendMessage", "chat_id": chat_id, "input_message_content": {
                        "@type": "inputMessageText", "text": self.parsed(said)}})
                for part in parts:
                    self.app.client.request({
                        "@type": "forwardMessages", "chat_id": chat_id, "from_chat_id": found[0]["chat_id"],
                        "message_ids": part, "options": {"@type": "messageSendOptions"},
                        "send_copy": checks["copy"], "remove_caption": False}, answer)
        return self.where_to("Forward %s" % (wording.plural(len(found), "message") if len(found) > 1 else "to"),
                             "_Forward", go, many=True, comment="Your words with it",
                             checks=[("copy", "Without saying whose it is")])

    def key_delete(self):
        found = self.acted_on()
        if found and self.delete(found):
            self.stop_choosing_messages(quiet=True)

    def delete(self, found):
        """Asks, and deletes these messages of one chat; whether it does."""
        can = [self.allowed(m) for m in found[:100]]
        me = all(c.get("can_be_deleted_only_for_self", True) for c in can)
        everyone = all(c.get("can_be_deleted_for_all_users", True) for c in can)
        if not me and not everyone:
            self.announce("You can't delete that.")
            return False
        chat_id = found[0]["chat_id"]
        one = len(found) == 1
        about = [wording.shorten(self.model.message_words(found[0]), 200)] if one else []
        both = "Delete for _everyone" if not self.model.is_private(chat_id) else "Delete for _both of us"
        if self.model.user_of(chat_id) == self.model.me or not (me and everyone):
            buttons = [("_Delete", 1 if everyone else 2)]
            if self.model.user_of(chat_id) != self.model.me:
                about.append("%s for everyone." % ("It goes" if one else "They go") if everyone else
                             "%s only for you: the others keep %s." % (
                                 ("It goes", "it") if one else ("They go", "them")))
        else:
            buttons = [(both, 1), ("Delete for _me only", 2)]
        answer = self.question("Delete this message?" if one else "Delete %s?" % wording.plural(len(found), "message"),
                               wording.sentences(about), buttons)
        if answer:
            self.ask({"@type": "deleteMessages", "chat_id": chat_id, "message_ids": [m["id"] for m in found],
                      "revoke": answer == 1}, done="Message deleted." if len(found) == 1 else "Deleted.")
        return bool(answer)

    def report_chat(self, chat_id, ids=()):
        self.report({"@type": "reportChat", "chat_id": chat_id, "message_ids": list(ids)})

    def report(self, query, option="", text=""):
        """Reports a chat, messages or a story. Telegram asks one question
        after the other, until it knows."""
        def got(result):
            kind = result.get("@type", "").partition("Result")[2]
            if kind == "OptionRequired":
                chosen = self.choose(result.get("title") or "Report", [
                    (o.get("id", ""), o.get("text", "")) for o in result.get("options") or []], "_Next", name="Why")
                if chosen:
                    self.report(query, chosen[0], text)
            elif kind == "TextRequired":
                more = self.ask_text("Report", "What is wrong", ok="_Report", many_lines=True,
                                     about="You can leave this empty." if result.get("is_optional") else "")
                if more is not None:
                    self.report(query, result.get("option_id", option), more)
            elif kind == "MessagesRequired":
                self.announce("Telegram wants to know which messages. Open the chat, and choose Report in the "
                              "menu of the message.")
            else:
                self.announce("Reported. Thank you.")
        self.ask(dict(query, option_id=option, text=text), got)

    def resend(self, m):
        self.ask({"@type": "resendMessages", "chat_id": m["chat_id"], "message_ids": [m["id"]],
                  "paid_message_star_count": 0}, done="Sending again.")

    # ----- polls and checklists -----
    def vote(self, m):
        poll = (m.get("content") or {}).get("poll") or {}
        items = [(n, wording.text_of(o.get("text"))) for n, o in enumerate(poll.get("options") or [])]
        chosen = [n for n, o in enumerate(poll.get("options") or []) if o.get("is_chosen")]
        if chosen and not poll.get("allows_revoting", True):
            self.announce("You voted already.")
            return
        got = self.choose(wording.text_of(poll.get("question")) or "Vote", items, "_Vote",
                          many=bool(poll.get("allows_multiple_answers")), chosen=chosen, name="Choices")
        if got is not None:
            self.send_vote(m, got)
        self.focus_messages()

    def send_vote(self, m, chosen):
        self.ask({"@type": "setPollAnswer", "chat_id": m["chat_id"], "message_id": m["id"], "option_ids": chosen},
                 done="Voted." if chosen else "Your vote is taken back.")

    def stop_poll(self, m):
        if self.question("Stop this poll?", "Nobody can vote any more. This can't be undone.", (("_Stop it", 1),)):
            self.ask({"@type": "stopPoll", "chat_id": m["chat_id"], "message_id": m["id"]}, done="The poll is over.")

    def poll_voters(self, m):
        """Who voted for what. Telegram tells some of them at a time."""
        options = ((m.get("content") or {}).get("poll") or {}).get("options") or []
        who, count = [[] for _ in options], [0] * len(options)

        def words(n):
            more = count[n] - len(who[n])
            return "%s: %s" % (wording.text_of(options[n].get("text")), ", ".join(
                who[n] + (["and %s more" % wording.number(more)] if more > 0 and who[n] else [])) or "nobody")

        def ask(n):
            if n == len(options):
                self.text_dialog("Who voted", "\n".join(words(i) for i in range(n)))
                return

            def got(result):
                voters = result.get("voters") or []
                count[n] = max(count[n], result.get("total_count", 0))
                who[n].extend(self.sender_name(v.get("voter_id")) for v in voters)
                ask(n if voters and len(who[n]) < min(count[n], MOST_VOTERS) else n + 1)
            self.ask({"@type": "getPollVoters", "chat_id": m["chat_id"], "message_id": m["id"], "option_id": n,
                      "offset": len(who[n]), "limit": VOTERS}, got)
        ask(0)

    def tick_tasks(self, m):
        if not self.allowed(m).get("can_mark_tasks_as_done"):
            self.announce("You can't mark the tasks of this checklist.")
            return
        if not self.model.options.get("is_premium"):
            self.announce("Only people with Telegram Premium can mark tasks as done.")
            return
        tasks = ((m.get("content") or {}).get("list") or {}).get("tasks") or []
        done = [t["id"] for t in tasks if t.get("completed_by") or t.get("completion_date")]
        got = self.choose("Tasks", [(t["id"], wording.text_of(t.get("text"))) for t in tasks], "_Save", many=True,
                          chosen=done, name="Tasks, chosen ones are done", none=True)
        if got is not None:
            self.ask({"@type": "markChecklistTasksAsDone", "chat_id": m["chat_id"], "message_id": m["id"],
                      "marked_as_done_task_ids": [i for i in got if i not in done],
                      "marked_as_not_done_task_ids": [i for i in done if i not in got]}, done="Saved.")
        self.focus_messages()

    # ----- words -----
    def reveal(self, m):
        self.model.shown.add(m["id"])
        self.refresh_message(m["id"])
        self.announce(self.words_of(m))

    def translate(self, m):
        """By Telegram: what is in a secret chat never goes there."""
        if self.model.is_secret(m["chat_id"]):
            self.announce("What is in a secret chat can't be translated: Telegram would have to read it.")
            return
        self.translated({"@type": "translateMessageText", "chat_id": m["chat_id"], "message_id": m["id"]})

    def translated(self, query):
        """Asks for the translation, and shows it."""
        to = languages.code_of(self.app.settings["translate_to"] or config.language())
        self.ask(dict(query, to_language_code=to, tone=""), lambda r: self.text_dialog(
            "Translation", wording.text_of(r) or "Nothing to translate."))

    def to_words(self, m):
        """What a voice message says, written down by Telegram."""
        self.wanted_words.add(m["id"])
        content = m.get("content") or {}
        result = (content.get("voice_note") or content.get("video_note") or {}).get("speech_recognition_result") or {}
        if result.get("@type") == "speechRecognitionResultText":
            self.words_came(m)              # Telegram wrote it down before
            return
        self.announce("Telegram is listening to it.")

        def answer(result):
            """The words have come already, with the message."""
            if result.get("@type") == "error" and m["id"] in self.wanted_words:
                self.wanted_words.discard(m["id"])
                self.announce("Telegram could not write it down. " + wording.error_words(result))
        self.app.client.request({"@type": "recognizeSpeech", "chat_id": m["chat_id"], "message_id": m["id"]}, answer)

    def words_came(self, m):
        """Says the words of a voice message when they have come."""
        if m["id"] not in self.wanted_words:
            return
        note = (m.get("content") or {}).get("voice_note") or (m.get("content") or {}).get("video_note") or {}
        result = note.get("speech_recognition_result") or {}
        if result.get("@type") == "speechRecognitionResultText":
            self.wanted_words.discard(m["id"])
            self.announce("It says: " + (result.get("text") or "nothing Telegram could make out."))
        elif result.get("@type") == "speechRecognitionResultError":
            self.wanted_words.discard(m["id"])
            self.announce("Telegram could not write it down. " + wording.error_words(result.get("error")))

    # ----- stickers and GIFs to keep -----
    def keep_gif(self, m):
        f = attachment(m)[0] or {}
        self.ask({"@type": "addSavedAnimation", "animation": {"@type": "inputFileId", "id": f.get("id", 0)}},
                 done="Added to your GIFs.")

    def keep_sticker(self, m):
        f = ((m.get("content") or {}).get("sticker") or {}).get("sticker") or {}
        self.ask({"@type": "addFavoriteSticker", "sticker": {"@type": "inputFileId", "id": f.get("id", 0)}},
                 done="Added to your favorite stickers.")

    def sticker_set_of(self, m):
        def got(result):
            title = result.get("title", "")
            words = "%s, %s" % (title, wording.plural(len(result.get("stickers") or []), "sticker"))
            has = result.get("is_installed")
            if self.question(words, "Take these stickers away?" if has else "Add these stickers to yours?",
                             (("_Take away" if has else "_Add", 1),)):
                self.ask({"@type": "changeStickerSet", "set_id": result["id"], "is_installed": not has,
                          "is_archived": False}, done="Taken away." if has else "Added.")
        self.ask({"@type": "getStickerSet", "set_id": (m["content"].get("sticker") or {}).get("set_id", "0")}, got)

    # ----- a bot's buttons in a message -----
    def press_button(self, m, b):
        what = b.get("type") or {}
        kind = what.get("@type", "")
        if kind == "inlineKeyboardButtonTypeUrl":
            self.follow_url(what.get("url", ""))
        elif kind in ("inlineKeyboardButtonTypeCallback", "inlineKeyboardButtonTypeCallbackWithPassword",
                      "inlineKeyboardButtonTypeCallbackGame"):
            payload = {"@type": "callbackQueryPayloadData", "data": what.get("data", "")}
            if kind.endswith("WithPassword"):
                got = self.form("Your two-step password", [("password", "password", "Password", "")], "_OK",
                                about="The bot asks for it.")
                if got is None:
                    return
                payload = {"@type": "callbackQueryPayloadDataWithPassword", "password": got["password"],
                           "data": what.get("data", "")}
            elif kind.endswith("Game"):
                payload = {"@type": "callbackQueryPayloadGame", "game_short_name": (
                    (m.get("content") or {}).get("game") or {}).get("short_name", "")}
            self.ask({"@type": "getCallbackQueryAnswer", "chat_id": m["chat_id"], "message_id": m["id"],
                      "payload": payload}, self.button_answered)
        elif kind == "inlineKeyboardButtonTypeCopyText":
            self.copy(what.get("text", ""))
            self.announce("Copied: " + what.get("text", ""))
        elif kind == "inlineKeyboardButtonTypeUser":
            self.write_to(what.get("user_id", 0))
        elif kind == "inlineKeyboardButtonTypeLoginUrl":
            self.log_in_at(m, what)
        elif kind == "inlineKeyboardButtonTypeSwitchInline":
            self.switch_inline(m, what)
        elif kind == "inlineKeyboardButtonTypeDisabled":
            self.announce("This button is switched off.")
        else:
            self.announce("This button needs one of Telegram's own programs.")

    def switch_inline(self, m, what):
        """A button that asks the bot for something in the message box of
        this chat, or of one that you choose."""
        bot = self.model.users.get(m.get("via_bot_user_id") or (m.get("sender_id") or {}).get("user_id")) or {}
        name = ((bot.get("usernames") or {}).get("active_usernames") or [""])[0]

        def go(chats, *_):
            self.open_chat(chats[0])
            self.start_inline(name, what.get("query", ""))
        if (what.get("target_chat") or {}).get("@type") != "targetChatChosen":
            self.start_inline(name, what.get("query", ""))
        elif not self.where_to("For which chat", "_Choose", go):
            self.focus_messages()

    def button_answered(self, result):
        if result.get("text"):
            if result.get("show_alert"):
                self.text_dialog("The bot says", result["text"])
            else:
                self.announce(result["text"])
        if result.get("url"):
            self.open_url(result["url"])
        elif not result.get("text"):
            notices.test_log("PRESSED", "ok")

    def log_in_at(self, m, what):
        """A button that logs you in on a website, after a question."""
        q = {"chat_id": m["chat_id"], "message_id": m["id"], "button_id": what.get("id", 0)}

        def info(result):
            if result.get("@type") == "loginUrlInfoOpen":
                self.open_url(result.get("url", ""))
                return
            answer = self.question("Log in to %s as %s?" % (result.get("domain", ""), self.model.my_name()),
                                   "The website gets your name, your username and your photo.",
                                   (("_Log in", 1), ("Only _open it", 2)))
            if answer == 1:
                self.ask(dict(q, **{"@type": "getLoginUrl", "allow_write_access": False}),
                         lambda r: self.open_url(r.get("url", "")))
            elif answer == 2:
                self.open_url(what.get("url", ""))
        self.ask(dict(q, **{"@type": "getLoginUrlInfo"}), info)


def is_call(m):
    """Whether it says that there was a call, with one person."""
    return ((m or {}).get("content") or {}).get("@type") == "messageCall"


def message_links(m):
    """(words, kind, value) of everything in a message that opens."""
    content = (m or {}).get("content") or {}
    out = entities.links(content.get("text")) + entities.links(content.get("caption"))
    if content.get("@type") not in ("messageText", "messagePhoto", "messageVideo", "messageAnimation",
                                    "messageDocument", "messageAudio", "messageVoiceNote"):
        return []
    preview = (content.get("link_preview") or {}).get("url")
    if preview and not any(k == "url" and entities.as_url(v).rstrip("/") == entities.as_url(preview).rstrip("/")
                           for _w, k, v in out):
        out.append((preview, "url", preview))
    return out


def has_hidden(m):
    content = (m or {}).get("content") or {}
    return entities.has_hidden(content.get("text")) or entities.has_hidden(content.get("caption"))

