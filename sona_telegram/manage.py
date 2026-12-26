# Sona Telegram: running a group or channel: its name, its link, what
# members may do, its admins, who was removed, invite links, what happened
# lately. What you may not change is not shown.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import time

from . import config, emoji, files, wording
from .pages import PageList

PERMISSIONS = [
    ("can_send_basic_messages", "Write messages"), ("can_send_photos", "Send photos"),
    ("can_send_videos", "Send videos"), ("can_send_audios", "Send music"), ("can_send_documents", "Send files"),
    ("can_send_voice_notes", "Send voice messages"), ("can_send_video_notes", "Send video messages"),
    ("can_send_other_messages", "Send stickers and GIFs"), ("can_send_polls", "Send polls"),
    ("can_add_link_previews", "Send links with a preview"), ("can_react_to_messages", "React to messages"),
    ("can_invite_users", "Add members"), ("can_pin_messages", "Pin messages"),
    ("can_create_topics", "Make topics"), ("can_change_info", "Change the group's name and photo"),
]
RIGHTS = [
    ("can_change_info", "Change the name and photo", "both"), ("can_post_messages", "Write in the channel", "channel"),
    ("can_edit_messages", "Edit messages of others", "channel"), ("can_delete_messages", "Delete messages", "both"),
    ("can_restrict_members", "Remove people", "both"), ("can_invite_users", "Add people, by a link too", "both"),
    ("can_pin_messages", "Pin messages", "group"), ("can_manage_topics", "Run the topics", "group"),
    ("can_manage_video_chats", "Run voice chats", "both"), ("can_promote_members", "Make others admins", "both"),
    ("is_anonymous", "Stay unknown: writes as the group", "group"),
]
SLOW = [(0, "Off"), (10, "10 seconds"), (30, "30 seconds"), (60, "1 minute"), (300, "5 minutes"),
        (900, "15 minutes"), (3600, "1 hour")]


def event_words(event, names):
    """One line of a group's recent actions."""
    action = event.get("action") or {}
    kind = action.get("@type", "")[len("chatEvent"):]
    sender = event.get("member_id") or {}
    who = names.user(sender["user_id"]) if sender.get("user_id") else names.chat(sender.get("chat_id"))

    def said(m):
        return wording.shorten(wording.message_words(m or {}, names), 200)

    def person(key="user_id"):
        value = action.get(key)
        if isinstance(value, dict):
            return names.user(value["user_id"]) if value.get("user_id") else names.chat(value.get("chat_id"))
        return names.user(value)
    status = (action.get("new_status") or {}).get("@type", "")
    before = (action.get("old_status") or {}).get("@type", "")
    words = {
        "MessageEdited": lambda: "edited a message. Now: " + said(action.get("new_message")),
        "MessageDeleted": lambda: "deleted a message. " + said(action.get("message")),
        "MessagePinned": lambda: "pinned a message. " + said(action.get("message")),
        "MessageUnpinned": lambda: "unpinned a message. " + said(action.get("message")),
        "PollStopped": lambda: "stopped a poll. " + said(action.get("message")),
        "MemberJoined": lambda: "came in",
        "MemberJoinedByInviteLink": lambda: "came in by the link " + (
            (action.get("invite_link") or {}).get("name") or (action.get("invite_link") or {}).get("invite_link", "")),
        "MemberJoinedByRequest": lambda: "was let in by " + person("approver_user_id"),
        "MemberInvited": lambda: "added " + person(),
        "MemberLeft": lambda: "left",
        "MemberPromoted": lambda: ("took the admin rights of %s away" if status == "chatMemberStatusMember"
                                   else "changed the admin rights of %s" if before == "chatMemberStatusAdministrator"
                                   else "made %s an admin") % person(),
        "MemberRestricted": lambda: ("removed %s" if status == "chatMemberStatusBanned"
                                     else "let %s come back" if before == "chatMemberStatusBanned"
                                     else "changed what %s may do") % person("member_id"),
        "DescriptionChanged": lambda: "changed the description to: " + (action.get("new_description") or "nothing"),
        "TitleChanged": lambda: "changed the name to " + action.get("new_title", ""),
        "UsernameChanged": lambda: ("changed the public link to @" + action["new_username"])
        if action.get("new_username") else "took the public link away",
        "PhotoChanged": lambda: "changed the photo" if action.get("new_photo") else "took the photo away",
        "PermissionsChanged": lambda: "changed what members may do",
        "SlowModeDelayChanged": lambda: "set slow mode to " + (
            wording.duration_words(action["new_slow_mode_delay"]) if action.get("new_slow_mode_delay") else "off"),
        "MessageAutoDeleteTimeChanged": lambda: "set messages to delete themselves: " + (
            "after " + wording.span_words(action["new_message_auto_delete_time"])
            if action.get("new_message_auto_delete_time") else "never"),
        "InvitesToggled": lambda: "let members add others" if action.get("can_invite_users")
        else "stopped members from adding others",
        "IsAllHistoryAvailableToggled": lambda: "showed the old messages to new members"
        if action.get("is_all_history_available") else "hid the old messages from new members",
        "SignMessagesToggled": lambda: "switched signatures " + ("on" if action.get("sign_messages") else "off"),
        "LinkedChatChanged": lambda: "changed the linked chat",
        "AvailableReactionsChanged": lambda: "changed the reactions",
        "HasProtectedContentToggled": lambda: "%s forwarding and saving" % (
            "switched off" if action.get("has_protected_content") else "allowed"),
        "InviteLinkEdited": lambda: "changed an invite link",
        "InviteLinkRevoked": lambda: "switched an invite link off",
        "InviteLinkDeleted": lambda: "deleted an invite link",
        "VideoChatCreated": lambda: "started a voice chat", "VideoChatEnded": lambda: "ended the voice chat",
        "VideoChatMuteNewParticipantsToggled": lambda: "%s speak in voice chats without being asked" % (
            "let nobody new" if action.get("mute_new_participants") else "let everybody"),
        "VideoChatParticipantIsMutedToggled": lambda: ("muted %s in the voice chat" if action.get("is_muted") else
                                                       "let %s speak in the voice chat") % person("participant_id"),
        "VideoChatParticipantVolumeLevelChanged": lambda: "changed how loud %s is in the voice chat" % person(
            "participant_id"),
        "IsForumToggled": lambda: "switched topics " + ("on" if action.get("is_forum") else "off"),
        "ForumTopicCreated": lambda: "made the topic " + (action.get("topic_info") or {}).get("name", ""),
        "ForumTopicEdited": lambda: "changed the topic " + (action.get("new_topic_info") or {}).get("name", ""),
        "ForumTopicDeleted": lambda: "deleted the topic " + (action.get("topic_info") or {}).get("name", ""),
    }.get(kind)
    return "%s %s. %s" % (who, words().rstrip(".") if words else "changed something (%s)" % kind,
                          wording.time_words(event.get("date")))


class Manage:
    """Pages for those who run a group (a part of window.Window)."""

    def open_manage(self, chat_id):
        """What there is to run, with your rights."""
        m = self.model
        kind = m.kind(chat_id)
        sid = m.type_of(chat_id).get("supergroup_id")

        def fill(box):
            may = lambda right: m.may(chat_id, right)  # noqa: E731
            owner = m.my_status(chat_id).get("@type") == "chatMemberStatusCreator"
            full = m.full_of(chat_id)
            c = m.chats.get(chat_id) or {}
            if may("can_change_info"):
                self.add_button(box, "Name and description...", lambda: self.edit_group(chat_id))
                self.add_button(box, "Photo...", lambda: self.group_photo(chat_id))
            if owner:
                self.add_button(box, "Public link...", lambda: self.public_link(chat_id),
                                "Makes it public, or private again.")
            if may("can_invite_users"):
                self.add_button(box, "Invite links", lambda: self.invite_links(chat_id))
                self.add_button(box, "Who wants to join", lambda: self.join_requests(chat_id))
            if kind == "group" and may("can_restrict_members"):
                self.add_button(box, "What members may do", lambda: self.permissions(chat_id))
            self.add_button(box, "Admins", lambda: self.admins(chat_id))
            if sid and may("can_restrict_members"):
                self.add_button(box, "Removed people", lambda: self.removed(chat_id))
            if may("can_change_info"):
                self.add_button(box, "Reactions to messages: %s..." % self.reactions_words(chat_id),
                                lambda: self.set_reactions(chat_id))
            # (Where there are topics, or comments to a channel, they do.)
            if sid and kind == "group" and may("can_change_info") and not (
                    m.is_forum(chat_id) or full.get("linked_chat_id")):
                self.add_check(box, "New members see the old messages", full.get("is_all_history_available"),
                               lambda on: self.ask({"@type": "toggleSupergroupIsAllHistoryAvailable",
                                                    "supergroup_id": sid, "is_all_history_available": on},
                                                   done="On." if on else "Off."))
            if kind == "group" and owner:
                self.add_check(box, "Topics", m.is_forum(chat_id), lambda on: self.switch_topics(chat_id, on),
                               "Messages are sorted into topics. The group becomes a large one.")
            if kind == "channel" and may("can_change_info"):
                g = m.group_of(chat_id)
                self.add_check(box, "Sign messages with the admin's name", g.get("sign_messages"), lambda on: self.ask(
                    {"@type": "toggleSupergroupSignMessages", "supergroup_id": sid, "sign_messages": on,
                     "show_message_sender": False}, done="On." if on else "Off."))
                self.add_button(box, "The group for its comments...", lambda: self.discussion(chat_id))
            if owner:
                self.add_check(box, "Nobody can forward or save its messages", c.get("has_protected_content"),
                               lambda on: self.ask({"@type": "toggleChatHasProtectedContent", "chat_id": chat_id,
                                                    "has_protected_content": on}, done="On." if on else "Off."))
            if sid:
                self.add_button(box, "What happened lately", lambda: self.event_log(chat_id))
            if full.get("can_get_statistics"):
                self.add_button(box, "Numbers", lambda: self.statistics(chat_id), "How many read and write.")
        self.with_full(chat_id, lambda: self.open_page("Manage " + m.chat(chat_id), fill))

    def with_full(self, chat_id, then):
        """then() when the chat's full info is there."""
        t = self.model.type_of(chat_id)
        for field, request in (("supergroup_id", "getSupergroupFullInfo"), ("basic_group_id", "getBasicGroupFullInfo"),
                               ("user_id", "getUserFullInfo")):
            if t.get(field):
                def got(info):
                    self.model.keep_full(chat_id, info)
                    then()
                self.ask({"@type": request, field: t[field]}, got)
                return

    # ----- name, photo, link -----
    def edit_group(self, chat_id):
        m = self.model
        got = self.form("Name and description", [
            ("text", "title", "Name", m.chat(chat_id)),
            ("long", "about", "Description", m.full_of(chat_id).get("description", ""))], "_Save",
            check=lambda v: wording.name_wrong(v["title"], v["about"]))
        if got is None:
            return
        todo = []
        if got["title"].strip() != m.chat(chat_id):
            todo.append({"@type": "setChatTitle", "chat_id": chat_id, "title": got["title"].strip()})
        if got["about"].strip() != m.full_of(chat_id).get("description", ""):
            todo.append({"@type": "setChatDescription", "chat_id": chat_id, "description": got["about"].strip()})

        def save(_result=None):
            if todo:
                self.ask(todo.pop(0), save)
            else:
                self.announce("Saved.")
        save()

    # ----- reactions -----
    def reactions_now(self, chat_id):
        """("all", "some" or "none", those that are allowed). In a channel
        all are some: each of them."""
        now = (self.model.chats.get(chat_id) or {}).get("available_reactions") or {}
        some = now.get("reactions") or []
        every = bool(self.model.reactions) and set(self.model.reactions) <= {r.get("emoji") for r in some}
        return ("all" if every or now.get("@type") == "chatAvailableReactionsAll" else "some" if some else "none"), some

    def reactions_words(self, chat_id):
        which, some = self.reactions_now(chat_id)
        names = [self.reaction_name(r) for r in some]
        return which if which != "some" else "only " + ", ".join(names[:3]) + (
            " and %d more" % (len(names) - 3) if len(names) > 3 else "")

    def set_reactions(self, chat_id):
        now, some = self.reactions_now(chat_id)
        got = self.choose("Reactions to messages", [("all", "All"), ("some", "Only some"), ("none", "None")], "_Next",
                          chosen=(now,), name="Reactions")
        if not got:
            return
        if got[0] == "some":
            # Of those that everybody has. Others that are allowed stay.
            mine = [r["emoji"] for r in some if r.get("emoji")]
            chosen = self.choose("Which reactions?", [(e, emoji.words(e)) for e in dict.fromkeys(
                self.model.reactions + mine)], "_Save", many=True, chosen=mine if now == "some" else (),
                name="Reactions")
            if chosen is None:
                return
            some = [{"@type": "reactionTypeEmoji", "emoji": e} for e in chosen] + [
                r for r in some if not r.get("emoji")]
        most = ((self.model.chats.get(chat_id) or {}).get("available_reactions") or {}).get("max_reaction_count") or 11
        self.ask({"@type": "setChatAvailableReactions", "chat_id": chat_id, "available_reactions": {
            "@type": "chatAvailableReactionsAll", "max_reaction_count": most} if got[0] == "all" else {
                "@type": "chatAvailableReactionsSome", "reactions": some if got[0] == "some" else [],
                "max_reaction_count": most}},
                 lambda _r: self.redraw_page("Manage " + self.model.chat(chat_id)), done="Saved.")

    def new_photo(self, title):
        """A photo from this computer for a chat or for you, or None."""
        paths = self.choose_files(title, ("Photos", ["image/*"]), many=False)
        if not paths:
            return None
        try:
            path, _w, _h = files.photo(paths[0], config.private_dir(config.cache_dir()))
        except Exception:  # noqa: BLE001  (no picture GTK can read)
            self.announce("This is not a photo.")
            return None
        return {"@type": "inputChatPhotoStatic", "photo": {"@type": "inputFileLocal", "path": path}}

    def group_photo(self, chat_id):
        has = bool((self.model.chats.get(chat_id) or {}).get("photo"))
        answer = 1
        if has:
            answer = self.question("The photo of " + self.model.chat(chat_id),
                                   buttons=(("_Another photo", 1), ("_Take it away", 2)))
        photo = self.new_photo("Choose a photo") if answer == 1 else None
        if photo or answer == 2:
            self.ask({"@type": "setChatPhoto", "chat_id": chat_id, "photo": photo},
                     done="The photo is changed." if photo else "The photo is gone.")

    def public_link(self, chat_id):
        m = self.model
        now = (m.group_of(chat_id).get("usernames") or {}).get("editable_username", "")
        name = self.ask_text("Public link", "Its name", now, "_Save",
                             "With a name, everybody can find it as t.me and its name. Leave it empty to keep it "
                             "private.")
        if name is None:
            return
        name = name.strip().lstrip("@").rsplit("/", 1)[-1]

        def save(number):
            self.ask({"@type": "setSupergroupUsername", "supergroup_id": number, "username": name},
                     done="It is public: t.me/%s." % name if name else "It is private.")
        if m.type_of(chat_id).get("supergroup_id"):
            save(m.type_of(chat_id)["supergroup_id"])
        elif name:
            self.larger_group(chat_id, lambda chat: save(chat["type"]["supergroup_id"]))

    def larger_group(self, chat_id, then, go=True):
        """Some things need a supergroup: Telegram makes one of the group.
        go: opens it, because the group is not there any more. False, when
        you don't want that."""
        if not self.question("Make this a large group?" if go else "Make %s a large group?" % self.model.chat(chat_id),
                             "Telegram needs that first. All members and messages stay. It can't be undone.",
                             (("_Make it a large group", 1),)):
            return False

        def made(chat):
            then(chat)
            if go:
                self.open_chat(chat["id"])
        self.ask({"@type": "upgradeBasicGroupChatToSupergroupChat", "chat_id": chat_id}, made)
        return True

    def switch_topics(self, chat_id, on):
        def switch(number):
            self.ask({"@type": "toggleSupergroupIsForum", "supergroup_id": number, "is_forum": on,
                      "has_forum_tabs": False, "has_forum_sidebar": False},
                     lambda _r: self.redraw_page("Manage " + self.model.chat(chat_id)),
                     done="Topics are %s." % ("on" if on else "off"))
        sid = self.model.type_of(chat_id).get("supergroup_id")
        if sid:
            switch(sid)
            return True
        return on and self.larger_group(chat_id, lambda chat: switch(chat["type"]["supergroup_id"]))

    def discussion(self, chat_id):
        """The group where people write comments to a channel's posts. It
        must be a large one, whose old messages everybody sees."""
        def save(group):
            self.ask({"@type": "setChatDiscussionGroup", "chat_id": chat_id, "discussion_chat_id": group},
                     done="Saved.")

        def show(group):
            """The old messages of a large group, first."""
            def look():
                if self.model.full_of(group).get("is_all_history_available", True):
                    save(group)
                elif self.question("Show its old messages to everybody?", "New members of %s don't see what was "
                                   "written before they came. A group for comments has to show it."
                                   % self.model.chat(group), (("_Show them", 1),)):
                    self.ask({"@type": "toggleSupergroupIsAllHistoryAvailable", "is_all_history_available": True,
                              "supergroup_id": self.model.type_of(group).get("supergroup_id")}, lambda _r: save(group))
            self.with_full(group, look)

        def got(result):
            items = [(0, "No group, no comments")] + [(i, self.model.chat(i)) for i in result.get("chat_ids") or []]
            chosen = self.choose("The group for comments", items, "_Choose", name="Groups")
            if not chosen:
                return
            group = chosen[0]
            if not group:
                save(0)
            elif self.model.type_of(group).get("supergroup_id"):
                show(group)
            else:
                self.larger_group(group, lambda chat: show(chat["id"]), go=False)
        self.ask({"@type": "getSuitableDiscussionChats"}, got)

    # ----- invite links -----
    def link_words(self, one):
        parts = [one.get("name") or ("The main link" if one.get("is_primary") else ""), one.get("invite_link", ""),
                 "%s came in" % wording.plural(one.get("member_count", 0), "person", "people")]
        if one.get("expiration_date"):
            parts.append("until " + wording.time_words(one["expiration_date"]))
        if one.get("member_limit"):
            parts.append("for %d people" % one["member_limit"])
        if one.get("creates_join_request"):
            parts.append("admins let them in")
        return ", ".join(p for p in parts if p)

    def invite_links(self, chat_id):
        def got(result):
            known = {one["invite_link"]: one for one in result.get("invite_links") or []}
            lists = []

            def copy(link):
                self.copy(link)
                self.announce("Link copied.")

            def revoke(link):
                main = known[link].get("is_primary")
                if self.question("Switch this link off?", "Nobody can come in by it any more." + (
                        " Telegram makes a new main link in its place." if main else ""), (("_Switch it off", 1),)):
                    self.ask({"@type": "revokeChatInviteLink", "chat_id": chat_id, "invite_link": link},
                             lambda _r: self.links_again(chat_id), done="The link is off.")

            def edit(link):
                if known[link].get("is_primary"):
                    self.announce("The main link stays as it is: anybody can use it, always. Switch it off, and "
                                  "Telegram makes a new one.")
                else:
                    self.edit_invite_link(chat_id, known[link])

            def fill(box):
                lists[:] = [PageList(self, "Invite links", [(k, self.link_words(v)) for k, v in known.items()],
                                     open_row=copy, buttons=(("Copy", copy, "Enter"), ("Change...", edit),
                                                             ("Switch off...", revoke)))]
                box.pack_start(lists[0], True, True, 0)
                self.add_button(box, "New link...", lambda: self.edit_invite_link(chat_id, None))
            self.open_page("Invite links", fill)
        self.ask({"@type": "getChatInviteLinks", "chat_id": chat_id, "creator_user_id": self.model.me,
                  "is_revoked": False, "offset_date": 0, "offset_invite_link": "", "limit": 100}, got)

    def links_again(self, chat_id):
        if self.page() == "page" and self.pages and self.pages[-1][0] == "Invite links":
            self.invite_links(chat_id)

    def edit_invite_link(self, chat_id, one):
        old = one or {}

        def check(values):
            return "" if not values["limit"].strip() or values["limit"].strip().isdigit() else "Type a number."
        got = self.form("Invite link", [
            ("text", "name", "Name, only admins see it", old.get("name", "")),
            ("text", "limit", "How many people can use it", str(old.get("member_limit") or ""), "Empty: any number"),
            ("check", "ask", "Admins decide who comes in", old.get("creates_join_request", False))], "_Save",
            check=check)
        if got is None:
            return
        q = {"chat_id": chat_id, "name": got["name"].strip(), "expiration_date": old.get("expiration_date", 0),
             "member_limit": 0 if got["ask"] else int(got["limit"].strip() or 0), "creates_join_request": got["ask"]}
        q.update({"@type": "editChatInviteLink", "invite_link": old["invite_link"]} if old
                 else {"@type": "createChatInviteLink"})

        def saved(result):
            self.copy(result.get("invite_link", ""))
            self.announce("Saved. The link is copied.")
            self.links_again(chat_id)
        self.ask(q, saved)

    # ----- members and admins -----
    def permissions(self, chat_id):
        now = dict((self.model.chats.get(chat_id) or {}).get("permissions") or {})
        boxes = {}

        def switch(on):
            """All of them as they stand now: one that Telegram refused
            went back."""
            now.update({key: box.get_active() for key, box in boxes.items()})
            self.ask({"@type": "setChatPermissions", "chat_id": chat_id,
                      "permissions": dict(now, **{"@type": "chatPermissions"})}, done="On." if on else "Off.")

        def fill(box):
            self.add_words(box, "What every member of %s may do. Admins may do all that their rights say."
                           % self.model.chat(chat_id))
            for key, words in PERMISSIONS:
                if key == "can_create_topics" and not self.model.is_forum(chat_id):
                    continue
                boxes[key] = self.add_check(box, words, now.get(key), switch)
            if self.model.type_of(chat_id).get("supergroup_id"):
                delay = self.model.full_of(chat_id).get("slow_mode_delay", 0)
                self.add_choice(box, "Time between two messages of a member", [(str(s), w) for s, w in SLOW],
                                str(delay), lambda k: self.ask({
                                    "@type": "setChatSlowModeDelay", "chat_id": chat_id, "slow_mode_delay": int(k)},
                                    done="Saved."))
        self.open_page("What members may do", fill)

    def admins(self, chat_id):
        may = self.model.may(chat_id, "can_promote_members")

        def got(result):
            known = {a["user_id"]: a for a in result.get("administrators") or []}

            def words(a):
                return ", ".join(x for x in (self.model.user(a["user_id"]), "owner" if a.get("is_owner") else "admin",
                                             a.get("custom_title")) if x)

            def rights(user_id):
                if not known[user_id].get("can_be_edited"):
                    self.announce("You can't change the rights of %s." % self.model.user(user_id))
                elif not self.model.type_of(chat_id).get("supergroup_id"):
                    self.announce("In a small group every admin may do all.")
                else:
                    self.edit_rights(chat_id, user_id)
            buttons = [("Info", self.open_user_info)]
            if may:
                buttons = [("Rights...", rights, "Enter"),
                           ("Take the rights away...", lambda u: self.demote(chat_id, u, known[u]))] + buttons

            def fill(box):
                box.pack_start(PageList(self, "Admins", [(u, words(a)) for u, a in known.items()],
                                        open_row=rights if may else self.open_user_info, buttons=buttons),
                               True, True, 0)
                if may:
                    self.add_button(box, "New admin...", lambda: self.new_admin(chat_id))
            self.open_page("Admins of " + self.model.chat(chat_id), fill)
        self.ask({"@type": "getChatAdministrators", "chat_id": chat_id}, got)

    def new_admin(self, chat_id):
        def got(result):
            ids = [(x.get("member_id") or {}).get("user_id") for x in result.get("members") or []
                   if (x.get("status") or {}).get("@type") in ("chatMemberStatusMember", "chatMemberStatusRestricted")]
            chosen = self.choose("Who becomes an admin?", self.user_items([i for i in ids if i]), "_Next",
                                 name="Members")
            if chosen:
                self.edit_rights(chat_id, chosen[0])
        self.ask({"@type": "searchChatMembers", "chat_id": chat_id, "query": "", "limit": 200}, got)

    def edit_rights(self, chat_id, user_id):
        """What an admin may do, or somebody who becomes one. A small
        group has only one kind of admin."""
        kind = self.model.kind(chat_id)
        name = self.model.user(user_id)
        if not self.model.type_of(chat_id).get("supergroup_id"):
            if self.question("Make %s an admin?" % name, "In a small group every admin may do all.",
                             (("_Make them an admin", 1),)):
                self.ask({"@type": "setChatMemberStatus", "chat_id": chat_id,
                          "member_id": {"@type": "messageSenderUser", "user_id": user_id},
                          "status": {"@type": "chatMemberStatusAdministrator", "can_be_edited": True, "rights": dict(
                              {k: True for k, _w, _k in RIGHTS if k != "is_anonymous"},
                              **{"@type": "chatAdministratorRights", "can_manage_chat": True})}},
                         lambda _r: self.rights_changed(chat_id, user_id), done="%s is an admin." % name)
            return

        def got(member):
            status = member.get("status") or {}
            old = status.get("rights") or {}
            new = status.get("@type") != "chatMemberStatusAdministrator"
            rows = [("check", key, words, old.get(key, new and key not in ("can_promote_members", "is_anonymous")))
                    for key, words, where in RIGHTS if where in ("both", kind)
                    and (key != "can_manage_topics" or self.model.is_forum(chat_id))]
            values = self.form("What %s may do" % name, rows, "_Save")
            if values is None:
                return
            self.ask({"@type": "setChatMemberStatus", "chat_id": chat_id,
                      "member_id": {"@type": "messageSenderUser", "user_id": user_id},
                      "status": {"@type": "chatMemberStatusAdministrator", "can_be_edited": True,
                                 "rights": dict(old, **dict(values, **{"@type": "chatAdministratorRights",
                                                                       "can_manage_chat": True}))}},
                     lambda _r: self.rights_changed(chat_id, user_id),
                     done="%s is an admin." % name if new else "Saved.")
        self.ask({"@type": "getChatMember", "chat_id": chat_id,
                  "member_id": {"@type": "messageSenderUser", "user_id": user_id}}, got)

    def rights_changed(self, chat_id, user_id):
        """On the page of the admins, or in the list of members."""
        if self.page() == "page" and self.pages and self.pages[-1][0].startswith("Admins"):
            self.admins(chat_id)
        else:
            self.member_again(chat_id, user_id)

    def demote(self, chat_id, user_id, admin):
        name = self.model.user(user_id)
        if not admin.get("can_be_edited"):
            self.announce("You can't change the rights of %s." % name)
            return
        if self.question("Take the admin rights of %s away?" % name, "They stay a member.", (("_Take them away", 1),)):
            self.ask({"@type": "setChatMemberStatus", "chat_id": chat_id,
                      "member_id": {"@type": "messageSenderUser", "user_id": user_id},
                      "status": {"@type": "chatMemberStatusMember", "member_until_date": 0}},
                     lambda _r: self.rights_changed(chat_id, user_id), done="%s is not an admin any more." % name)

    def restrict_member(self, chat_id, user_id, member, then=None):
        """What one member may do, less than the others."""
        status = member.get("status") or {}
        everybody = (self.model.chats.get(chat_id) or {}).get("permissions") or {}
        now = status.get("permissions") if status.get("@type") == "chatMemberStatusRestricted" else everybody
        end = status.get("restricted_until_date") or 0
        rows = [("check", key, words, (now or {}).get(key)) for key, words in PERMISSIONS
                if everybody.get(key) and (key != "can_create_topics" or self.model.is_forum(chat_id))]
        choices = [("0", "Always"), ("86400", "1 day"), ("604800", "1 week"), ("2592000", "1 month")]
        if end > time.time():
            choices.insert(0, ("same", "As now, until " + wording.time_words(end)))
        rows.append(("choice", "until", "For how long", choices[0][0], choices))
        got = self.form("What %s may do" % self.model.user(user_id), rows, "_Save",
                        about="Only what everybody may do here can be taken away from one of them.")
        if got is None:
            return
        until = got.pop("until")
        until = end if until == "same" else int(time.time()) + int(until) if int(until) else 0
        full = all(got.values())
        self.ask({"@type": "setChatMemberStatus", "chat_id": chat_id,
                  "member_id": {"@type": "messageSenderUser", "user_id": user_id},
                  "status": {"@type": "chatMemberStatusMember", "member_until_date": 0} if full else {
                      "@type": "chatMemberStatusRestricted", "is_member": status.get("is_member", True),
                      "restricted_until_date": until,
                      "permissions": dict(everybody, **dict(got, **{"@type": "chatPermissions"}))}},
                 then, done="Saved.")

    def removed(self, chat_id):
        """People who were removed, and may not come back by themselves."""
        def got(result):
            ids = [(x.get("member_id") or {}).get("user_id") for x in result.get("members") or []]
            lists = []

            def back(user_id):
                self.ask({"@type": "setChatMemberStatus", "chat_id": chat_id,
                          "member_id": {"@type": "messageSenderUser", "user_id": user_id},
                          "status": {"@type": "chatMemberStatusLeft"}}, lambda _r: lists[0].take(user_id),
                         done="%s may come back." % self.model.user(user_id))

            def fill(box):
                lists[:] = [PageList(self, "Removed people", [(i, self.model.user(i)) for i in ids if i],
                                     open_row=back, buttons=(("Let them come back", back, "Enter"),
                                                             ("Info", self.open_user_info)),
                                     empty="Nobody was removed.")]
                box.pack_start(lists[0], True, True, 0)
            self.open_page("Removed people", fill)
        self.ask({"@type": "getSupergroupMembers", "supergroup_id": self.model.type_of(chat_id).get("supergroup_id"),
                  "filter": {"@type": "supergroupMembersFilterBanned", "query": ""}, "offset": 0, "limit": 200}, got)

    # ----- what happened, and numbers -----
    def event_log(self, chat_id):
        def got(result):
            events = result.get("events") or []
            self.list_page("What happened lately", "Actions of the last two days",
                           [(str(e.get("id")), event_words(e, self.model)) for e in events],
                           empty="Nothing in the last two days.", search=len(events) > 20)
        self.ask({"@type": "getChatEventLog", "chat_id": chat_id, "query": "", "from_event_id": "0", "limit": 100,
                  "user_ids": []}, got)

    def statistics(self, chat_id):
        names = {"member_count": "Members", "message_count": "Messages", "viewer_count": "People who read",
                 "sender_count": "People who wrote", "mean_message_view_count": "Views of a message",
                 "mean_message_share_count": "Times a message was shared",
                 "mean_message_reaction_count": "Reactions to a message"}

        def got(result):
            lines = []
            for key, words in names.items():
                v = result.get(key)
                if v:
                    lines.append("%s: %s, %+.1f percent against the time before." % (
                        words, wording.number(round(v.get("value", 0))), v.get("growth_rate_percentage", 0)))
            period = result.get("period") or {}
            if period:
                lines.insert(0, "From %s to %s." % (wording.time_words(period.get("start_date")),
                                                    wording.time_words(period.get("end_date"))))
            self.text_dialog("Numbers", "\n".join(lines) or "Telegram has no numbers for this chat.")
        self.ask({"@type": "getChatStatistics", "chat_id": chat_id, "is_dark": False}, got)
