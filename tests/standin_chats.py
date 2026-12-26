"""The stand-in's chats: the list of them, folders, the archive, what is
found by a search, and what can be done with a chat (standin_td.py)."""

import copy
import json
import time

import standin_world as world
from standin_world import ALICE, BOB, CLUB, DAVE, ME, NOW

MAIN, ARCHIVE = "main", "archive"
PAGE = 20           # at most this many found messages at a time


def list_of(key):
    if isinstance(key, int):
        return {"@type": "chatListFolder", "chat_folder_id": key}
    return {"@type": "chatListArchive" if key == ARCHIVE else "chatListMain"}


def key_of(chat_list):
    kind = (chat_list or {}).get("@type", "")
    return ARCHIVE if kind == "chatListArchive" else chat_list["chat_folder_id"] if kind == "chatListFolder" else MAIN


class Chats:
    def start_chats(self):
        self.chats = world.chats()
        self.messages = world.messages()
        self.folders = world.folders()
        self.place = {c: MAIN for c in self.chats}
        self.place[DAVE] = ARCHIVE
        self.pins = {MAIN: [CLUB], ARCHIVE: []}
        self.loaded = set()
        self.known = set()      # the chats the program was told of
        self.said = {}          # chat: its positions as last told
        self.said_lists = {}    # and the lists that it is in
        self.opened = set()     # the chats that are open
        self.cleared = {}       # chat: the last message before it was emptied
        self.secret_chats = {}  # number: its state
        self.folder_links = {}  # folder: the links to it
        self.main_place = 0     # where "All chats" stands among the folders
        self.basic_groups = world.basic_groups()
        self.supergroups = world.supergroups()

    def other_chats(self):
        """Those of another account of yours: Alice, whose messages have the
        same numbers there, but say something else, and Bob."""
        self.place = {ALICE: MAIN, BOB: MAIN}
        self.pins, self.folders = {MAIN: [], ARCHIVE: []}, {}
        self.messages = {
            ALICE: [world.msg(world.M(12), ALICE, ALICE, world.plain("Is the report ready?"), 30),
                    world.msg(world.M(13), ALICE, ME, world.plain("Nearly."), 20, True),
                    world.msg(world.M(14), ALICE, ALICE, world.plain("Send it to me, please"), 10)],
            BOB: [world.msg(world.M(20), BOB, BOB, world.plain("Lunch at one?"), 200)]}
        self.chats[ALICE].update(unread_count=1, last_read_inbox_message_id=world.M(13))
        self.chats[BOB].update(unread_count=0, last_read_inbox_message_id=world.M(20),
                               notification_settings=world.notify())

    def ready_chats(self):
        self.after("updateChatFolders", chat_folders=self.folder_infos(), main_chat_list_position=self.main_place)
        for g in self.basic_groups.values():
            self.after("updateBasicGroup", basic_group=g)
        for g in self.supergroups.values():
            self.after("updateSupergroup", supergroup=g)
        for topic in self.topics.values():
            self.after("updateForumTopicInfo", info=topic["info"])

    # ----- where a chat stands -----
    def last(self, chat_id):
        return (self.messages.get(chat_id) or [None])[-1]

    def in_folder(self, number, chat_id):
        f = self.folders[number]
        c = self.chats[chat_id]
        kind = c["type"]["@type"]
        if chat_id in f.get("excluded_chat_ids", []):
            return False
        channel = c["type"].get("is_channel")
        return (chat_id in f.get("included_chat_ids", []) + f.get("pinned_chat_ids", [])
                or bool(f.get("include_channels") and channel)
                or bool(f.get("include_groups") and "roup" in kind and not channel))

    def told_positions(self, chat_id):
        """Where it stands, in the lists that were loaded: of the others
        TDLib says nothing."""
        return [p for p in self.positions(chat_id) if key_of(p["list"]) in self.loaded]

    def lists(self, chat_id):
        """The lists that a chat is in, loaded or not."""
        place = self.place.get(chat_id)
        if place is None:
            return []
        return [list_of(place)] + [list_of(n) for n in self.folders if self.in_folder(n, chat_id)]

    def positions(self, chat_id):
        place = self.place.get(chat_id)
        last = self.last(chat_id) or self.cleared.get(chat_id)
        if place is None or last is None:
            return []
        # As in the real TDLib: by the time, then by the number of the message.
        order = (last["date"] << 32) + ((last.get("id") or 0) >> 20)
        out = []
        for key in [place] + [n for n in self.folders if self.in_folder(n, chat_id)]:
            pinned = chat_id in self.pins.get(key, []) if not isinstance(key, int) else \
                chat_id in self.folders[key].get("pinned_chat_ids", [])
            out.append({"@type": "chatPosition", "list": list_of(key), "is_pinned": pinned,
                        "order": str(order + (1 << 62 if pinned else 0))})
        return out

    def move(self, chat_id):
        """Says where a chat stands now, when that changed."""
        new = self.told_positions(chat_id)
        old = self.said.get(chat_id, [])
        self.said[chat_id] = new
        if chat_id not in self.known:
            return
        now, before = self.lists(chat_id), self.said_lists.get(chat_id, [])
        self.said_lists[chat_id] = now
        for one in now:
            if one not in before:
                self.send("updateChatAddedToList", chat_id=chat_id, chat_list=one)
        for one in before:
            if one not in now:
                self.send("updateChatRemovedFromList", chat_id=chat_id, chat_list=one)
        for p in new:
            if p not in old:
                self.send("updateChatPosition", chat_id=chat_id, position=p)
        for p in old:
            if p["list"] not in [n["list"] for n in new]:
                self.send("updateChatPosition", chat_id=chat_id, position=dict(p, order="0", is_pinned=False))
        self.count_unread()

    def chat_object(self, chat_id):
        c = copy.deepcopy(self.chats[chat_id])
        c["last_message"] = self.last(chat_id)
        c["chat_lists"] = self.lists(chat_id)
        return c

    def tell_chat(self, chat_id):
        if chat_id not in self.known:
            self.known.add(chat_id)
            self.send("updateNewChat", chat=self.chat_object(chat_id))
            self.said[chat_id] = []
            self.said_lists[chat_id] = self.lists(chat_id)

    def count_unread(self):
        for key in [MAIN, ARCHIVE] + list(self.folders):
            if key in self.loaded or key == MAIN:
                there = [c for c in self.chats if any(key_of(p["list"]) == key for p in self.positions(c))]
                unread = [c for c in there if self.chats[c].get("unread_count") or self.chats[c].get("is_marked_as_unread")]
                self.after("updateUnreadChatCount", chat_list=list_of(key), total_count=len(there),
                           unread_count=len(unread))

    def find(self, chat_id, message_id):
        return next((m for m in self.messages.get(chat_id, []) if m["id"] == message_id), None)

    def chat(self, chat_id):
        if chat_id not in self.chats:
            raise self.error(400, "Chat not found")
        return self.chats[chat_id]

    def do_loadChats(self, q):
        key = key_of(q.get("chat_list"))
        if key in self.loaded:
            raise self.error(404, "Not Found")
        self.loaded.add(key)
        for chat_id in self.chats:
            if any(key_of(p["list"]) == key for p in self.positions(chat_id)):
                self.tell_chat(chat_id)
                self.move(chat_id)

    def do_getChat(self, q):
        self.chat(q["chat_id"])
        self.tell_chat(q["chat_id"])
        return self.chat_object(q["chat_id"])

    def do_openChat(self, q):
        self.chat(q["chat_id"])
        if q["chat_id"] in self.opened:
            self.problem("a chat is opened that is open")
        self.opened.add(q["chat_id"])

    def do_closeChat(self, q):
        self.chat(q["chat_id"])
        if q["chat_id"] not in self.opened:
            self.problem("a chat is closed that is not open")
        self.opened.discard(q["chat_id"])

    def do_createPrivateChat(self, q):
        uid = q["user_id"]
        if uid not in self.users:
            raise self.error(400, "User not found")
        if uid not in self.chats:
            u = self.users[uid]
            name = " ".join(x for x in (u["first_name"], u.get("last_name")) if x)
            self.chats[uid] = world.a_chat(uid, name, {"@type": "chatTypePrivate", "user_id": uid},
                                           can_be_deleted_for_all_users=uid != ME)
            self.place[uid] = MAIN
            self.messages[uid] = []
        self.tell_chat(uid)
        return self.chat_object(uid)

    # ----- what is done with a chat -----
    def change(self, chat_id, update, **fields):
        self.chat(chat_id).update(fields)
        self.send(update, chat_id=chat_id, **fields)

    def do_toggleChatIsPinned(self, q):
        key = key_of(q["chat_list"])
        pins = self.pins.setdefault(key, []) if not isinstance(key, int) else \
            self.folders[key].setdefault("pinned_chat_ids", [])
        if q["is_pinned"] and q["chat_id"] not in pins:
            if len(pins) >= 5:
                raise self.error(400, "PINNED_DIALOGS_TOO_MUCH")
            pins.append(q["chat_id"])
        elif not q["is_pinned"] and q["chat_id"] in pins:
            pins.remove(q["chat_id"])
        self.move(q["chat_id"])

    def do_addChatToList(self, q):
        key = key_of(q["chat_list"])
        if isinstance(key, int):
            self.folders[key].setdefault("included_chat_ids", []).append(q["chat_id"])
        else:
            self.place[q["chat_id"]] = key
            for pins in self.pins.values():
                if q["chat_id"] in pins:
                    pins.remove(q["chat_id"])
        self.move(q["chat_id"])

    def do_setChatNotificationSettings(self, q):
        self.change(q["chat_id"], "updateChatNotificationSettings", notification_settings=q["notification_settings"])

    def do_toggleChatIsMarkedAsUnread(self, q):
        self.change(q["chat_id"], "updateChatIsMarkedAsUnread", is_marked_as_unread=q["is_marked_as_unread"])
        self.count_unread()

    def do_readChatList(self, q):
        key = key_of(q["chat_list"])
        for chat_id, c in self.chats.items():
            if any(key_of(p["list"]) == key for p in self.positions(chat_id)) and self.last(chat_id):
                self.read(chat_id, self.last(chat_id)["id"])
                if c.get("is_marked_as_unread"):
                    self.change(chat_id, "updateChatIsMarkedAsUnread", is_marked_as_unread=False)

    def do_readAllChatMentions(self, q):
        for m in self.messages[q["chat_id"]]:
            m["contains_unread_mention"] = False
        self.change(q["chat_id"], "updateChatUnreadMentionCount", unread_mention_count=0)

    def do_readAllChatReactions(self, q):
        for m in self.messages[q["chat_id"]]:
            m["unread_reactions"] = []
        self.change(q["chat_id"], "updateChatUnreadReactionCount", unread_reaction_count=0)

    def do_readAllChatPollVotes(self, q):
        for m in self.messages[q["chat_id"]]:
            m["contains_unread_poll_votes"] = False
        self.change(q["chat_id"], "updateChatUnreadPollVoteCount", unread_poll_vote_count=0)

    def read(self, chat_id, message_id):
        c = self.chat(chat_id)
        if message_id <= c["last_read_inbox_message_id"]:
            return
        c["last_read_inbox_message_id"] = message_id
        c["unread_count"] = len([m for m in self.messages[chat_id] if m["id"] > message_id and not m.get("is_outgoing")])
        self.send("updateChatReadInbox", chat_id=chat_id, last_read_inbox_message_id=message_id,
                  unread_count=c["unread_count"])
        self.count_unread()

    def do_setMessageSenderBlockList(self, q):
        sender = q["sender_id"]
        chat_id = sender.get("user_id") or sender.get("chat_id")
        if q.get("block_list"):
            self.blocked.append(sender)
        else:
            self.blocked = [s for s in self.blocked if s != sender]
        if chat_id in self.chats:
            c = self.chats[chat_id]
            c["block_list"] = q.get("block_list")
            self.send("updateChatBlockList", chat_id=chat_id, block_list=q.get("block_list"))

    def secret_state(self, chat_id):
        """The state of a secret chat; empty for all others."""
        return self.secret_chats.get(self.chat(chat_id)["type"].get("secret_chat_id"), "")

    def do_deleteChatHistory(self, q):
        if self.secret_state(q["chat_id"]) not in ("", "secretChatStateClosed") and not q["revoke"]:
            raise self.error(400, "Can't delete history of a secret chat only for self")
        self.empty(q)

    def empty(self, q):
        chat_id = q["chat_id"]
        gone = [m["id"] for m in self.messages.get(chat_id, [])]
        self.cleared[chat_id] = self.last(chat_id)      # the empty chat keeps its place
        self.messages[chat_id] = []
        self.send("updateDeleteMessages", chat_id=chat_id, message_ids=gone, is_permanent=True, from_cache=False)
        self.chat(chat_id)["unread_count"] = 0
        if q["remove_from_chat_list"]:
            self.place[chat_id] = None
        self.send("updateChatLastMessage", chat_id=chat_id, last_message=None, positions=self.told_positions(chat_id))
        self.move(chat_id)

    def do_deleteChat(self, q):
        number = self.chat(q["chat_id"])["type"].get("secret_chat_id")
        if number:
            if self.secret_state(q["chat_id"]) == "secretChatStateClosed":
                raise self.error(400, "Secret chat is already closed")
            self.say_secret(number, "secretChatStateClosed")
            self.empty(dict(q, remove_from_chat_list=True))
            return
        self.place[q["chat_id"]] = None
        self.move(q["chat_id"])

    def do_leaveChat(self, q):
        self.set_status(q["chat_id"], {"@type": "chatMemberStatusLeft"})
        if self.chat(q["chat_id"])["type"]["@type"] == "chatTypeSupergroup":
            self.place[q["chat_id"]] = None
            self.move(q["chat_id"])

    def set_status(self, chat_id, status):
        """What you are in a group or channel."""
        t = self.chat(chat_id)["type"]
        if "supergroup_id" in t:
            g = self.supergroups[t["supergroup_id"]]
            g["status"] = status
            if status == world.MEMBER:
                g["date"] = int(time.time())        # when you joined
            self.send("updateSupergroup", supergroup=g)
        else:
            g = self.basic_groups[t["basic_group_id"]]
            g["status"] = status
            self.send("updateBasicGroup", basic_group=g)

    def do_joinChat(self, q):
        if self.supergroups.get(self.chat(q["chat_id"])["type"].get("supergroup_id"), {}).get("join_by_request"):
            return {"@type": "chatJoinResultRequestSent"}
        self.set_status(q["chat_id"], world.MEMBER)
        self.place[q["chat_id"]] = MAIN
        self.move(q["chat_id"])
        return {"@type": "chatJoinResultSuccess", "chat_id": q["chat_id"]}

    def do_setChatDraftMessage(self, q):
        draft = q.get("draft_message")
        if draft is not None:
            draft = dict(draft, date=NOW)
        if q.get("topic_id"):
            topic = self.topics.get(q["topic_id"].get("forum_topic_id"))
            if topic is not None:
                topic["draft_message"] = draft
                self.say_topic(topic)
            elif q["topic_id"].get("message_thread_id"):
                # Kept, and told only by getMessageThread.
                self.thread_drafts[q["chat_id"], q["topic_id"]["message_thread_id"]] = draft
            return
        self.chat(q["chat_id"])["draft_message"] = draft
        self.send("updateChatDraftMessage", chat_id=q["chat_id"], draft_message=draft,
                  positions=self.told_positions(q["chat_id"]))

    def do_removeChatActionBar(self, q):
        self.change(q["chat_id"], "updateChatActionBar", action_bar=None)

    # ----- folders -----
    def folder_infos(self):
        return [self.folder_info(n) for n in self.folders]

    def folder_info(self, number):
        f = self.folders[number]
        return {"@type": "chatFolderInfo", "id": number, "name": f["name"],
                "icon": f.get("icon") or {"@type": "chatFolderIcon", "name": "Custom"},
                "is_shareable": f.get("is_shareable", False)}

    def folders_changed(self):
        self.send("updateChatFolders", chat_folders=self.folder_infos(), main_chat_list_position=self.main_place)
        for chat_id in self.chats:
            self.move(chat_id)

    def do_getChatFolder(self, q):
        if q["chat_folder_id"] not in self.folders:
            raise self.error(400, "Chat folder not found")
        return self.folders[q["chat_folder_id"]]

    def do_createChatFolder(self, q):
        number = max(self.folders, default=0) + 1
        return self.keep_folder(number, q["folder"])

    def do_editChatFolder(self, q):
        self.do_getChatFolder(q)
        return self.keep_folder(q["chat_folder_id"], q["folder"])

    def keep_folder(self, number, folder):
        if not any(folder.get(k) for k in folder if k.startswith("include") or k == "pinned_chat_ids"):
            raise self.error(400, "FILTER_INCLUDE_EMPTY")
        self.folders[number] = dict(folder, is_shareable=True)
        self.folders_changed()
        return self.folder_info(number)

    def do_deleteChatFolder(self, q):
        self.do_getChatFolder(q)
        for chat_id in q.get("leave_chat_ids") or []:
            self.do_leaveChat({"chat_id": chat_id})
        del self.folders[q["chat_folder_id"]]
        self.folders_changed()

    def do_reorderChatFolders(self, q):
        """Without Telegram Premium "All chats" stays the first one."""
        if not 0 <= q["main_chat_list_position"] <= len(self.folders):
            raise self.error(400, "Invalid main chat list position specified")
        self.main_place = q["main_chat_list_position"] if self.premium else 0
        self.folders = {n: self.folders[n] for n in q["chat_folder_ids"]}
        self.folders_changed()

    def do_getRecommendedChatFolders(self, q):
        return {"@type": "recommendedChatFolders", "chat_folders": [{
            "@type": "recommendedChatFolder", "description": "Messages you have not read", "folder": {
                "@type": "chatFolder", "name": {"@type": "chatFolderName", "text": world.text("Unread")},
                "exclude_read": True, "include_contacts": True, "include_groups": True}}]}

    def do_getChatsForChatFolderInviteLink(self, q):
        return {"@type": "chats", "total_count": 1, "chat_ids": [world.NEWS]}

    def do_getChatFolderInviteLinks(self, q):
        self.do_getChatFolder(q)
        return {"@type": "chatFolderInviteLinks", "invite_links": self.folder_links.get(q["chat_folder_id"], [])}

    def do_createChatFolderInviteLink(self, q):
        there = self.folder_links.setdefault(q["chat_folder_id"], [])
        there.append({"@type": "chatFolderInviteLink", "invite_link": "https://t.me/addlist/Folder%d" % (len(there) + 1),
                      "name": q["name"], "chat_ids": q["chat_ids"]})
        return there[-1]

    def do_deleteChatFolderInviteLink(self, q):
        there = self.folder_links.get(q["chat_folder_id"], [])
        self.folder_links[q["chat_folder_id"]] = [x for x in there if x["invite_link"] != q["invite_link"]]

    def do_checkChatFolderInviteLink(self, q):
        return {"@type": "chatFolderInviteLinkInfo", "missing_chat_ids": [world.TALK], "added_chat_ids": [],
                "chat_folder_info": {"@type": "chatFolderInfo", "id": 0, "name": {
                    "@type": "chatFolderName", "text": world.text("Reading")},
                    "icon": {"@type": "chatFolderIcon", "name": "Custom"}}}

    # ----- searching -----
    def do_searchChatsOnServer(self, q):
        found = [i for i, c in self.chats.items() if self.place.get(i) and q["query"].lower() in c["title"].lower()]
        return self.some_chats(found)

    def some_chats(self, ids):
        for chat_id in ids:
            self.tell_chat(chat_id)
        return {"@type": "chats", "total_count": len(ids), "chat_ids": ids}

    def do_searchPublicChats(self, q):
        words = q["query"].lower()
        found = [u for u in (8,) if words in (self.users[u]["first_name"] + self.users[u]["last_name"]).lower()
                 or words in self.users[u]["usernames"]["active_usernames"][0]]
        for u in found:
            self.do_createPrivateChat({"user_id": u})
        return self.some_chats(found)

    def do_searchPublicChat(self, q):
        for u in self.users.values():
            if q["username"] in (u.get("usernames") or {}).get("active_usernames", []):
                return self.do_createPrivateChat({"user_id": u["id"]})
        for chat_id, c in self.chats.items():
            g = self.supergroups.get(c["type"].get("supergroup_id")) or {}
            if q["username"] in (g.get("usernames") or {}).get("active_usernames", []):
                self.tell_chat(chat_id)
                return self.chat_object(chat_id)
        raise self.error(400, "USERNAME_NOT_OCCUPIED")

    def do_searchSecretMessages(self, q):
        there = [m for m in reversed(self.messages.get(q["chat_id"], [])) if self.matches(m, q.get("filter"), q["query"])]
        start = int(q["offset"] or 0)
        page = there[start:start + min(q["limit"], PAGE)]
        return {"@type": "foundMessages", "total_count": len(there), "messages": page,
                "next_offset": str(start + len(page)) if start + len(page) < len(there) else ""}

    def do_searchChatMessages(self, q):
        if self.chat(q["chat_id"])["type"]["@type"] == "chatTypeSecret" and q.get("query"):
            raise self.error(500, "Message search is not supported in secret chats")
        start = q.get("from_message_id") or (1 << 62)
        every = [m for m in reversed(self.messages.get(q["chat_id"], []))
                 if self.matches(m, q.get("filter"), q.get("query"))
                 and (not q.get("topic_id") or m.get("topic_id") == q["topic_id"])]
        found = [m for m in every if m["id"] < start]
        page = found[:min(q["limit"], PAGE)]
        return {"@type": "foundChatMessages", "total_count": len(every), "messages": page,
                "next_from_message_id": page[-1]["id"] if len(found) > len(page) else 0}

    def do_getChatMessageCount(self, q):
        self.chat(q["chat_id"])
        if (q.get("filter") or {}).get("@type", "searchMessagesFilterEmpty") == "searchMessagesFilterEmpty":
            raise self.error(400, "Unsupported filter")
        return {"@type": "count", "count": len([m for m in self.messages.get(q["chat_id"], [])
                                                if self.matches(m, q["filter"], "")])}

    def do_searchMessages(self, q):
        if (q.get("filter") or {}).get("@type") in (
                "searchMessagesFilterMention", "searchMessagesFilterPinned", "searchMessagesFilterUnreadMention",
                "searchMessagesFilterFailedToSend"):
            raise self.error(400, "Filter is not supported")
        every = sorted((m for ms in self.messages.values() for m in ms
                        if self.matches(m, q.get("filter"), q.get("query"))),
                       key=lambda m: (m["date"], m["chat_id"], m["id"]), reverse=True)
        start = int(q.get("offset") or 0)
        page = every[start:start + min(q["limit"], PAGE)]
        for m in page:
            self.tell_chat(m["chat_id"])
        return {"@type": "foundMessages", "total_count": len(every), "messages": page,
                "next_offset": str(start + len(page)) if start + len(page) < len(every) else ""}

    def matches(self, m, a_filter, query):
        """Whether a message is found by a search filter and words."""
        words = (query or "").lower()
        if words and words not in json.dumps(m.get("content"), ensure_ascii=False).lower():
            return False
        f = (a_filter or {}).get("@type", "searchMessagesFilterEmpty")
        content = m.get("content") or {}
        by_content = {
            "searchMessagesFilterPhoto": ("messagePhoto",),
            "searchMessagesFilterVideo": ("messageVideo",),
            "searchMessagesFilterPhotoAndVideo": ("messagePhoto", "messageVideo"),
            "searchMessagesFilterDocument": ("messageDocument",),
            "searchMessagesFilterAudio": ("messageAudio",),
            "searchMessagesFilterVoiceNote": ("messageVoiceNote",),
            "searchMessagesFilterVideoNote": ("messageVideoNote",),
            "searchMessagesFilterVoiceAndVideoNote": ("messageVoiceNote", "messageVideoNote"),
            "searchMessagesFilterAnimation": ("messageAnimation",),
            "searchMessagesFilterPoll": ("messagePoll",),
            "searchMessagesFilterChatPhoto": ("messageChatChangePhoto",),
        }
        if f in by_content:
            return content.get("@type", "") in by_content[f]
        if f == "searchMessagesFilterUrl":
            return any((e.get("type") or {}).get("@type") in ("textEntityTypeUrl", "textEntityTypeTextUrl")
                       for part in (content.get("text"), content.get("caption")) if isinstance(part, dict)
                       for e in part.get("entities") or [])
        if f == "searchMessagesFilterMention":
            return "@sam" in json.dumps(content).lower()
        if f == "searchMessagesFilterUnreadMention":
            return bool(m.get("contains_unread_mention"))
        if f == "searchMessagesFilterUnreadReaction":
            return bool(m.get("unread_reactions"))
        if f == "searchMessagesFilterUnreadPollVote":
            return bool(m.get("contains_unread_poll_votes"))
        if f == "searchMessagesFilterPinned":
            return bool(m.get("is_pinned"))
        return f == "searchMessagesFilterEmpty"
