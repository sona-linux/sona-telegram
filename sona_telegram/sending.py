# Sona Telegram: everything you can send besides words: photos, files,
# music, polls, checklists, places, contacts, emoji, stickers and GIFs.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import os

from . import config, emoji, entities, files, keys, menus, wording

KIND_WORDS = {"photo": "photo", "video": "video", "gif": "GIF", "audio": "song", "file": "file"}
RECENT_EMOJI = 24


class Sending:
    """Attach, and the emoji button (a part of window.Window)."""

    # ----- the menu of Attach -----
    def attach_entries(self):
        m, chat_id = self.model, self.current_chat
        premium = bool(m.options.get("is_premium"))
        secret = m.is_secret(chat_id)
        # Two people have no polls: only you alone, or you and a bot.
        polls = not m.is_private(chat_id) or not secret and (m.is_bot(chat_id) or m.user_of(chat_id) == m.me)
        return [("Photo or video...", self.send_photo), ("File...", self.key_send_file, keys.shortcut("send_file")),
                ("Music...", self.send_music), None,
                polls and ("Poll...", self.make_poll),
                premium and not secret and ("Checklist...", self.make_checklist),
                ("Contact...", self.send_contact), ("Place...", self.send_place),
                not secret and ("With a bot's help...", self.choose_inline)]

    def key_attach(self):
        if self.may_write():
            menus.popup(self.attach_entries(), self.attach_button)

    def may_write(self):
        """Whether the message box is there; if not, why, said."""
        if not self.need_chat():
            return False
        if not self.write_row.get_visible():
            self.announce(self.bottom_label.get_text() or "You can't write here.")
            return False
        return True

    # ----- files -----
    def send_photo(self):
        self.send_files(self.choose_files("Send photos or videos", (
            "Photos and videos", ["image/*", "video/*"])))

    def send_music(self):
        self.send_files(self.choose_files("Send music", ("Music", ["audio/*"])))

    def key_send_file(self):
        if self.may_write():
            self.send_files(self.choose_files("Send files"))

    def files_words(self, kinds):
        out = []
        for kind, word in KIND_WORDS.items():
            n = kinds.count(kind)
            if n:
                out.append(wording.plural(n, word))
        return " and ".join(out)

    def send_files(self, paths, as_files=False):
        paths = [p for p in paths or [] if os.path.isfile(p)]
        if not paths or not self.may_write():
            return
        kinds = [files.kind_of(p) for p in paths]
        seen = any(k in ("photo", "video", "gif") for k in kinds)
        names = ", ".join(os.path.basename(p) for p in paths[:5]) + (
            " and %d more" % (len(paths) - 5) if len(paths) > 5 else "")
        fields = [("long", "caption", "Caption", self.composer_text())]
        if seen:
            fields.append(("check", "as_files", "Send as files, just as they are", as_files))
            if not self.model.is_secret(self.current_chat):
                fields.append(("check", "hidden", "Hide it until it is pressed", False))
        if any(k in ("photo", "video") for k in kinds) and self.can_go_away():
            fields.append(("choice", "goes", "After they opened it", "", [
                ("", "it stays"), ("0", "it is gone, they see it once")] + [
                    (str(n), "it goes away in %s" % wording.duration_words(n)) for n in (3, 10, 30, 60)]))
        fields.append(("check", "silent", "Without a sound", False))
        most = int(self.model.options.get("message_caption_length_max") or 1024)
        got = self.form("Send " + self.files_words(kinds), fields, "_Send", about=names,
                        check=lambda v: wording.too_long("A caption", v["caption"], most))
        if got is None:
            self.composer.grab_focus()
            return
        folder = config.private_dir(config.cache_dir())
        caption = self.parsed(got["caption"])
        goes = files.goes_away(got.get("goes"))
        contents = [files.content(p, entities.plain(""), folder, got.get("as_files", False), got.get("hidden", False),
                                  goes) for p in paths]
        groups = [[c] for c in contents] if goes else files.albums(contents)
        # Photos have their caption on the first one, files on the last.
        first = groups[0][0] if files.GROUP.get(groups[0][0]["@type"]) == "seen" else groups[-1][-1]
        first["caption"] = caption
        self.fill_box(None)
        self.composer.grab_focus()
        self.announce("Sending %s." % self.files_words(kinds))
        for group in groups:
            self.send_content(group if len(group) > 1 else group[0], silent=got["silent"], done="")

    def can_go_away(self):
        """Whether what you send can go away after it was opened: only
        between two people. (A secret chat has a time for all of it.)"""
        chat_id, m = self.current_chat, self.model
        return (m.is_private(chat_id) and not m.is_secret(chat_id) and not m.is_bot(chat_id)
                and m.user_of(chat_id) != m.me)

    def parsed(self, text):
        """Typed words with **bold** and the like."""
        formatted = entities.make(text, [])
        try:
            got = self.app.client.td.execute({"@type": "parseMarkdown", "text": formatted})
        except Exception:  # noqa: BLE001
            got = None
        return got if (got or {}).get("@type") == "formattedText" else formatted

    # ----- a poll, a checklist -----
    def make_poll(self, only=""):
        """Whether one was sent. only: "quiz" or "regular", when a bot
        wants just that. In a channel nobody ever sees who voted."""
        limit = int(self.model.options.get("poll_answer_count_max") or 10)
        channel = self.model.kind(self.current_chat) == "channel"

        def lines(values):
            return [x.strip() for x in values["choices"].splitlines() if x.strip()]

        def check(values):
            if not values["question"].strip():
                return "Type the question."
            wrong = wording.too_long("A question", values["question"], 255)
            if wrong:
                return wrong
            n = len(lines(values))
            if n < 2:
                return "Type at least two choices, each on its own line."
            if n > limit:
                return "A poll has at most %d choices." % limit
            return max(wording.too_long("A choice", x, 100) for x in lines(values))
        fields = [("text", "question", "Question", ""), ("long", "choices", "Choices, one on each line", ""),
                  not channel and ("check", "hidden", "Nobody sees who voted for what", True),
                  ("check", "many", "People can choose several", False),
                  not only and ("check", "quiz", "A quiz, with right answers", False)]
        got = self.form("New quiz" if only == "quiz" else "New poll", [f for f in fields if f], "_Send", check=check)
        if got is None:
            return False
        choices = lines(got)
        quiz = got.get("quiz", only == "quiz")
        kind = {"@type": "inputPollTypeRegular", "allow_adding_options": False}
        if quiz:
            right = self.choose("Which answers are right?", list(enumerate(choices)), many=got["many"])
            if right is None:
                return False
            why = self.form("Quiz", [("text", "why", "What people read after a wrong answer", "")], "_Send",
                            about="You can leave this empty.",
                            check=lambda v: wording.too_long("This text", v["why"], 200))
            if why is None:
                return False
            kind = {"@type": "inputPollTypeQuiz", "correct_option_ids": right, "explanation": self.parsed(why["why"])}
        self.send_content({"@type": "inputMessagePoll", "question": entities.make(got["question"], []),
                           "options": [{"@type": "inputPollOption", "text": entities.plain(c)} for c in choices],
                           "is_anonymous": got.get("hidden", True), "allows_multiple_answers": got["many"],
                           "allows_revoting": not quiz, "type": kind}, done="Poll sent.")
        return True

    def make_checklist(self):
        limits = {k: int(self.model.options.get("checklist_" + k) or n) for k, n in (
            ("title_length_max", 255), ("task_count_max", 30), ("task_text_length_max", 100))}

        def check(values):
            tasks = [x.strip() for x in values["tasks"].splitlines() if x.strip()]
            if not values["title"].strip():
                return "Type a title."
            if not tasks:
                return "Type at least one task."
            if len(tasks) > limits["task_count_max"]:
                return "A checklist has at most %d tasks." % limits["task_count_max"]
            return wording.too_long("A title", values["title"], limits["title_length_max"]) or max(
                wording.too_long("A task", x, limits["task_text_length_max"]) for x in tasks)
        got = self.form("New checklist", [
            ("text", "title", "Title", ""), ("long", "tasks", "Tasks, one on each line", ""),
            ("check", "add", "Others can add tasks", True), ("check", "mark", "Others can mark tasks as done", True)],
            "_Send", check=check)
        if got is None:
            return
        tasks = [x.strip() for x in got["tasks"].splitlines() if x.strip()]
        self.send_content({"@type": "inputMessageChecklist", "checklist": {
            "@type": "inputChecklist", "title": entities.make(got["title"], []),
            "tasks": [{"@type": "inputChecklistTask", "id": n + 1, "text": entities.plain(t)}
                      for n, t in enumerate(tasks)],
            "others_can_add_tasks": got["add"], "others_can_mark_tasks_as_done": got["mark"]}},
            done="Checklist sent.")

    # ----- a contact, a place -----
    def contact_of(self, user_id):
        u = self.model.users.get(user_id) or {}
        return {"@type": "inputMessageContact", "contact": {
            "@type": "contact", "phone_number": u.get("phone_number", ""), "first_name": u.get("first_name", ""),
            "last_name": u.get("last_name", ""), "vcard": "", "user_id": user_id}}

    def send_my_contact(self):
        self.send_content(self.contact_of(self.model.me), done="Your number was sent.")

    def send_contact(self):
        def chosen(ids):
            got = self.choose("Send a contact", [(self.model.me, "You, your own number")] + self.user_items(ids),
                              "_Send", name="Contacts")
            for user_id in got or []:
                self.send_content(self.contact_of(user_id), done="Contact sent.")
        self.with_contacts(chosen)

    def send_place(self):
        """Whether one was sent."""
        def check(values):
            return "" if files.place_of(values["where"]) else \
                "Type where it is, like 40.7128, -74.0060, or paste its address from a map in the browser."
        got = self.form("Send a place", [
            ("text", "where", "Where", "", "Two numbers like 40.7128, -74.0060, or a link from a map"),
            ("text", "name", "Name, if it has one", ""), ("text", "address", "Street address", "")],
            "_Send", check=check)
        if got is None:
            return False
        lat, lon = files.place_of(got["where"])
        where = {"@type": "location", "latitude": lat, "longitude": lon, "horizontal_accuracy": 0}
        if got["name"].strip():
            self.send_content({"@type": "inputMessageVenue", "venue": {
                "@type": "venue", "location": where, "title": got["name"].strip(), "address": got["address"].strip(),
                "provider": "", "id": "", "type": ""}}, done="Place sent.")
        else:
            self.send_content({"@type": "inputMessageLocation", "location": where}, done="Place sent.")
        return True

    # ----- emoji, stickers, GIFs -----
    def emoji_menu(self):
        menus.popup([("Emoji...", self.key_emoji, keys.shortcut("emoji")),
                     ("Stickers...", self.key_stickers, keys.shortcut("stickers")),
                     ("GIFs...", self.key_gifs, keys.shortcut("gifs"))], self.emoji_button)

    def emoji_items(self):
        recent = [e for e in self.app.settings["recent_emoji"].split() if e]
        return [(e, emoji.words(e)) for e in recent] + [
            (e, emoji.words(e, name)) for e, name, _words in emoji.load() if e not in recent]

    def choose_emoji(self, title, ok="_OK", items=None):
        """One emoji, or None."""
        def rank(typed):
            return [e for e, _name in emoji.find(typed, 200)]
        got = self.choose(title, items or self.emoji_items(), ok, name="Emoji", rank=None if items else rank)
        if not got:
            return None
        recent = [e for e in self.app.settings["recent_emoji"].split() if e and e != got[0]]
        self.app.settings["recent_emoji"] = " ".join([got[0]] + recent[:RECENT_EMOJI - 1])
        return got[0]

    def key_emoji(self):
        if not self.may_write():
            return
        got = self.choose_emoji("Emoji", "_Insert")
        self.composer.grab_focus()
        if got:
            self.composer.get_buffer().insert_at_cursor(got)
            self.announce(emoji.name_of(got) or got)

    def key_stickers(self):
        """First the sets, then the stickers of one: their emoji says what
        they show."""
        if not self.may_write():
            return
        self.tell_action("chatActionChoosingSticker")

        def sets(result):
            items = [("recent", "Recent stickers"), ("favorite", "Favorite stickers")] + [
                (s["id"], "%s, %s" % (s.get("title", ""), wording.plural(s.get("size", 0), "sticker")))
                for s in result.get("sets") or []]
            got = self.choose("Stickers", items, "_Open", name="Sticker sets")
            if not got:
                self.composer.grab_focus()
                return
            query = {"recent": {"@type": "getRecentStickers", "is_attached": False},
                     "favorite": {"@type": "getFavoriteStickers"}}.get(
                         got[0], {"@type": "getStickerSet", "set_id": got[0]})
            self.ask(query, lambda r: self.choose_sticker(dict(items)[got[0]].rsplit(",", 1)[0], r))
        self.ask({"@type": "getInstalledStickerSets", "sticker_type": {"@type": "stickerTypeRegular"}}, sets)

    def choose_sticker(self, title, result):
        stickers = result.get("stickers") or []
        if not stickers:
            self.announce("There are no stickers here yet.")
            self.composer.grab_focus()
            return
        items = [(n, emoji.words(s.get("emoji", ""), more=", %d of %d" % (n + 1, len(stickers))))
                 for n, s in enumerate(stickers)]
        got = self.choose(title, items, "_Send", name="Stickers")
        self.composer.grab_focus()
        if got:
            self.send_sticker(stickers[got[0]])

    def send_sticker(self, s):
        self.send_content({"@type": "inputMessageSticker", "sticker": {
            "@type": "inputSticker", "sticker": {"@type": "inputFileId", "id": (s.get("sticker") or {}).get("id", 0)},
            "width": s.get("width", 0), "height": s.get("height", 0)}, "emoji": s.get("emoji", "")},
            done="Sticker sent.")

    def key_gifs(self):
        """Your saved GIFs, and a search for others."""
        if not self.may_write():
            return

        def saved(result):
            found = result.get("animations") or []
            items = [("search", "Search for GIFs...")] + [
                (n, self.gif_words(a, n)) for n, a in enumerate(found)]
            got = self.choose("GIFs", items, "_Send", name="Saved GIFs")
            self.composer.grab_focus()
            if not got:
                return
            if got[0] == "search":
                self.search_gifs()
                return
            a = found[got[0]]
            self.send_content({"@type": "inputMessageAnimation", "animation": {
                "@type": "inputAnimation", "animation": {"@type": "inputFileId", "id": a["animation"]["id"]},
                "duration": a.get("duration", 0), "width": a.get("width", 0), "height": a.get("height", 0)}},
                done="GIF sent.")
        self.ask({"@type": "getSavedAnimations"}, saved)

    def gif_words(self, a, n):
        name = os.path.splitext(a.get("file_name") or "")[0]
        return "GIF %d%s, %s" % (n + 1, ": " + name if name and not name.isdigit() else "",
                                 wording.duration_words(a.get("duration")))

    def send_found(self, chat_id, query_id, result_id, done="Sent.", hide=False, failed=None):
        """Sends one of the things that a bot found."""
        query = {"@type": "sendInlineQueryResultMessage", "chat_id": chat_id, "topic_id": self.model.open_topic,
                 "reply_to": self.reply_object(), "options": {"@type": "messageSendOptions"}, "query_id": query_id,
                 "result_id": result_id, "hide_via_bot": hide}
        self.reply_sent()

        def answer(result):
            if result.get("@type") == "error":
                if failed:
                    failed()
                self.announce("Not sent. " + wording.error_words(result))
            else:
                self.announce(done)
        self.app.client.request(query, answer)

    def search_gifs(self):
        words = self.ask_text("Search for GIFs", "What should it show", ok="_Search")
        if not words or not words.strip():
            return
        bot = self.model.options.get("animation_search_bot_username") or "gif"
        chat_id = self.current_chat

        def found(result):
            results = [r for r in result.get("results") or [] if r.get("@type") == "inlineQueryResultAnimation"]
            if not results:
                self.announce("Nothing found.")
                return
            items = [(r["id"], "GIF %d%s" % (n + 1, ": " + r["title"] if r.get("title") else " for " + words))
                     for n, r in enumerate(results)]
            got = self.choose("GIFs for " + words, items, "_Send", name="GIFs")
            self.composer.grab_focus()
            if got:
                self.send_found(chat_id, result.get("inline_query_id", "0"), got[0], "GIF sent.", hide=True)

        def chat(result):
            self.ask({"@type": "getInlineQueryResults", "bot_user_id": (result.get("type") or {}).get("user_id", 0),
                      "chat_id": chat_id, "query": words.strip(), "offset": ""}, found)
        self.ask({"@type": "searchPublicChat", "username": bot}, chat)
