"""The stand-in's people and groups: who somebody is, contacts, new
chats, members, and running a group (standin_td.py)."""

import time

import standin_world as world
from standin_world import (ALICE, BOB, CAROL, CLUB, DAVE, MEMBER, NEWS, OWNER, TALK, USERS, member, msg, plain, user_id)

MEMBER_PAGE = 25        # at most this many members at a time


def invite(link, name="", primary=False, **more):
    return dict({"@type": "chatInviteLink", "invite_link": link, "name": name, "creator_user_id": world.ME,
                 "date": world.NOW - world.DAY, "is_primary": primary}, **more)


class People:
    def start_people(self):
        self.members = world.group_members()
        self.about = {CLUB: "We read a book a month.", NEWS: "News about Sona Linux.", TALK: "Talk about the news.",
                      USERS: "Help each other with Sona."}
        self.slow = {}
        self.linked = {NEWS: TALK, TALK: NEWS}
        self.hides_old = set()  # the groups whose new members don't see the old messages
        self.for_comments = [USERS]
        self.links = {USERS: [invite("https://t.me/+SonaUsers", primary=True, member_count=2),
                              invite("https://t.me/+Second", "For the club", member_limit=10, member_count=1)],
                      NEWS: [invite("https://t.me/+SonaNews", primary=True)]}
        self.revoked = {}
        self.events = []        # what happened in a group, when a test says it
        self.bots = {}          # group: its bots with their commands, when a test says it
        self.requests = {USERS: [{"@type": "chatJoinRequest", "user_id": 8, "date": world.NOW - 3600,
                                  "bio": "I like Sona"}]}
        self.banned = {USERS: [member(DAVE, {"@type": "chatMemberStatusBanned"})]}

    # ----- who somebody is -----
    def do_getUser(self, q):
        if q["user_id"] not in self.users:
            raise self.error(404, "User not found")
        return self.users[q["user_id"]]

    def do_getUserFullInfo(self, q):
        uid = q["user_id"]
        self.do_getUser(q)
        full = {"@type": "userFullInfo", "can_be_called": uid != world.BOT, "supports_video_calls": uid != world.BOT, "gift_settings": {
            "@type": "giftSettings", "accepted_gift_types": {"@type": "acceptedGiftTypes"}},
            "group_in_common_count": len(self.shared_groups(uid)) if uid != world.ME else 0,
            "bio": world.text({ALICE: "Reads a lot. Loves long novels.", world.ME: self.bio}.get(uid, "")),
            "has_posted_to_profile_stories": self.keeps_stories(uid)}
        if uid == ALICE:
            full["birthdate"] = {"@type": "birthdate", "day": 3, "month": 5}
        if uid == world.ME and self.birthdate:
            full["birthdate"] = self.birthdate
        if uid == world.BOT:
            full["bot_info"] = {"@type": "botInfo", "short_description": "Asks questions",
                                "description": "A quiz for everybody.", "commands": [
                                    {"@type": "botCommand", "command": "quiz", "description": "A new question"},
                                    {"@type": "botCommand", "command": "stop", "description": "The end"}]}
        return full

    def do_getSupergroup(self, q):
        if q["supergroup_id"] not in self.supergroups:
            raise self.error(400, "Supergroup not found")
        return self.supergroups[q["supergroup_id"]]

    def supergroup_chat(self, number):
        self.do_getSupergroup({"supergroup_id": number})
        return next(i for i, c in self.chats.items() if c["type"].get("supergroup_id") == number)

    def do_getSupergroupFullInfo(self, q):
        chat_id = self.supergroup_chat(q["supergroup_id"])
        first = next((x for x in self.links.get(chat_id, []) if x["is_primary"]), None)
        g = self.supergroups[q["supergroup_id"]]
        if g["status"] == OWNER:
            # Known from now on, and told only to those who ask.
            self.chats[chat_id]["can_be_deleted_for_all_users"] = True
        return {"@type": "supergroupFullInfo", "description": self.about.get(chat_id, ""),
                "member_count": g["member_count"], "administrator_count": 2, "can_get_members": True,
                "linked_chat_id": self.linked.get(chat_id, 0), "slow_mode_delay": self.slow.get(chat_id, 0),
                "invite_link": first if g["status"] == OWNER else None, "can_get_statistics": chat_id == NEWS,
                "is_all_history_available": chat_id not in self.hides_old,
                "has_pinned_stories": self.keeps_stories(chat_id)}

    def do_getBasicGroupFullInfo(self, q):
        chat_id = -q["basic_group_id"]
        if chat_id not in self.members:
            raise self.error(400, "Group not found")
        owner = next((m["member_id"]["user_id"] for m in self.members[chat_id]
                      if m["status"]["@type"] == "chatMemberStatusCreator"), 0)
        return {"@type": "basicGroupFullInfo", "description": self.about.get(chat_id, ""), "creator_user_id": owner,
                "bot_commands": self.bots.get(chat_id, []),
                "invite_link": invite("https://t.me/+BookClub123", primary=True), "members": self.members[chat_id]}

    # ----- members -----
    def tell_members(self, found):
        for m in found:
            uid = m["member_id"]["user_id"]
            if uid not in self.users:
                self.users[uid] = world.reader(uid)
                self.send("updateUser", user=self.users[uid])

    def some_members(self, chat_id, a_filter):
        kind = (a_filter or {}).get("@type", "")
        there = self.members.get(chat_id, [])
        if kind.endswith("Administrators"):
            return [m for m in there if m["status"]["@type"] in ("chatMemberStatusCreator",
                                                                 "chatMemberStatusAdministrator")]
        if kind.endswith("Banned"):
            return self.banned.get(chat_id, [])
        if kind.endswith("Restricted"):
            return [m for m in there if m["status"]["@type"] == "chatMemberStatusRestricted"]
        return there

    def do_getSupergroupMembers(self, q):
        chat_id = self.supergroup_chat(q["supergroup_id"])
        found = self.named(self.some_members(chat_id, q.get("filter")), (q.get("filter") or {}).get("query"))
        page = found[q["offset"]:q["offset"] + min(q["limit"], MEMBER_PAGE)]
        self.tell_members(page)
        return {"@type": "chatMembers", "total_count": len(found), "members": page}

    def named(self, members, words):
        """Those with these words in their name."""
        def name(m):
            u = self.users.get(m["member_id"]["user_id"]) or world.reader(m["member_id"]["user_id"])
            return (u["first_name"] + " " + u.get("last_name", "")).lower()
        return [m for m in members if (words or "").lower() in name(m)]

    def do_searchChatMembers(self, q):
        found = self.named(self.some_members(q["chat_id"], q.get("filter")), q["query"])
        self.tell_members(found[:q["limit"]])
        return {"@type": "chatMembers", "total_count": len(found), "members": found[:q["limit"]]}

    def member_of(self, chat_id, sender):
        for m in self.members.get(chat_id, []) + self.banned.get(chat_id, []):
            if m["member_id"] == sender:
                return m
        return None

    def do_getChatMember(self, q):
        return self.member_of(q["chat_id"], q["member_id"]) or {
            "@type": "chatMember", "member_id": q["member_id"], "status": {"@type": "chatMemberStatusLeft"}}

    def do_getChatAdministrators(self, q):
        return {"@type": "chatAdministrators", "administrators": [
            {"@type": "chatAdministrator", "user_id": m["member_id"]["user_id"],
             "is_owner": m["status"]["@type"] == "chatMemberStatusCreator",
             "can_be_edited": bool(m["status"].get("can_be_edited"))}
            for m in self.some_members(q["chat_id"], {"@type": "Administrators"})]}

    def do_addChatMember(self, q):
        if q["user_id"] == CAROL and q["chat_id"] == CLUB:
            return self.do_addChatMembers({"chat_id": q["chat_id"], "user_ids": [q["user_id"]]})
        return self.do_addChatMembers({"chat_id": q["chat_id"], "user_ids": [q["user_id"]]})

    def do_addChatMembers(self, q):
        failed = []
        t = self.chat(q["chat_id"])["type"]
        if len(q["user_ids"]) > (100 if t.get("is_channel") else 20 if "supergroup_id" in t else 1):
            raise self.error(400, "USERS_TOO_MUCH")
        for uid in q["user_ids"]:
            if uid == BOB and q["chat_id"] == NEWS:
                failed.append({"@type": "failedToAddMember", "user_id": uid})
            elif not self.member_of(q["chat_id"], user_id(uid)):
                self.members.setdefault(q["chat_id"], []).append(member(uid, MEMBER))
        self.count_members(q["chat_id"])
        return {"@type": "failedToAddMembers", "failed_to_add_members": failed}

    def count_members(self, chat_id):
        t = self.chats[chat_id]["type"]
        n = len(self.members.get(chat_id, []))
        if "supergroup_id" in t:
            g = self.supergroups[t["supergroup_id"]]
            g["member_count"] = n
            self.send("updateSupergroup", supergroup=g)
        else:
            g = self.basic_groups[t["basic_group_id"]]
            g["member_count"] = n
            self.send("updateBasicGroup", basic_group=g)

    def do_banChatMember(self, q):
        self.do_setChatMemberStatus(dict(q, status={"@type": "chatMemberStatusBanned"}))

    def do_setChatMemberStatus(self, q):
        chat_id, kind = q["chat_id"], q["status"]["@type"]
        there = self.member_of(chat_id, q["member_id"])
        self.members[chat_id] = [m for m in self.members[chat_id] if m is not there]
        self.banned[chat_id] = [m for m in self.banned.get(chat_id, []) if m is not there]
        new = dict(there or member(q["member_id"]["user_id"], MEMBER), status=q["status"])
        if kind == "chatMemberStatusAdministrator":
            new["status"] = dict(q["status"], can_be_edited=True)
        if kind == "chatMemberStatusBanned":
            self.banned[chat_id].append(new)
        elif kind != "chatMemberStatusLeft":
            self.members[chat_id].append(new)
        self.count_members(chat_id)

    # ----- contacts -----
    def contact_ids(self, words=""):
        return [u["id"] for u in self.users.values() if u.get("is_contact")
                and words.lower() in (u["first_name"] + " " + u.get("last_name", "")).lower()]

    def do_getContacts(self, q):
        found = self.contact_ids()
        return {"@type": "users", "total_count": len(found), "user_ids": found}

    def do_searchContacts(self, q):
        found = self.contact_ids(q["query"])
        return {"@type": "users", "total_count": len(found), "user_ids": found[:q["limit"]]}

    def rename(self, uid, first, last, **more):
        u = self.users[uid]
        u.update(first_name=first, last_name=last, **more)
        self.send("updateUser", user=u)
        if uid in self.chats and uid != world.ME:
            self.change(uid, "updateChatTitle", title=" ".join(x for x in (first, last) if x))

    def do_addContact(self, q):
        c = q["contact"]
        self.do_getUser(q)
        self.rename(q["user_id"], c["first_name"], c["last_name"], is_contact=True)
        if self.chats.get(q["user_id"], {}).get("action_bar"):
            self.do_removeChatActionBar({"chat_id": q["user_id"]})

    def do_importContacts(self, q):
        out = []
        for c in q["contacts"]:
            digits = "".join(ch for ch in c["phone_number"] if ch.isdigit())
            uid = next((u["id"] for u in self.users.values() if u.get("phone_number") == digits), 0)
            if digits == "15555550199":
                uid = 9
                self.users[uid] = world.a_user(uid, c["first_name"], c["last_name"], phone_number=digits)
            if uid:
                self.rename(uid, c["first_name"], c["last_name"], is_contact=True)
            out.append(uid)
        return {"@type": "importedContacts", "user_ids": out, "importer_count": [0 for _ in out]}

    def do_removeContacts(self, q):
        for uid in q["user_ids"]:
            self.rename(uid, self.users[uid]["first_name"], self.users[uid].get("last_name", ""), is_contact=False)

    def shared_groups(self, uid):
        return [c for c, there in self.members.items()
                if c != NEWS and any(m["member_id"].get("user_id") == uid for m in there)]

    def do_getGroupsInCommon(self, q):
        return self.some_chats(self.shared_groups(q["user_id"]) if not q["offset_chat_id"] else [])

    def do_searchUserByToken(self, q):
        if q["token"] != "erin-token":
            raise self.error(400, "IMPORT_TOKEN_INVALID")
        return self.users[8]

    def do_searchUserByPhoneNumber(self, q):
        digits = "".join(ch for ch in q["phone_number"] if ch.isdigit())
        for u in self.users.values():
            if u.get("phone_number") == digits:
                return u
        raise self.error(404, "Not Found")

    # ----- new chats -----
    def new_chat(self, chat_id, title, kind, first, **more):
        self.chats[chat_id] = world.a_chat(chat_id, title, kind, can_be_deleted_for_all_users=True, **more)
        self.place[chat_id] = "main"
        self.messages[chat_id] = [first] if first else []
        if first:
            self.chats[chat_id]["last_read_inbox_message_id"] = first["id"]
        elif kind["@type"] == "chatTypeSecret":
            self.cleared[chat_id] = {"date": int(time.time())}      # listed by the day it was made
        self.tell_chat(chat_id)
        self.move(chat_id)
        return self.chat_object(chat_id)

    def do_createNewBasicGroupChat(self, q):
        number = self.new_id() >> 20
        chat_id = -number
        self.basic_groups[number] = {"@type": "basicGroup", "id": number, "member_count": 1 + len(q["user_ids"]),
                                     "status": OWNER, "is_active": True}
        self.members[chat_id] = [member(world.ME, OWNER)] + [member(u, MEMBER) for u in q["user_ids"] if u != CAROL]
        self.send("updateBasicGroup", basic_group=self.basic_groups[number])
        first = msg(self.new_id(), chat_id, world.ME, {
            "@type": "messageBasicGroupChatCreate", "title": q["title"], "member_user_ids": q["user_ids"]}, 0, True)
        self.new_chat(chat_id, q["title"], {"@type": "chatTypeBasicGroup", "basic_group_id": number}, first)
        failed = [{"@type": "failedToAddMember", "user_id": CAROL}] if CAROL in q["user_ids"] else []
        return {"@type": "createdBasicGroupChat", "chat_id": chat_id, "failed_to_add_members": {
            "@type": "failedToAddMembers", "failed_to_add_members": failed}}

    def do_createNewSupergroupChat(self, q):
        number = self.new_id() >> 20
        chat_id = -1000000000000 - number
        self.supergroups[number] = {"@type": "supergroup", "id": number, "is_channel": q["is_channel"],
                                    "member_count": 1, "status": OWNER, "is_forum": q["is_forum"],
                                    "join_to_send_messages": True,
                                    "date": int(time.time())}
        self.members[chat_id] = [member(world.ME, OWNER)]
        self.about[chat_id] = q["description"]
        self.send("updateSupergroup", supergroup=self.supergroups[number])
        first = msg(self.new_id(), chat_id, chat_id if q["is_channel"] else world.ME, {
            "@type": "messageSupergroupChatCreate", "title": q["title"]}, 0, True, is_channel_post=q["is_channel"])
        return self.new_chat(chat_id, q["title"], {"@type": "chatTypeSupergroup", "supergroup_id": number,
                                                   "is_channel": q["is_channel"]}, first)

    def do_createNewSecretChat(self, q):
        number = self.new_id() >> 20
        chat_id = -2000000000000 + number
        self.say_secret(number, "secretChatStatePending", q["user_id"])
        u = self.users[q["user_id"]]
        made = self.new_chat(chat_id, "%s %s" % (u["first_name"], u["last_name"]), {
            "@type": "chatTypeSecret", "secret_chat_id": number, "user_id": q["user_id"]}, None)
        self.say_secret(number, "secretChatStateReady", q["user_id"], self.after)
        return made

    def say_secret(self, number, state, uid=ALICE, send=None):
        self.secret_chats[number] = state
        (send or self.send)("updateSecretChat", secret_chat={
            "@type": "secretChat", "id": number, "user_id": uid, "is_outbound": True, "state": {"@type": state}})

    def do_closeSecretChat(self, q):
        self.say_secret(q["secret_chat_id"], "secretChatStateClosed")

    def do_upgradeBasicGroupChatToSupergroupChat(self, q):
        made = self.do_createNewSupergroupChat({"title": self.chat(q["chat_id"])["title"], "is_channel": False,
                                                "is_forum": False, "description": ""})
        self.members[made["id"]] = self.members[q["chat_id"]]
        self.do_deleteChat(q)
        return made

    # ----- running a group -----
    def supergroup_of(self, chat_id):
        return self.supergroups[self.chat(chat_id)["type"]["supergroup_id"]]

    def do_setChatTitle(self, q):
        if not 0 < len(q["title"]) <= 128:
            raise self.error(400, "CHAT_TITLE_INVALID")
        self.change(q["chat_id"], "updateChatTitle", title=q["title"])
        self.arrived(msg(self.new_id(), q["chat_id"], world.ME, {
            "@type": "messageChatChangeTitle", "title": q["title"]}, 0, True))

    def do_setChatDescription(self, q):
        if len(q["description"]) > 255:
            raise self.error(400, "CHAT_ABOUT_TOO_LONG")
        self.about[q["chat_id"]] = q["description"]

    def do_setChatPermissions(self, q):
        self.change(q["chat_id"], "updateChatPermissions", permissions=q["permissions"])

    def do_setChatSlowModeDelay(self, q):
        if q["slow_mode_delay"] not in (0, 5, 10, 30, 60, 300, 900, 3600):
            raise self.error(400, "SECONDS_INVALID")
        self.slow[q["chat_id"]] = q["slow_mode_delay"]

    def do_setChatPhoto(self, q):
        photo = q.get("photo")
        if photo:
            self.file_of((photo.get("photo") or {}))
            self.next_file += 1
            f = world.a_file(self.next_file, 1000)
            photo = {"@type": "chatPhotoInfo", "small": f, "big": f}
        self.change(q["chat_id"], "updateChatPhoto", photo=photo)

    def do_setSupergroupUsername(self, q):
        g = self.do_getSupergroup(q)
        if q["username"] in ("alice_example", "sonanews"):
            raise self.error(400, "USERNAME_OCCUPIED")
        g["usernames"] = world.usernames(q["username"]) if q["username"] else None
        self.send("updateSupergroup", supergroup=g)

    def do_toggleSupergroupIsAllHistoryAvailable(self, q):
        chat_id = self.supergroup_chat(q["supergroup_id"])
        if q["is_all_history_available"]:
            self.hides_old.discard(chat_id)
        elif self.do_getSupergroup(q).get("is_forum"):
            raise self.error(400, "Message history can't be hidden in forum and channel direct messages supergroups")
        elif self.linked.get(chat_id):
            raise self.error(400, "Message history can't be hidden in discussion supergroups")
        else:
            self.hides_old.add(chat_id)

    def do_toggleSupergroupIsForum(self, q):
        g = self.do_getSupergroup(q)
        g["is_forum"] = q["is_forum"]
        self.send("updateSupergroup", supergroup=g)

    def do_toggleSupergroupSignMessages(self, q):
        g = self.do_getSupergroup(q)
        g["sign_messages"] = q["sign_messages"]
        self.send("updateSupergroup", supergroup=g)

    def do_toggleChatHasProtectedContent(self, q):
        self.change(q["chat_id"], "updateChatHasProtectedContent", has_protected_content=q["has_protected_content"])

    def do_toggleChatViewAsTopics(self, q):
        self.change(q["chat_id"], "updateChatViewAsTopics", view_as_topics=q["view_as_topics"])

    def do_setChatMessageAutoDeleteTime(self, q):
        self.change(q["chat_id"], "updateChatMessageAutoDeleteTime",
                    message_auto_delete_time=q["message_auto_delete_time"])

    def do_setChatAvailableReactions(self, q):
        """In a channel "all" becomes some: each that there is."""
        now = q["available_reactions"]
        if not 1 <= now["max_reaction_count"] <= 11:
            raise self.error(400, "REACTIONS_COUNT_INVALID")
        if self.chat(q["chat_id"])["type"].get("is_channel") and now["@type"].endswith("All"):
            now = {"@type": "chatAvailableReactionsSome", "max_reaction_count": now["max_reaction_count"], "reactions": [
                {"@type": "reactionTypeEmoji", "emoji": e} for e in world.REACTIONS]}
        self.change(q["chat_id"], "updateChatAvailableReactions", available_reactions=now)

    def do_getSuitableDiscussionChats(self, q):
        return self.some_chats(self.for_comments)

    def do_setChatDiscussionGroup(self, q):
        group = q["discussion_chat_id"]
        if group and self.chat(group)["type"]["@type"] != "chatTypeSupergroup":
            raise self.error(400, "Discussion chat is not a supergroup")
        if group in self.hides_old:
            raise self.error(400, "MEGAGROUP_PREHISTORY_HIDDEN")
        self.linked[q["chat_id"]] = group

    # ----- links into a group -----
    def do_getChatInviteLinks(self, q):
        there = (self.revoked if q["is_revoked"] else self.links).get(q["chat_id"], [])
        return {"@type": "chatInviteLinks", "total_count": len(there), "invite_links": there}

    def do_createChatInviteLink(self, q):
        if q["creates_join_request"] and q["member_limit"]:
            raise self.error(400, "Member limit can't be specified for links requiring administrator approval")
        made = invite("https://t.me/+New%d" % (self.new_id() >> 20), q["name"], member_limit=q["member_limit"],
                      expiration_date=q["expiration_date"], creates_join_request=q["creates_join_request"])
        self.links.setdefault(q["chat_id"], []).append(made)
        return made

    def link(self, q):
        for x in self.links.get(q["chat_id"], []):
            if x["invite_link"] == q["invite_link"]:
                return x
        raise self.error(400, "INVITE_HASH_INVALID")

    def do_editChatInviteLink(self, q):
        x = self.link(q)
        if x["is_primary"]:
            raise self.error(400, "INVITE_PERMANENT_NOT_CHANGEABLE")
        x.update(name=q["name"], member_limit=q["member_limit"], expiration_date=q["expiration_date"],
                 creates_join_request=q["creates_join_request"])
        return x

    def do_revokeChatInviteLink(self, q):
        x = self.link(q)
        self.links[q["chat_id"]].remove(x)
        gone = dict(x, is_revoked=True, is_primary=False)
        self.revoked.setdefault(q["chat_id"], []).append(gone)
        found = [gone]
        if x["is_primary"]:
            new = invite("https://t.me/+Fresh%d" % (self.new_id() >> 20), primary=True)
            self.links[q["chat_id"]].insert(0, new)
            found.append(new)
        return {"@type": "chatInviteLinks", "total_count": len(found), "invite_links": found}

    def do_checkChatInviteLink(self, q):
        if "Closed" in q["invite_link"]:
            raise self.error(400, "INVITE_HASH_EXPIRED")
        return {"@type": "chatInviteLinkInfo", "type": {"@type": "inviteLinkChatTypeSupergroup"},
                "title": "Audio Games", "member_count": 42, "description": "Games you hear",
                "creates_join_request": "Ask" in q["invite_link"]}

    def do_joinChatByInviteLink(self, q):
        if "Ask" in q["invite_link"]:
            return {"@type": "chatJoinResultRequestSent"}
        number = 400
        chat_id = -1000000000400
        self.supergroups[number] = {"@type": "supergroup", "id": number, "member_count": 43, "status": MEMBER,
                                    "date": int(time.time())}
        self.send("updateSupergroup", supergroup=self.supergroups[number])
        self.members[chat_id] = [member(ALICE, OWNER), member(world.ME, MEMBER)]
        self.new_chat(chat_id, "Audio Games", {"@type": "chatTypeSupergroup", "supergroup_id": number},
                      msg(world.M(2), chat_id, ALICE, plain("Welcome to the games"), 5))
        return {"@type": "chatJoinResultSuccess", "chat_id": chat_id}

    def do_getChatJoinRequests(self, q):
        there = self.requests.get(q["chat_id"], [])
        return {"@type": "chatJoinRequests", "total_count": len(there), "requests": there}

    def do_processChatJoinRequest(self, q):
        there = [r for r in self.requests.get(q["chat_id"], []) if r["user_id"] != q["user_id"]]
        self.requests[q["chat_id"]] = there
        if q["approve"]:
            self.members[q["chat_id"]].append(member(q["user_id"], MEMBER))
            self.count_members(q["chat_id"])
        self.change(q["chat_id"], "updateChatPendingJoinRequests", pending_join_requests={
            "@type": "chatJoinRequestsInfo", "total_count": len(there), "user_ids": [r["user_id"] for r in there]}
            if there else None)

    # ----- what happened, and numbers -----
    def do_getChatEventLog(self, q):
        if q["from_event_id"] not in (0, "0", None):
            return {"@type": "chatEvents", "events": []}
        if self.events:
            return {"@type": "chatEvents", "events": self.events}
        gone = self.messages[USERS][1]
        actions = [
            (ALICE, {"@type": "chatEventMessageDeleted", "message": gone}),
            (world.ME, {"@type": "chatEventTitleChanged", "old_title": "Sona", "new_title": "Sona Users"}),
            (BOB, {"@type": "chatEventMemberJoined"}),
            (world.ME, {"@type": "chatEventMemberPromoted", "user_id": ALICE, "old_status": MEMBER,
                        "new_status": world.ADMIN}),
            (world.ME, {"@type": "chatEventPermissionsChanged", "old_permissions": world.permissions(),
                        "new_permissions": world.permissions(without=("can_send_polls",))})]
        return {"@type": "chatEvents", "events": [
            {"@type": "chatEvent", "id": str(90 - n), "date": world.NOW - 3600 * (n + 1), "member_id": user_id(who),
             "action": action} for n, (who, action) in enumerate(actions) if q["query"].lower() in str(action).lower()]}

    def do_getChatStatistics(self, q):
        def number(value, before):
            return {"@type": "statisticalValue", "value": value, "previous_value": before,
                    "growth_rate_percentage": (value - before) * 100 / before}
        graph = {"@type": "statisticalGraphError", "error_message": "Not enough data"}
        graphs = ("member_count_graph", "join_graph", "mute_graph", "view_count_by_hour_graph",
                  "view_count_by_source_graph", "join_by_source_graph", "language_graph", "message_interaction_graph",
                  "message_reaction_graph", "story_interaction_graph", "story_reaction_graph",
                  "instant_view_interaction_graph")
        return dict({"@type": "chatStatisticsChannel", "period": {
            "@type": "dateRange", "start_date": world.NOW - 7 * world.DAY, "end_date": world.NOW},
            "member_count": number(61, 50), "mean_message_view_count": number(40, 44),
            "mean_message_share_count": number(3, 2), "mean_message_reaction_count": number(5, 4),
            "mean_story_view_count": number(1, 1), "mean_story_share_count": number(1, 1),
            "mean_story_reaction_count": number(1, 1), "enabled_notifications_percentage": 71.5},
            **{g: graph for g in graphs})
