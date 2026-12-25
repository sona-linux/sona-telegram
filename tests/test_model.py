# The rules of the real Telegram that the model goes by: which new
# messages you are told of, what counts as read, where you may write.
# They were read in TDLib's own source; the names in the comments are its.

import time
import unittest

import helpers  # noqa: F401  (finds the program)
from sona_telegram import model, settings
from standin_world import M

ME, ALICE, BOB = 1, 2, 3
GROUP, FORUM, BASIC = -1000000000001, -1000000000002, -5
NOW = int(time.time())


def text(words):
    return {"@type": "messageText", "text": {"@type": "formattedText", "text": words}}


def notify(mute=None, **more):
    return dict({"use_default_mute_for": mute is None, "mute_for": mute or 0}, **more)


def in_topic(number):
    return {"@type": "messageTopicForum", "forum_topic_id": number}


class Rules(unittest.TestCase):
    def setUp(self):
        m = self.m = model.Model()
        m.me = ME
        for uid, name in ((ME, "Sam"), (ALICE, "Alice"), (BOB, "Bob")):
            m.apply({"@type": "updateUser", "user": {"id": uid, "first_name": name}})
            self.chat(uid, name, {"@type": "chatTypePrivate", "user_id": uid})
        self.supergroup(1, date=NOW - 1000)
        self.supergroup(2, is_forum=True)
        m.apply({"@type": "updateBasicGroup", "basic_group": {
            "id": 5, "is_active": True, "status": {"@type": "chatMemberStatusMember"}}})
        self.chat(GROUP, "Readers", {"@type": "chatTypeSupergroup", "supergroup_id": 1})
        self.chat(FORUM, "Topics", {"@type": "chatTypeSupergroup", "supergroup_id": 2})
        self.chat(BASIC, "Friends", {"@type": "chatTypeBasicGroup", "basic_group_id": 5})

    def chat(self, chat_id, title, kind, **more):
        self.m.apply({"@type": "updateNewChat", "chat": dict({
            "id": chat_id, "title": title, "type": kind, "notification_settings": notify(),
            "last_read_inbox_message_id": 0, "unread_count": 0,
            "permissions": {"can_send_basic_messages": True}}, **more)})

    def supergroup(self, number, status="Member", **more):
        self.m.apply({"@type": "updateSupergroup", "supergroup": dict({
            "id": number, "status": {"@type": "chatMemberStatus" + status}}, **more)})

    def message(self, chat_id=GROUP, number=100, sender=ALICE, words="Hello", **more):
        return dict({"@type": "message", "id": M(number), "chat_id": chat_id, "date": NOW, "content": text(words),
                     "sender_id": {"@type": "messageSenderUser", "user_id": sender}}, **more)

    def rings(self, *args, **more):
        return self.m.rings(self.message(*args, **more))

    # ----- which ones you are told of (is_message_notification_disabled) -----
    def test_the_usual_ones(self):
        for chat_id in (ALICE, GROUP, BASIC):
            self.assertTrue(self.rings(chat_id), chat_id)
        self.assertFalse(self.rings(is_outgoing=True))
        self.assertFalse(self.rings(content={"@type": "messageUnsupported"}))
        self.assertFalse(self.rings(import_info={"@type": "messageImportInfo"}))

    def test_saved_messages_are_silent(self):
        self.assertFalse(self.rings(ME))

    def test_groups_you_are_not_in(self):
        for kind in ("Left", "Banned"):
            self.supergroup(1, kind)
            self.assertFalse(self.rings(), kind)
        self.supergroup(1, date=NOW + 50)
        self.assertFalse(self.rings(), "from before you joined")
        self.m.apply({"@type": "updateBasicGroup", "basic_group": {
            "id": 5, "is_active": False, "status": {"@type": "chatMemberStatusMember"}}})
        self.assertFalse(self.rings(BASIC), "a group that became another one")

    def test_a_muted_group(self):
        self.m.chats[GROUP]["notification_settings"] = notify(1000)
        self.assertFalse(self.rings())
        self.assertTrue(self.rings(contains_unread_mention=True))
        self.m.chats[ALICE]["notification_settings"] = notify(1000)
        self.assertFalse(self.rings(contains_unread_mention=True), "by somebody you muted")
        self.assertTrue(self.rings(sender=BOB, contains_unread_mention=True))
        self.m.chats[GROUP]["notification_settings"] = notify(
            1000, use_default_disable_mention_notifications=False, disable_mention_notifications=True)
        self.assertFalse(self.rings(sender=BOB, contains_unread_mention=True), "you switched that off")

    def test_read_on_another_device(self):
        self.m.chats[GROUP]["last_read_inbox_message_id"] = M(100)
        self.assertFalse(self.rings())
        self.assertTrue(self.rings(number=101))

    # ----- topics -----
    def topic(self, number, last, unread, read, **more):
        self.m.keep_topic(FORUM, dict({
            "@type": "forumTopic", "info": {"forum_topic_id": number, "name": "T%d" % number}, "unread_count": unread,
            "last_read_inbox_message_id": M(read), "last_message": self.message(FORUM, last),
            "notification_settings": notify()}, **more))

    def test_a_topic_has_its_own_setting(self):
        self.topic(3, 90, 0, 90, notification_settings=notify(1000))
        self.topic(4, 91, 0, 91)
        self.assertFalse(self.rings(FORUM, topic_id=in_topic(3)))
        self.assertTrue(self.rings(FORUM, topic_id=in_topic(4)))
        self.assertTrue(self.m.topic_known(self.message(FORUM, topic_id=in_topic(3))))
        self.assertFalse(self.m.topic_known(self.message(FORUM, topic_id=in_topic(7))))
        # The other way round: a muted group, one topic that is not.
        self.m.chats[FORUM]["notification_settings"] = notify(1000)
        self.topic(4, 91, 0, 91, notification_settings=notify(0))
        self.assertTrue(self.rings(FORUM, topic_id=in_topic(4)))

    def test_a_topic_counts_by_itself(self):
        """updateForumTopic has neither the last message nor the count."""
        m = self.m
        self.topic(3, 90, 2, 80)
        topic = m.topic_record(FORUM, 3)
        events = m.apply({"@type": "updateNewMessage", "message": self.message(FORUM, 100, topic_id=in_topic(3))})
        self.assertEqual((events[0], events[1][0]), (("topic", FORUM, 3), "new"))
        self.assertEqual((topic["unread_count"], topic["last_message"]["id"]), (3, M(100)))
        m.apply({"@type": "updateNewMessage", "message": self.message(
            FORUM, 101, sender=ME, is_outgoing=True, topic_id=in_topic(3))})
        self.assertEqual((topic["unread_count"], topic["last_message"]["id"]), (3, M(101)))
        # Read to the end on another device.
        m.apply({"@type": "updateForumTopic", "chat_id": FORUM, "forum_topic_id": 3,
                 "last_read_inbox_message_id": M(101), "notification_settings": notify()})
        self.assertEqual(topic["unread_count"], 0)

    def test_a_draft_that_was_sent_is_gone(self):
        self.topic(3, 90, 0, 90, draft_message={"content": text("Half")})
        self.m.open_chat, self.m.open_topic = FORUM, in_topic(3)
        self.assertTrue(self.m.draft(FORUM))
        self.m.apply({"@type": "updateForumTopic", "chat_id": FORUM, "forum_topic_id": 3,
                      "last_read_inbox_message_id": M(90), "notification_settings": notify()})
        self.assertIsNone(self.m.draft(FORUM))

    def test_reading_a_topic(self):
        m = self.m
        self.topic(3, 103, 3, 100)
        m.open_chat, m.open_topic = FORUM, in_topic(3)
        m.add_history(FORUM, [self.message(FORUM, n, topic_id=in_topic(3)) for n in range(98, 104)])
        self.assertEqual(m.first_unread(FORUM)["id"], M(101))
        m.read_to(FORUM, M(102))
        self.assertEqual((m.counts(FORUM)["unread_count"], m.last_read(FORUM)), (1, M(102)))
        self.assertEqual(m.first_unread(FORUM)["id"], M(103))
        m.read_to(FORUM, M(103))
        self.assertEqual(m.counts(FORUM)["unread_count"], 0)

    # ----- comments (messageThreadInfo) -----
    def test_comments(self):
        m = self.m
        thread = {"@type": "messageTopicThread", "message_thread_id": M(50)}
        m.open_chat, m.open_topic = GROUP, thread
        m.thread = {"@type": "messageThreadInfo", "unread_message_count": 2, "reply_info": {
            "last_read_inbox_message_id": 0}, "draft_message": {"content": text("Half")}}
        m.add_history(GROUP, [self.message(GROUP, 50, topic_id=thread)] + [
            self.message(GROUP, n, topic_id=thread) for n in (60, 70)])
        # Never read: at the first comment, not at the post above it.
        self.assertEqual(m.first_unread(GROUP)["id"], M(60))
        self.assertTrue(m.draft(GROUP))
        m.read_to(GROUP, M(60))
        self.assertEqual((m.counts(GROUP)["unread_count"], m.first_unread(GROUP)["id"]), (1, M(70)))
        self.assertEqual(m.chats[GROUP]["last_read_inbox_message_id"], 0)        # the group's own place stays
        m.apply({"@type": "updateNewMessage", "message": self.message(GROUP, 80, topic_id=thread)})
        self.assertEqual(m.counts(GROUP)["unread_count"], 2)

    # ----- what is seen only by looking at it -----
    def test_news(self):
        m = self.m
        m.open_chat = GROUP
        m.add_history(GROUP, [self.message(GROUP, 10, contains_unread_mention=True), self.message(GROUP, 11)])
        one, other = m.find(M(10)), m.find(M(11))
        self.assertTrue(m.has_news(one) and not m.has_news(other))
        m.apply({"@type": "updateMessageMentionRead", "chat_id": GROUP, "message_id": M(10), "unread_mention_count": 0})
        self.assertFalse(m.has_news(one))
        events = m.apply({"@type": "updateMessageUnreadReactions", "chat_id": GROUP, "message_id": M(11),
                          "unread_reactions": [{"@type": "unreadReaction"}], "unread_reaction_count": 1})
        self.assertIn(("changed", GROUP, M(11)), events)
        self.assertTrue(m.has_news(other))
        # All seen at once, on another device: Telegram only says none is left.
        m.apply({"@type": "updateChatUnreadReactionCount", "chat_id": GROUP, "unread_reaction_count": 0})
        self.assertFalse(m.has_news(other))

    # ----- where you may write -----
    def test_writing_without_joining(self):
        m = self.m
        self.assertFalse(m.can_write(GROUP))
        self.supergroup(1, "Left", join_to_send_messages=False, has_linked_chat=True)
        self.assertFalse(m.can_write(GROUP), "the group for a channel's comments")
        m.chats[GROUP]["permissions"] = {"can_send_basic_messages": False}
        self.assertEqual(m.can_write(GROUP), "banned")
        self.supergroup(1, "Left", join_to_send_messages=True)
        self.assertEqual(m.can_write(GROUP), "join")
        self.assertTrue(m.outside(GROUP) and not m.outside(FORUM) and not m.outside(ALICE))

    def test_rights_that_change(self):
        m = self.m
        self.supergroup(1, "Member")
        before = m.rights_in(GROUP)
        m.apply({"@type": "updateChatTitle", "chat_id": GROUP, "title": "Readers and writers"})
        self.assertEqual(m.rights_in(GROUP), before, "its name says nothing about your rights")
        for change in (
                {"@type": "updateChatPermissions", "chat_id": GROUP, "permissions": {"can_pin_messages": True}},
                {"@type": "updateChatHasProtectedContent", "chat_id": GROUP, "has_protected_content": True},
                {"@type": "updateSupergroup", "supergroup": {
                    "id": 1, "status": {"@type": "chatMemberStatusAdministrator", "rights": {}}}},
                {"@type": "updateOption", "name": "is_premium", "value": {
                    "@type": "optionValueBoolean", "value": True}}):
            m.apply(change)
            self.assertNotEqual(m.rights_in(GROUP), before, change["@type"])
            before = m.rights_in(GROUP)

    def test_what_can_be_edited(self):
        mine, theirs = self.message(is_outgoing=True), self.message()
        self.assertEqual(model.editable(mine)[0], "text")
        self.assertEqual(model.editable(theirs), ("", None))
        self.assertEqual(model.editable(theirs, {"can_be_edited": True})[0], "text", "an admin, and a post")
        self.assertEqual(model.editable(mine, {"can_be_edited": False}), ("", None), "too old")
        self.assertEqual(model.editable(None), ("", None))
        for content, kind, words in (
                ({"@type": "messageAnimatedEmoji", "emoji": "\U0001F389"}, "text", "\U0001F389"),
                ({"@type": "messagePhoto"}, "caption", ""),
                ({"@type": "messageVideo", "caption": {"@type": "formattedText", "text": "Look"}}, "caption", "Look")):
            got = model.editable(dict(mine, content=content))
            self.assertEqual((got[0], got[1]["text"]), (kind, words))
        self.assertEqual(model.editable(dict(mine, content={"@type": "messagePoll"})), ("", None))

    # ----- the row of a chat -----
    def test_how_your_last_message_stands(self):
        def words(**more):
            self.m.apply({"@type": "updateChatLastMessage", "chat_id": ALICE, "last_message": self.message(
                ALICE, 100, ME, is_outgoing=True, **more)})
            return self.m.chat_words(ALICE)
        self.assertIn("Sending", words(sending_state={"@type": "messageSendingStatePending"}))
        self.assertIn("Not sent", words(sending_state={"@type": "messageSendingStateFailed"}))
        self.assertIn("Sent ", words())
        self.m.apply({"@type": "updateChatReadOutbox", "chat_id": ALICE, "last_read_outbox_message_id": M(100)})
        self.assertIn("Seen, ", self.m.chat_words(ALICE))

    def test_lists_that_are_not_loaded(self):
        m = self.m
        family = {"@type": "chatListFolder", "chat_folder_id": 7}
        self.assertFalse(m.in_list(ALICE, "folder:7"))
        m.apply({"@type": "updateChatAddedToList", "chat_id": ALICE, "chat_list": family})
        self.assertTrue(m.in_list(ALICE, "folder:7"))
        self.assertEqual(m.listed("folder:7"), [])          # it has no place there yet
        m.apply({"@type": "updateChatRemovedFromList", "chat_id": ALICE, "chat_list": family})
        self.assertFalse(m.in_list(ALICE, "folder:7"))

    # ----- messages for later -----
    def planned(self, chat_id, words, when, repeat=0):
        self.m.keep_scheduled(chat_id, [dict(self.message(chat_id, 5, ME, words, is_outgoing=True), scheduling_state={
            "@type": "messageSchedulingStateSendAtDate", "send_date": when, "repeat_period": repeat})])

    def went(self, chat_id, words, **more):
        m = self.message(chat_id, 200, ME, words, is_outgoing=True, **more)
        return self.m.sent_words(m) if self.m.from_schedule(m) else ""

    def test_reminders(self):
        self.planned(ME, "Water the plants", NOW + 3)
        self.assertEqual(self.went(ME, "Something else"), "", "a note from your phone")
        self.assertEqual(self.went(ME, "Water the plants", sending_state={"@type": "messageSendingStatePending"}), "",
                         "typed here just now")
        self.assertEqual(self.went(ME, "Water the plants"), "Reminder: Water the plants")
        self.assertEqual(self.went(ME, "Water the plants"), "", "it comes once")

    def test_scheduled_messages(self):
        self.planned(ALICE, "Happy birthday", NOW + 3000)
        self.assertEqual(self.went(ALICE, "Happy birthday"), "", "long before its time: sent by hand")
        self.planned(ALICE, "Happy birthday", NOW)
        self.assertEqual(self.went(ALICE, "Happy birthday"),
                         "Your scheduled message to Alice was sent: Happy birthday")
        self.planned(ALICE, "Good morning", NOW, repeat=86400)
        for _day in range(2):
            self.assertTrue(self.went(ALICE, "Good morning"), "every day")

    def test_scheduled_ones_do_not_stand_in_the_chat(self):
        m = self.m
        m.open_chat = ALICE
        later = dict(self.message(ALICE, 300, ME, "Later", is_outgoing=True), scheduling_state={
            "@type": "messageSchedulingStateSendAtDate", "send_date": NOW + 100})
        self.assertEqual(m.apply({"@type": "updateNewMessage", "message": later}), [])
        self.assertIsNone(m.find(M(300)))
        self.assertIn(M(300), m.scheduled[ALICE])


class Privacy(unittest.TestCase):
    def test_rules_that_have_no_words_here_stay(self):
        def rule(kind, **more):
            return dict({"@type": "userPrivacySettingRule" + kind}, **more)
        old = {"rules": [rule("RestrictContacts"), rule("AllowChatMembers", chat_ids=[GROUP]), rule("AllowAll")]}
        self.assertEqual(settings.rules_words(old), (settings.EVERYBODY, [], []))

        def kinds(who):
            return [r["@type"][len("userPrivacySettingRule"):] for r in settings.rules_of(who, [ALICE], [], old)["rules"]]
        self.assertEqual(kinds(settings.EVERYBODY), ["AllowUsers", "RestrictContacts", "AllowChatMembers", "AllowAll"])
        self.assertEqual(kinds(settings.CONTACTS), ["AllowUsers", "AllowChatMembers", "AllowContacts"])


if __name__ == "__main__":
    unittest.main()
