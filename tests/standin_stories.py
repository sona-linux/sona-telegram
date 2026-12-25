"""The stand-in's stories: who has some, looking at them, answering, and
posting your own (standin_td.py)."""

import standin_world as world
from standin_world import ME, NEWS, user_id

SHOWN, HIDDEN = "storyListMain", "storyListArchive"


class Stories:
    def start_stories(self):
        self.stories = world.stories()          # {chat: [story]}: all that are there
        self.active = {c: [s["id"] for s in there if not s.get("old")] for c, there in self.stories.items()}
        self.story_read = {NEWS: 3}             # chat: the last one you saw
        self.story_lists = {world.DAVE: HIDDEN}
        self.stories_told = set()               # the lists that were loaded
        self.may_post = {"@type": "canPostStoryResultOk", "story_count": 3}
        self.channels_to_post = [NEWS]          # that you may post some for
        self.close_friends = []
        self.post_fails = ""                    # why a story is not posted
        for there in self.stories.values():
            for s in there:
                s.pop("old", None)

    # ----- whose there are -----
    def story_list(self, chat_id):
        return self.story_lists.get(chat_id, SHOWN)

    def active_stories(self, chat_id):
        there = [s for s in self.stories.get(chat_id, []) if s["id"] in self.active.get(chat_id, [])]
        return {"@type": "chatActiveStories", "chat_id": chat_id, "list": {"@type": self.story_list(chat_id)},
                "order": max([s["date"] for s in there], default=0), "can_be_archived": chat_id != ME,
                "max_read_story_id": self.story_read.get(chat_id, 0), "stories": [
                    {"@type": "storyInfo", "story_id": s["id"], "date": s["date"],
                     "is_for_close_friends": s["privacy_settings"]["@type"] == "storyPrivacySettingsCloseFriends",
                     "is_live": s["content"]["@type"] == "storyContentLive"} for s in there]}

    def tell_stories(self, chat_id, send=None):
        if self.story_list(chat_id) in self.stories_told:
            (send or self.after)("updateChatActiveStories", active_stories=self.active_stories(chat_id))

    def new_story(self, s):
        """Somebody posted one. Telegram's library tells of the chat
        first."""
        chat_id = s["poster_chat_id"]
        if chat_id > 0:
            self.do_createPrivateChat({"user_id": chat_id})
        self.stories.setdefault(chat_id, []).append(s)
        self.active.setdefault(chat_id, []).append(s["id"])
        self.tell_stories(chat_id, self.send)

    def do_loadActiveStories(self, q):
        which = q["story_list"]["@type"]
        if which in self.stories_told:
            raise self.error(404, "Not Found")
        self.stories_told.add(which)
        there = [c for c in self.stories if self.story_list(c) == which and self.active.get(c)]
        for chat_id in there:
            if chat_id != ME:
                self.tell_chat(chat_id)
            self.tell_stories(chat_id, self.send)
        self.send("updateStoryListChatCount", story_list=q["story_list"], chat_count=len(there))

    def do_getChatActiveStories(self, q):
        return self.active_stories(q["chat_id"])

    def do_setChatActiveStoriesList(self, q):
        self.story_lists[q["chat_id"]] = q["story_list"]["@type"]
        self.stories_told.add(q["story_list"]["@type"])
        self.tell_stories(q["chat_id"])

    # ----- one story -----
    def story(self, q):
        chat_id = q.get("story_poster_chat_id", ME)
        s = next((s for s in self.stories.get(chat_id, []) if s["id"] == q["story_id"]), None)
        if s is None:
            raise self.error(404, "Not Found")
        return s

    def do_getStory(self, q):
        return self.story(q)

    def do_openStory(self, q):
        self.story(q)
        chat_id = q["story_poster_chat_id"]
        if q["story_id"] in self.active.get(chat_id, []) and q["story_id"] > self.story_read.get(chat_id, 0):
            self.story_read[chat_id] = q["story_id"]
            self.tell_stories(chat_id)

    def tell_story(self, s):
        self.after("updateStory", story=s)

    def do_getStoryAvailableReactions(self, q):
        def some(emoji):
            return [{"@type": "availableReaction", "type": {"@type": "reactionTypeEmoji", "emoji": e}} for e in emoji]
        return {"@type": "availableReactions", "top_reactions": some("\u2764\U0001F44D\U0001F525"),
                "popular_reactions": some("\U0001F389\U0001F44F\U0001F601\U0001F44E\U0001F62E\U0001F622\U0001F64F")}

    def do_setStoryReaction(self, q):
        s = self.story(q)
        s["chosen_reaction_type"] = q.get("reaction_type")
        self.tell_story(s)

    def do_translateText(self, q):
        return world.text("In %s: %s" % (q["to_language_code"], q["text"]["text"]))

    def do_reportStory(self, q):
        self.story(q)
        if not q.get("option_id"):
            return {"@type": "reportStoryResultOptionRequired", "title": "Report story", "options": [
                {"@type": "reportOption", "id": "c3BhbQ==", "text": "Spam"},
                {"@type": "reportOption", "id": "b3RoZXI=", "text": "Something else"}]}
        if q["option_id"] == "b3RoZXI=" and not q.get("text"):
            return {"@type": "reportStoryResultTextRequired", "option_id": q["option_id"], "is_optional": False}
        return {"@type": "reportStoryResultOk"}

    # ----- your own -----
    def do_getStoryInteractions(self, q):
        """Two at a time, to see that the rest is asked for."""
        every = [{"@type": "storyInteraction", "actor_id": user_id(u), "interaction_date": world.NOW - 60 * n,
                  "type": {"@type": "storyInteractionTypeView", "chosen_reaction_type":
                           {"@type": "reactionTypeEmoji", "emoji": "\u2764"} if u == world.ALICE else None}}
                 for n, u in enumerate((world.ALICE, world.BOB, world.CAROL), 1)]
        start = int(q["offset"] or 0)
        return {"@type": "storyInteractions", "total_count": 3, "total_reaction_count": 1,
                "interactions": every[start:start + 2], "next_offset": "2" if start == 0 else ""}

    def do_canPostStory(self, q):
        return self.may_post

    def do_getChatsToPostStories(self, q):
        return self.some_chats(self.channels_to_post)

    def do_getCloseFriends(self, q):
        return {"@type": "users", "total_count": len(self.close_friends), "user_ids": self.close_friends}

    def do_setCloseFriends(self, q):
        self.close_friends = q["user_ids"]

    def do_postStory(self, q):
        chat_id = q["chat_id"]
        f, _name = self.file_of(q["content"]["photo"])
        there = self.stories.setdefault(chat_id, [])
        number = 1 + max([s["id"] for s in there], default=0)
        self.check_story_photo(f["local"]["path"])
        s = world.story(number, chat_id, {"@type": "storyContentPhoto", "photo": {
            "@type": "photo", "sizes": [{"@type": "photoSize", "type": "y", "width": 1080, "height": 1920,
                                         "photo": f}]}}, 0, q.get("caption"),
                        privacy_settings=q["privacy_settings"], is_posted_to_chat_page=q["is_posted_to_chat_page"],
                        can_be_forwarded=not q["protect_content"], **world.OWN_STORY)
        # On its way it has a number of its own, and is among the others.
        temporary = dict(s, id=2000000000 + number, is_being_posted=True, can_be_edited=False,
                         can_set_privacy_settings=False, can_toggle_is_posted_to_chat_page=False,
                         can_get_interactions=False, can_be_forwarded=False)
        active = self.active.setdefault(chat_id, [])
        there.append(temporary)
        active.append(temporary["id"])
        self.tell_stories(chat_id)
        if self.post_fails:
            self.after("updateStoryPostFailed", story=temporary, error={
                "@type": "error", "code": 400, "message": self.post_fails}, error_type=None)
        else:
            self.after("updateStoryPostSucceeded", story=s, old_story_id=temporary["id"])
            there.append(s)
            active.append(number)
        there.remove(temporary)
        active.remove(temporary["id"])
        self.tell_stories(chat_id)
        return temporary

    def check_story_photo(self, path):
        """Telegram takes only a photo of just this size."""
        with open(path, "rb") as f:
            data = f.read()
        size, at = None, 2
        while size is None and at < len(data) - 8:
            if data[at + 1] in (0xC0, 0xC1, 0xC2):          # the part of a JPEG that says it
                size = int.from_bytes(data[at + 7:at + 9], "big"), int.from_bytes(data[at + 5:at + 7], "big")
            at += 2 + int.from_bytes(data[at + 2:at + 4], "big")
        if size != (1080, 1920) or len(data) > 10 * 1024 * 1024 or b"Exif" in data[:4096]:
            self.problem("a story's photo is %s, with %d bytes" % (size, len(data)))

    def do_editStory(self, q):
        s = self.story(q)
        if q.get("caption") is not None:
            s["caption"] = q["caption"]
        s["is_edited"] = True
        self.tell_story(s)

    def do_setStoryPrivacySettings(self, q):
        s = self.story(q)
        s["privacy_settings"] = q["privacy_settings"]
        self.tell_story(s)

    def do_toggleStoryIsPostedToChatPage(self, q):
        s = self.story(q)
        s["is_posted_to_chat_page"] = q["is_posted_to_chat_page"]
        self.tell_story(s)

    def do_deleteStory(self, q):
        chat_id = q["story_poster_chat_id"]
        self.stories[chat_id].remove(self.story(q))
        self.active[chat_id] = [i for i in self.active.get(chat_id, []) if i != q["story_id"]]
        self.after("updateStoryDeleted", story_poster_chat_id=chat_id, story_id=q["story_id"])
        self.tell_stories(chat_id)

    # ----- the ones that are kept -----
    def keeps_stories(self, chat_id):
        return any(s.get("is_posted_to_chat_page") for s in self.stories.get(chat_id, []))

    def some_stories(self, q, there):
        """A few at a time, the newest first, after the one that was last."""
        there = sorted(there, key=lambda s: -s["id"])
        after = [s for s in there if not q["from_story_id"] or s["id"] < q["from_story_id"]]
        return {"@type": "stories", "total_count": len(there), "stories": after[:min(q["limit"], 3)]}

    def do_getChatPostedToChatPageStories(self, q):
        return self.some_stories(q, [s for s in self.stories.get(q["chat_id"], [])
                                     if s.get("is_posted_to_chat_page")])

    def do_getChatArchivedStories(self, q):
        if q["chat_id"] not in (ME, NEWS):
            raise self.error(400, "Not enough rights to get the story archive")
        return self.some_stories(q, self.stories.get(q["chat_id"], []))

    def do_getInternalLink(self, q):
        t = q["type"]
        if t["@type"] != "internalLinkTypeStory":
            self.problem("the stand-in does not know the link " + t["@type"])
        return {"@type": "httpUrl", "url": "https://t.me/%s/s/%d" % (t["story_poster_username"], t["story_id"])}
