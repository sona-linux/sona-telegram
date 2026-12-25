# Sona Telegram: stories, as in Unigram: whose there are, looking at them,
# answering, and posting your own.
#
# A page lists the chats that have stories. Enter on one shows its
# stories, one row each, that says all there is to say about it: what it
# is, its words, its links, when. The row you are on counts as seen, and
# whoever posted it can see that. Pictures and videos open with the
# usual program; the sound of a video plays here.
#
# Not here: posting videos, stealth mode, albums of stories, live streams.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import config, entities, files, menus, wording  # noqa: E402
from .pages import PageList  # noqa: E402
from .widgets import button  # noqa: E402

PAGE = 50               # so many of the stories that are kept, at a time
SLOW = 900              # milliseconds, then you hear that it is loading
HOUR, DAY = 3600, 86400
HOW_LONG = [(str(6 * HOUR), "6 hours"), (str(12 * HOUR), "12 hours"), (str(DAY), "A day"), (str(2 * DAY), "Two days")]
WHO = [("Everyone", "Everybody"), ("Contacts", "My contacts"), ("CloseFriends", "My close friends"),
       ("SelectedUsers", "People I choose")]


def as_message(story):
    """A story as if it was a message, for what works with their files:
    play, open, save. It has no number: Telegram is not told that it was
    opened, as it is with a message. "@story" is a mark of this program."""
    content = story.get("content") or {}
    chat_id, name = story.get("poster_chat_id", 0), "story-%s" % story.get("id", 0)
    made = {"@type": "messageStory"}
    if content.get("@type") == "storyContentPhoto":
        made = {"@type": "messagePhoto", "photo": content.get("photo"), "caption": story.get("caption")}
    elif content.get("@type") == "storyContentVideo":
        video = content.get("video") or {}
        made = {"@type": "messageVideo", "caption": story.get("caption"), "video": {
            "@type": "video", "duration": int(video.get("duration", 0)), "file_name": name + ".mp4",
            "video": video.get("video")}}
    return {"@type": "message", "id": 0, "chat_id": chat_id, "sender_id": story.get("poster_id"), "content": made,
            "@story": story.get("id")}


class Stories:
    """Stories (a part of window.Window)."""

    chats_with_stories = None   # the list of the chats, on its page
    story_list = None           # the list of the stories of one chat, on its page
    story_on = None             # (chat, story) that Telegram was told you look at

    # ----- whose there are -----
    def open_stories(self, hidden=False):
        """The chats that have stories."""
        title = "Hidden stories" if hidden else "Stories"

        def fill(box):
            lst = self.chats_with_stories = PageList(
                self, title, [(i, self.story_chat_words(i)) for i in self.model.with_stories(hidden)],
                open_row=self.open_chat_stories, entries=self.story_chat_entries,
                buttons=(("Show", self.open_chat_stories, "Enter"),),
                empty="Nobody has a hidden story now." if hidden else "Nobody has a story now.")
            lst.hidden = hidden
            box.pack_start(lst, True, True, 0)
            if hidden:
                return
            self.add_button(box, "New story...", self.new_story, "A photo with a few words, for a day.")
            there = self.model.with_stories(hidden=True)
            if there:
                self.add_button(box, "Hidden stories, %s" % wording.plural(len(there), "chat"),
                                lambda: self.open_stories(hidden=True))
            self.my_story_buttons(box)
            self.add_button(box, "My close friends...", self.my_close_friends,
                            "The people who see what you post only for them.")
        self.open_page(title, fill)

    def my_story_buttons(self, box):
        """The ways to what you posted: here, and in My profile."""
        self.add_button(box, "Stories on my profile", lambda: self.open_kept_stories(self.model.me))
        self.add_button(box, "My old stories", lambda: self.open_kept_stories(self.model.me, archive=True),
                        "All that you ever posted. Only you see them here.")

    def story_chat_words(self, chat_id):
        return wording.story_chat_words(chat_id, self.model.stories.get(chat_id) or {}, self.model,
                                        len(self.model.new_stories(chat_id)))

    def story_chat_entries(self, chat_id, looking=False):
        """What can be done with somebody's stories. looking: they are
        shown already."""
        m = self.model
        mine = chat_id == m.me
        there = m.stories.get(chat_id) or {}
        hidden = (there.get("list") or {}).get("@type") == "storyListArchive"
        return [there and not looking and ("Show the stories", lambda: self.open_chat_stories(chat_id), "Enter"),
                mine and ("New story...", self.new_story), None,
                not mine and ("Open the chat", lambda: self.open_chat(chat_id)),
                not mine and ("Info", lambda: self.open_info(chat_id)),
                ("Stories on my profile" if mine else "Stories on the profile",
                 lambda: self.open_kept_stories(chat_id)), None,
                not mine and menus.Check("Tell me about their new stories", m.tells_stories(chat_id),
                                         lambda: self.tell_new_stories(chat_id, not m.tells_stories(chat_id))),
                there and not mine and ("Show their stories with the others" if hidden else "Hide their stories",
                                        lambda: self.hide_stories(chat_id, not hidden))]

    def ways_to_stories(self, chat_id):
        """The stories of a chat, for its menu and its info: what it has
        now, and what it keeps on its profile."""
        full = self.model.full_of(chat_id)
        now = self.model.stories.get(chat_id)
        new = len(self.model.new_stories(chat_id))
        kept = full.get("has_posted_to_profile_stories") or full.get("has_pinned_stories")
        return [now and ("Stories, %d new" % new if new else "Stories", lambda: self.open_chat_stories(chat_id)),
                kept and ("Stories on the profile", lambda: self.open_kept_stories(chat_id))]

    def hide_stories(self, chat_id, on):
        self.ask({"@type": "setChatActiveStoriesList", "chat_id": chat_id, "story_list": {
            "@type": "storyListArchive" if on else "storyListMain"}},
            done="Hidden. They are under Hidden stories now." if on else "Shown with the others again.")

    def tell_new_stories(self, chat_id, on):
        settings = dict((self.model.chats.get(chat_id) or {}).get("notification_settings") or {})
        settings.update({"@type": "chatNotificationSettings", "use_default_mute_stories": False,
                         "mute_stories": not on})
        name = self.model.chat(chat_id)
        self.ask({"@type": "setChatNotificationSettings", "chat_id": chat_id, "notification_settings": settings},
                 done="You will hear when %s has a new story." % name if on
                 else "New stories from %s stay quiet." % name)

    # ----- the stories of one chat -----
    def get_stories(self, chat_id, ids, then):
        """then(those of them that are still there); when there is none,
        it is said why."""
        got, left, wrong = {}, [len(ids)], []

        def answer(number, result):
            left[0] -= 1
            if result.get("@type") == "story":
                got[number] = result
            elif result.get("code") != 404:
                wrong.append(result)
            if left[0]:
                return
            if got:
                then([got[i] for i in ids if i in got])
            elif wrong:
                self.announce("Not loaded. " + wording.error_words(wrong[0]))
            else:
                self.announce("This story is not there any more." if len(ids) == 1 else
                              "These stories are not there any more.")

        def slow():
            if left[0]:
                self.announce("Loading.")
            return False
        GLib.timeout_add(SLOW, slow)
        for number in ids:
            self.app.client.request({"@type": "getStory", "story_poster_chat_id": chat_id, "story_id": number,
                                     "only_local": False}, lambda r, n=number: answer(n, r))

    def open_chat_stories(self, chat_id, instead=False):
        """The stories that a chat has now, at the first new one. instead:
        of the page that is there, when you go on to the next chat."""
        def show(active):
            there = [s["story_id"] for s in active.get("stories") or []]
            if not there:
                self.announce("There are no stories now.")
                return
            new = [i for i in there if i > active.get("max_read_story_id", 0) and chat_id != self.model.me]
            self.get_stories(chat_id, there, lambda found: self.stories_page(
                self.stories_title(chat_id), chat_id, found, new[0] if new else 0, instead=instead))
        known = self.model.stories.get(chat_id)
        if known:
            show(known)
        else:
            self.ask({"@type": "getChatActiveStories", "chat_id": chat_id}, show)

    def stories_title(self, chat_id):
        return "My stories" if chat_id == self.model.me else "Stories from " + self.model.chat(chat_id)

    def story_poster_words(self, chat_id):
        return "Your story" if chat_id == self.model.me else "Story from " + self.model.chat(chat_id)

    def open_story(self, chat_id, story_id):
        """One story: of a message, or a link."""
        active = [s["story_id"] for s in (self.model.stories.get(chat_id) or {}).get("stories") or []]
        self.get_stories(chat_id, active if story_id in active else [story_id], lambda found: self.stories_page(
            self.stories_title(chat_id), chat_id, found, story_id))

    def say_story(self, chat_id, story_id):
        """What a story is, without looking at it: that does not count as
        seen."""
        self.get_stories(chat_id, [story_id], lambda found: self.announce(
            "%s. %s" % (self.story_poster_words(chat_id), self.story_row_words(found[0]))))

    def open_kept_stories(self, chat_id, archive=False):
        """The stories that somebody keeps on their profile; or all that
        you ever posted."""
        mine = chat_id == self.model.me
        title = "My old stories" if archive else "Stories on my profile" if mine \
            else "Stories on the profile of " + self.model.chat(chat_id)
        query = {"@type": "getChatArchivedStories" if archive else "getChatPostedToChatPageStories",
                 "chat_id": chat_id, "from_story_id": 0, "limit": PAGE}

        def got(result):
            found = result.get("stories") or []
            if found:
                self.stories_page(title, chat_id, found, 0, query)
            else:
                self.announce("You have posted no story yet." if archive else "There are no stories on the profile.")
        self.ask(query, got)

    def stories_page(self, title, chat_id, found, at=0, query=None, instead=False):
        """Stories, a row each. at: the one to start with. query: what
        asks for more of them."""
        there = {s["id"]: s for s in found}
        state = {"asking": False, "query": query, "at": at}

        def more():
            if state["asking"] or not state["query"] or not there:
                return
            state["asking"] = True

            def got(result):
                new = [s for s in result.get("stories") or [] if s["id"] not in there]
                state["asking"] = False
                if not new:
                    state["query"] = None
                for s in new:
                    there[s["id"]] = s
                    if self.story_list is not None and self.story_list.there is there:
                        self.story_list.put(s["id"], self.story_row_words(s))
            self.app.client.request(dict(state["query"], from_story_id=list(there)[-1]), got)

        def fill(box):
            lst = PageList(self, title, [(i, self.story_row_words(s)) for i, s in there.items()],
                           open_row=self.activate_story, entries=self.story_entries,
                           buttons=(("Open", self.activate_story, "Enter"), ("React...", self.react_to_story)),
                           empty="No stories here.", more=more)
            lst.chat, lst.there = chat_id, there
            self.story_list = lst
            lst.list.connect("row-selected", lambda _l, row: self.story_chosen(lst, row))
            lst.list.connect("unmap", lambda *_: self.look_at_story(None))
            lst.list.connect("map", lambda *_: self.story_chosen(lst, lst.list.get_selected_row()))
            box.pack_start(lst, True, True, 0)
            if self.may_answer_stories(chat_id, there):
                box.pack_start(self.story_answer_row(lst), False, False, 0)
            others = [i for i in self.model.with_stories() if i != chat_id and self.model.new_stories(i)]
            if others and query is None:
                self.add_button(box, "Next: " + self.story_chat_words(others[0]),
                                lambda: self.open_chat_stories(others[0], instead=True))
            if chat_id == self.model.me:
                self.add_button(box, "New story...", self.new_story)
            start = state.pop("at", 0)
            if lst.row_of(start) is not None:
                lst.list.select_row(lst.row_of(start))
        if instead and self.page() == "page" and self.pages:
            # Escape goes to the list of those with stories, to the chat you are at now.
            self.pages[-1] = [title, fill, None]
            if len(self.pages) > 1 and self.pages[-2][0] == "Stories":
                self.pages[-2][2] = (chat_id, "", 0)
            self.draw_page()
        else:
            self.open_page(title, fill)

    def story_row_words(self, s):
        return wording.story_words(s, self.model)

    def may_answer_stories(self, chat_id, there):
        m = self.model
        return m.is_private(chat_id) and chat_id != m.me and any(s.get("can_be_replied") for s in there.values())

    def story_answer_row(self, lst):
        """A box to answer a story in; the answer goes into the chat."""
        row = Gtk.Box(spacing=8)
        entry = Gtk.Entry()
        name = "Answer " + self.model.chat(lst.chat)
        entry.set_placeholder_text(name)
        entry.get_accessible().set_name(name)
        entry.connect("activate", lambda *_: self.answer_story(lst, entry))
        row.pack_start(entry, True, True, 0)
        row.pack_start(button("Send", lambda: self.answer_story(lst, entry), "Enter, in the box"), False, False, 0)
        lst.answers_in(entry)
        return row

    def answer_story(self, lst, entry):
        words = entry.get_text().strip()
        s = lst.there.get(lst.key())
        if not words or s is None:
            self.announce("Type your answer first." if s else "Choose a story first.")
            return
        if not s.get("can_be_replied"):
            self.announce("This story can't be answered.")
            return
        entry.set_text("")
        self.send_to_story(s, {"@type": "inputMessageText", "text": self.parsed(words)}, "Your answer was sent.",
                           lambda: entry.set_text(words))

    def send_to_story(self, s, content, done, failed=None):
        def answer(result):
            if result.get("@type") == "error":
                if failed:
                    failed()
                self.announce("Not sent. " + wording.error_words(result))
            else:
                self.announce(done)
        self.app.client.request({
            "@type": "sendMessage", "chat_id": s["poster_chat_id"], "topic_id": None, "reply_to": {
                "@type": "inputMessageReplyToStory", "story_poster_chat_id": s["poster_chat_id"], "story_id": s["id"]},
            "options": {"@type": "messageSendOptions"}, "input_message_content": content}, answer)

    # ----- the story you are on -----
    def shown_story(self, key=None):
        """The story you are on, or the one with that number, when a page
        with stories is there."""
        lst = self.story_list
        if lst is None or not lst.get_mapped():
            return None
        return lst.there.get(lst.key() if key is None else key)

    def story_chosen(self, lst, row):
        s = lst.there.get(row.key) if row is not None else None
        self.look_at_story((lst.chat, s["id"]) if s is not None else None)
        self.update_story_buttons(lst, s)

    def look_at_story(self, now):
        """Telegram hears which story you are looking at: whoever posted it
        sees that you saw it."""
        if now == self.story_on:
            return
        old, self.story_on = self.story_on, now
        for what, one in (("closeStory", old), ("openStory", now)):
            if one is not None:
                self.app.client.request({"@type": what, "story_poster_chat_id": one[0], "story_id": one[1]})

    def update_story_buttons(self, lst=None, s=None):
        """The button says what Enter does with this story."""
        lst = lst or self.story_list
        if lst is None or not lst.buttons.get_children():
            return
        s = s or lst.there.get(lst.key())
        if s is None:
            return
        opens, react = lst.buttons.get_children()[:2]
        kind = (s.get("content") or {}).get("@type")
        words = "Show the photo" if kind == "storyContentPhoto" else "Open"
        if kind == "storyContentVideo":
            words = "Stop playing" if self.playing_story(s) else "Play"
        if opens.get_label() != words:
            opens.set_label(words)
        react.set_visible(s.get("poster_chat_id") != self.model.me)

    def playing_story(self, s):
        now = self.now_playing or {}
        return (self.app.player.playing and now.get("@story") == s.get("id")
                and now.get("chat_id") == s.get("poster_chat_id"))

    def activate_story(self, key):
        """Enter: a photo is shown, a video plays."""
        s = self.shown_story(key)
        if s is None:
            return
        kind = (s.get("content") or {}).get("@type")
        if self.playing_story(s):
            self.stop_playing()
            self.announce("Stopped.")
        elif kind == "storyContentVideo" and not ((s["content"].get("video") or {}).get("is_animation")):
            self.play_here(as_message(s))
        elif kind in ("storyContentVideo", "storyContentPhoto"):
            self.open_attachment(as_message(s))
        else:
            self.announce("Live streams need one of Telegram's own programs." if kind == "storyContentLive"
                          else "This story needs a newer version of Telegram.")

    def story_entries(self, key):
        """The menu of a story."""
        s = self.shown_story(key)
        if s is None:
            return []
        m, chat_id = self.model, s["poster_chat_id"]
        kind = (s.get("content") or {}).get("@type")
        mine = chat_id == m.me
        kept = s.get("is_posted_to_chat_page")
        caption = wording.text_of(s.get("caption"))
        names = (m.user_info(chat_id) if m.is_private(chat_id) else m.group_of(chat_id)).get("usernames") or {}
        public = names.get("editable_username") or (names.get("active_usernames") or [""])[0]
        video, photo = kind == "storyContentVideo", kind == "storyContentPhoto"
        chosen = s.get("chosen_reaction_type")
        return [
            video and ("Stop playing" if self.playing_story(s) else "Play", lambda: self.activate_story(key), "Enter"),
            (video or photo) and ("Show the photo" if photo else "Open in another program",
                                  lambda: self.open_attachment(as_message(s)), "Enter" if photo else ""),
            not mine and ("React...", lambda: self.react_to_story(key)),
            chosen and ("Take back your reaction", lambda: self.set_story_reaction(s, None)), None,
            s.get("can_get_interactions") and ("Who has seen it...", lambda: self.story_viewers(s)),
            s.get("can_be_edited") and ("Change the words...", lambda: self.edit_story(s)),
            # Of a channel everybody sees them, and Telegram changes only yours.
            mine and s.get("can_set_privacy_settings") and (
                "Who can see it...", lambda: self.change_story_privacy(s)),
            s.get("can_toggle_is_posted_to_chat_page") and (
                "Take it off the profile" if kept else "Keep it on the profile", lambda: self.keep_story(s, not kept)),
            None, ("Links", self.story_links(s)),
            caption and ("Copy the words", lambda: self.copy_words(caption)),
            caption and ("Translate", lambda: self.translated({"@type": "translateText", "text": s.get("caption")})),
            ("Read it in a window", lambda: self.text_dialog("Story", self.story_row_words(s))), None,
            s.get("can_be_forwarded") and ("Send it to somebody...", lambda: self.forward_story(s)),
            public and s.get("can_be_forwarded") and ("Copy its link", lambda: self.copy_story_link(s, public)),
            # As in Telegram's own programs: others' only for Premium members.
            (video or photo) and (mine or m.options.get("is_premium") and s.get("can_be_forwarded")) and (
                "Save", lambda: self.save_attachment(as_message(s))),
            not mine and not s.get("can_be_deleted") and ("Report...", lambda: self.report({
                "@type": "reportStory", "story_poster_chat_id": chat_id, "story_id": s["id"]})),
            s.get("can_be_deleted") and ("Delete...", lambda: self.delete_story(s)), None,
            not mine and (m.chat(chat_id), self.story_chat_entries(chat_id, looking=True))]

    def copy_words(self, words):
        self.copy(words)
        self.announce("Copied.")

    def story_links(self, s):
        """What can be followed in a story: its words, and what lies on
        the picture."""
        out = [(words, lambda k=k, v=v: self.follow(k, v)) for words, k, v in entities.links(s.get("caption"))]
        for area in s.get("areas") or []:
            t = area.get("type") or {}
            kind = t.get("@type", "")[len("storyAreaType"):]
            place = t.get("location") or (t.get("venue") or {}).get("location")
            if kind == "Link":
                out.append((t.get("url", ""), lambda u=t.get("url", ""): self.follow_url(u)))
            elif kind == "Message":
                out.append((wording.area_words(area, self.model), lambda t=t: self.open_chat(
                    t["chat_id"], target=t.get("message_id", 0))))
            elif place:
                out.append((wording.area_words(area, self.model), lambda p=place: self.open_map(p)))
        return out

    # ----- reacting -----
    def react_to_story(self, key):
        s = self.shown_story(key)
        if s is None:
            return
        got = self.ask_now({"@type": "getStoryAvailableReactions", "row_size": 8})
        mine = [s["chosen_reaction_type"]] if s.get("chosen_reaction_type") else []
        self.reaction_menu(got, mine, lambda kind, on: self.set_story_reaction(s, kind if on else None),
                           self.get_focus() or self.story_list)

    def set_story_reaction(self, s, kind):
        self.ask({"@type": "setStoryReaction", "story_poster_chat_id": s["poster_chat_id"], "story_id": s["id"],
                  "reaction_type": kind, "update_recent_reactions": True},
                 done="Your reaction: %s." % self.reaction_name(kind) if kind else "Taken back.")

    # ----- passing it on -----
    def forward_story(self, s):
        def go(chats, said, _checks):
            for chat_id in chats:
                self.send_content({"@type": "inputMessageStory", "story_poster_chat_id": s["poster_chat_id"],
                                   "story_id": s["id"]}, chat_id=chat_id, done="")
                if said:
                    self.send_content({"@type": "inputMessageText", "text": self.parsed(said)}, chat_id=chat_id,
                                      done="")
            self.announce("Sent to %s." % (self.model.chat(chats[0]) if len(chats) == 1
                                           else wording.plural(len(chats), "chat")))
        self.where_to("Send the story to", "_Send", go, many=True, comment="Your words with it")

    def copy_story_link(self, s, name):
        def got(result):
            self.copied(result.get("url", ""))
        self.ask({"@type": "getInternalLink", "type": {"@type": "internalLinkTypeStory", "story_poster_username": name,
                                                       "story_id": s["id"]}, "is_http": True}, got)

    # ----- your own -----
    def story_viewers(self, s):
        """Who has seen a story of yours, and who reacted."""
        people, state = {}, {"offset": "", "asking": False, "list": None}

        def words(x):
            sender = x.get("actor_id") or {}
            kind = x.get("type") or {}
            what = {"storyInteractionTypeForward": "sent it on",
                    "storyInteractionTypeRepost": "posted it too"}.get(kind.get("@type"), "")
            reaction = kind.get("chosen_reaction_type")
            return ", ".join(w for w in (self.sender_name(sender), wording.reaction_kind(reaction) if reaction else "",
                                         what, wording.time_words(x.get("interaction_date"))) if w)

        def load(then=None):
            if state["asking"] or state["offset"] is None:
                return
            state["asking"] = True

            def got(result):
                state["asking"] = False
                state["offset"] = result.get("next_offset") or None
                for x in result.get("interactions") or []:
                    sender = x.get("actor_id") or {}
                    key = (sender.get("user_id") or sender.get("chat_id"), (x.get("type") or {}).get("@type"))
                    people[key] = words(x)
                    if state["list"] is not None:
                        state["list"].put(key, people[key])
                if then:
                    then(result)
            self.ask({"@type": "getStoryInteractions", "story_id": s["id"], "query": "", "only_contacts": False,
                      "prefer_forwards": False, "prefer_with_reaction": True, "offset": state["offset"],
                      "limit": PAGE}, got)

        def show(result):
            total = result.get("total_count", 0)

            def fill(box):
                state["list"] = PageList(self, "People who saw it", list(people.items()),
                                         open_row=lambda k: self.open_chat_of(k[0]), more=load,
                                         buttons=(("Open the chat", lambda k: self.open_chat_of(k[0]), "Enter"),),
                                         empty="Nobody has seen it yet.")
                box.pack_start(state["list"], True, True, 0)
            self.open_page("Seen by %s" % wording.plural(total, "person", "people") if total else "Seen by nobody yet",
                           fill)
        load(show)

    def open_chat_of(self, number):
        """The chat with a person, or a channel."""
        if number > 0:
            self.write_to(number)
        else:
            self.open_chat(number)

    def edit_story(self, s):
        now = s.get("caption") or {}
        got = self.ask_text("Change the words", "Words", wording.text_of(now), "_Save", many_lines=True)
        if got is not None and got.strip() != wording.text_of(now):
            self.ask({"@type": "editStory", "story_poster_chat_id": s["poster_chat_id"], "story_id": s["id"],
                      "content": None, "areas": None, "caption": self.parsed(got.strip())}, done="Changed.")

    def keep_story(self, s, on):
        self.ask({"@type": "toggleStoryIsPostedToChatPage", "story_poster_chat_id": s["poster_chat_id"],
                  "story_id": s["id"], "is_posted_to_chat_page": on},
                 done="It stays on the profile." if on else "It is not on the profile any more.")

    def delete_story(self, s):
        if self.question("Delete this story?", "Nobody can see it any more. This can't be undone.",
                         (("_Delete", 1),)):
            self.ask({"@type": "deleteStory", "story_poster_chat_id": s["poster_chat_id"], "story_id": s["id"]},
                     done="Deleted.")

    def change_story_privacy(self, s):
        now = (s.get("privacy_settings") or {}).get("@type", "")[len("storyPrivacySettings"):]
        got = self.form("Who can see it", [("choice", "who", "Who can see it", now or "Everyone", WHO)])
        if got:
            self.story_privacy(got["who"], s.get("privacy_settings"), lambda settings: self.ask(
                {"@type": "setStoryPrivacySettings", "story_id": s["id"], "privacy_settings": settings},
                done="Saved."))

    def story_privacy(self, who, old, then):
        """then(StoryPrivacySettings): the people are asked for first, when
        it is for some of them."""
        kind = "storyPrivacySettings" + who
        same = (old or {}).get("@type") == kind
        if who in ("Everyone", "Contacts"):
            # Whoever was left out before, on a phone, stays out.
            then({"@type": kind, "except_user_ids": (old or {}).get("except_user_ids", []) if same else []})
        elif who == "SelectedUsers":
            def chosen(ids):
                got = self.choose("People who can see it", self.user_items(ids), "_Choose", many=True, name="Contacts",
                                  chosen=(old or {}).get("user_ids", []) if same else ())
                if got:
                    then({"@type": kind, "user_ids": got})
            self.with_contacts(chosen)
        else:
            def friends(result):
                if result.get("user_ids"):
                    then({"@type": kind})
                else:
                    self.choose_close_friends([], lambda: then({"@type": kind}))
            self.with_contacts(lambda _ids: self.ask({"@type": "getCloseFriends"}, friends))

    def my_close_friends(self):
        self.with_contacts(lambda _ids: self.ask({"@type": "getCloseFriends"}, lambda r: self.choose_close_friends(
            r.get("user_ids") or [])))

    def choose_close_friends(self, now, then=None):
        """Who your close friends are. then(): when there are some now,
        and Telegram knows them."""
        got = self.choose("Your close friends", self.user_items(self.model.contacts), "_Save", many=True,
                          name="Contacts", chosen=now, none=then is None)
        if got is not None:
            self.ask({"@type": "setCloseFriends", "user_ids": got}, lambda _r: then and then(),
                     done="" if then else "Saved.")

    # ----- a new one -----
    def new_story(self):
        """A photo as a story: which, its words, who sees it."""
        me = self.model.me
        premium = self.model.options.get("is_premium")

        def chats(result, why):
            """why: you can post none yourself now, only for a channel."""
            who = ([me] if not why else []) + (result.get("chat_ids") or [])
            if not who:
                self.announce(why)
                return
            path = next(iter(self.choose_files("A photo for your story", ("Photos", ["image/*"]), many=False)), "")
            if not path:
                return
            if files.kind_of(path) != "photo":
                self.announce("Only photos can be a story from here. For videos, use Telegram on your phone.")
                return
            fields = [("long", "caption", "Words with it", "")]
            if len(who) > 1:
                fields.append(("choice", "as", "Post it as", str(who[0]), [
                    (str(i), self.model.my_name() if i == me else self.model.chat(i)) for i in who]))
            if me in who:
                fields.append(("choice", "who", "Who can see it", "Everyone", WHO))
            if premium:
                fields.append(("choice", "long", "How long it is there", str(DAY), HOW_LONG))
            fields += [("check", "keep", "Keep it on the profile after that", False),
                       ("check", "pass_on", "Others may save it and pass it on", True)]
            limit = int(self.model.options.get("story_caption_length_max") or 200)
            got = self.form("New story", fields, "_Post", check=lambda v: "" if len(v["caption"].strip()) <= limit
                            else "At most %d letters. These are %d." % (limit, len(v["caption"].strip())))
            if got is None:
                return
            chat_id = int(got.get("as") or who[0])
            if chat_id == me:
                self.story_privacy(got["who"], None, lambda privacy: self.post_story(chat_id, path, got, privacy))
            else:
                self.post_story(chat_id, path, got, {"@type": "storyPrivacySettingsEveryone", "except_user_ids": []})
        self.ask({"@type": "canPostStory", "chat_id": me}, lambda may: self.app.client.request(
            {"@type": "getChatsToPostStories"}, lambda result: chats(result, wording.cant_post_words(may))))

    def post_story(self, chat_id, path, got, privacy):
        """Whether it can be posted is asked again: a channel has limits
        of its own."""
        def may(result):
            why = wording.cant_post_words(result)
            if why:
                self.announce(why)
                return
            try:
                picture = files.story_photo(path, config.private_dir(config.cache_dir()))
            except GLib.Error as e:
                self.announce("This photo can't be used: %s." % e.message)
                return
            self.ask({"@type": "postStory", "chat_id": chat_id, "content": {
                "@type": "inputStoryContentPhoto", "photo": {"@type": "inputFileLocal", "path": picture},
                "added_sticker_file_ids": []}, "areas": None, "caption": self.parsed(got["caption"].strip()),
                "music": None, "privacy_settings": privacy, "album_ids": [],
                "active_period": int(got.get("long") or DAY),
                "from_story_full_id": None, "is_posted_to_chat_page": got["keep"],
                "protect_content": not got["pass_on"]}, done="Posting your story.")
        self.ask({"@type": "canPostStory", "chat_id": chat_id}, may)

    # ----- what comes from Telegram -----
    def stories_clear(self):
        """Logged out: nothing of them is left."""
        self.chats_with_stories = self.story_list = self.story_on = None

    def came_stories(self, chat_id):
        self.update_stories_row()
        lst = self.chats_with_stories
        if lst is not None and lst.get_mapped():
            if chat_id in self.model.with_stories(lst.hidden):
                lst.put(chat_id, self.story_chat_words(chat_id))
            else:
                lst.take(chat_id)

    def came_story(self, s):
        lst = self.story_list
        if lst is not None and lst.chat == s.get("poster_chat_id") and s.get("id") in lst.there:
            lst.there[s["id"]] = s
            lst.put(s["id"], self.story_row_words(s))
            if lst.key() == s["id"]:
                self.update_story_buttons(lst, s)

    def came_story_gone(self, chat_id, story_id):
        lst = self.story_list
        if lst is not None and lst.chat == chat_id and story_id in lst.there:
            del lst.there[story_id]
            lst.take(story_id)

    def came_story_posted(self, s, old):
        """old: its number while it was on its way."""
        self.announce("Your story is there for others now.")
        lst = self.story_list
        if lst is not None and lst.chat == s.get("poster_chat_id") and (lst.get_mapped() or old in lst.there):
            lst.there[s["id"]] = s
            lst.put(s["id"], self.story_row_words(s))
        self.came_story_gone(s.get("poster_chat_id"), old)

    def came_story_failed(self, s, error):
        self.announce("Your story was not posted. " + wording.error_words(error))
        self.came_story_gone(s.get("poster_chat_id"), s.get("id"))
