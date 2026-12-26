# Sona Telegram: bots that help while you write, as "@gif cat" or
# "@wiki Texas" in the message box of any chat. What the bot finds comes
# as suggestions: Down goes through them, Tab sends the one you are on.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import re

from . import entities, wording

NAMED = re.compile(r"@(\w{3,32})\s(.*)\Z", re.S)
# Telegram's own and well known ones, for who has used none yet.
KNOWN = (("gif", "GIFs"), ("pic", "Pictures"), ("vid", "Videos"), ("wiki", "Wikipedia"), ("youtube", "YouTube"),
         ("imdb", "Films"), ("music", "Classical music"))


class InlineBots:
    """Bots in the message box (a part of window.Window)."""

    def inline_part(self):
        self.inline_bots = {}       # username: the bot's number, or 0 when it does not do this
        self.inline_key = None      # (chat, bot, words) that the suggestions are for
        self.inline_next = ""       # where more of them start
        self.inline_loading = False

    def inline_wanted(self):
        """(username, words) when the box begins with the name of a bot
        that may help."""
        found = NAMED.match(self.composer_text()) if not self.editing else None
        if found is None or self.inline_bots.get(found.group(1).lower()) == 0:
            return None
        return found.group(1).lower(), found.group(2).strip()

    def suggest_inline(self, name, words):
        if name not in self.inline_bots:
            def got(result):
                user = self.model.users.get((result.get("type") or {}).get("user_id")) or {}
                self.inline_bots[name] = user["id"] if (user.get("type") or {}).get("is_inline") else 0
                self.suggest_soon()
            self.app.client.request({"@type": "searchPublicChat", "username": name}, got)
            return
        key = (self.current_chat, self.inline_bots[name], words)
        if key != self.inline_key:
            self.inline_key = key
            self.ask_inline(("inline", (name, words)))

    def ask_inline(self, token, offset=""):
        """What the bot finds, or with offset, more of it."""
        key = chat_id, bot, words = self.inline_key
        self.inline_loading = True

        def found(result):
            if key != self.inline_key:
                return
            self.inline_loading = False
            if result.get("@type") == "error":
                self.announce(wording.error_words(result))
                return
            number = result.get("inline_query_id", "0")
            got = [(wording.found_words(x), "", lambda x=x: self.send_inline(chat_id, number, x.get("id", "")))
                   for x in result.get("results") or []]
            self.inline_next = result.get("next_offset") or ""
            if offset:
                self.suggestions += got
                return
            b = result.get("button")
            if b:
                got.insert(0, (b.get("text", "") + ", button", "", lambda: self.press_inline(bot, b.get("type") or {})))
            self.show_suggestions(token, got)
            if not got:
                self.inline_key = key       # not once more for the same words
                self.announce("Nothing found.")
        self.app.client.request({"@type": "getInlineQueryResults", "bot_user_id": bot, "chat_id": chat_id,
                                 "query": words, "offset": offset}, found)

    def more_inline(self):
        """Near the end of what was found, more is asked for."""
        if self.inline_key and self.inline_next and not self.inline_loading \
                and self.suggested >= len(self.suggestions) - 5:
            self.ask_inline(self.token(), self.inline_next)

    def send_inline(self, chat_id, query_id, result_id):
        typed, turn = entities.from_buffer(self.composer.get_buffer()), self.turn

        def failed():
            if turn == self.turn and not self.composer_text():
                self.fill_box(typed)
        self.fill_box(None)
        self.send_found(chat_id, query_id, result_id, failed=failed)
        self.composer.grab_focus()

    def press_inline(self, bot, what):
        """The button that some bots give above what they found."""
        if what.get("@type") != "inlineQueryResultsButtonTypeStartBot":
            self.announce("This button needs one of Telegram's own programs.")
            return

        def chat(result):
            self.open_chat(result["id"])
            self.ask({"@type": "sendBotStartMessage", "bot_user_id": bot, "chat_id": result["id"],
                      "parameter": what.get("parameter", "")})
        self.ask({"@type": "createPrivateChat", "user_id": bot, "force": False}, chat)

    # ----- without knowing their names -----
    def choose_inline(self):
        """More to send, With a bot's help: the bots you used, and well known
        ones. What is in the box already is what it looks for."""
        if not self.may_write():
            return

        def top(result):
            items = []
            for chat_id in result.get("chat_ids") or []:
                user = self.model.user_info(chat_id)
                for name in ((user.get("usernames") or {}).get("active_usernames") or [])[:1]:
                    items.append((name, "%s, @%s" % (self.model.chat(chat_id), name)))
            used = [name.lower() for name, _words in items]
            items += [(name, "%s, @%s" % (words, name)) for name, words in KNOWN if name not in used]
            got = self.choose("With a bot's help", items, "_Choose", name="Bots")
            if got:
                self.start_inline(got[0], self.composer_text().strip())
            else:
                self.composer.grab_focus()
        self.app.client.request({"@type": "getTopChats", "category": {"@type": "topChatCategoryInlineBots"},
                                 "limit": 10}, top)

    def start_inline(self, name, words):
        """The message box with the bot's name and these words in it."""
        self.fill_box({"@type": "formattedText", "text": "@%s %s" % (name, words), "entities": []})
        self.composer.grab_focus()
        if not words:
            self.announce("Type what @%s should look for." % name)
        self.inline_key = None
        self.suggest_soon()
