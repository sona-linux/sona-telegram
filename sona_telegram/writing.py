# Sona Telegram: writing: the message box and what stands around it, as in
# Unigram: what you reply to or edit, Attach, the box, Emoji, Send or
# Record, and the buttons a bot shows. Where you may not write, one button
# stands there instead: Join, Unblock, Mute.
#
# What you wrote and did not send is kept as a draft, which your other
# devices get too.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import os
import re
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from . import config, emoji, entities, keys, menus, notices, wording  # noqa: E402
from .files import goes_away  # noqa: E402
from .model import editable  # noqa: E402
from .widgets import Buttons, button, icon_button, label, said_of, strip  # noqa: E402

TYPING_EVERY = 5            # seconds between telling them that you type
SUGGEST_AFTER = 350         # milliseconds without a key, then suggestions
TOKEN = re.compile(r"(?:^|(?<=\s))([@#:/])([\w+\-]*)$")
STYLE_WORDS = {"bold": "Bold", "italic": "Italic", "underline": "Underlined", "strike": "Crossed out",
               "mono": "Like code", "spoiler": "Hidden", "quote": "Quote"}


def same_reply(one, other):
    """Whether two replies (InputMessageReplyTo objects, or None) are to
    the same words of the same message."""
    def key(reply):
        reply = reply or {}
        return (reply.get("message_id", 0), reply.get("chat_id", 0),
                wording.text_of((reply.get("quote") or {}).get("text")))
    return key(one) == key(other)


class Writing:
    """The message box (a part of window.Window)."""

    def writing_part(self):
        self.reply_to = 0
        self.reply_chat = 0             # the chat that message is in, when it is another one
        self.reply_quote = None
        self.forced = 0                 # the message that a bot wants an answer to, while you reply to it
        self.editing = 0
        self.record_pending = False
        self.styles_now = set()         # styles for what is typed next
        self.suggestions, self.suggested = [], 0
        self.suggest_token = ""
        self.suggest_timer = 0
        self.stepped = False
        self.typing_told = 0.0
        self.filling = False
        self.keyboard = None
        self.inline_part()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)

        row = Gtk.Box(spacing=8)
        self.state_label = label("")
        self.state_label.set_hexpand(True)
        self.state_label.set_no_show_all(True)
        self.cancel_button = button("Stop", self.cancel_clicked, "Escape")
        self.cancel_button.set_no_show_all(True)
        self.pause_button = button("Pause", self.key_pause_recording, keys.shortcut("pause_recording"))
        self.pause_button.set_no_show_all(True)
        row.pack_start(self.state_label, True, True, 0)
        row.pack_start(self.pause_button, False, False, 0)
        row.pack_start(self.cancel_button, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.suggest_label = label("")
        self.suggest_label.set_no_show_all(True)
        box.pack_start(self.suggest_label, False, False, 0)

        self.write_row = Gtk.Box(spacing=6)
        self.file_button = icon_button("mail-attachment-symbolic", "Attach file", self.key_send_file,
                                       keys.shortcut("send_file"))
        self.attach_button = icon_button("list-add-symbolic", "More to send", self.key_attach,
                                         keys.shortcut("attach"))
        self.composer = Gtk.TextView()
        self.composer.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.composer.set_accepts_tab(False)
        self.composer.get_accessible().set_name("Message")
        self.composer.connect("paste-clipboard", self.pasting)
        self.composer.connect("populate-popup", self.box_menu)
        buf = self.composer.get_buffer()
        buf.connect("changed", self.typed)
        buf.connect_after("insert-text", self.style_typed)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(56)
        sc.set_hexpand(True)
        sc.set_can_focus(False)
        sc.add(self.composer)
        self.emoji_button = icon_button("face-smile-symbolic", "Emoji, stickers and GIFs", self.emoji_menu,
                                        keys.shortcut("emoji"))
        self.send_button = button("Send", self.key_send, "Enter, in the message box")
        self.send_button.set_no_show_all(True)
        self.record_button = button("Record a voice message", self.key_record, keys.shortcut("record"))
        self.send_options_button = icon_button("pan-down-symbolic", "Send options", self.send_options)
        for w in (sc, self.file_button, self.emoji_button, self.send_button, self.record_button,
                  self.attach_button, self.send_options_button):
            self.write_row.pack_start(w, w is sc, w is sc, 0)
            if w is not sc:
                w.set_valign(Gtk.Align.CENTER)
        box.pack_start(self.write_row, False, False, 0)
        self.keyboard_buttons = Buttons("The bot's buttons")    # self.keyboard is the message they are of
        self.keyboard_buttons.set_no_show_all(True)
        box.pack_start(strip(self.keyboard_buttons), False, False, 0)
        self.bottom_label = label("")
        self.bottom_label.set_no_show_all(True)
        self.bottom_button = button("Join", self.bottom_clicked)
        self.bottom_button.set_no_show_all(True)
        box.pack_start(self.bottom_label, False, False, 0)
        box.pack_start(self.bottom_button, False, False, 0)
        return box

    # ----- a chat opens, and is left -----
    def writing_opened(self):
        """The message box of the chat that was just opened: its draft."""
        self.stop_reply_edit(quiet=True)
        self.typing_told = 0.0
        self.show_keyboard(None)
        draft = self.model.draft(self.current_chat)
        content = (draft or {}).get("content") or {}
        self.fill_box(content.get("text") if content.get("@type") == "draftMessageContentText" else None)
        self.draft_reply((draft or {}).get("reply_to") or {})
        self.update_writing()
        # Also the message that a bot wants an answer to, when it is not
        # answered yet.
        chat = self.model.chats.get(self.current_chat) or {}
        if chat.get("reply_markup_message_id"):
            turn = self.turn

            def got(m):
                if turn == self.turn and m.get("@type") == "message":
                    self.show_keyboard(m)
            self.app.client.request({"@type": "getMessage", "chat_id": self.current_chat,
                                     "message_id": chat["reply_markup_message_id"]}, got)
        self.commands_wanted()

    def draft_reply(self, reply):
        """What the draft is a reply to: a message here or in another
        chat, perhaps some of its words. Telegram says whose it is."""
        number, turn = reply.get("message_id"), self.turn
        if not number:
            return
        self.reply_to, self.reply_chat, self.reply_quote = number, reply.get("chat_id", 0), reply.get("quote")
        self.show_state("Replying to a message.", "Message, replying")

        def got(m):
            if turn != self.turn or self.reply_to != number:
                return
            if m.get("@type") == "message":
                self.show_reply(m, self.reply_quote)
            elif m.get("code") == 404:
                self.stop_reply_edit(quiet=True)        # it was deleted
        self.app.client.request({"@type": "getMessage", "chat_id": self.reply_chat or self.current_chat,
                                 "message_id": number}, got)

    def writing_left(self):
        if self.app.recorder.recording or self.record_pending:
            self.app.recorder.cancel()
            self.recording_ended()
        self.save_draft()
        self.forget_suggestions()
        self.stop_reply_edit(quiet=True)
        self.fill_box(None)

    def save_draft(self):
        """What is in the box, kept as the chat's draft."""
        chat_id = self.current_chat
        if not chat_id or self.editing or self.model.can_write(chat_id) or self.model.saved_open():
            return
        formatted = entities.from_buffer(self.composer.get_buffer())
        old = self.model.draft(chat_id)
        before = wording.text_of(((old or {}).get("content") or {}).get("text"))
        # (That a bot wants an answer is no draft of yours.)
        reply = self.reply_object() if formatted["text"] or not self.forced else None
        if formatted["text"] == before and same_reply(reply, (old or {}).get("reply_to")):
            return
        draft = None
        if formatted["text"] or reply:
            draft = {"@type": "draftMessage", "reply_to": reply, "date": int(time.time()),
                     "content": {"@type": "draftMessageContentText", "text": formatted,
                                 "link_preview_options": {"@type": "linkPreviewOptions"}},
                     "effect_id": 0}
        self.ask({"@type": "setChatDraftMessage", "chat_id": chat_id, "topic_id": self.model.open_topic,
                  "draft_message": draft}, fail=False)

    def fill_box(self, formatted):
        self.filling = True
        entities.to_buffer(self.composer.get_buffer(), formatted, self.tag)
        self.filling = False
        self.styles_now = set()
        self.update_send_button()

    def composer_text(self):
        return entities.buffer_text(self.composer.get_buffer())

    def key_to_composer(self):
        if not self.need_chat():
            return
        self.show_side("right")
        self.show_right("chat")
        if self.place() == "composer" or self.bottom_button.is_focus():
            self.focus_messages()
        elif self.write_row.get_visible():
            self.composer.grab_focus()
        elif self.bottom_button.get_visible():
            self.bottom_button.grab_focus()
        else:
            self.say_here(self.bottom_label.get_text())

    # ----- where you may not write -----
    def update_writing(self):
        """The message box, or what stands there instead."""
        chat_id = self.current_chat
        if not chat_id:
            return
        m = self.model
        why = m.can_write(chat_id)
        kind = m.kind(chat_id)
        words, said = "", ""
        if why == "join":
            words = "Join the " + kind
        elif why == "unblock":
            words = "Unblock"
        elif why == "mute":
            words = "Unmute" if m.is_muted(chat_id) else "Mute"
        elif why == "banned":
            said = "You can't write in this %s." % kind
        elif why == "closed":
            said = "This secret chat has ended."
        elif why == "waiting":
            said = "They have to be online once to start the secret chat."
        elif m.topic_closed(chat_id):
            said = "This topic is closed."
        elif m.saved_open():
            why, words = "saved", "Write in Saved Messages"
        elif m.is_bot(chat_id) and not (m.chats.get(chat_id) or {}).get("last_message"):
            why, words = "start", "Start the bot"
        self.why_not = why
        focus = self.get_focus()
        inside = focus is not None and (focus.is_ancestor(self.write_row) or focus is self.bottom_button)
        writes = not words and not said
        self.write_row.set_visible(writes)
        self.bottom_button.set_visible(bool(words))
        self.bottom_label.set_visible(bool(said))
        self.bottom_label.set_text(said)
        if words:
            self.bottom_button.set_label(words)
        self.keyboard_buttons.set_visible(writes and bool(self.keyboard))
        if inside and not focus.get_mapped() and self.is_visible():
            (self.composer if writes else self.bottom_button if words else self.title_button).grab_focus()

    def bottom_clicked(self):
        chat_id = self.current_chat
        if self.why_not == "join":
            self.join_chat(chat_id)
        elif self.why_not == "unblock":
            self.block(chat_id)
        elif self.why_not == "start":
            self.ask({"@type": "sendBotStartMessage", "bot_user_id": self.model.user_of(chat_id),
                      "chat_id": chat_id, "parameter": ""}, done="Started.")
        elif self.why_not == "saved":
            self.open_chat(chat_id, topic={}, focus=False)
            self.composer.grab_focus()
        else:
            self.mute(chat_id, 0 if self.model.is_muted(chat_id) else 366 * 86400)

    def join_chat(self, chat_id):
        self.ask({"@type": "joinChat", "chat_id": chat_id},
                 lambda result: self.joined(result, chat_id, self.model.chat(chat_id)))

    def joined(self, result, chat_id, name):
        """What Telegram says to joining a chat. (Its number may be 0: of
        some you know nothing before you are in.)"""
        kind = result.get("@type", "")
        if kind == "chatJoinResultRequestSent":
            self.app.account.asked_to_join(chat_id, name)
            self.announce("The admins have to let you in. You hear when they did.")
        elif kind == "chatJoinResultDeclined":
            self.announce("You were not let in.")
        elif kind == "chatJoinResultGuardBotApprovalRequired":
            self.announce("A bot has to let you in. Write to it first.")
        else:
            self.announce("You joined.")
            if result.get("chat_id") and result["chat_id"] != self.current_chat:
                self.open_chat(result["chat_id"])

    # ----- typing -----
    def typed(self, *_):
        if self.filling:
            return
        self.update_send_button()
        text = self.composer_text()
        self.suggest_soon()
        chat_id = self.current_chat
        now = time.monotonic()
        if text.strip() and not self.editing and now - self.typing_told > TYPING_EVERY and chat_id:
            self.typing_told = now
            if self.model.kind(chat_id) != "channel" and self.model.user_of(chat_id) != self.model.me:
                self.tell_action("chatActionTyping")

    def tell_action(self, kind):
        """Tells the others in the chat what you are doing."""
        if self.current_chat:
            self.app.client.request({"@type": "sendChatAction", "chat_id": self.current_chat,
                                     "topic_id": self.model.open_topic, "business_connection_id": "",
                                     "action": {"@type": kind}})

    def update_send_button(self):
        """Send while there is something to send, else Record."""
        sends = bool(self.composer_text().strip()) or bool(self.editing) or self.app.recorder.recording
        if self.send_button.get_visible() != sends:
            focus = self.get_focus()
            self.send_button.set_visible(sends)
            self.record_button.set_visible(not sends)
            if focus in (self.send_button, self.record_button):
                (self.send_button if sends else self.record_button).grab_focus()
        words = "Save" if self.editing else "Send the voice message" if self.app.recorder.recording else "Send"
        if self.send_button.get_label() != words:
            self.send_button.set_label(words)

    def type_letter(self, letter):
        """A letter typed in the messages goes into the message box."""
        if not self.write_row.get_visible():
            self.announce(self.bottom_label.get_text() or "You can't write here.")
            return
        self.composer.grab_focus()
        self.composer.get_buffer().insert_at_cursor(letter)

    # ----- formatting -----
    def tag(self, name):
        """The buffer's tag of that name, made when it is first needed."""
        buf = self.composer.get_buffer()
        found = buf.get_tag_table().lookup(name)
        if found is not None:
            return found
        looks = {"bold": {"weight": Pango.Weight.BOLD}, "italic": {"style": Pango.Style.ITALIC},
                 "underline": {"underline": Pango.Underline.SINGLE}, "strike": {"strikethrough": True},
                 "mono": {"family": "Monospace"}, "spoiler": {"background": "#888888"},
                 "quote": {"left_margin": 24}}
        look = looks.get(name) or {"underline": Pango.Underline.SINGLE}
        return buf.create_tag(name, **look)

    def style_typed(self, buf, place, text, _length):
        """What is typed after Control+B is bold."""
        if self.filling or not self.styles_now:
            return
        end = place.copy()
        start = buf.get_iter_at_offset(end.get_offset() - len(text))
        for name in self.styles_now:
            buf.apply_tag(self.tag(name), start, end)

    def style(self, name):
        buf = self.composer.get_buffer()
        words = STYLE_WORDS[name]
        bounds = buf.get_selection_bounds()
        if bounds:
            start, end = bounds
            tag = self.tag(name)
            if start.has_tag(tag):
                buf.remove_tag(tag, start, end)
                self.announce("Not %s." % words.lower())
            else:
                buf.apply_tag(tag, start, end)
                self.announce("%s." % words)
            return
        self.styles_now ^= {name}
        self.announce("%s %s." % (words, "on" if name in self.styles_now else "off"))

    def key_bold(self):
        self.style("bold")

    def key_italic(self):
        self.style("italic")

    def key_underline(self):
        self.style("underline")

    def key_strike(self):
        self.style("strike")

    def key_mono(self):
        self.style("mono")

    def key_spoiler(self):
        self.style("spoiler")

    def key_quote(self):
        self.style("quote")

    def key_regular(self):
        buf = self.composer.get_buffer()
        bounds = buf.get_selection_bounds()
        if bounds:
            buf.remove_all_tags(*bounds)
        self.styles_now = set()
        self.announce("Plain.")

    def key_link(self):
        """A link on the selected words, or new words with a link."""
        buf = self.composer.get_buffer()
        bounds = buf.get_selection_bounds()
        chosen = buf.get_text(bounds[0], bounds[1], False) if bounds else ""
        marks = [buf.create_mark(None, i, n == 0) for n, i in enumerate(bounds)] if bounds else []

        def check(values):
            address = values["url"].strip()
            if not address or " " in address:
                return "Type the address, like https://sonalinux.com."
            return "" if values["text"].strip() else "Type the words of the link."
        got = self.form("Add a link", [("text", "text", "Words", chosen), ("text", "url", "Address", "")],
                        "_Add", check=check)
        self.composer.grab_focus()
        if got is None:
            return
        tag = self.tag("link:" + entities.as_url(got["url"]))
        if marks:
            start, end = (buf.get_iter_at_mark(m) for m in marks)
            buf.delete(start, end)
            place = buf.get_iter_at_mark(marks[0])
        else:
            place = buf.get_iter_at_mark(buf.get_insert())
        buf.insert_with_tags(place, got["text"].strip(), tag)
        self.announce("Link added.")

    def format_menu(self):
        """The same as a menu, for the send options."""
        return [(words, lambda n=name: self.style(n), keys.shortcut(name)) for name, words in STYLE_WORDS.items()] + [
            ("Link...", self.key_link, keys.shortcut("link")), ("Plain", self.key_regular, keys.shortcut("regular"))]

    def box_menu(self, _view, menu):
        """The box's own menu (cut, copy, paste) has the formatting too."""
        if isinstance(menu, Gtk.Menu):
            menus.extend(menu, [None, ("Format", self.format_menu())])

    # ----- suggestions -----
    def suggest_soon(self):
        if self.suggest_timer:
            GLib.source_remove(self.suggest_timer)
        self.suggest_timer = GLib.timeout_add(SUGGEST_AFTER, self.suggest_now)

    def token(self):
        """(sign, letters) being typed at the cursor, or ("inline", what a
        bot is asked for), or None."""
        inline = self.inline_wanted()
        if inline:
            return "inline", inline
        buf = self.composer.get_buffer()
        before = buf.get_text(buf.get_start_iter(), buf.get_iter_at_mark(buf.get_insert()), False)
        found = TOKEN.search(before)
        if not found:
            return None
        sign, letters = found.groups()
        if sign == "/" and found.start(1) != 0 or sign == ":" and len(letters) < 2:
            return None
        return sign, letters

    def suggest_now(self):
        self.suggest_timer = 0
        token = self.token() if self.current_chat and self.composer.is_focus() else None
        if token is None:
            self.forget_suggestions()
            return False
        sign, letters = token
        if sign == "inline":
            self.suggest_inline(*letters)
            return False
        self.suggest_token = sign + letters
        if sign == ":":
            self.show_suggestions(token, [(emoji.words(e, name), e, None) for e, name in emoji.find(letters)[:20]])
        elif sign == "/":
            found = [(c, about) for c, about in self.commands() if c.startswith(letters.lower())]
            self.show_suggestions(token, [("/%s, %s" % (c, about) if about else "/" + c, "/%s " % c, None)
                                          for c, about in found[:20]])
        elif sign == "#":
            def tags(result):
                self.show_suggestions(token, [("#" + t, "#%s " % t, None) for t in result.get("hashtags") or []])
            self.app.client.request({"@type": "searchHashtags", "prefix": letters, "limit": 20}, tags)
        else:
            self.suggest_people(token)
        return False

    def suggest_people(self, token):
        chat_id = self.current_chat
        if self.model.kind(chat_id) != "group":
            self.show_suggestions(token, [])
            return

        def members(result):
            out = []
            for member in result.get("members") or []:
                user = self.model.users.get((member.get("member_id") or {}).get("user_id")) or {}
                if not user or user.get("id") == self.model.me:
                    continue
                name = self.model.user(user["id"])
                names = (user.get("usernames") or {}).get("active_usernames") or []
                if names:
                    out.append(("%s, @%s" % (name, names[0]), "@%s " % names[0], None))
                else:
                    out.append((name, name, "user:%d" % user["id"]))
            self.show_suggestions(token, out)
        topic = self.model.open_topic
        self.app.client.request({"@type": "searchChatMembers", "chat_id": chat_id, "query": token[1], "limit": 20,
                                 "filter": {"@type": "chatMembersFilterMention", "topic_id": topic} if topic
                                 else None}, members)

    def show_suggestions(self, token, found):
        """found: (words, what is put in the box, a tag for it; or what is
        done instead, when it is not for the box)."""
        if self.token() != token:
            return
        new = not self.suggestions
        self.suggestions, self.suggested, self.stepped = found, 0, False
        if not found:
            self.forget_suggestions()
            return
        self.draw_suggestions()
        words = said_of(found[0][0])
        if len(found) > 1:
            words += ", 1 of %d" % len(found)
        self.announce(words + ("." if not new else ". Tab sends it." if callable(found[0][2]) else ". Tab takes it."))

    def draw_suggestions(self):
        shown = self.suggestions[max(0, self.suggested - 2):self.suggested + 6]
        here = self.suggestions[self.suggested]
        self.suggest_label.set_markup("Suggestions: " + "; ".join(
            ("<b>%s</b>" if s is here else "%s") % GLib.markup_escape_text(s[0]) for s in shown))
        self.suggest_label.show()

    def forget_suggestions(self):
        self.suggestions, self.suggested, self.stepped = [], 0, False
        self.inline_key = None
        self.suggest_label.hide()

    def step_suggestion(self, by):
        if not self.suggestions:
            return False
        self.stepped = True
        self.suggested = (self.suggested + by) % len(self.suggestions)
        self.draw_suggestions()
        self.announce("%s, %d of %d" % (said_of(self.suggestions[self.suggested][0]), self.suggested + 1,
                                        len(self.suggestions)))
        self.more_inline()
        return True

    def key_next_suggestion(self):
        return self.step_suggestion(1)

    def key_take_suggestion(self):
        if not self.suggestions:
            return False
        words, put, tag = self.suggestions[self.suggested]
        if callable(tag):
            self.forget_suggestions()
            tag()
            return True
        buf = self.composer.get_buffer()
        end = buf.get_iter_at_mark(buf.get_insert())
        start = buf.get_iter_at_offset(end.get_offset() - len(self.suggest_token))
        self.filling = True
        buf.delete(start, end)
        place = buf.get_iter_at_mark(buf.get_insert())
        if tag:
            buf.insert_with_tags(place, put, self.tag(tag))
            buf.insert_at_cursor(" ")
        else:
            buf.insert(place, put)
        self.filling = False
        self.forget_suggestions()
        self.update_send_button()
        self.announce(words.split(",")[0] if put.startswith(("@", "/", "#")) or tag else said_of(words))
        return True

    def commands_wanted(self):
        """The commands of the bots here come with the chat's full info."""
        chat_id = self.current_chat
        t = self.model.type_of(chat_id)
        if self.model.full_of(chat_id) or self.model.user_of(chat_id) == self.model.me:
            return
        if t.get("user_id"):
            q = {"@type": "getUserFullInfo", "user_id": t["user_id"]}
        elif t.get("supergroup_id"):
            q = {"@type": "getSupergroupFullInfo", "supergroup_id": t["supergroup_id"]}
        elif t.get("basic_group_id"):
            q = {"@type": "getBasicGroupFullInfo", "basic_group_id": t["basic_group_id"]}
        else:
            return

        def got(result):
            if result.get("@type") != "error":
                self.model.keep_full(chat_id, result)
                self.update_header()
        self.app.client.request(q, got)

    def commands(self):
        """(command, about) of the bots in the open chat."""
        full = self.model.full_of(self.current_chat)
        own = (full.get("bot_info") or {}).get("commands") or []
        out = [(c.get("command", ""), c.get("description", "")) for c in own]
        for bot in full.get("bot_commands") or []:
            names = ((self.model.users.get(bot.get("bot_user_id")) or {}).get("usernames") or {}).get(
                "active_usernames") or []
            for c in bot.get("commands") or []:
                name = c.get("command", "")
                out.append((name + ("@" + names[0] if names and len(full["bot_commands"]) > 1 else ""),
                            c.get("description", "")))
        return out

    # ----- replying and editing -----
    def key_reply(self):
        m = self.need_message()
        if m is not None:
            self.reply_with(m)

    def reply_with(self, m, quote=None):
        """quote: the words of it that are quoted (a formattedText, and
        their place)."""
        if not self.write_row.get_visible():
            self.announce(self.bottom_label.get_text() or "You can't write here.")
            return
        self.stop_reply_edit(quiet=True)
        self.show_reply(m, quote)
        self.composer.grab_focus()

    def show_reply(self, m, quote=None):
        self.reply_to = m["id"]
        self.reply_quote = quote
        who = wording.sender_words(m, self.model)
        said = wording.shorten(wording.text_of(quote["text"]) if quote else
                               wording.content_words(m.get("content"), self.model, who), 60)
        who = "yourself" if m.get("is_outgoing") else who
        self.show_state("Replying to %s: %s" % (who, said), "Message, replying to " + who)

    def key_reply_previous(self):
        return self.reply_step(-1)

    def key_reply_next(self):
        return self.reply_step(1)

    def reply_step(self, by):
        """Control+Up and Down in the box: which message you reply to."""
        ids = sorted(i for i in self.model.messages if not wording.is_service(self.model.messages[i]))
        if not ids:
            return
        if self.reply_to in ids:
            new = ids.index(self.reply_to) + by
            if new >= len(ids):
                self.stop_reply_edit()
                return
            if new < 0:
                self.announce("No older message is loaded.")
                return
        elif by < 0:
            new = len(ids) - 1
        else:
            return
        self.reply_with(self.model.find(ids[new]))
        self.announce(self.state_label.get_text())

    def key_edit(self):
        m = self.need_message()
        if m is not None:
            self.edit_message(m)

    def edit_message(self, m):
        kind, formatted = editable(m, self.properties.get(m["id"]))
        if not kind:
            self.announce("You can only edit your own messages with text, for two days." if m.get("is_outgoing")
                          else "You can only edit your own messages.")
            return
        self.start_edit(m["id"], formatted)
        if self.composer.is_focus():
            # The keyboard was here already: nothing else says it.
            self.announce("Editing your message: " + wording.shorten(wording.text_of(formatted), 200))
        self.composer.grab_focus()

    def start_edit(self, message_id, formatted):
        self.stop_reply_edit(quiet=True)
        self.editing = message_id
        self.fill_box(formatted)
        self.show_state("Editing your message. Enter saves it, Escape stops editing.", "Message, editing your message")
        self.update_send_button()

    def key_edit_last(self):
        """Up in the empty box: your last message, to edit."""
        if self.suggestions:
            return self.step_suggestion(-1)
        if self.composer_text() or self.editing:
            return False
        mine = [m for m in self.model.sorted_messages() if m.get("is_outgoing") and editable(m)[0]]
        if not mine:
            self.announce("You have no message here to edit.")
            return True
        self.edit_message(mine[-1])
        return True

    def show_state(self, shown, name):
        self.state_label.set_text(shown)
        self.state_label.show()
        self.composer.get_accessible().set_name(name)
        self.update_cancel()

    def update_cancel(self):
        """The button beside what is going on stops it, as Escape does."""
        rec = self.app.recorder
        self.pause_button.set_visible(rec.recording)
        self.pause_button.set_label("Go on recording" if rec.paused else "Pause")
        if rec.recording or self.record_pending:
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
        if not self.stop_recording():
            self.stop_reply_edit()
        self.composer.grab_focus()

    def stop_reply_edit(self, quiet=False):
        """quiet: something else comes in its place, or you leave the
        chat. Else you want it gone."""
        was = "Reply stopped." if self.reply_to else "Edit stopped." if self.editing else ""
        if self.editing:
            self.fill_box(None)
        if self.forced and not quiet:
            self.bot_answered(self.forced)
        self.reply_to, self.reply_chat, self.reply_quote, self.editing, self.forced = 0, 0, None, 0, 0
        if not self.app.recorder.recording:
            self.state_label.hide()
        self.composer.get_accessible().set_name("Message")
        self.update_cancel()
        self.update_send_button()
        if was and not quiet:
            self.announce(was)
        return bool(was)

    def reply_sent(self):
        if self.forced:
            self.bot_answered(self.forced)
        self.stop_reply_edit(quiet=True)

    # ----- sending -----
    def reply_object(self):
        if not self.reply_to:
            return None
        if self.reply_chat:
            return {"@type": "inputMessageReplyToExternalMessage", "chat_id": self.reply_chat,
                    "message_id": self.reply_to, "quote": self.reply_quote}
        return {"@type": "inputMessageReplyToMessage", "message_id": self.reply_to, "quote": self.reply_quote}

    def send_content(self, content, plan=None, silent=False, done="Sent.", failed=None, topic=None, chat_id=0,
                     answers=0):
        """Sends one content, or a list of them as an album, to the open
        chat and topic, or to another chat. plan: a MessageSchedulingState.
        answers: a message it is a reply to, whatever you reply to."""
        options = {"@type": "messageSendOptions", "disable_notification": silent, "scheduling_state": plan}
        here = chat_id in (0, self.current_chat)
        reply = {"@type": "inputMessageReplyToMessage", "message_id": answers} if answers else self.reply_object()
        query = {"chat_id": chat_id or self.current_chat, "reply_to": reply if here else None,
                 "topic_id": topic or (self.model.open_topic if here else None), "options": options}
        if isinstance(content, list):
            query.update({"@type": "sendMessageAlbum", "input_message_contents": content})
        else:
            query.update({"@type": "sendMessage", "input_message_content": content})
        if here and not self.editing:
            self.reply_sent()

        def answer(result):
            if result.get("@type") == "error":
                if failed:
                    failed()
                self.announce("Not sent. " + wording.error_words(result))
            elif done:
                self.announce(done)
        self.app.client.request(query, answer)

    def composed(self):
        """What is in the box, with **bold** and the like as Telegram's
        own programs take it."""
        formatted = entities.from_buffer(self.composer.get_buffer())
        try:
            parsed = self.app.client.execute({"@type": "parseMarkdown", "text": formatted})
        except Exception:  # noqa: BLE001
            parsed = None
        return parsed if (parsed or {}).get("@type") == "formattedText" and parsed.get("text") else formatted

    def key_send(self):
        self.send_box()

    def send_box(self, plan=None, silent=False):
        if not self.current_chat:
            return
        if self.app.recorder.recording:
            self.send_recording(plan, silent)
            self.composer.grab_focus()
            return
        if self.stepped and self.suggestions and plan is None:
            self.key_take_suggestion()
            return
        formatted = self.composed()
        chat_id, turn = self.current_chat, self.turn
        if self.editing:
            self.save_edit(formatted)
            return
        if not formatted["text"]:
            self.announce("The message box is empty.")
            return

        def failed():
            if turn == self.turn and not self.composer_text():
                self.fill_box(formatted)
        limit = int(self.model.options.get("message_text_length_max") or 4096)
        parts = entities.split(formatted, limit)
        done = "Sent." if plan is None else self.plan_words(plan)
        self.fill_box(None)
        self.forget_suggestions()
        for n, part in enumerate(parts):
            self.send_content({"@type": "inputMessageText", "text": part, "clear_draft": True}, plan, silent,
                              done if n == len(parts) - 1 else "", failed, chat_id=chat_id)
        self.composer.grab_focus()

    def save_edit(self, formatted):
        m = self.model.find(self.editing) or {}
        kind, old = editable(m, {"can_be_edited": True})
        content = m.get("content") or {}
        q = {"chat_id": self.current_chat, "message_id": self.editing}
        if kind == "caption":
            q.update({"@type": "editMessageCaption", "caption": formatted,
                      "show_caption_above_media": content.get("show_caption_above_media", False)})
        elif not formatted["text"]:
            self.announce("The message box is empty. Delete takes a message away.")
            return
        else:
            # How its link is shown stays as it was, unless that link goes.
            look = content.get("link_preview_options")
            url = (look or {}).get("url")
            if url and url in wording.text_of(old) and url not in formatted["text"]:
                look = None
            q.update({"@type": "editMessageText", "input_message_content": {
                "@type": "inputMessageText", "text": formatted, "link_preview_options": look}})
        turn, number = self.turn, self.editing
        self.stop_reply_edit(quiet=True)
        self.composer.grab_focus()

        def answer(result):
            if result.get("@type") == "error":
                again = turn == self.turn and not self.composer_text() and self.model.find(number)
                if again:
                    self.start_edit(number, formatted)
                self.announce(wording.sentences(["Not saved. " + wording.error_words(result),
                                                 "You are still editing it." if again else ""]))
            else:
                self.announce("Saved.")
        self.app.client.request(q, answer)

    def key_newline(self):
        self.composer.get_buffer().insert_at_cursor("\n")

    def key_box_page_up(self):
        """Page Up at the start of the box: to the messages."""
        buf = self.composer.get_buffer()
        if buf.get_iter_at_mark(buf.get_insert()).is_start():
            self.focus_messages()
            return True
        return False

    def key_box_page_down(self):
        buf = self.composer.get_buffer()
        if buf.get_iter_at_mark(buf.get_insert()).is_end():
            self.focus_messages()
            return True
        return False

    def plan_words(self, plan):
        if plan.get("@type") == "messageSchedulingStateSendAtDate":
            return "It will be sent %s." % wording.time_words(plan["send_date"])
        return "It will be sent when they are online."

    def send_options(self):
        chat_id = self.current_chat
        mine = self.model.user_of(chat_id) == self.model.me
        private = self.can_go_away()
        # Whether Telegram tells you when they are there.
        known = (self.model.user_info(chat_id).get("status") or {}).get("@type") in (
            "userStatusOnline", "userStatusOffline")
        records = self.app.recorder.recording
        text = bool(self.composer_text().strip()) or records
        scheduled = (self.model.chats.get(chat_id) or {}).get("has_scheduled_messages")
        secret = self.model.is_secret(chat_id)
        menus.popup([
            text and not mine and ("Send without a sound", lambda: self.send_box(silent=True)),
            text and not secret and ("Set a reminder..." if mine else "Send later...", self.send_later),
            text and private and known and ("Send when they are online", lambda: self.send_box(
                plan={"@type": "messageSchedulingStateSendWhenOnline"})),
            records and private and ("Send to be heard only once", lambda: self.send_recording(once=True)),
            None, scheduled and ("Reminders" if mine else "Scheduled messages", self.open_scheduled),
            None, ("Format", self.format_menu()),
            None, not text and ("Nothing is written yet.", self.composer.grab_focus)],
            self.send_options_button)

    def send_later(self):
        when = self.choose_time("Send later", "_Send then")
        if when:
            self.send_box(plan={"@type": "messageSchedulingStateSendAtDate", "send_date": when, "repeat_period": 0})

    # ----- voice messages -----
    def key_record(self):
        rec = self.app.recorder
        if not self.need_chat():
            return
        if self.record_pending:
            self.recording_ended()
            self.announce("Nothing was recorded.")
            return
        if rec.recording:
            self.send_recording()
            return
        if not self.write_row.get_visible():
            self.announce(self.bottom_label.get_text() or "You can't write here.")
            return
        folder = config.private_dir(config.cache_dir())
        path = os.path.join(folder, "voice-%d.ogg" % int(time.time() * 1000))
        self.stop_playing()
        self.announce("Recording. Control+R sends it, Escape throws it away.")
        self.show_state("Recording a voice message.", self.composer.get_accessible().get_name())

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
                self.update_cancel()
                self.update_send_button()
                self.tell_action("chatActionRecordingVoiceNote")
                GLib.timeout_add_seconds(1, self.recording_tick)
            return False
        GLib.timeout_add(1200, begin)

    def recording_tick(self):
        rec = self.app.recorder
        if not rec.recording:
            return False
        seconds = rec.seconds()
        self.state_label.set_text("%s: %s. Control+R sends it, Escape throws it away." % (
            "Recording is paused" if rec.paused else "Recording a voice message", wording.duration_words(seconds)))
        if seconds and seconds % 5 == 0 and not rec.paused:
            self.tell_action("chatActionRecordingVoiceNote")
        return True

    def key_pause_recording(self):
        rec = self.app.recorder
        if not rec.recording:
            self.announce("Nothing is being recorded.")
            return
        rec.pause(not rec.paused)
        self.announce("Paused." if rec.paused else "Recording.")
        self.update_cancel()

    def key_discard(self):
        if not self.stop_recording():
            self.announce("Nothing is being recorded.")

    def stop_recording(self):
        """Throws a recording away; whether there was one."""
        if not (self.app.recorder.recording or self.record_pending):
            return False
        self.app.recorder.cancel()
        self.recording_ended()
        self.announce("Voice message thrown away.")
        return True

    def recording_ended(self):
        self.record_pending = False
        self.update_cancel()
        self.update_send_button()
        if not self.reply_to and not self.editing:
            self.state_label.hide()
        self.tell_action("chatActionCancel")

    def send_recording(self, plan=None, silent=False, once=False):
        path, seconds = self.app.recorder.finish()
        self.recording_ended()
        if not path or not os.path.exists(path):
            self.announce("Nothing was recorded.")
            return
        self.send_content({"@type": "inputMessageVoiceNote", "voice_note": {
            "@type": "inputVoiceNote", "voice_note": {"@type": "inputFileLocal", "path": path},
            "duration": seconds, "waveform": ""},
            "self_destruct_type": goes_away("0" if once else "")}, plan, silent,
            "Voice message sent, %s." % wording.duration_words(seconds) if plan is None else self.plan_words(plan))

    # ----- pasting -----
    def pasting(self, view):
        """Control+V with files or a picture sends them; words are pasted."""
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        uris = clip.wait_for_uris() if clip.wait_is_uris_available() else None
        paths = [GLib.filename_from_uri(u)[0] for u in uris or [] if u.startswith("file:")]
        if paths:
            view.stop_emission_by_name("paste-clipboard")
            self.send_files(paths)
            return
        if clip.wait_is_image_available() and not clip.wait_is_text_available():
            picture = clip.wait_for_image()
            if picture is not None:
                view.stop_emission_by_name("paste-clipboard")
                folder = config.private_dir(config.cache_dir())
                path = os.path.join(folder, "picture-%d.png" % int(time.time() * 1000))
                picture.savev(path, "png", [], [])
                self.send_files([path])

    # ----- a bot's buttons -----
    def show_keyboard(self, message):
        """What a bot's message wants under the message box: its buttons,
        and that you answer it; or nothing. The buttons of a keyboard that
        was used, and is not for good, wait behind one button."""
        markup = (message or {}).get("reply_markup") or {}
        kind = markup.get("@type")
        self.keyboard = message if kind == "replyMarkupShowKeyboard" else None
        if self.keyboard and not markup.get("is_personal"):
            self.put_keyboard([("Show the bot's buttons", self.open_keyboard)])
        else:
            self.put_keyboard(self.keyboard_rows())
        self.composer.set_tooltip_text(markup.get("input_field_placeholder") or None)
        if kind == "replyMarkupForceReply" or markup.get("force_reply"):
            self.force_reply(message)

    def keyboard_rows(self):
        return [(b.get("text", ""), lambda b=b: self.keyboard_pressed(b))
                for row in ((self.keyboard or {}).get("reply_markup") or {}).get("rows") or [] for b in row]

    def open_keyboard(self):
        self.put_keyboard(self.keyboard_rows())

    def put_keyboard(self, buttons):
        """These buttons instead of those that are there. The keyboard
        stays with them, or goes to the message box."""
        focus = self.get_focus()
        had = focus is not None and focus.is_ancestor(self.keyboard_buttons)
        if had:
            self.set_focus(None)
        for b in self.keyboard_buttons.get_children():
            self.keyboard_buttons.remove(b)
        self.keyboard_buttons.settle()
        for words, do in buttons:
            self.keyboard_buttons.put(button(words, do)).show()
        self.keyboard_buttons.set_visible(bool(buttons) and self.write_row.get_visible())
        if had and not (buttons and self.keyboard_buttons.focus()):
            self.composer.grab_focus()

    def force_reply(self, message):
        """A bot wants an answer to its message: what you write next is a
        reply to it, unless you are at something else."""
        if self.reply_to == message["id"]:
            self.forced = message["id"]         # in your draft already
        elif not self.reply_to and not self.editing and self.write_row.get_visible():
            self.forced = message["id"]
            self.show_reply(message)
            if self.composer.is_focus():
                self.announce("Replying to %s." % wording.sender_words(message, self.model))

    def bot_answered(self, message_id):
        """What a bot asked for with this message is done, or you don't
        want to: it does not ask again, and buttons for one press close."""
        self.ask({"@type": "deleteChatReplyMarkup", "chat_id": self.current_chat, "message_id": message_id},
                 fail=False)

    def keyboard_pressed(self, b):
        kind = (b.get("type") or {}).get("@type", "")
        message = self.keyboard or {}
        markup = message.get("reply_markup") or {}
        used = True
        if kind == "keyboardButtonTypeText":
            # In a group the bot sees it only when it is a reply.
            answers = markup.get("force_reply") or not self.model.is_private(self.current_chat)
            self.send_content({"@type": "inputMessageText", "text": entities.plain(b.get("text", ""))},
                              answers=message["id"] if answers else 0)
        elif kind == "keyboardButtonTypeRequestPhoneNumber":
            used = self.question("Send your phone number to this bot?", buttons=(("_Send", 1),))
            if used:
                self.send_my_contact()
        elif kind == "keyboardButtonTypeRequestLocation":
            used = self.send_place()
        elif kind == "keyboardButtonTypeRequestPoll":
            used = self.make_poll("quiz" if b["type"].get("force_quiz") else
                                  "regular" if b["type"].get("force_regular") else "")
        else:
            self.announce("This button needs one of Telegram's own programs.")
            return
        if used and markup.get("one_time"):
            self.bot_answered(message["id"])
            self.show_keyboard(dict(message, reply_markup=dict(markup, is_personal=False, force_reply=False)))
        if used:
            self.composer.grab_focus()
