# Sona Telegram: groups with topics (forums): the list of topics, and one
# topic open like a chat. Saved Messages have something like it: what you
# saved from each chat.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

from . import wording
from .pages import PageList


class Topics:
    """Topics of a group (a part of window.Window)."""

    topic_list = (0, None)      # the group whose topics are shown, and its PageList

    def topic_name(self, topic):
        kind = (topic or {}).get("@type")
        if kind == "messageTopicForum":
            info = (self.model.topic(self.current_chat) or {}).get("info") or {}
            return info.get("name") or "a topic"
        if kind == "messageTopicSavedMessages":
            return self.saved_name(topic["saved_messages_topic_id"])
        return "Comments"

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
        if self.current_chat == self.model.me:
            self.open_saved()
            return
        if not self.model.is_forum(self.current_chat):
            self.announce("This chat has no topics.")
            return
        self.open_topics(self.current_chat)

    def open_topics(self, chat_id, leave=False):
        """The list of a group's topics, as a page. With leave, the open
        topic is closed: you come from it, and go on to the chats."""
        order = []

        def ask(then, date=0, message_id=0, topic_id=0):
            self.ask({"@type": "getForumTopics", "chat_id": chat_id, "query": "", "offset_date": date,
                      "offset_message_id": message_id, "offset_forum_topic_id": topic_id, "limit": 100}, then)

        def keep(result):
            """Keeps the topics that came; those that are new here."""
            new = [tid for tid in (self.model.keep_topic(chat_id, t) for t in result.get("topics") or [])
                   if tid not in order]
            order.extend(new)
            total = result.get("total_count", 0)
            if new and not 0 < total <= len(order):
                ask(more, result.get("next_offset_date", 0), result.get("next_offset_message_id", 0),
                    result.get("next_offset_forum_topic_id", 0))
            return new

        def more(result):
            """A large group gives its topics a hundred at a time: the rest
            comes while you are on the list."""
            shown, lst = self.topic_list
            if shown == chat_id and lst.get_parent() is not None:
                for tid in keep(result):
                    lst.put(tid, self.topic_words(chat_id, tid))

        def got(result):
            keep(result)
            self.not_marked(chat_id)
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
                self.voice_in_topics(box, chat_id)
                row = lst.row_of(here)
                if row is not None:
                    lst.list.select_row(row)
            self.open_page("Topics of " + self.model.chat(chat_id), fill)
        ask(got)

    def topic_changed(self, chat_id, tid):
        """New words for the topic's row, when the list is there."""
        shown, lst = self.topic_list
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
            t.get("unread_count") and ("Mark as read", lambda: self.topic_seen(chat_id, tid, True)),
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

    def topic_seen(self, chat_id, tid, say=False):
        """All messages of a topic count as read."""
        topic = self.model.topic_record(chat_id, tid)
        last = (topic.get("last_message") or {}).get("id")
        if last and topic.get("unread_count"):
            self.model.topic_read(topic, last)
            self.ask({"@type": "viewMessages", "chat_id": chat_id, "message_ids": [last],
                      "source": {"@type": "messageSourceForumTopicHistory"}, "force_read": True},
                     done="Marked as read." if say else "")
            self.topic_changed(chat_id, tid)

    def topics_seen(self, chat_id):
        """All messages in all topics of a group count as read."""
        def got(result):
            for t in result.get("topics") or []:
                self.topic_seen(chat_id, self.model.keep_topic(chat_id, t))
        self.ask({"@type": "getForumTopics", "chat_id": chat_id, "query": "", "offset_date": 0,
                  "offset_message_id": 0, "offset_forum_topic_id": 0, "limit": 100}, got, fail=False)

    def ask_topic_name(self, title, name="", ok="_Save"):
        got = self.form(title, [("text", "name", "Name of the topic", name)], ok,
                        check=lambda v: wording.name_wrong(v["name"]))
        return got["name"].strip() if got else ""

    def new_topic(self, chat_id):
        name = self.ask_topic_name("New topic", ok="_Make it")
        if name:
            self.ask({"@type": "createForumTopic", "chat_id": chat_id, "name": name, "is_name_implicit": False,
                      "icon": {"@type": "forumTopicIcon", "color": 0x6FB9F0, "custom_emoji_id": "0"}},
                     lambda info: self.open_chat(chat_id, topic={"@type": "messageTopicForum",
                                                                 "forum_topic_id": info["forum_topic_id"]}))

    def rename_topic(self, chat_id, tid):
        info = ((self.model.topics.get(chat_id) or {}).get(tid) or {}).get("info") or {}
        name = self.ask_topic_name("Change the name", info.get("name", ""))
        if name:
            self.ask({"@type": "editForumTopic", "chat_id": chat_id, "forum_topic_id": tid, "name": name,
                      "edit_icon_custom_emoji": False, "icon_custom_emoji_id": "0"},
                     lambda _r: self.open_topics(chat_id), done="Saved.")

    def delete_topic(self, chat_id, tid):
        info = ((self.model.topics.get(chat_id) or {}).get(tid) or {}).get("info") or {}
        if self.question("Delete the topic %s?" % info.get("name", ""), "All its messages go, for everyone. "
                         "This can't be undone.", (("_Delete", 1),)):
            self.ask({"@type": "deleteForumTopic", "chat_id": chat_id, "forum_topic_id": tid},
                     lambda _r: self.open_topics(chat_id), done="Deleted.")

    # ----- Saved Messages, by where they are from -----
    def saved_name(self, tid):
        kind = (self.model.saved.get(tid) or {}).get("type") or {}
        if kind.get("@type") == "savedMessagesTopicTypeSavedFromChat":
            return "Saved from " + self.model.chat(kind.get("chat_id"))
        if kind.get("@type") == "savedMessagesTopicTypeAuthorHidden":
            return "Saved from people who hide their account"
        return "My notes"

    def saved_words(self, tid):
        t = self.model.saved.get(tid) or {}
        last = t.get("last_message") or {}
        return wording.sentences([self.saved_name(tid) + (", pinned" if t.get("is_pinned") else ""),
                                  wording.preview_words(last, self.model, False),
                                  wording.time_words(last.get("date")) if last else ""])

    def open_saved(self, leave=False):
        """What you saved, by chat, as a page."""
        chat_id = self.model.me

        def more(then=None):
            # They come as updates, also when all are here (an error).
            self.app.client.request({"@type": "loadSavedMessagesTopics", "limit": 100}, then)

        def show(_result):
            here = (self.model.open_topic or {}).get("saved_messages_topic_id")
            if leave and self.current_chat == chat_id:
                self.leave_chat()
                self.show_right("none")

            def go(tid):
                self.open_chat(chat_id, topic={"@type": "messageTopicSavedMessages", "saved_messages_topic_id": tid})

            def fill(box):
                order = sorted(self.model.saved, key=lambda t: int(self.model.saved[t]["order"]), reverse=True)
                self.saved_list = PageList(self, "Saved from", [(t, self.saved_words(t)) for t in order], open_row=go,
                                           entries=lambda t: self.saved_entries(t, go), search=len(order) > 12,
                                           buttons=(("Open", go, "Enter"),), empty="You saved nothing yet.", more=more)
                box.pack_start(self.saved_list, True, True, 0)
                self.add_button(box, "All Saved Messages", lambda: self.open_chat(chat_id, topic={}))
                row = self.saved_list.row_of(here)
                if row is not None:
                    self.saved_list.list.select_row(row)
            self.open_page("Saved Messages by chat", fill)
        more(show)

    def saved_changed(self, tid):
        """New words for its row, when the list is there."""
        lst = getattr(self, "saved_list", None)
        if lst is None or lst.get_parent() is None:
            return
        if tid in self.model.saved:
            lst.put(tid, self.saved_words(tid))
        else:
            lst.take(tid)

    def saved_entries(self, tid, go):
        pinned = (self.model.saved.get(tid) or {}).get("is_pinned")
        q = {"saved_messages_topic_id": tid}
        return [
            ("Open", lambda: go(tid), "Enter"),
            ("Unpin" if pinned else "Pin", lambda: self.ask(
                dict(q, **{"@type": "toggleSavedMessagesTopicIsPinned", "is_pinned": not pinned}),
                done="Unpinned." if pinned else "Pinned.")),
            None, ("Delete...", lambda: self.question("Delete all of this? " + self.saved_name(tid) + ".",
                                                      "The messages go from Saved Messages. This can't be undone.",
                                                      (("_Delete", 1),)) and self.ask(
                dict(q, **{"@type": "deleteSavedMessagesTopicHistory"}), done="Deleted."))]
