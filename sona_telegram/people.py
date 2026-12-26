# Sona Telegram: people: your contacts, a new chat, group or channel, and
# the menu of the open chat.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import time

from . import keys, menus, wording
from .pages import PageList

FIRST_MESSAGE = 1 << 20         # the lowest number a chat's message can have on Telegram
DELETE_AFTER = [(0, "Never"), (86400, "After 1 day"), (604800, "After 1 week"), (2592000, "After 1 month")]


class People:
    """Contacts and new chats (a part of window.Window)."""

    contact_list = None         # the list on the page of your contacts

    # ----- contacts -----
    def with_contacts(self, then):
        """then(ids of your contacts)."""
        def got(result):
            self.model.keep_contacts(result)
            then(self.model.contacts)
        self.ask({"@type": "getContacts"}, got)

    def contact_entries(self, user_id):
        name = self.model.user(user_id)
        return [("Write to " + name, lambda: self.write_to(user_id)), ("Call", lambda: self.call_user(user_id)),
                ("Info", lambda: self.open_user_info(user_id)),
                ("Secret chat", lambda: self.secret_chat(user_id)), None,
                ("Change the name...", lambda: self.edit_contact(user_id)),
                ("Delete the contact...", lambda: self.delete_contact(user_id))]

    def open_contacts(self, title="Contacts"):
        def show(ids):
            def fill(box):
                self.contact_list = PageList(self, "Contacts", self.user_items(ids), open_row=self.write_to,
                                             entries=self.contact_entries, search=True,
                                             buttons=(("Write", self.write_to, "Enter"), ("Call", self.call_user)),
                                             empty="You have no contacts on Telegram yet.")
                box.pack_start(self.contact_list, True, True, 0)
                self.add_button(box, "New group...", self.new_group)
                self.add_button(box, "New channel...", self.new_channel)
                self.add_button(box, "New secret chat...", self.new_secret_chat, "Only on this computer and theirs.")
                self.add_button(box, "New contact...", self.new_contact)
                self.add_button(box, "Write to a username...", self.write_to_username)
            self.open_page(title, fill)
        self.with_contacts(show)

    def key_new_chat(self):
        self.open_contacts("New message")

    def new_contact(self, number=""):
        def check(values):
            if not any(c.isdigit() for c in values["phone"]):
                return "Type the phone number with its country code."
            return "" if values["first"].strip() else "Type a first name."
        got = self.form("New contact", [
            ("text", "phone", "Phone number", number, "With its country code, like +1 555 123 4567"),
            ("text", "first", "First name", ""), ("text", "last", "Last name", "")], "_Add", check=check)
        if got is None:
            return

        def added(result):
            user_id = (result.get("user_ids") or [0])[0]
            if not user_id:
                self.announce("%s is not on Telegram yet." % got["first"].strip())
                return
            self.announce("%s is in your contacts." % self.model.user(user_id))
            self.write_to(user_id)
        self.ask({"@type": "importContacts", "contacts": [{
            "@type": "importedContact", "phone_number": got["phone"].strip(), "first_name": got["first"].strip(),
            "last_name": got["last"].strip()}]}, added)

    def contact_changed(self, user_id, gone=False):
        """In the list of your contacts, when it is there."""
        lst = self.contact_list
        if lst is None or lst.get_parent() is None or lst.row_of(user_id) is None:
            return
        if gone:
            lst.take(user_id)
        else:
            for key, words in self.user_items([user_id]):
                lst.put(key, words)

    def edit_contact(self, user_id):
        """Adds somebody to your contacts, or changes how they are called
        there."""
        u = self.model.users.get(user_id) or {}
        known = u.get("is_contact")
        fields = [("text", "first", "First name", u.get("first_name", "")),
                  ("text", "last", "Last name", u.get("last_name", ""))]
        if not known:
            fields.append(("check", "share", "Let them see my phone number", False))
        got = self.form("Change the name" if known else "New contact", fields, "_Save",
                        check=lambda v: "" if v["first"].strip() else "Type a first name.")
        if got is None:
            return
        self.ask({"@type": "addContact", "user_id": user_id, "contact": {
            "@type": "importedContact", "phone_number": u.get("phone_number", ""),
            "first_name": got["first"].strip(), "last_name": got["last"].strip()},
            "share_phone_number": got.get("share", False)}, lambda _r: self.contact_changed(user_id),
            done="Saved." if known else "%s is in your contacts." % got["first"].strip())

    def delete_contact(self, user_id):
        name = self.model.user(user_id)
        if self.question("Delete %s from your contacts?" % name, "The chat stays.", (("_Delete", 1),)):
            self.ask({"@type": "removeContacts", "user_ids": [user_id]},
                     lambda _r: self.contact_changed(user_id, gone=True),
                     done="%s is not in your contacts any more." % name)

    def write_to_username(self):
        name = self.ask_text("Write to a username", "Username", ok="_Open", about="Like @alice, or a t.me address.")
        if name and name.strip():
            name = name.strip()
            if "/" in name:
                self.follow_url(name)
            else:
                self.open_username(name.lstrip("@"))

    def open_user_info(self, user_id):
        self.ask({"@type": "createPrivateChat", "user_id": user_id, "force": False},
                 lambda chat: self.open_info(chat["id"]))

    # ----- new chats -----
    def new_group(self):
        got = self.form("New group", [("text", "name", "Name of the group", "")], "_Next",
                        check=lambda v: wording.name_wrong(v["name"]))
        if got is None:
            return
        name = got["name"]

        def people(ids):
            got = self.choose("Who comes into %s?" % name.strip(), self.user_items(ids), "_Make the group", many=True,
                              name="Contacts", none=True)
            if got is None:
                return

            def made(result):
                missing = (result.get("failed_to_add_members") or {}).get("failed_to_add_members") or []
                if missing:
                    self.announce("%s could not be added." % wording.user_list(
                        [f.get("user_id") for f in missing], self.model))
                self.open_chat(result["chat_id"])
            self.ask({"@type": "createNewBasicGroupChat", "user_ids": got, "title": name.strip(),
                      "message_auto_delete_time": 0}, made)
        self.with_contacts(people)

    def new_channel(self):
        got = self.form("New channel", [("text", "name", "Name of the channel", ""), ("long", "about", "About it", "")],
                        "_Make the channel", check=lambda v: wording.name_wrong(v["name"], v["about"]),
                        about="In a channel only you and its admins write; everybody else reads.")
        if got is None:
            return
        self.ask({"@type": "createNewSupergroupChat", "title": got["name"].strip(), "is_forum": False,
                  "is_channel": True, "description": got["about"].strip(), "message_auto_delete_time": 0,
                  "for_import": False}, lambda chat: self.open_chat(chat["id"]))

    def new_secret_chat(self):
        def people(ids):
            got = self.choose("Secret chat with", self.user_items(ids), "_Start", name="Contacts")
            if got:
                self.secret_chat(got[0])
        self.with_contacts(people)

    def secret_chat(self, user_id):
        self.ask({"@type": "createNewSecretChat", "user_id": user_id}, lambda chat: self.open_chat(chat["id"]))

    # ----- members -----
    def add_members(self, chat_id, then=None):
        """then(who): with the people who are in it now."""
        def people(ids):
            got = self.choose("Add to " + self.model.chat(chat_id), self.user_items(ids), "_Add", many=True,
                              name="Contacts")
            if not got:
                return
            # A small group takes one at a time, others some.
            large = self.model.type_of(chat_id).get("supergroup_id")
            some = 1 if not large else 100 if self.model.kind(chat_id) == "channel" else 20
            parts = [got[n:n + some] for n in range(0, len(got), some)]
            left, wrong = [], []

            def add(part):
                def answer(result):
                    if result.get("@type") == "error":
                        wrong.append(result)
                        left.extend(part)
                    left.extend(f.get("user_id") for f in result.get("failed_to_add_members") or [])
                    if parts:
                        add(parts.pop(0))
                        return
                    if then:
                        then([i for i in got if i not in left])
                    if not left:
                        self.announce("Added.")
                    else:
                        self.announce(wording.sentences([
                            "%s could not be added" % wording.user_list(left, self.model),
                            wording.error_words(wrong[0]) if wrong else "Send them the link of the %s." % (
                                "channel" if self.model.kind(chat_id) == "channel" else "group")]))
                q = {"@type": "addChatMembers", "user_ids": part} if large else {
                    "@type": "addChatMember", "user_id": part[0], "forward_limit": 100}
                self.app.client.request(dict(q, chat_id=chat_id), answer)
            add(parts.pop(0))
        self.with_contacts(people)

    def remove_member(self, chat_id, user_id, then=None):
        name = self.model.user(user_id)
        channel = self.model.kind(chat_id) == "channel"
        words = "Remove %s from %s?" % (name, self.model.chat(chat_id))
        if self.model.type_of(chat_id).get("supergroup_id"):
            answer = self.question(words, buttons=(("_Remove for good", 1), ("Remove, they may come _back", 2)))
        else:
            # A small group can't keep anybody out.
            answer = self.question(words, "They can come back when they have a link to the group.", (("_Remove", 2),))
        member = {"@type": "messageSenderUser", "user_id": user_id}
        if answer == 1:
            q = {"@type": "banChatMember", "banned_until_date": 0, "revoke_messages": False}
        elif answer == 2:
            q = {"@type": "setChatMemberStatus", "status": {"@type": "chatMemberStatusLeft"}}
        else:
            return
        self.ask(dict(q, chat_id=chat_id, member_id=member), then,
                 done="%s is not in the %s any more." % (name, "channel" if channel else "group"))

    def join_requests(self, chat_id):
        """People who want to come into a group or channel."""
        def show(result):
            requests = result.get("requests") or []

            def answer(user_id, yes):
                self.ask({"@type": "processChatJoinRequest", "chat_id": chat_id, "user_id": user_id, "approve": yes},
                         lambda _r: lists[0].take(user_id) if lists[0].get_parent() is not None else None,
                         done="%s %s." % (self.model.user(user_id), "is in" if yes else "was turned away"))
            lists = []

            def fill(box):
                lists[:] = [PageList(self, "Requests", [(r["user_id"], ", ".join(x for x in (
                    self.model.user(r["user_id"]), wording.time_words(r.get("date")), r.get("bio")) if x))
                    for r in requests], open_row=lambda u: answer(u, True),
                    buttons=(("Let them in", lambda u: answer(u, True), "Enter"),
                             ("Turn them away", lambda u: answer(u, False)), ("Info", self.open_user_info)),
                    empty="Nobody is waiting.")]
                box.pack_start(lists[0], True, True, 0)
            self.open_page("Who wants to join " + self.model.chat(chat_id), fill)
        self.ask({"@type": "getChatJoinRequests", "chat_id": chat_id, "invite_link": "", "query": "", "limit": 100},
                 show)

    # ----- the menu of the open chat -----
    def header_menu(self):
        if self.current_chat:
            menus.popup(self.open_chat_menu(self.current_chat), self.options_button)

    def open_chat_menu(self, chat_id):
        """What the button beside the chat's name does, as in Unigram; after
        it comes what the menu of the chat in the list has."""
        m = self.model
        c = m.chats.get(chat_id) or {}
        me = m.user_of(chat_id) == m.me and m.is_private(chat_id)
        user = m.user_info(chat_id)
        person = m.is_private(chat_id) and not me and not m.is_bot(chat_id)
        runs = m.my_status(chat_id).get("@type") in ("chatMemberStatusCreator", "chatMemberStatusAdministrator")
        channel = m.kind(chat_id) == "channel"
        delete = c.get("message_auto_delete_time", 0)
        choices = list(DELETE_AFTER)
        if delete and delete not in dict(choices):
            choices.append((delete, "After " + wording.span_words(delete)))
        return [
            ("Search", self.key_find, keys.shortcut("find")),
            m.is_forum(chat_id) and ("Topics", self.key_to_topics, keys.shortcut("to_topics")),
            m.is_forum(chat_id) and ("Show as topics" if not c.get("view_as_topics") else "Show as one chat",
                                     lambda: self.view_as_topics(chat_id, not c.get("view_as_topics"))),
            me and ("Saved Messages by chat", self.open_saved, keys.shortcut("to_topics")),
            self.pinned and ("Pinned messages...", self.all_pinned),
            c.get("has_scheduled_messages") and ("Reminders" if me else "Scheduled messages", self.open_scheduled),
            not m.open_topic and ("Go to a day...", self.go_to_day), None,
            runs and ("Manage the %s..." % m.kind(chat_id), lambda: self.open_manage(chat_id)),
            not m.is_private(chat_id) and m.may_invite(chat_id) and (
                "Add members...", lambda: self.add_members(chat_id)),
            (c.get("pending_join_requests") or {}).get("total_count") and (
                "Who wants to join", lambda: self.join_requests(chat_id)),
            person and ("Change the contact..." if user.get("is_contact") else "Add to contacts...",
                        lambda: self.edit_contact(m.user_of(chat_id))),
            person and not m.is_secret(chat_id) and ("Secret chat", lambda: self.secret_chat(m.user_of(chat_id))),
            (m.is_private(chat_id) and not me or m.may(chat_id, "can_change_info")) and (
                "Delete messages by themselves", [menus.Check(words, seconds == delete, lambda s=seconds: self.ask(
                    {"@type": "setChatMessageAutoDeleteTime", "chat_id": chat_id, "message_auto_delete_time": s},
                    done=dict(choices)[s] + "."), radio=True) for seconds, words in choices]),
            channel and m.full_of(chat_id).get("linked_chat_id") and (
                "The group for its comments", lambda: self.open_chat(m.full_of(chat_id)["linked_chat_id"])),
            c.get("can_be_reported") and not runs and ("Report...", lambda: self.report_chat(chat_id)),
            None] + self.chat_menu(chat_id)

    def view_as_topics(self, chat_id, on):
        self.ask({"@type": "toggleChatViewAsTopics", "chat_id": chat_id, "view_as_topics": on},
                 done="Shown as topics." if on else "Shown as one chat.")

    def all_pinned(self):
        """All pinned messages as a list."""
        chat_id = self.current_chat
        items = [(m["id"], self.model.message_words(m)) for m in self.pinned]
        buttons = [("Go to the message", self.go_from_page, "Enter")]
        if self.model.may_pin(chat_id):
            buttons.append(("Unpin", lambda i: self.unpin(chat_id, i)))

        def fill(box):
            box.pack_start(PageList(self, "Pinned messages", items, open_row=self.go_from_page, buttons=buttons),
                           True, True, 0)
            if self.model.may_pin(chat_id) and len(items) > 1 and unpin:
                self.add_button(box, "Unpin all...", unpin_all)

        # In a topic only what is pinned there; and never those of the
        # whole group from the comments of one post.
        topic = (self.model.open_topic or {}).get("forum_topic_id")
        unpin = {"@type": "unpinAllForumTopicMessages", "chat_id": chat_id, "forum_topic_id": topic} if topic else \
            None if self.model.open_topic else {"@type": "unpinAllChatMessages", "chat_id": chat_id}

        def unpin_all():
            if self.question("Unpin all messages?", buttons=(("_Unpin all", 1),)):
                self.ask(unpin, lambda _r: self.page_back(), done="Unpinned.")
        self.open_page("Pinned messages", fill)

    def unpin(self, chat_id, message_id):
        self.ask({"@type": "unpinChatMessage", "chat_id": chat_id, "message_id": message_id}, done="Unpinned.")

    def go_from_page(self, message_id):
        self.pages = []
        self.show_right("chat")
        self.go_to_message(message_id)

    def go_to_day(self):
        """The first message of a day."""
        got = self.form("Go to a day", [("text", "day", "Day", "", "Like 12/24/2026, or December 24")], "_Go",
                        check=lambda v: "" if wording.parse_day(v["day"]) else "Type a day, like 12/24/2026.")
        if got is None:
            return
        day = wording.parse_day(got["day"])
        stamp = int(time.mktime(day.timetuple()))
        turn = self.turn

        def found(result):
            """The last message before that day; 404 when there is none:
            then the chat began on that day, or later."""
            if turn != self.turn:
                return
            if result.get("@type") == "message":
                self.go_to_message(result["id"], since=stamp)
            elif result.get("code") == 404:
                self.go_to_message(FIRST_MESSAGE, since=stamp)
            else:
                self.announce(wording.error_words(result))
        # (Telegram counts seconds in 31 bits: until 2038.)
        self.app.client.request({"@type": "getChatMessageByDate", "chat_id": self.current_chat,
                                 "date": min(stamp - 1, 2 ** 31 - 1)}, found)

    # ----- scheduled messages -----
    def open_scheduled(self):
        chat_id = self.current_chat
        mine = self.model.user_of(chat_id) == self.model.me

        def show(result):
            self.model.keep_scheduled(chat_id, result.get("messages") or [])
            found = {m["id"]: m for m in sorted(result.get("messages") or [], key=lambda m: m["id"])}
            lists = []

            def send_now(i):
                self.ask({"@type": "editMessageSchedulingState", "chat_id": chat_id, "message_id": i,
                          "scheduling_state": None}, lambda _r: lists[0].take(i), done="Sent.")

            def later(i):
                plan = found[i].get("scheduling_state") or {}
                when = self.choose_time("Another time", "_Save", at=plan.get("send_date", 0))
                if when:
                    self.ask({"@type": "editMessageSchedulingState", "chat_id": chat_id, "message_id": i,
                              "scheduling_state": {"@type": "messageSchedulingStateSendAtDate", "send_date": when,
                                                   "repeat_period": 0}},
                             lambda _r: self.open_scheduled(), done="Saved.")

            def drop(i):
                if self.question("Delete this message?", buttons=(("_Delete", 1),)):
                    self.ask({"@type": "deleteMessages", "chat_id": chat_id, "message_ids": [i], "revoke": True},
                             lambda _r: lists[0].take(i), done="Deleted.")

            def fill(box):
                lists[:] = [PageList(self, "Scheduled messages", [
                    (i, self.model.message_words(m)) for i, m in found.items()], open_row=later,
                    buttons=(("Another time...", later, "Enter"), ("Send now", send_now), ("Delete...", drop)),
                    empty="Nothing is waiting to be sent.")]
                box.pack_start(lists[0], True, True, 0)
            self.open_page("Reminders" if mine else "Scheduled messages", fill)
        self.ask({"@type": "getChatScheduledMessages", "chat_id": chat_id}, show)
