# Sona Telegram: groups with topics (forums): the list of topics, and one
# topic open like a chat.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

from . import wording
from .pages import PageList


class Topics:
    """Topics of a group (a part of window.Window)."""

    def topic_name(self, topic):
        kind = (topic or {}).get("@type")
        if kind == "messageTopicForum":
            info = (self.model.topic(self.current_chat) or {}).get("info") or {}
            return info.get("name") or "a topic"
        if kind == "messageTopicThread":
            return "Comments"
        return ""

    def topic_words(self, chat_id, tid):
        """A topic's row: its name, what is new in it, its last message."""
        t = (self.model.topics.get(chat_id) or {}).get(tid) or {}
        info = t.get("info") or {}
        last = t.get("last_message") or {}
        unread = t.get("unread_count", 0)
        head = ", ".join(x for x in (
            info.get("name", ""), "pinned" if t.get("is_pinned") else "", "closed" if info.get("is_closed") else "",
            wording.plural(unread, "new message") if unread else "",
            wording.plural(t.get("unread_mention_count", 0), "mention") if t.get("unread_mention_count") else "",
            "muted" if (t.get("notification_settings") or {}).get("mute_for", 0) else "") if x)
        return wording.sentences([head, wording.preview_words(last, self.model, False),
                                  wording.time_words(last.get("date")) if last else ""])

    def key_to_topics(self):
        if not self.need_chat():
            return
        if not self.model.is_forum(self.current_chat):
            self.announce("This chat has no topics.")
            return
        self.open_topics(self.current_chat)

    def open_topics(self, chat_id, leave=False):
        """The list of a group's topics, as a page. With leave, the open
        topic is closed: you come from it, and go on to the chats."""
        def got(result):
            known = self.model.topics.setdefault(chat_id, {})
            order = []
            for t in result.get("topics") or []:
                tid = (t.get("info") or {}).get("forum_topic_id")
                known[tid] = t
                order.append(tid)
            manage = self.model.may(chat_id, "can_manage_topics")
            here = (self.model.open_topic or {}).get("forum_topic_id") if self.current_chat == chat_id else None
            if leave and self.current_chat == chat_id:
                self.leave_chat()
                self.show_right("none")

            def go(tid):
                self.open_chat(chat_id, topic={"@type": "messageTopicForum", "forum_topic_id": tid})

            def fill(box):
                lst = PageList(self, "Topics of " + self.model.chat(chat_id),
                               [(tid, self.topic_words(chat_id, tid)) for tid in order], open_row=go,
                               entries=lambda tid: self.topic_entries(chat_id, tid), search=len(order) > 12,
                               buttons=(("Open", go, "Enter"),), empty="There are no topics yet.")
                box.pack_start(lst, True, True, 0)
                self.topic_list = (chat_id, lst)
                if manage or ((self.model.chats.get(chat_id) or {}).get("permissions") or {}).get("can_create_topics"):
                    self.add_button(box, "New topic...", lambda: self.new_topic(chat_id))
                self.add_button(box, "All messages of the group", lambda: self.open_chat(chat_id, topic={}))
                row = lst.row_of(here)
                if row is not None:
                    lst.list.select_row(row)
            self.open_page("Topics of " + self.model.chat(chat_id), fill)
        self.ask({"@type": "getForumTopics", "chat_id": chat_id, "query": "", "offset_date": 0,
                  "offset_message_id": 0, "offset_forum_topic_id": 0, "limit": 100}, got)

    def topic_changed(self, chat_id, tid):
        """New words for the topic's row, when the list is there."""
        shown, lst = getattr(self, "topic_list", (0, None))
        if chat_id == shown and lst.get_parent() is not None and lst.row_of(tid) is not None:
            lst.put(tid, self.topic_words(chat_id, tid))

    def topic_entries(self, chat_id, tid):
        t = (self.model.topics.get(chat_id) or {}).get(tid) or {}
        info = t.get("info") or {}
        manage = self.model.may(chat_id, "can_manage_topics")
        mine = info.get("is_outgoing")
        q = {"chat_id": chat_id, "forum_topic_id": tid}
        muted = (t.get("notification_settings") or {}).get("mute_for", 0) > 0
        again = lambda _r: self.open_topics(chat_id)  # noqa: E731
        return [
            ("Open", lambda: self.open_chat(chat_id, topic={"@type": "messageTopicForum", "forum_topic_id": tid})),
            manage and ("Unpin" if t.get("is_pinned") else "Pin", lambda: self.ask(
                dict(q, **{"@type": "toggleForumTopicIsPinned", "is_pinned": not t.get("is_pinned")}), again)),
            ("Unmute" if muted else "Mute", lambda: self.ask(dict(q, **{
                "@type": "setForumTopicNotificationSettings", "notification_settings": dict(
                    t.get("notification_settings") or {}, **{"@type": "chatNotificationSettings",
                                                             "use_default_mute_for": False,
                                                             "mute_for": 0 if muted else 366 * 86400})}),
                done="Unmuted." if muted else "Muted.")),
            (manage or mine) and ("Change the name...", lambda: self.rename_topic(chat_id, tid)),
            (manage or mine) and ("Open it again" if info.get("is_closed") else "Close it", lambda: self.ask(
                dict(q, **{"@type": "toggleForumTopicIsClosed", "is_closed": not info.get("is_closed")}), again)),
            None, self.model.may(chat_id, "can_delete_messages") and not info.get("is_general") and (
                "Delete...", lambda: self.delete_topic(chat_id, tid))]

    def new_topic(self, chat_id):
        name = self.ask_text("New topic", "Name of the topic", ok="_Make it")
        if name and name.strip():
            self.ask({"@type": "createForumTopic", "chat_id": chat_id, "name": name.strip(), "is_name_implicit": False,
                      "icon": {"@type": "forumTopicIcon", "color": 0x6FB9F0, "custom_emoji_id": "0"}},
                     lambda info: self.open_chat(chat_id, topic={"@type": "messageTopicForum",
                                                                 "forum_topic_id": info["forum_topic_id"]}))

    def rename_topic(self, chat_id, tid):
        info = ((self.model.topics.get(chat_id) or {}).get(tid) or {}).get("info") or {}
        name = self.ask_text("Change the name", "Name of the topic", info.get("name", ""), "_Save")
        if name and name.strip():
            self.ask({"@type": "editForumTopic", "chat_id": chat_id, "forum_topic_id": tid, "name": name.strip(),
                      "edit_icon_custom_emoji": False, "icon_custom_emoji_id": "0"},
                     lambda _r: self.open_topics(chat_id), done="Saved.")

    def delete_topic(self, chat_id, tid):
        info = ((self.model.topics.get(chat_id) or {}).get(tid) or {}).get("info") or {}
        if self.question("Delete the topic %s?" % info.get("name", ""), "All its messages go, for everyone. "
                         "This can't be undone.", (("_Delete", 1),)):
            self.ask({"@type": "deleteForumTopic", "chat_id": chat_id, "forum_topic_id": tid},
                     lambda _r: self.open_topics(chat_id), done="Deleted.")
