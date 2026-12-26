"""The stand-in's messages: reading them, sending, editing, reactions,
polls, bots, topics, stickers and links (standin_td.py)."""

import copy
import os
import time

import standin_world as world
from standin_world import ALICE, BOB, BOT, M, ME, NEWS, TALK, USERS, a_file, chat_sender, msg, plain, user_id

FEW = 15            # TDLib gives fewer messages at a time than asked for
TOPICS = 2          # and topics


class Messages:
    def start_messages(self):
        self.topics = world.topics()
        self.scheduled = {}
        self.saved_pinned, self.saved_told = set(), False
        self.first_history = set()      # the chats whose history was asked for
        self.thread_read = {}           # (chat, its first message): how far a thread is read
        self.thread_drafts = {}
        self.sticker_sets = world.sticker_sets()
        self.favorite_stickers = [world.sticker(540, "\u2764")]
        self.recent_stickers = [world.sticker(541, "\U0001F602")]
        self.gifs = [world.animation(542, "cat.mp4")]
        self.voters = {}                # (poll, its choice): who voted for it, besides you
        self.started = []               # the names of bots that a link may start by itself
        self.next_file = 600

    # ----- reading -----
    def history(self, q, there):
        """Some messages, the newest first, as TDLib counts: those before
        from_message_id, and -offset of the ones from it on."""
        start = q.get("from_message_id") or (1 << 62)
        offset, limit = q.get("offset", 0), q["limit"]
        if limit < 1 or limit > 100 or offset > 0 or -offset > limit:
            raise self.error(400, "Parameter limit must be positive and not less than -offset")
        older = [m for m in reversed(there) if m["id"] < start]
        newer = [m for m in there if m["id"] >= start][:-offset] if offset else []
        page = list(reversed(newer)) + older[:max(0, min(limit - len(newer), FEW))]
        return {"@type": "messages", "total_count": len(there), "messages": page}

    def do_getChatHistory(self, q):
        chat_id = q["chat_id"]
        self.chat(chat_id)
        there = self.messages.get(chat_id, [])
        if chat_id not in self.first_history and not q.get("from_message_id") and there:
            # The first time, only the last message is known here.
            self.first_history.add(chat_id)
            return {"@type": "messages", "total_count": len(there), "messages": there[-1:]}
        self.first_history.add(chat_id)
        return self.history(q, there)

    def do_getForumTopicHistory(self, q):
        return self.history(q, [m for m in self.messages[q["chat_id"]]
                                if (m.get("topic_id") or {}).get("forum_topic_id") == q["forum_topic_id"]])

    def thread(self, chat_id, number):
        """The comments of a post, or the replies to a message; not the
        post itself, which is not in a thread's history either."""
        return [m for m in self.messages[chat_id] if (m.get("topic_id") or {}).get("message_thread_id") == number]

    def do_getMessageThreadHistory(self, q):
        return self.history(q, self.thread(q["chat_id"], q["message_id"]))

    def message(self, q):
        m = self.find(q["chat_id"], q["message_id"])
        if m is None:
            raise self.error(404, "Message not found")
        return m

    def do_getMessage(self, q):
        return self.message(q)

    def do_getRepliedMessage(self, q):
        reply = self.message(q).get("reply_to") or {}
        return self.message({"chat_id": reply.get("chat_id") or q["chat_id"], "message_id": reply.get("message_id")})

    def do_getChatMessageByDate(self, q):
        before = [m for m in self.messages[q["chat_id"]] if m["date"] <= q["date"]]
        if not before:
            raise self.error(404, "Not Found")
        return before[-1]

    def do_viewMessages(self, q):
        """As in TDLib's view_messages: everything up to the newest of the
        messages is read then; but a mention, a reaction or a vote is seen
        only in the messages that are named."""
        chat_id = q["chat_id"]
        c = self.chat(chat_id)
        source = (q.get("source") or {}).get("@type", "")
        named = [m for m in (self.find(chat_id, i) for i in q["message_ids"]) if m is not None]
        if source == "messageSourceForumTopicHistory":
            if not (self.supergroups.get(c["type"].get("supergroup_id")) or {}).get("is_forum"):
                raise self.error(400, "Chat is not a forum")
            if len({(m.get("topic_id") or {}).get("forum_topic_id") for m in named}) > 1:
                raise self.error(400, "All messages must be from the same forum topic")
        elif source == "messageSourceMessageThreadHistory":
            if c["type"]["@type"] != "chatTypeSupergroup" or c["type"].get("is_channel"):
                raise self.error(400, "There are no message threads in the chat")
            of = {(m.get("topic_id") or {}).get("message_thread_id") or (m["id"] if self.thread(chat_id, m["id"]) else 0)
                  for m in named}
            if 0 in of:
                raise self.error(400, "Messages must be from a message thread")
            if len(of) > 1:
                raise self.error(400, "All messages must be from the same message thread")
        elif source != "messageSourceChatHistory" and not q.get("force_read"):
            return
        for m in named:
            self.looked_at(m)
        # One that is still on its way does not count.
        newest = max((i for i in q["message_ids"] if not i & 1), default=0)
        if not newest or source.endswith("HistoryPreview"):
            return
        if source == "messageSourceForumTopicHistory":
            topic = self.topics.get(((named or [{}])[0].get("topic_id") or {}).get("forum_topic_id"))
            if topic is not None and newest > topic.get("last_read_inbox_message_id", 0):
                topic["last_read_inbox_message_id"] = newest
                topic["unread_count"] = len([m for m in self.messages[chat_id] if not m.get("is_outgoing")
                                             and (m.get("topic_id") or {}).get("forum_topic_id") == topic["info"][
                                                 "forum_topic_id"] and m["id"] > newest])
                self.say_topic(topic)
        elif source == "messageSourceMessageThreadHistory":
            number = of.pop()
            self.thread_read[chat_id, number] = max(newest, self.thread_read.get((chat_id, number), 0))
        else:
            self.read(chat_id, newest)
            if c.get("is_marked_as_unread"):
                self.change(chat_id, "updateChatIsMarkedAsUnread", is_marked_as_unread=False)

    def has_news(self, m, what):
        """Alice reacts to a message, or votes in its poll."""
        c = self.chats[m["chat_id"]]
        field = "unread_reaction_count" if what == "reaction" else "unread_poll_vote_count"
        c[field] = c.get(field, 0) + 1
        where = {"chat_id": m["chat_id"], "message_id": m["id"], field: c[field]}
        if what == "reaction":
            m["unread_reactions"] = [{"@type": "unreadReaction", "sender_id": user_id(ALICE), "is_big": False,
                                      "type": {"@type": "reactionTypeEmoji", "emoji": "\u2764"}}]
            self.send("updateMessageUnreadReactions", unread_reactions=m["unread_reactions"], **where)
        else:
            m["contains_unread_poll_votes"] = True
            self.send("updateMessageContainsUnreadPollVotes", contains_unread_poll_votes=True, **where)

    def looked_at(self, m):
        """What is seen by looking at this very message."""
        c = self.chats[m["chat_id"]]
        topic = self.topics.get((m.get("topic_id") or {}).get("forum_topic_id")) or {}
        where = {"chat_id": m["chat_id"], "message_id": m["id"]}

        def less(field):
            for one in (c, topic):
                if one.get(field):
                    one[field] -= 1
            return {field: c.get(field, 0)}
        if m.get("contains_unread_mention") and m["content"]["@type"] not in ("messageVoiceNote", "messageVideoNote"):
            m["contains_unread_mention"] = False
            self.send("updateMessageMentionRead", **where, **less("unread_mention_count"))
        if m.get("unread_reactions"):
            m["unread_reactions"] = []
            self.send("updateMessageUnreadReactions", unread_reactions=[], **where, **less("unread_reaction_count"))
        if m.get("contains_unread_poll_votes"):
            m["contains_unread_poll_votes"] = False
            self.send("updateMessageContainsUnreadPollVotes", contains_unread_poll_votes=False, **where,
                      **less("unread_poll_vote_count"))
        if topic:
            self.say_topic(topic)

    def do_openMessageContent(self, q):
        m = self.message(q)
        content = m["content"]
        if content["@type"] == "messageVoiceNote":
            content["is_listened"] = True
        if m.get("contains_unread_mention"):
            m["contains_unread_mention"] = False
            c = self.chats[q["chat_id"]]
            c["unread_mention_count"] = max(0, c.get("unread_mention_count", 0) - 1)
            self.send("updateMessageMentionRead", chat_id=q["chat_id"], message_id=q["message_id"],
                      unread_mention_count=c["unread_mention_count"])
        self.send("updateMessageContentOpened", chat_id=q["chat_id"], message_id=q["message_id"])

    # ----- what may be done with a message -----
    def do_getMessageProperties(self, q):
        m = self.message(q)
        kind = m["content"]["@type"]
        chat = self.chat(q["chat_id"])
        private = chat["type"]["@type"] == "chatTypePrivate"
        mine, failed = m["is_outgoing"], bool(m.get("sending_state"))
        service = kind in ("messageChatAddMembers", "messageChatChangePhoto", "messageCall",
                           "messageForumTopicCreated", "messageSupergroupChatCreate", "messagePinMessage")
        runs = (self.supergroups.get(chat["type"].get("supergroup_id")) or {}).get("status", {}).get("@type") in (
            "chatMemberStatusCreator", "chatMemberStatusAdministrator")
        return dict({
                "@type": "messageProperties",
                "can_be_copied": not service, "can_be_forwarded": not service and not failed and m["can_be_saved"],
                "can_be_deleted_only_for_self": private or q["chat_id"] == world.CLUB,
                "can_be_deleted_for_all_users": mine or private or runs,
                "can_be_edited": (mine or q["chat_id"] == NEWS) and not failed and kind in (
                    "messageText", "messageAnimatedEmoji", "messagePhoto", "messageDocument", "messagePoll"),
                "can_be_pinned": not service and (private or runs), "can_be_replied": not service,
                "can_be_replied_in_another_chat": not service, "can_be_saved": m["can_be_saved"],
                "can_get_link": chat["type"]["@type"] == "chatTypeSupergroup",
                "can_get_message_thread": bool((m.get("interaction_info") or {}).get("reply_info")),
                "can_get_read_date": mine and private, "can_get_viewers": mine and not private and not runs,
                "can_mark_tasks_as_done": kind == "messageChecklist",
                "can_recognize_speech": kind == "messageVoiceNote",
                "can_report_chat": bool(chat.get("can_be_reported")) and not mine}, **self.can.get(m["id"], {}))

    def do_getMessageLink(self, q):
        public = q["chat_id"] in (NEWS, USERS)
        name = {NEWS: "sonanews", USERS: "sonausers"}.get(q["chat_id"], "c/201")
        return {"@type": "messageLink", "link": "https://t.me/%s/%d" % (name, q["message_id"] >> 20),
                "is_public": public}

    def do_getMessageReadDate(self, q):
        return {"@type": "messageReadDateRead", "read_date": int(time.time()) - 60}

    def do_getMessageViewers(self, q):
        return {"@type": "messageViewers", "viewers": [
            {"@type": "messageViewer", "user_id": ALICE, "view_date": int(time.time()) - 60}]}

    def do_getMessageThread(self, q):
        found = self.message(q)
        if q["chat_id"] != NEWS:
            number = (found.get("topic_id") or {}).get("message_thread_id") or found["id"]
            if not self.thread(q["chat_id"], number):
                raise self.error(400, "MESSAGE_ID_INVALID")
            return self.thread_info(self.find(q["chat_id"], number))
        post = next(m for m in self.messages[TALK] if m.get("forward_info"))
        self.tell_chat(TALK)
        return self.thread_info(post)

    def thread_info(self, first):
        there = self.thread(first["chat_id"], first["id"])
        read = self.thread_read.get((first["chat_id"], first["id"]), 0)
        return {"@type": "messageThreadInfo", "chat_id": first["chat_id"], "message_thread_id": first["id"],
                "messages": [first], "draft_message": self.thread_drafts.get((first["chat_id"], first["id"])),
                "unread_message_count": len([m for m in there if m["id"] > read and not m["is_outgoing"]]),
                "reply_info": {"@type": "messageReplyInfo", "reply_count": len(there),
                               "last_read_inbox_message_id": read,
                               "last_message_id": there[-1]["id"] if there else 0}}

    # ----- reactions, polls, lists -----
    def do_getMessageAvailableReactions(self, q):
        secret = self.chat(q["chat_id"])["type"]["@type"] == "chatTypeSecret"

        def some(emoji):
            return [{"@type": "availableReaction", "type": {"@type": "reactionTypeEmoji", "emoji": e}}
                    for e in emoji if not secret]
        return {"@type": "availableReactions", "top_reactions": some("\U0001F44D\u2764\U0001F525\U0001F389"),
                "recent_reactions": some("\U0001F602"),
                "popular_reactions": some("\U0001F622\U0001F92F\U0001F44F\U0001F64F\U0001F914")}

    def reactions(self, m):
        info = m.setdefault("interaction_info", {"@type": "messageInteractionInfo"})
        return info.setdefault("reactions", {"@type": "messageReactions", "reactions": [],
                                             "can_get_added_reactions": True})["reactions"]

    def do_addMessageReaction(self, q):
        m = self.message(q)
        found = self.reactions(m)
        for r in found:
            if r["is_chosen"]:
                r["is_chosen"] = False
                r["total_count"] -= 1
        one = next((r for r in found if r["type"] == q["reaction_type"]), None)
        if one is None:
            one = {"@type": "messageReaction", "type": q["reaction_type"], "total_count": 0}
            found.append(one)
        one.update(is_chosen=True, total_count=one["total_count"] + 1)
        self.reacted(m)

    def do_removeMessageReaction(self, q):
        m = self.message(q)
        for r in self.reactions(m):
            if r["type"] == q["reaction_type"] and r["is_chosen"]:
                r.update(is_chosen=False, total_count=r["total_count"] - 1)
        self.reacted(m)

    def reacted(self, m):
        info = m["interaction_info"]
        info["reactions"]["reactions"] = [r for r in info["reactions"]["reactions"] if r["total_count"]]
        self.send("updateMessageInteractionInfo", chat_id=m["chat_id"], message_id=m["id"], interaction_info=info)

    def do_getMessageAddedReactions(self, q):
        found = []
        for r in self.reactions(self.message(q)):
            found.append({"@type": "addedReaction", "type": r["type"], "is_outgoing": bool(r.get("is_chosen")),
                          "sender_id": user_id(ME if r.get("is_chosen") else BOB), "date": int(time.time())})
        return {"@type": "addedReactions", "total_count": len(found), "reactions": found}

    def poll_of(self, q):
        content = self.message(q)["content"]
        if content["@type"] != "messagePoll":
            raise self.error(400, "MESSAGE_ID_INVALID")
        return content["poll"]

    def do_setPollAnswer(self, q):
        poll = self.poll_of(q)
        if poll.get("is_closed"):
            raise self.error(400, "MESSAGE_POLL_CLOSED")
        for n, o in enumerate(poll["options"]):
            on = n in q["option_ids"]
            o["voter_count"] = o.get("voter_count", 0) + on - bool(o.get("is_chosen"))
            o["is_chosen"] = on
        poll["total_voter_count"] = sum(o["voter_count"] for o in poll["options"])
        for o in poll["options"]:
            o["vote_percentage"] = o["voter_count"] * 100 // max(1, poll["total_voter_count"])
        self.send("updatePoll", poll=poll)

    def do_stopPoll(self, q):
        poll = self.poll_of(q)
        poll["is_closed"] = True
        self.send("updatePoll", poll=poll)

    def do_getPollVoters(self, q):
        """Fewer at a time than asked for; and only one after the other."""
        poll = self.poll_of(q)
        if not poll.get("can_get_voters"):
            raise self.error(400, "Poll results can't be received")
        o = poll["options"][q["option_id"]]
        every = [ME] * bool(o.get("is_chosen")) + self.voters.get((poll["id"], q["option_id"]), [])
        page = every[q["offset"]:q["offset"] + min(q["limit"], FEW)]
        for uid in page:
            if uid not in self.users:
                self.users[uid] = world.reader(uid)
                self.send("updateUser", user=self.users[uid])
        return {"@type": "pollVoters", "total_count": len(every) if page else 0, "voters": [
            {"@type": "pollVoter", "voter_id": user_id(uid)} for uid in page]}

    def do_markChecklistTasksAsDone(self, q):
        if not self.premium:
            raise self.error(400, "PREMIUM_ACCOUNT_REQUIRED")
        m = self.message(q)
        for t in m["content"]["list"]["tasks"]:
            if t["id"] in q["marked_as_done_task_ids"]:
                t.update(completed_by=user_id(ME), completion_date=int(time.time()))
            elif t["id"] in q["marked_as_not_done_task_ids"]:
                t.update(completed_by=None, completion_date=0)
        self.new_content(m)

    def new_content(self, m):
        self.send("updateMessageContent", chat_id=m["chat_id"], message_id=m["id"], new_content=m["content"])

    def do_recognizeSpeech(self, q):
        m = self.message(q)
        note = m["content"]["voice_note"]
        note["speech_recognition_result"] = {
            "@type": "speechRecognitionResultText", "text": "See you at six."} if note["duration"] > 5 else {
                "@type": "speechRecognitionResultError",
                "error": {"@type": "error", "code": 400, "message": "TRANSCRIPTION_FAILED"}}
        self.new_content(m)

    def do_translateMessageText(self, q):
        if self.chat(q["chat_id"])["type"]["@type"] == "chatTypeSecret":
            self.problem("what is in a secret chat was sent to be translated")
        return world.text("In %s: hello" % q["to_language_code"])

    # ----- the keyboard of a bot -----
    def show_markup(self, chat_id, m):
        """A message whose keyboard, or wish for an answer, is the chat's
        from now on; or None."""
        self.chats[chat_id]["reply_markup_message_id"] = m["id"] if m else 0
        self.send("updateChatReplyMarkup", chat_id=chat_id, reply_markup_message=m)

    def do_deleteChatReplyMarkup(self, q):
        """As delete_dialog_reply_markup in MessagesManager.cpp."""
        if self.chat(q["chat_id"]).get("reply_markup_message_id") != q["message_id"]:
            return
        m = self.message(q)
        markup = m["reply_markup"]
        if markup["@type"] != "replyMarkupShowKeyboard":
            self.show_markup(q["chat_id"], None)
        elif not markup.get("one_time"):
            raise self.error(400, "Do not need to delete non one-time keyboard")
        elif markup.get("is_personal") or markup.get("force_reply"):
            markup.update(is_personal=False, force_reply=False)
            self.show_markup(q["chat_id"], m)

    # ----- pinning -----
    def do_pinChatMessage(self, q):
        self.pin(self.message(q), True)

    def do_unpinChatMessage(self, q):
        self.pin(self.message(q), False)

    def do_unpinAllChatMessages(self, q, topic=0):
        for m in self.messages[q["chat_id"]]:
            if m.get("is_pinned") and topic in (0, (m.get("topic_id") or {}).get("forum_topic_id")):
                self.pin(m, False)

    def do_unpinAllForumTopicMessages(self, q):
        self.topic(q)
        self.do_unpinAllChatMessages(q, q["forum_topic_id"])

    def pin(self, m, on):
        m["is_pinned"] = on
        self.send("updateMessageIsPinned", chat_id=m["chat_id"], message_id=m["id"], is_pinned=on)

    # ----- a new message -----
    def arrived(self, m):
        """A message that came, or was sent on another device."""
        chat_id = m["chat_id"]
        self.messages.setdefault(chat_id, []).append(m)
        self.send("updateNewMessage", message=m)
        markup = m.get("reply_markup") or {}
        if markup.get("is_personal") or markup.get("force_reply"):
            self.show_markup(chat_id, m)
        self.became_last(m)
        if m["is_outgoing"]:
            return
        topic = self.topics.get((m.get("topic_id") or {}).get("forum_topic_id")) if chat_id == USERS else None
        if topic is not None:
            topic["unread_count"] = topic.get("unread_count", 0) + 1
            self.say_topic(topic)
        c = self.chats[chat_id]
        c["unread_count"] += 1
        self.send("updateChatReadInbox", chat_id=chat_id, last_read_inbox_message_id=c["last_read_inbox_message_id"],
                  unread_count=c["unread_count"])
        self.count_unread()

    def became_last(self, m, send=None):
        chat_id = m["chat_id"]
        self.said[chat_id] = self.told_positions(chat_id)
        (send or self.send)("updateChatLastMessage", chat_id=chat_id, last_message=self.last(chat_id),
                            positions=self.said[chat_id])
        if chat_id == ME and self.saved_told:
            self.tell_saved(self.saved_from(m), send or self.send)

    # ----- sending -----
    def file_of(self, given, fallback="file"):
        """A file that is sent: from this computer, or one Telegram has."""
        self.next_file += 1
        path = (given or {}).get("path", "")
        if (given or {}).get("@type") == "inputFileLocal":
            if not os.path.exists(path):
                raise self.error(400, "Wrong file path")
            return a_file(self.next_file, os.path.getsize(path), path), os.path.basename(path)
        return a_file((given or {}).get("id") or self.next_file, 1000), fallback

    def content_of(self, c, chat_id):
        """What a sent content becomes as a message's."""
        kind = c["@type"]
        caption = c.get("caption") or world.text("")
        if kind == "inputMessageText":
            if not c["text"]["text"].strip():
                raise self.error(400, "Message must be non-empty")
            if "please refuse" in c["text"]["text"]:
                raise self.error(400, "MESSAGE_TOO_LONG")
            if c["text"]["text"] in ("\U0001F389", "\u2764"):
                return {"@type": "messageAnimatedEmoji", "emoji": c["text"]["text"], "animated_emoji": {
                    "@type": "animatedEmoji", "sticker": world.sticker(548, c["text"]["text"])}}
            return {"@type": "messageText", "text": c["text"], "link_preview_options": c.get("link_preview_options")}
        if kind == "inputMessagePhoto":
            f, _ = self.file_of(c["photo"]["photo"])
            return {"@type": "messagePhoto", "caption": caption, "has_spoiler": c.get("has_spoiler", False), "photo": {
                "@type": "photo", "sizes": [{"@type": "photoSize", "type": "x", "width": 800, "height": 600,
                                             "photo": f}]}}
        if kind == "inputMessageVideo":
            f, name = self.file_of(c["video"]["video"])
            return {"@type": "messageVideo", "caption": caption,
                    "video": {"@type": "video", "file_name": name, "video": f}}
        if kind == "inputMessageDocument":
            f, name = self.file_of(c["document"]["document"])
            return {"@type": "messageDocument", "caption": caption,
                    "document": {"@type": "document", "file_name": name, "document": f}}
        if kind == "inputMessageAudio":
            f, name = self.file_of(c["audio"]["audio"])
            return {"@type": "messageAudio", "caption": caption,
                    "audio": {"@type": "audio", "file_name": name, "title": c["audio"].get("title", ""), "audio": f}}
        if kind == "inputMessageAnimation":
            f, name = self.file_of(c["animation"]["animation"])
            return {"@type": "messageAnimation", "caption": caption,
                    "animation": {"@type": "animation", "file_name": name, "animation": f}}
        if kind == "inputMessageVoiceNote":
            f, _ = self.file_of(c["voice_note"]["voice_note"])
            return {"@type": "messageVoiceNote", "is_listened": True, "caption": caption, "voice_note": {
                "@type": "voiceNote", "duration": c["voice_note"].get("duration", 0), "mime_type": "audio/ogg",
                "voice": f}}
        if kind == "inputMessageSticker":
            return {"@type": "messageSticker", "sticker": world.sticker(545, c.get("emoji") or "\U0001F602")}
        if kind == "inputMessageLocation":
            return {"@type": "messageLocation", "location": c["location"]}
        if kind == "inputMessageVenue":
            return {"@type": "messageVenue", "venue": c["venue"]}
        if kind == "inputMessageContact":
            return {"@type": "messageContact", "contact": c["contact"]}
        if kind == "inputMessagePoll":
            t = self.chat(chat_id)["type"]
            if t["@type"] == "chatTypeSecret" or t.get("user_id") and t["user_id"] not in (
                    ME, BOT) or not c.get("is_anonymous") and t.get("is_channel"):
                raise self.error(400, "Polls can't be sent to the chat" if t.get("user_id") else
                                 "Non-anonymous polls can't be sent to channel chats")
            made = world.poll("%d" % (self.next_id >> 20), c["question"]["text"], [o["text"]["text"] for o in c["options"]],
                              several=c.get("allows_multiple_answers", False), mine=not c.get("is_anonymous", True))
            return {"@type": "messagePoll", "poll": made, "description": world.text("")}
        if kind == "inputMessageDice":
            return {"@type": "messageDice", "emoji": c["emoji"], "value": 4}
        if kind == "inputMessageChecklist":
            made = c["checklist"]
            return {"@type": "messageChecklist", "list": {
                "@type": "checklist", "title": made["title"], "can_mark_tasks_as_done": True, "tasks": [
                    {"@type": "checklistTask", "id": t["id"], "text": t["text"]} for t in made["tasks"]]}}
        if kind == "inputMessageStory":
            self.story(c)
            return {"@type": "messageStory", "story_poster_chat_id": c["story_poster_chat_id"],
                    "story_id": c["story_id"], "via_mention": False}
        raise self.error(400, "Not supported by the stand-in: " + kind)

    def new_id(self):
        self.next_id += 1 << 20
        return self.next_id

    def outgoing(self, q, content, **extra):
        """A message on its way: with a number of its own at first, which
        it changes when Telegram has it."""
        chat_id = q["chat_id"]
        self.chat(chat_id)
        new = self.new_id()
        reply = q.get("reply_to") or {}
        if reply.get("message_id"):
            extra["reply_to"] = {"@type": "messageReplyToMessage", "chat_id": reply.get("chat_id") or chat_id,
                                 "message_id": reply["message_id"]}
            if reply.get("quote"):
                extra["reply_to"]["quote"] = {"@type": "textQuote", "text": reply["quote"]["text"], "is_manual": True}
        if reply.get("@type") == "inputMessageReplyToStory":
            self.story(reply)
            extra["reply_to"] = dict(reply, **{"@type": "messageReplyToStory"})
        if q.get("topic_id"):
            extra["topic_id"] = q["topic_id"]
        elif chat_id == USERS:
            extra["topic_id"] = {"@type": "messageTopicForum", "forum_topic_id": world.GENERAL}
        elif chat_id == ME:
            extra["topic_id"] = {"@type": "messageTopicSavedMessages", "saved_messages_topic_id": self.saved_from(extra)}
        plan = (q.get("options") or {}).get("scheduling_state")
        sender = NEWS if chat_id == NEWS else ME
        done = msg(new, chat_id, sender, content, 0, True, is_channel_post=chat_id == NEWS,
                   **extra)
        done["date"] = int(time.time())
        if plan:
            done["scheduling_state"] = plan
            self.scheduled.setdefault(chat_id, []).append(done)
            self.after("updateChatHasScheduledMessages", chat_id=chat_id, has_scheduled_messages=True)
        else:
            self.messages.setdefault(chat_id, []).append(done)
        temporary = dict(copy.deepcopy(done), id=new + 1, sending_state={"@type": "messageSendingStatePending"})
        self.after("updateNewMessage", message=temporary)
        words = (content.get("text") or {}).get("text", "") if content["@type"] == "messageText" else ""
        if "please fail" in words:
            bad = {"@type": "error", "code": 403, "message": "Have no write access to the chat"}
            done["sending_state"] = {"@type": "messageSendingStateFailed", "error": bad}
            self.after("updateMessageSendFailed", message=done, old_message_id=new + 1, error=bad)
            return temporary
        self.after("updateMessageSendSucceeded", message=done, old_message_id=new + 1)
        if not plan:
            if self.place.get(chat_id) is None:
                self.place[chat_id] = "main"
            self.became_last(done, self.after)
        return temporary

    def do_sendMessage(self, q):
        if q["input_message_content"]["@type"] == "inputMessageText" and q["input_message_content"].get("clear_draft"):
            self.chat(q["chat_id"])["draft_message"] = None
        return self.outgoing(q, self.content_of(q["input_message_content"], q["chat_id"]))

    def do_sendMessageAlbum(self, q):
        if not 2 <= len(q["input_message_contents"]) <= 10:
            raise self.error(400, "Wrong number of messages in an album")
        made = [self.outgoing(q, self.content_of(c, q["chat_id"]), media_album_id=str(self.next_id))
                for c in q["input_message_contents"]]
        return {"@type": "messages", "total_count": len(made), "messages": made}

    def do_forwardMessages(self, q):
        if len(q["message_ids"]) > 100:
            raise self.error(400, "Too many messages to forward")
        made = []
        for i in q["message_ids"]:
            m = self.message({"chat_id": q["from_chat_id"], "message_id": i})
            if self.can.get(i, {}).get("can_be_forwarded") is False:
                made.append(None)
                continue
            extra = {} if q["send_copy"] else {"forward_info": {
                "@type": "messageForwardInfo", "date": m["date"],
                "origin": {"@type": "messageOriginUser", "sender_user_id": m["sender_id"].get("user_id", ALICE)}}}
            made.append(self.outgoing(q, m["content"], **extra))
        return {"@type": "messages", "total_count": len(made), "messages": made}

    def do_resendMessages(self, q):
        made = []
        for i in q["message_ids"]:
            m = self.message({"chat_id": q["chat_id"], "message_id": i})
            if not (m.get("sending_state") or {}).get("can_retry"):
                raise self.error(400, "Message can't be re-sent")
            self.do_deleteMessages({"chat_id": q["chat_id"], "message_ids": [i]})
            made.append(self.outgoing(q, m["content"]))
        return {"@type": "messages", "total_count": len(made), "messages": made}

    def do_getChatScheduledMessages(self, q):
        there = list(reversed(self.scheduled.get(q["chat_id"], [])))
        return {"@type": "messages", "total_count": len(there), "messages": there}

    def do_editMessageSchedulingState(self, q):
        there = self.scheduled.get(q["chat_id"], [])
        m = next((m for m in there if m["id"] == q["message_id"]), None)
        if m is None:
            raise self.error(400, "MESSAGE_ID_INVALID")
        if q.get("scheduling_state"):
            m["scheduling_state"] = q["scheduling_state"]
            return
        there.remove(m)
        m = dict(m, id=self.new_id(), scheduling_state=None)
        self.arrived(m)

    def goes_out(self, chat_id, message_id):
        """The time of a scheduled message has come: it is a new one now,
        and the planned one is gone, but when it repeats."""
        there = self.scheduled[chat_id]
        planned = next(m for m in there if m["id"] == message_id)
        self.arrived(dict(copy.deepcopy(planned), id=self.new_id(), date=int(time.time()), scheduling_state=None))
        if not planned["scheduling_state"].get("repeat_period"):
            there.remove(planned)
            self.send("updateDeleteMessages", chat_id=chat_id, message_ids=[message_id], is_permanent=True,
                      from_cache=False)

    def do_editMessageText(self, q):
        m = self.message(q)
        if not m["is_outgoing"] and q["chat_id"] != NEWS:
            raise self.error(400, "MESSAGE_ID_INVALID")
        return self.edited(m, self.content_of(q["input_message_content"], q["chat_id"]))

    def do_editMessageCaption(self, q):
        m = self.message(q)
        above = {"show_caption_above_media": q["show_caption_above_media"]} if m["content"]["@type"] in (
            "messagePhoto", "messageVideo", "messageAnimation") else {}
        return self.edited(m, dict(m["content"], caption=q.get("caption") or world.text(""), **above))

    def edited(self, m, content):
        m["content"], m["edit_date"] = content, int(time.time())
        self.after("updateMessageContent", chat_id=m["chat_id"], message_id=m["id"], new_content=content)
        self.after("updateMessageEdited", chat_id=m["chat_id"], message_id=m["id"], edit_date=m["edit_date"],
                   reply_markup=m.get("reply_markup"))
        return m

    def do_deleteMessages(self, q):
        chat_id, ids = q["chat_id"], q["message_ids"]
        was_last = (self.last(chat_id) or {}).get("id") in ids
        self.messages[chat_id] = [m for m in self.messages.get(chat_id, []) if m["id"] not in ids]
        self.scheduled[chat_id] = [m for m in self.scheduled.get(chat_id, []) if m["id"] not in ids]
        self.after("updateDeleteMessages", chat_id=chat_id, message_ids=ids, is_permanent=True, from_cache=False)
        if was_last:
            self.said[chat_id] = self.told_positions(chat_id)
            self.after("updateChatLastMessage", chat_id=chat_id, last_message=self.last(chat_id),
                       positions=self.said[chat_id])

    def do_deleteChatMessagesBySender(self, q):
        ids = [m["id"] for m in self.messages[q["chat_id"]] if m["sender_id"] == q["sender_id"]]
        self.do_deleteMessages({"chat_id": q["chat_id"], "message_ids": ids})

    def do_reportChat(self, q):
        if not q.get("option_id"):
            return {"@type": "reportChatResultOptionRequired", "title": "What is wrong?", "options": [
                {"@type": "reportOption", "id": "MQ==", "text": "Spam"},
                {"@type": "reportOption", "id": "Mg==", "text": "Something else"}]}
        if q["option_id"] == "Mg==" and not q.get("text"):
            return {"@type": "reportChatResultTextRequired", "option_id": "Mg==", "is_optional": False}
        return {"@type": "reportChatResultOk"}

    # ----- files -----
    def do_downloadFile(self, q):
        folder = self.files_dir or "/tmp"
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "standin-file-%d" % q["file_id"])
        with open(path, "wb") as f:
            f.write(b"stand-in file %d\n" % q["file_id"])
        f = a_file(q["file_id"], os.path.getsize(path), path)
        self.send("updateFile", file=f)
        return f

    # ----- bots -----
    def do_sendBotStartMessage(self, q):
        words = "/start" + (" " + q["parameter"] if q.get("parameter") else "")
        made = self.outgoing(q, plain(words, ("BotCommand", "/start")))
        return made

    def do_getCallbackQueryAnswer(self, q):
        if q["payload"]["@type"] == "callbackQueryPayloadGame":
            return {"@type": "callbackQueryAnswer", "url": "https://quiz.example/" + q["payload"]["game_short_name"]}
        if q["payload"]["@type"] == "callbackQueryPayloadDataWithPassword":
            if q["payload"]["password"] != world.PASSWORD:
                raise self.error(400, "PASSWORD_HASH_INVALID")
            return {"@type": "callbackQueryAnswer", "text": "It is Alice's now."}
        right = q["payload"]["data"] == "cGFyaXM="
        return {"@type": "callbackQueryAnswer", "text": "Right!" if right else "No, that is wrong. Try again.",
                "show_alert": not right}

    def do_getLoginUrlInfo(self, q):
        return {"@type": "loginUrlInfoRequestConfirmation", "url": "https://quiz.example/login",
                "domain": "quiz.example", "bot_user_id": BOT, "request_write_access": False}

    def do_getLoginUrl(self, q):
        return {"@type": "httpUrl", "url": "https://quiz.example/login?id=1&hash=abc"}

    def do_getInlineQueryResults(self, q):
        more = {}
        if q["query"] == "please fail":
            raise self.error(400, "BOT_RESPONSE_TIMEOUT")
        if q["bot_user_id"] == 7:
            names = ("Dancing cat", "Sleeping dog", "Running horse", "Singing bird", "Swimming fish", "Jumping goat")
            names = names[3:] if q["offset"] == "3" else names[:3]
            results = [{"@type": "inlineQueryResultAnimation", "id": "g" + name, "title": name,
                        "animation": world.animation(550 + n, name + ".mp4")} for n, name in enumerate(names)]
            more["next_offset"] = "3" if q["offset"] != "3" else ""
        else:
            if not q["query"]:
                more["button"] = {"@type": "inlineQueryResultsButton", "text": "Make your own quiz", "type": {
                    "@type": "inlineQueryResultsButtonTypeStartBot", "parameter": "new"}}
            results = [{"@type": "inlineQueryResultArticle", "id": "a%d" % n, "title": name, "description": about}
                       for n, (name, about) in enumerate((("Capitals", "Ten questions"), ("Rivers", "Five questions")))
                       if q["query"].lower() in name.lower()]
        return dict({"@type": "inlineQueryResults", "inline_query_id": "99", "results": results}, **more)

    def do_getTopChats(self, q):
        bots = [self.do_createPrivateChat({"user_id": BOT})["id"]] if q["category"][
            "@type"] == "topChatCategoryInlineBots" else []
        return {"@type": "chats", "total_count": len(bots), "chat_ids": bots}

    def do_sendInlineQueryResultMessage(self, q):
        content = {"@type": "messageAnimation", "animation": world.animation(550, "cat.mp4"),
                   "caption": world.text("")} if q["result_id"].startswith("g") else plain("The quiz of capitals")
        return self.outgoing(q, content, via_bot_user_id=7 if q["result_id"].startswith("g") else BOT)

    # ----- topics -----
    def say_topic(self, topic):
        info = topic["info"]
        self.send("updateForumTopicInfo", info=info)
        self.send("updateForumTopic", chat_id=info["chat_id"], forum_topic_id=info["forum_topic_id"],
                  is_pinned=topic.get("is_pinned", False),
                  last_read_inbox_message_id=topic.get("last_read_inbox_message_id", 0),
                  notification_settings=topic["notification_settings"], draft_message=topic.get("draft_message"),
                  **{n: topic.get(n, 0) for n in (
                      "unread_mention_count", "unread_reaction_count", "unread_poll_vote_count")})

    def topic(self, q):
        if q["forum_topic_id"] not in self.topics:
            raise self.error(400, "TOPIC_ID_INVALID")
        return self.topics[q["forum_topic_id"]]

    def topic_now(self, number):
        """A topic with its last message."""
        last = [m for m in self.messages[USERS] if (m.get("topic_id") or {}).get("forum_topic_id") == number]
        return dict(self.topics[number], last_message=last[-1] if last else None,
                    order=str(last[-1]["id"] if last else 1))

    def do_getForumTopic(self, q):
        self.topic(q)
        return self.topic_now(q["forum_topic_id"])

    def do_getForumTopics(self, q):
        """Some topics; the place to go on from is that of the last one,
        and nothing when there are no more."""
        if not 0 < q["limit"] <= 100:
            raise self.error(400, "Invalid limit specified")
        found = [self.topic_now(n) for n, topic in self.topics.items()
                 if q["query"].lower() in topic["info"]["name"].lower()]
        found.sort(key=lambda t: (t.get("is_pinned", False), int(t["order"])), reverse=True)
        after = [n for n, t in enumerate(found) if t["info"]["forum_topic_id"] == q["offset_forum_topic_id"]]
        page = found[after[0] + 1 if after else 0:][:min(q["limit"], TOPICS)]
        last = (page[-1]["last_message"] or {}) if page else {}
        return {"@type": "forumTopics", "total_count": len(found), "topics": page,
                "next_offset_date": last.get("date", 0), "next_offset_message_id": last.get("id", 0),
                "next_offset_forum_topic_id": page[-1]["info"]["forum_topic_id"] if page else 0}

    def do_createForumTopic(self, q):
        number = self.new_id() >> 20
        info = {"@type": "forumTopicInfo", "chat_id": q["chat_id"], "forum_topic_id": number, "name": q["name"],
                "icon": {"@type": "forumTopicIcon", "color": 7322096}, "creation_date": int(time.time()),
                "creator_id": user_id(ME), "is_outgoing": True}
        self.topics[number] = {"@type": "forumTopic", "info": info, "notification_settings": world.notify()}
        self.arrived(msg(number << 20, q["chat_id"], ME, {
            "@type": "messageForumTopicCreated", "name": q["name"], "icon": info["icon"]}, 0, True,
            topic_id={"@type": "messageTopicForum", "forum_topic_id": number}))
        self.send("updateForumTopicInfo", info=info)
        return info

    def do_editForumTopic(self, q):
        self.topic(q)["info"]["name"] = q["name"]
        self.say_topic(self.topic(q))

    def do_toggleForumTopicIsClosed(self, q):
        self.topic(q)["info"]["is_closed"] = q["is_closed"]
        self.say_topic(self.topic(q))

    def do_toggleForumTopicIsPinned(self, q):
        self.topic(q)["is_pinned"] = q["is_pinned"]
        self.say_topic(self.topic(q))

    def do_setForumTopicNotificationSettings(self, q):
        self.topic(q)["notification_settings"] = q["notification_settings"]
        self.say_topic(self.topic(q))

    def do_deleteForumTopic(self, q):
        self.topic(q)
        del self.topics[q["forum_topic_id"]]
        gone = [m["id"] for m in self.messages[USERS]
                if (m.get("topic_id") or {}).get("forum_topic_id") == q["forum_topic_id"]]
        self.do_deleteMessages({"chat_id": USERS, "message_ids": gone})

    # ----- Saved Messages, by where they are from -----
    def saved_from(self, m):
        """The number of the topic that a saved message is in."""
        return ((m.get("forward_info") or {}).get("origin") or {}).get("sender_user_id", ME)

    def saved_in(self, number):
        return [m for m in self.messages.get(ME, []) if m["topic_id"]["saved_messages_topic_id"] == number]

    def tell_saved(self, number, send=None):
        there = self.saved_in(number)
        order = there[-1]["id"] + (number in self.saved_pinned) * (1 << 50) if there else 0
        (send or self.after)("updateSavedMessagesTopic", topic={
            "@type": "savedMessagesTopic", "id": number, "is_pinned": number in self.saved_pinned,
            "type": {"@type": "savedMessagesTopicTypeMyNotes"} if number == ME else
            {"@type": "savedMessagesTopicTypeSavedFromChat", "chat_id": number},
            "order": str(order), "last_message": there[-1] if there else None})

    def do_loadSavedMessagesTopics(self, q):
        if self.saved_told:
            raise self.error(404, "Not Found")
        self.saved_told = True
        for number in {m["topic_id"]["saved_messages_topic_id"] for m in self.messages.get(ME, [])}:
            self.tell_saved(number, self.send)

    def do_getSavedMessagesTopicHistory(self, q):
        return self.history(q, self.saved_in(q["saved_messages_topic_id"]))

    def do_toggleSavedMessagesTopicIsPinned(self, q):
        (self.saved_pinned.add if q["is_pinned"] else self.saved_pinned.discard)(q["saved_messages_topic_id"])
        self.tell_saved(q["saved_messages_topic_id"])

    def do_deleteSavedMessagesTopicHistory(self, q):
        number = q["saved_messages_topic_id"]
        self.do_deleteMessages({"chat_id": ME, "message_ids": [m["id"] for m in self.saved_in(number)]})
        self.tell_saved(number)

    # ----- links -----
    def do_getInternalLinkType(self, q):
        link = q["link"].split("://", 1)[-1]
        name = link.partition("t.me/")[2].strip("/")
        if link.startswith("resolve?domain="):
            name = link.split("=", 1)[1].replace("&", "?", 1)
        for word in ("videochat", "voicechat", "livestream"):
            group, there, invite = name.partition("?" + word)
            if there:
                return {"@type": "internalLinkTypeVideoChat", "chat_username": group,
                        "invite_hash": invite.lstrip("="), "is_live_stream": word == "livestream"}
        if link.startswith("resolve?phone="):
            return {"@type": "internalLinkTypeUserPhoneNumber", "phone_number": link.split("=", 1)[1]}
        if link.startswith("msg?text="):
            return {"@type": "internalLinkTypeMessageDraft", "text": world.text(link.split("=", 1)[1])}
        own = {"settings": "Settings", "contacts": "ContactsPage", "saved": "SavedMessages", "new": "NewPrivateChat",
               "premium_offer": "PremiumFeaturesPage", "boost": "ChatBoost"}.get(link.split("?")[0])
        if own:
            return dict({"@type": "internalLinkType" + own}, **(
                {"url": "https://t.me/sonanews?boost"} if own == "ChatBoost" else {}))
        if name.startswith("+"):
            return {"@type": "internalLinkTypeChatInvite", "invite_link": q["link"]}
        if name.startswith("contact/"):
            return {"@type": "internalLinkTypeUserToken", "token": name.split("/")[1], "unpaid_messages_token": ""}
        if name.startswith("addlist/"):
            return {"@type": "internalLinkTypeChatFolderInvite", "invite_link": q["link"]}
        if name.startswith("addstickers/"):
            return {"@type": "internalLinkTypeStickerSet", "sticker_set_name": name.split("/")[1]}
        if name.startswith("proxy?"):
            fields = dict(p.split("=") for p in name.split("?")[1].split("&"))
            return {"@type": "internalLinkTypeProxy", "proxy": {
                "@type": "proxy", "server": fields["server"], "port": int(fields["port"]),
                "type": {"@type": "proxyTypeMtproto", "secret": fields["secret"]}}}
        if "/s/" in name:
            poster, _, number = name.partition("/s/")
            return {"@type": "internalLinkTypeStory", "story_poster_username": poster, "story_id": int(number)}
        if "/" in name:
            return {"@type": "internalLinkTypeMessage", "url": q["link"]}
        if "?start=" in name:
            bot, _, start = name.partition("?start=")
            return {"@type": "internalLinkTypeBotStart", "bot_username": bot, "start_parameter": start,
                    "autostart": bot in self.started}
        if name:
            return {"@type": "internalLinkTypePublicChat", "chat_username": name, "draft_text": "",
                    "open_profile": False}
        raise self.error(404, "Not Found")

    def do_getMessageLinkInfo(self, q):
        name, _, number = q["url"].split("t.me/")[1].partition("/")
        chat_id = {"sonanews": NEWS, "sonausers": USERS}.get(name, 0)
        if chat_id:
            self.tell_chat(chat_id)
        return {"@type": "messageLinkInfo", "is_public": True, "chat_id": chat_id,
                "message": self.find(chat_id, M(int(number)))}

    def do_searchHashtags(self, q):
        return {"@type": "hashtags", "hashtags": [h for h in ("reading", "radio") if h.startswith(q["prefix"])]}

    # ----- stickers and GIFs -----
    def do_getStickerSet(self, q):
        if str(q["set_id"]) not in self.sticker_sets:
            raise self.error(400, "STICKERSET_INVALID")
        return self.sticker_sets[str(q["set_id"])]

    def do_searchStickerSet(self, q):
        for s in self.sticker_sets.values():
            if s["name"] == q["name"]:
                return s
        raise self.error(400, "STICKERSET_INVALID")

    def set_infos(self, installed):
        infos = [dict({k: v for k, v in s.items() if k not in ("stickers", "emojis")},
                      **{"@type": "stickerSetInfo", "size": len(s["stickers"])})
                 for s in self.sticker_sets.values() if s["is_installed"] == installed]
        return {"total_count": len(infos), "sets": infos}

    def do_getInstalledStickerSets(self, q):
        return dict({"@type": "stickerSets"}, **self.set_infos(True))

    def do_getTrendingStickerSets(self, q):
        return dict({"@type": "trendingStickerSets"}, **self.set_infos(False))

    def do_changeStickerSet(self, q):
        self.do_getStickerSet(q)["is_installed"] = q["is_installed"]

    def do_getRecentStickers(self, q):
        return {"@type": "stickers", "stickers": self.recent_stickers}

    def do_getFavoriteStickers(self, q):
        return {"@type": "stickers", "stickers": self.favorite_stickers}

    def do_clearRecentStickers(self, q):
        self.recent_stickers = []

    def do_addFavoriteSticker(self, q):
        self.favorite_stickers.insert(0, world.sticker(546, "\U0001F602"))

    def do_getSavedAnimations(self, q):
        return {"@type": "animations", "animations": self.gifs}

    def do_addSavedAnimation(self, q):
        self.gifs.insert(0, world.animation(547, "dance.mp4"))


__all__ = ["Messages", "chat_sender"]
