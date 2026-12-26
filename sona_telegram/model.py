# Sona Telegram: what is known about the account, its chats and the open
# chat's messages, kept up to date from TDLib's updates.
#
# No window here, so it can be tested with scripted updates: apply()
# takes one update and returns what changed, as events for the window:
#   ("auth", state)                      the login state changed
#   ("connection", type)                 the connection state changed
#   ("chat", chat_id)                    a chat's row should be redrawn
#   ("order", chat_id)                   ... and the chats sorted again
#   ("folders",)                         the chat folders changed
#   ("unread", list)                     how many chats of a list are unread
#   ("action", chat_id)                  somebody is typing, or stopped
#   ("topic", chat_id, topic_id)         a topic of a group changed
#   ("saved", topic_id)                  what you saved from one chat changed
#   ("bar", chat_id)                     what is above a chat's messages
#   ("pinned", chat_id)                  a message was pinned or unpinned
#   ("keyboard", chat_id, message)       the buttons a bot shows, or None
#   ("new", message)                     a new message, in any chat
#   ("scheduled", chat_id)               a chat has messages for later
#   ("service", update)                  Telegram has something to tell you
#   ("changed", chat_id, message_id)     a message of the open chat changed
#   ("seen", chat_id)                    they read your messages up to here
#   ("deleted", chat_id, [ids])          messages are gone
#   ("sent", chat_id, old_id, message)   a message went out (new number)
#   ("failed", chat_id, old_id, message, error)
#   ("file", file)                       a download moved on
#   ("stories", chat_id)                 the stories that a chat has now changed
#   ("story_new", chat_id)               somebody just posted one
#   ("story", story)                     something about one of them changed
#   ("story_gone", chat_id, story_id)    one was deleted
#   ("story_posted", story, old)         yours is there for the others now; its number was old
#   ("story_failed", story, error)       ... or not
#
# The lists of chats are named "main", "archive" and "folder:NUMBER".
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import time

from . import wording

MAIN, ARCHIVE = "main", "archive"
JUST = 120          # a story older than so many seconds is not news
SAME_TIME = 90      # a scheduled message goes out within so many seconds of its time

# What you see only by looking at the very message it is in: how the chat
# counts it, and how the message says that it has it.
TO_SEE = {"unread_mention_count": "contains_unread_mention", "unread_reaction_count": "unread_reactions",
          "unread_poll_vote_count": "contains_unread_poll_votes"}

# Messages that Telegram never tells anybody about.
SILENT = ("messageChatUpgradeTo", "messageUnsupported", "messageExpiredPhoto", "messageExpiredVideo",
          "messageExpiredVideoNote", "messageExpiredVoiceNote", "messagePassportDataSent",
          "messagePassportDataReceived", "messageWebAppDataSent", "messageWebAppDataReceived",
          "messageGiveawayCreated")

# Updates that only change what a chat has by the same name.
CHAT_FIELDS = {
    "updateChatTitle": ["title"],
    "updateChatPhoto": ["photo"],
    "updateChatPermissions": ["permissions"],
    "updateChatActionBar": ["action_bar"],
    "updateChatBusinessBotManageBar": ["business_bot_manage_bar"],
    "updateChatAvailableReactions": ["available_reactions"],
    "updateChatEmojiStatus": ["emoji_status"],
    "updateChatMessageSender": ["message_sender_id"],
    "updateChatMessageAutoDeleteTime": ["message_auto_delete_time"],
    "updateChatNotificationSettings": ["notification_settings"],
    "updateChatPendingJoinRequests": ["pending_join_requests"],
    "updateChatBackground": ["background"],
    "updateChatTheme": ["theme"],
    "updateChatUnreadMentionCount": ["unread_mention_count"],
    "updateChatUnreadReactionCount": ["unread_reaction_count"],
    "updateChatUnreadPollVoteCount": ["unread_poll_vote_count"],
    "updateChatVideoChat": ["video_chat"],
    "updateChatDefaultDisableNotification": ["default_disable_notification"],
    "updateChatHasProtectedContent": ["has_protected_content"],
    "updateChatIsTranslatable": ["is_translatable"],
    "updateChatIsMarkedAsUnread": ["is_marked_as_unread"],
    "updateChatViewAsTopics": ["view_as_topics"],
    "updateChatBlockList": ["block_list"],
}


def list_key(chat_list):
    chat_list = chat_list or {}
    kind = chat_list.get("@type", "")
    if kind == "chatListArchive":
        return ARCHIVE
    if kind == "chatListFolder":
        return "folder:%d" % chat_list.get("chat_folder_id", 0)
    return MAIN


def list_of(key):
    """TDLib's name of a list of chats."""
    if key == ARCHIVE:
        return {"@type": "chatListArchive"}
    if key.startswith("folder:"):
        return {"@type": "chatListFolder", "chat_folder_id": int(key[7:])}
    return {"@type": "chatListMain"}


def same_topic(a, b):
    """Whether two topics (of messages) are the same one."""
    def key(t):
        t = t or {}
        return tuple(sorted((k, v) for k, v in t.items() if k != "@extra"))
    return key(a) == key(b)


class Model:
    def __init__(self):
        self.reset()

    def reset(self):
        self.users = {}
        self.contacts = []       # the users in your contacts
        self.chats = {}
        self.groups = {}         # basic groups, by their own number
        self.supergroups = {}    # and supergroups and channels
        self.secret = {}
        self.full = {}           # ("user"/"group"/"supergroup", number): the full info
        self.folders = []        # chatFolderInfo, in order
        self.main_place = 0      # how many folders stand before All chats
        self.unread = {}         # list: how many of its chats are unread
        self.online = {}         # chat: how many members are online
        self.doing = {}          # chat: {(kind of sender, number): action}
        self.topics = {}         # chat: {topic: forumTopic}
        self.saved = {}          # Saved Messages by where they are from: savedMessagesTopic
        self.stories = {}        # chat: the stories it has now (chatActiveStories)
        self.options = {}
        self.reactions = []         # the emoji that everybody can react with
        self.scopes = {}         # private/group/channel: its notification settings
        self.scope_mute = {"private": 0, "group": 0, "channel": 0}
        self.me = 0
        self.auth = {"@type": "authorizationStateWaitTdlibParameters"}
        self.connection = "connectionStateConnecting"
        self.open_chat = 0
        self.open_topic = None   # a MessageTopic, when only one topic is open
        self.thread = {}         # the open comments: their messageThreadInfo
        self.scheduled = {}      # chat: {number: a message for later}
        self.messages = {}       # the open chat's loaded messages, by number
        self.shown = set()       # messages whose hidden text you had shown
        self.files = {}

    # ----- names, for wording -----
    def user(self, user_id):
        if user_id and user_id == self.me:
            return "You"
        u = self.users.get(user_id)
        if not u:
            return "Someone"
        if (u.get("type") or {}).get("@type") == "userTypeDeleted":
            return "Deleted account"
        name = " ".join(x for x in (u.get("first_name"), u.get("last_name")) if x)
        return name or "No name"

    def chat(self, chat_id):
        c = self.chats.get(chat_id)
        if self.me and self.user_of(chat_id) == self.me:
            return "Saved Messages"
        return (c or {}).get("title") or "a chat"

    # ----- chats -----
    def type_of(self, chat_id):
        return (self.chats.get(chat_id) or {}).get("type") or {}

    def user_of(self, chat_id):
        """The other person of a private or secret chat, or 0."""
        return self.type_of(chat_id).get("user_id", 0)

    def user_info(self, chat_id):
        return self.users.get(self.user_of(chat_id)) or {}

    def group_of(self, chat_id):
        """A group's or channel's own record: the member count, whether you
        run it, its public name."""
        t = self.type_of(chat_id)
        if "supergroup_id" in t:
            return self.supergroups.get(t["supergroup_id"]) or {}
        return self.groups.get(t.get("basic_group_id")) or {}

    def full_of(self, chat_id):
        t = self.type_of(chat_id)
        for kind, field in (("user", "user_id"), ("supergroup", "supergroup_id"), ("group", "basic_group_id")):
            if t.get(field):
                return self.full.get((kind, t[field])) or {}
        return {}

    def keep_full(self, chat_id, info):
        """The full info of a chat, that was asked for."""
        t = self.type_of(chat_id)
        for kind, field in (("user", "user_id"), ("supergroup", "supergroup_id"), ("group", "basic_group_id")):
            if t.get(field):
                self.full[kind, t[field]] = info

    def keep_contacts(self, result):
        if result.get("@type") == "users":
            self.contacts = result.get("user_ids") or []

    def sender(self, sender):
        """The name of a MessageSender: a person, or a chat."""
        sender = sender or {}
        return self.user(sender["user_id"]) if sender.get("user_id") else self.chat(sender.get("chat_id"))

    def my_name(self):
        u = self.users.get(self.me) or {}
        return " ".join(x for x in (u.get("first_name"), u.get("last_name")) if x) or "yourself"

    def topic(self, chat_id):
        """The open topic's record, when a topic of a group is open."""
        if (self.open_topic or {}).get("@type") != "messageTopicForum":
            return None
        return (self.topics.get(chat_id) or {}).get(self.open_topic.get("forum_topic_id")) or {}

    def saved_open(self):
        """Whether what you saved from one chat is open, and not all."""
        return (self.open_topic or {}).get("@type") == "messageTopicSavedMessages"

    def thread_open(self):
        """Whether the comments of a post are open, or the replies to a
        message."""
        return (self.open_topic or {}).get("@type") == "messageTopicThread"

    def counts(self, chat_id):
        """Where it stands how much is unread in what is open: the chat, or
        its open topic."""
        if not self.open_topic:
            return self.chats.get(chat_id) or {}
        if self.thread_open():
            return {"unread_count": self.thread.get("unread_message_count", 0)}
        return self.topic(chat_id) or {}

    def topic_closed(self, chat_id):
        info = (self.topic(chat_id) or {}).get("info") or {}
        return bool(info.get("is_closed")) and not self.may(chat_id, "can_manage_topics")

    def draft(self, chat_id):
        """What you wrote in the open chat, or its open topic, and did not
        send."""
        if self.thread_open():
            return self.thread.get("draft_message")
        if self.open_topic:
            return (self.topic(chat_id) or {}).get("draft_message")
        return (self.chats.get(chat_id) or {}).get("draft_message")

    def progress(self, message):
        """How far a file on its way is, in words."""
        f = attachment(message)[0]
        f = self.files.get((f or {}).get("id")) or f or {}
        size = f.get("size") or f.get("expected_size") or 0
        for part, done, words in (("remote", "uploaded_size", "sent"), ("local", "downloaded_size", "downloaded")):
            part = f.get(part) or {}
            if part.get("is_uploading_active") or part.get("is_downloading_active"):
                return "%d percent %s" % (part.get(done, 0) * 100 // size if size else 0, words)
        return ""

    def kind(self, chat_id):
        t = self.type_of(chat_id)
        kind = t.get("@type", "")
        if kind in ("chatTypePrivate", "chatTypeSecret"):
            return "private"
        if kind == "chatTypeSupergroup" and t.get("is_channel"):
            return "channel"
        return "group"

    def is_private(self, chat_id):
        return self.kind(chat_id) == "private"

    def is_secret(self, chat_id):
        return self.type_of(chat_id).get("@type") == "chatTypeSecret"

    def is_bot(self, chat_id):
        return (self.user_info(chat_id).get("type") or {}).get("@type") == "userTypeBot"

    def is_forum(self, chat_id):
        return bool(self.group_of(chat_id).get("is_forum"))

    def kind_words(self, chat_id):
        """What a chat is, when it is not simply a person."""
        kind = self.kind(chat_id)
        if kind != "private":
            return kind
        return "bot" if self.is_bot(chat_id) else "secret chat" if self.is_secret(chat_id) else ""

    def my_status(self, chat_id):
        """What you are in a group or channel (a chatMemberStatus)."""
        return self.group_of(chat_id).get("status") or {}

    def voice_chat(self, chat_id):
        """The number of the voice chat that a group has now, or has
        planned; or 0."""
        return ((self.chats.get(chat_id) or {}).get("video_chat") or {}).get("group_call_id") or 0

    def voice_words(self, chat_id):
        """What it is called there."""
        return "live stream" if self.kind(chat_id) == "channel" else "voice chat"

    def rights_in(self, chat_id):
        """All that says what you may do in a chat, to see that it changed."""
        chat = self.chats.get(chat_id) or {}
        return (self.my_status(chat_id), chat.get("permissions"), chat.get("has_protected_content"),
                self.options.get("is_premium"))

    def may(self, chat_id, right):
        """Whether you may do something in a group or channel: as its owner,
        or by a right of an admin (can_pin_messages...)."""
        status = self.my_status(chat_id)
        kind = status.get("@type", "")
        if kind == "chatMemberStatusCreator":
            return True
        if kind == "chatMemberStatusAdministrator":
            return bool((status.get("rights") or {}).get(right))
        return False

    def may_member(self, chat_id, permission, right):
        """Something every member of a group may do, unless it is switched
        off for them, and admins with the right."""
        if self.may(chat_id, right):
            return True
        kind = self.my_status(chat_id).get("@type", "")
        if self.kind(chat_id) != "group" or kind not in ("chatMemberStatusMember", "chatMemberStatusRestricted"):
            return False
        allowed = (self.chats.get(chat_id) or {}).get("permissions") or {}
        if kind == "chatMemberStatusRestricted":
            mine = self.my_status(chat_id).get("permissions") or {}
            return bool(allowed.get(permission) and mine.get(permission))
        return bool(allowed.get(permission))

    def may_invite(self, chat_id):
        """Whether you may add people to a group or channel."""
        return self.may_member(chat_id, "can_invite_users", "can_invite_users")

    def may_pin(self, chat_id):
        """Whether you may pin and unpin messages; in a private chat, both
        of you may."""
        if self.is_private(chat_id):
            return not self.is_secret(chat_id)
        if self.kind(chat_id) == "channel":
            return self.may(chat_id, "can_edit_messages")
        return self.may_member(chat_id, "can_pin_messages", "can_pin_messages")

    def can_write(self, chat_id):
        """Whether you may send messages here; if not, what the button at
        the bottom does instead: join, unblock, mute."""
        c = self.chats.get(chat_id) or {}
        if self.is_private(chat_id):
            if (c.get("block_list") or {}).get("@type") == "blockListMain":
                return "unblock"
            state = (self.secret.get(self.type_of(chat_id).get("secret_chat_id")) or {}).get("state") or {}
            if self.is_secret(chat_id) and state.get("@type") != "secretChatStateReady":
                return "closed" if state.get("@type") == "secretChatStateClosed" else "waiting"
            return ""
        kind = self.my_status(chat_id).get("@type", "")
        channel = self.kind(chat_id) == "channel"
        if kind == "chatMemberStatusLeft" and (channel or self.group_of(chat_id).get("join_to_send_messages", True)):
            return "join"
        if kind == "chatMemberStatusBanned":
            return "banned"
        if channel:
            return "" if self.may(chat_id, "can_post_messages") else "mute"
        if kind == "chatMemberStatusRestricted" and not (self.my_status(chat_id).get("permissions") or {}).get(
                "can_send_basic_messages", True):
            return "banned"
        # (Left: the group for a channel's comments, where anybody may write.)
        if kind in ("chatMemberStatusMember", "chatMemberStatusLeft") and not (c.get("permissions") or {}).get(
                "can_send_basic_messages", True):
            return "banned"
        return ""

    def outside(self, chat_id):
        """Whether you are not in a group or channel (any more)."""
        if self.is_private(chat_id):
            return False
        status = self.my_status(chat_id)
        kind = status.get("@type", "")
        if kind in ("chatMemberStatusCreator", "chatMemberStatusRestricted"):
            return not status.get("is_member", True)
        return kind in ("chatMemberStatusLeft", "chatMemberStatusBanned") or not self.group_of(chat_id).get(
            "is_active", True)

    def is_muted(self, chat_id, topic=None):
        """Whether a chat is muted; or a topic of it, whose own setting
        comes before the group's."""
        if (topic or {}).get("@type") == "messageTopicForum":
            s = self.topic_record(chat_id, topic["forum_topic_id"]).get("notification_settings") or {}
            if not s.get("use_default_mute_for", True):
                return s.get("mute_for", 0) > 0
        c = self.chats.get(chat_id) or {}
        s = c.get("notification_settings") or {}
        if not s or s.get("use_default_mute_for", True):
            kind = self.kind(chat_id) if c.get("type") else "private" if chat_id > 0 else "group"
            return self.scope_mute.get(kind, 0) > 0
        return s.get("mute_for", 0) > 0

    def notice_setting(self, chat_id, name):
        """A chat's own setting for notices, or that of all of its kind."""
        s = (self.chats.get(chat_id) or {}).get("notification_settings") or {}
        if s.get("use_default_" + name, True):
            s = self.scopes.get(self.kind(chat_id)) or {}
        return s.get(name)

    # ----- the topics of a group -----
    def topic_record(self, chat_id, topic_id):
        return (self.topics.get(chat_id) or {}).get(topic_id) or {}

    def topic_known(self, message):
        """Whether the settings of the topic that a message is in are
        known: whether it is muted. TDLib tells them only when it is
        asked."""
        topic = message.get("topic_id") or {}
        return (topic.get("@type") != "messageTopicForum" or "notification_settings" in self.topic_record(
            message.get("chat_id"), topic.get("forum_topic_id")))

    def keep_topic(self, chat_id, topic):
        """A forumTopic that Telegram gave; its number."""
        topic_id = (topic.get("info") or {}).get("forum_topic_id")
        self.topics.setdefault(chat_id, {})[topic_id] = topic
        return topic_id

    def in_list(self, chat_id, key):
        """Whether a chat is in a folder, or the archive. It has a place
        there only once that list was loaded."""
        lists = (self.chats.get(chat_id) or {}).get("chat_lists") or []
        return key in [list_key(one) for one in lists] or self.order(chat_id, key) > 0

    def position(self, chat_id, key=MAIN):
        for p in (self.chats.get(chat_id) or {}).get("positions", []):
            if list_key(p.get("list")) == key:
                return p
        return None

    def order(self, chat_id, key=MAIN):
        p = self.position(chat_id, key)
        try:
            return int(p.get("order", 0)) if p else 0
        except (TypeError, ValueError):
            return 0

    def pinned(self, chat_id, key=MAIN):
        p = self.position(chat_id, key)
        return bool(p and p.get("is_pinned"))

    def listed(self, key=MAIN):
        """The chats of a list, in Telegram's order."""
        ids = [i for i in self.chats if self.order(i, key) > 0]
        return sorted(ids, key=lambda i: self.order(i, key), reverse=True)

    def lists(self):
        """(list, name) of every folder, as they stand beside each other."""
        out = [("folder:%d" % f.get("id", 0), wording.text_of((f.get("name") or {}).get("text")) or "Folder")
               for f in self.folders]
        place = max(0, min(self.main_place, len(out)))
        return out[:place] + [(MAIN, "All chats")] + out[place:]

    def unread_count(self, chat_id):
        c = self.chats.get(chat_id) or {}
        return c.get("unread_count") or (1 if c.get("is_marked_as_unread") else 0)

    def status_words(self, chat_id, now=None):
        """The line under a chat's name: who is typing, when they were last
        there, or how many members there are."""
        doing = wording.action_words(self.doing.get(chat_id) or {}, self, self.is_private(chat_id))
        if doing:
            return doing
        if self.is_private(chat_id):
            if self.user_of(chat_id) == self.me:
                return ""
            if self.is_bot(chat_id):
                return "bot"
            return wording.status_words(self.user_info(chat_id).get("status"), now)
        count = self.group_of(chat_id).get("member_count") or self.full_of(chat_id).get("member_count") or 0
        words = wording.plural(count, "subscriber" if self.kind(chat_id) == "channel" else "member") if count else \
            self.kind(chat_id)
        if self.online.get(chat_id, 0) > 1:
            words += ", %s online" % wording.number(self.online[chat_id])
        return words

    def about(self, chat_id):
        """Verified, scam, online: said with a chat's name."""
        record = self.user_info(chat_id) if self.is_private(chat_id) else self.group_of(chat_id)
        mark = record.get("verification_status") or {}
        out = [word for field, word in (("is_verified", "verified"), ("is_scam", "scam"), ("is_fake", "fake"))
               if mark.get(field)]
        if (self.is_private(chat_id) and self.user_of(chat_id) != self.me and not self.is_bot(chat_id)
                and (record.get("status") or {}).get("@type") == "userStatusOnline"):
            out.append("online")
        if ((self.chats.get(chat_id) or {}).get("video_chat") or {}).get("has_participants"):
            out.append(self.voice_words(chat_id) + " now")
        return out

    def chat_words(self, chat_id, key=MAIN, now=None):
        c = self.chats.get(chat_id) or {}
        last = c.get("last_message") or {}
        draft = ((c.get("draft_message") or {}).get("content") or {})
        when = wording.time_words(last.get("date"), now) if last else ""
        if last.get("is_outgoing") and not c.get("draft_message"):
            # On its way, or it did not go out; else whether they saw it.
            when = wording.state_words(last) or (
                "Seen, " if last.get("id", 0) <= c.get("last_read_outbox_message_id", 0) else "Sent ") + when
        return wording.chat_words(
            self.chat(chat_id), self.unread_count(chat_id), c.get("unread_mention_count", 0),
            self.pinned(chat_id, key), self.is_muted(chat_id),
            wording.preview_words(last, self, self.is_private(chat_id)),
            kind=self.kind_words(chat_id), about=self.about(chat_id),
            reactions=c.get("unread_reaction_count", 0),
            now_doing=wording.action_words(self.doing.get(chat_id) or {}, self, self.is_private(chat_id)),
            draft=wording.text_of(draft.get("text")) if chat_id != self.open_chat else "", when=when)

    def set_positions(self, chat_id, positions):
        c = self.chats.setdefault(chat_id, {"id": chat_id})
        for new in positions or []:
            self.set_position(chat_id, new, c)

    def set_position(self, chat_id, new, c=None):
        c = c if c is not None else self.chats.setdefault(chat_id, {"id": chat_id})
        key = list_key(new.get("list"))
        keep = [p for p in c.get("positions", []) if list_key(p.get("list")) != key]
        if str(new.get("order", "0")) != "0":
            keep.append(new)
        c["positions"] = keep

    # ----- messages of the open chat -----
    def find(self, message_id):
        return self.messages.get(message_id)

    def sorted_messages(self):
        return [self.messages[i] for i in sorted(self.messages)]

    def seen(self, message):
        """Whether your own message was seen; None when that means nothing."""
        chat_id = message.get("chat_id")
        if not message.get("is_outgoing") or self.user_of(chat_id) == self.me or self.kind(chat_id) == "channel":
            return None
        return message.get("id", 0) <= (self.chats.get(chat_id) or {}).get("last_read_outbox_message_id", 0)

    def message_words(self, message, now=None, sender=True, when=True):
        return wording.message_words(message, self, self.find, now, seen=self.seen(message), sender=sender,
                                     revealed=message.get("id") in self.shown, when=when)

    def in_open(self, message):
        """Whether a message belongs to what is open: the chat, or the one
        topic of it."""
        if message.get("chat_id") != self.open_chat:
            return False
        return self.open_topic is None or same_topic(message.get("topic_id"), self.open_topic)

    def add_history(self, chat_id, messages):
        """Messages from getChatHistory; the ones not loaded before."""
        if chat_id != self.open_chat:
            return []
        added = []
        for m in messages or []:
            if m and m.get("id") not in self.messages:
                self.messages[m["id"]] = m
                added.append(m)
        return added

    def last_read(self, chat_id):
        if self.thread_open():
            # The post itself, on top of its comments, is no comment.
            return max((self.thread.get("reply_info") or {}).get("last_read_inbox_message_id", 0),
                       self.open_topic.get("message_thread_id", 0))
        if self.open_topic and not self.saved_open():
            return (self.topic(chat_id) or {}).get("last_read_inbox_message_id", 0)
        return (self.chats.get(chat_id) or {}).get("last_read_inbox_message_id", 0)

    def read_to(self, chat_id, message_id):
        """What is open is read up to this message. TDLib says so a moment
        later, but nothing of comments, and not how many messages of a
        topic are left."""
        now = len(self.unread_up_to(chat_id, message_id))
        if self.thread_open():
            info = self.thread.setdefault("reply_info", {})
            self.thread["unread_message_count"] = max(0, self.thread.get("unread_message_count", 0) - now)
        elif self.open_topic and not self.saved_open():
            info = self.topic(chat_id)
            self.topic_read(info, message_id, now)
        else:
            info = self.chats.get(chat_id) or {}
        info["last_read_inbox_message_id"] = max(info.get("last_read_inbox_message_id", 0), message_id)

    @staticmethod
    def topic_read(topic, message_id, seen=0):
        """How many messages of a topic are unread, when seen more of them
        were read, up to this one."""
        last = (topic.get("last_message") or {}).get("id")
        topic["unread_count"] = 0 if last and message_id >= last else max(0, topic.get("unread_count", 0) - seen)

    @staticmethod
    def has_news(message):
        """Whether there is something in a message that you see only by
        looking at this very one: that somebody mentions you, a reaction
        to it, a vote in its poll."""
        return any(message.get(field) for field in TO_SEE.values())

    def first_unread(self, chat_id):
        last = self.last_read(chat_id)
        for m in self.sorted_messages():
            if m["id"] > last and not m.get("is_outgoing"):
                return m
        return None

    def unread_up_to(self, chat_id, message_id):
        """The loaded unread messages up to this one: to mark read."""
        last = self.last_read(chat_id)
        return [i for i in sorted(self.messages)
                if last < i <= message_id and not self.messages[i].get("is_outgoing")]

    # ----- stories -----
    def with_stories(self, hidden=False):
        """The chats that have stories: you, then the others, the newest
        first. hidden: the ones whose stories you do not want to see."""
        def there(chat_id):
            which = (self.stories[chat_id].get("list") or {}).get("@type")
            return which == ("storyListArchive" if hidden else "storyListMain")
        others = [i for i in self.stories if i != self.me and there(i)]
        others.sort(key=lambda i: (self.stories[i].get("order", 0), i), reverse=True)
        return ([self.me] if self.me in self.stories and not hidden else []) + others

    def new_stories(self, chat_id):
        """The numbers of the stories of a chat that you did not see yet."""
        a = self.stories.get(chat_id) or {}
        if chat_id == self.me:
            return []
        return [s["story_id"] for s in a.get("stories") or [] if s.get("story_id", 0) > a.get("max_read_story_id", 0)]

    def tells_stories(self, chat_id):
        """Whether you want to hear when a chat has a new story: by its
        own setting, or the one for all chats of its kind. Telegram itself
        has a middle way too, the people you write with most; that is
        taken as no."""
        own = (self.chats.get(chat_id) or {}).get("notification_settings") or {}
        if own.get("use_default_mute_stories", True):
            own = self.scopes.get(self.kind(chat_id)) or {}
        return not own.get("use_default_mute_stories", True) and not own.get("mute_stories")

    def on_updateChatActiveStories(self, u):
        a = u.get("active_stories") or {}
        chat_id = a.get("chat_id")
        old = {s.get("story_id") for s in (self.stories.get(chat_id) or {}).get("stories") or []}
        if a.get("stories"):
            self.stories[chat_id] = a
        else:
            self.stories.pop(chat_id, None)
        new = [s for s in a.get("stories") or [] if s.get("story_id") not in old
               and s.get("date", 0) > time.time() - JUST and s["story_id"] in self.new_stories(chat_id)]
        return [("stories", chat_id)] + ([("story_new", chat_id)] if new else [])

    def on_updateStory(self, u):
        return [("story", u.get("story") or {})]

    def on_updateStoryDeleted(self, u):
        return [("story_gone", u.get("story_poster_chat_id"), u.get("story_id"))]

    def on_updateStoryPostSucceeded(self, u):
        return [("story_posted", u.get("story") or {}, u.get("old_story_id", 0))]

    def on_updateStoryPostFailed(self, u):
        return [("story_failed", u.get("story") or {}, u.get("error") or {})]

    # ----- new messages -----
    def rings(self, message):
        """Whether you are told of a new message, by Telegram's own rules
        (is_message_notification_disabled in TDLib). In a muted group you
        still are when it mentions you or answers you, unless you muted
        its sender, or switched that off."""
        chat_id = message.get("chat_id")
        kind = (message.get("content") or {}).get("@type", "")
        if (message.get("is_outgoing") or message.get("import_info") or kind in SILENT or self.outside(chat_id)
                or self.me and self.user_of(chat_id) == self.me
                or message.get("date", 0) < self.group_of(chat_id).get("date", 0)):
            return False
        off = "disable_%s_notifications" % ("pinned_message" if kind == "messagePinMessage" else "mention")
        if message.get("contains_unread_mention") and not self.notice_setting(chat_id, off):
            sender = message.get("sender_id") or {}
            return not self.is_muted(sender.get("user_id") or sender.get("chat_id") or chat_id)
        return not self.is_read(message) and not self.is_muted(chat_id, message.get("topic_id"))

    def is_read(self, message):
        """Whether you read it already, on another device."""
        chat = self.chats.get(message.get("chat_id")) or {}
        return message.get("id", 0) <= chat.get("last_read_inbox_message_id", 0)

    def notice(self, message, speak_setting):
        """(sound, speak) for a new message in a chat that is not being
        read; speech by the "Speak new messages" setting (all, private,
        off)."""
        chat_id = message.get("chat_id")
        if not self.rings(message):
            return False, False
        if speak_setting == "off":
            return True, False
        if speak_setting == "private" and not self.is_private(chat_id):
            return True, False
        return True, True

    def notice_words(self, message):
        chat_id = message.get("chat_id")
        return wording.notice_words(self.chat(chat_id), self.is_private(chat_id), message, self)

    # ----- messages for later -----
    def keep_scheduled(self, chat_id, messages):
        """The scheduled messages of a chat, as Telegram gives them."""
        there = self.scheduled.setdefault(chat_id, {})
        for m in messages:
            if m:
                there[m.get("id")] = m

    def from_schedule(self, message):
        """Whether a message of yours that comes in now was scheduled. You
        are told of those: a reminder, or that it went out. Telegram does
        not say it of a message, so it is looked for among those that were
        planned."""
        there = self.scheduled.get(message.get("chat_id")) or {}
        if not message.get("is_outgoing") or message.get("sending_state") or message.get("scheduling_state"):
            return False
        said = message.get("content") or {}
        for number, planned in there.items():
            plan = planned.get("scheduling_state") or {}
            due = plan.get("send_date")
            if due and abs(message.get("date", 0) - due) > SAME_TIME:
                continue
            content = planned.get("content") or {}
            if content.get("@type") == said.get("@type") and all(
                    wording.text_of(content.get(part)) == wording.text_of(said.get(part)) for part in (
                        "text", "caption")):
                if not plan.get("repeat_period"):
                    del there[number]
                return True
        return False

    def sent_words(self, message):
        """What is said when a scheduled message went out."""
        chat_id = message.get("chat_id")
        words = wording.shorten(wording.content_words(message.get("content"), self), 300)
        if self.user_of(chat_id) == self.me:
            return "Reminder: " + words
        return "Your scheduled message to %s was sent: %s" % (self.chat(chat_id), words)

    # ----- updates -----
    def apply(self, u):
        kind = u.get("@type", "")
        handler = getattr(self, "on_" + kind, None)
        if handler:
            return handler(u) or []
        fields = CHAT_FIELDS.get(kind)
        if fields:
            cid = self._chat_field(u, *fields)
            for f in fields:
                if f in TO_SEE and not u.get(f) and cid == self.open_chat:
                    for m in self.messages.values():        # all seen, on another device
                        m.pop(TO_SEE[f], None)
            return [("chat", cid), ("bar", cid)]
        return []

    def on_updateAuthorizationState(self, u):
        self.auth = u.get("authorization_state") or {}
        if self.auth.get("@type") == "authorizationStateClosed":
            auth = self.auth
            self.reset()
            self.auth = auth
        return [("auth", self.auth)]

    def on_updateConnectionState(self, u):
        self.connection = (u.get("state") or {}).get("@type", "")
        return [("connection", self.connection)]

    def on_updateOption(self, u):
        value = (u.get("value") or {}).get("value")
        self.options[u.get("name")] = value
        if u.get("name") == "my_id":
            self.me = int(value or 0)

    def of_user(self, user_id):
        return [cid for cid, c in self.chats.items() if (c.get("type") or {}).get("user_id") == user_id]

    def on_updateActiveEmojiReactions(self, u):
        self.reactions = u.get("emojis") or []
        return []

    def on_updateUser(self, u):
        user = u.get("user") or {}
        self.users[user.get("id")] = user
        return [("chat", cid) for cid in self.of_user(user.get("id"))]

    def on_updateUserStatus(self, u):
        user = self.users.get(u.get("user_id"))
        if user is None:
            return None
        before = (user.get("status") or {}).get("@type")
        user["status"] = u.get("status") or {}
        if before == "userStatusOnline" or user["status"].get("@type") == "userStatusOnline":
            return [("chat", cid) for cid in self.of_user(u.get("user_id"))]
        return None

    def on_updateBasicGroup(self, u):
        g = u.get("basic_group") or {}
        self.groups[g.get("id")] = g
        return self.of_group("basic_group_id", g.get("id"))

    def on_updateSupergroup(self, u):
        g = u.get("supergroup") or {}
        self.supergroups[g.get("id")] = g
        return self.of_group("supergroup_id", g.get("id"))

    def on_updateSecretChat(self, u):
        g = u.get("secret_chat") or {}
        self.secret[g.get("id")] = g
        return self.of_group("secret_chat_id", g.get("id"))

    def of_group(self, field, number):
        out = []
        for cid, c in self.chats.items():
            if (c.get("type") or {}).get(field) == number:
                out += [("chat", cid), ("bar", cid)]
        return out

    def on_updateUserFullInfo(self, u):
        self.full["user", u.get("user_id")] = u.get("user_full_info") or {}

    def on_updateBasicGroupFullInfo(self, u):
        self.full["group", u.get("basic_group_id")] = u.get("basic_group_full_info") or {}

    def on_updateSupergroupFullInfo(self, u):
        self.full["supergroup", u.get("supergroup_id")] = u.get("supergroup_full_info") or {}

    def on_updateChatFolders(self, u):
        self.folders = u.get("chat_folders") or []
        self.main_place = u.get("main_chat_list_position", 0)
        return [("folders",)]

    def on_updateUnreadChatCount(self, u):
        key = list_key(u.get("chat_list"))
        self.unread[key] = u.get("unread_count", 0)
        return [("unread", key)]

    def on_updateChatOnlineMemberCount(self, u):
        self.online[u.get("chat_id")] = u.get("online_member_count", 0)

    def on_updateChatAction(self, u):
        cid = u.get("chat_id")
        sender = u.get("sender_id") or {}
        who = (sender.get("@type", ""), sender.get("user_id") or sender.get("chat_id") or 0)
        action = (u.get("action") or {}).get("@type", "")
        doing = self.doing.setdefault(cid, {})
        if action in ("", "chatActionCancel"):
            if doing.pop(who, None) is None:
                return None
        else:
            if doing.get(who) == action:
                return None
            doing[who] = action
        return [("action", cid), ("chat", cid)]

    def on_updateForumTopicInfo(self, u):
        info = u.get("info") or {}
        cid, tid = info.get("chat_id"), info.get("forum_topic_id")
        self.topics.setdefault(cid, {}).setdefault(tid, {})["info"] = info
        return [("topic", cid, tid)]

    def on_updateForumTopic(self, u):
        cid, tid = u.get("chat_id"), u.get("forum_topic_id")
        topic = self.topics.setdefault(cid, {}).setdefault(tid, {})
        read = u.get("last_read_inbox_message_id", 0)
        if read > topic.get("last_read_inbox_message_id", 0):           # on another device
            here = cid == self.open_chat and topic is self.topic(cid)
            self.topic_read(topic, read, len(self.unread_up_to(cid, read)) if here else 0)
        topic.update({k: v for k, v in u.items() if k not in ("@type", "chat_id", "forum_topic_id")})
        topic["draft_message"] = u.get("draft_message")     # left out when there is none any more
        return [("topic", cid, tid)]

    def on_updateSavedMessagesTopic(self, u):
        topic = u.get("topic") or {}
        if int(topic.get("order") or 0):
            self.saved[topic.get("id")] = topic
        else:
            self.saved.pop(topic.get("id"), None)
        return [("saved", topic.get("id"))]

    def on_updateNewChat(self, u):
        chat = dict(u.get("chat") or {})
        cid = chat.get("id")
        old = self.chats.get(cid, {})
        if old.get("positions") and not chat.get("positions"):
            chat["positions"] = old["positions"]
        self.chats[cid] = chat
        return [("order", cid)] + ([("scheduled", cid)] if chat.get("has_scheduled_messages") else [])

    def _chat_field(self, u, *fields):
        """TDLib leaves out what is empty now (a draft that was sent), so
        what an update does not name is emptied."""
        cid = u.get("chat_id")
        c = self.chats.setdefault(cid, {"id": cid})
        for f in fields:
            c[f] = u.get(f)
        return cid

    def on_updateChatReadInbox(self, u):
        return [("chat", self._chat_field(u, "last_read_inbox_message_id", "unread_count"))]

    def on_updateChatReadOutbox(self, u):
        cid = self._chat_field(u, "last_read_outbox_message_id")
        return [("chat", cid), ("seen", cid)]

    def on_updateScopeNotificationSettings(self, u):
        scope = (u.get("scope") or {}).get("@type", "")
        key = {"notificationSettingsScopePrivateChats": "private",
               "notificationSettingsScopeGroupChats": "group",
               "notificationSettingsScopeChannelChats": "channel"}.get(scope)
        if key:
            self.scopes[key] = u.get("notification_settings") or {}
            self.scope_mute[key] = self.scopes[key].get("mute_for", 0)
            return [("chat", cid) for cid in self.chats if self.kind(cid) == key]
        return None

    def on_updateChatAddedToList(self, u):
        c = self.chats.setdefault(u.get("chat_id"), {"id": u.get("chat_id")})
        c["chat_lists"] = (c.get("chat_lists") or []) + [u.get("chat_list")]

    def on_updateChatRemovedFromList(self, u):
        c = self.chats.setdefault(u.get("chat_id"), {"id": u.get("chat_id")})
        gone = list_key(u.get("chat_list"))
        c["chat_lists"] = [one for one in c.get("chat_lists") or [] if list_key(one) != gone]

    def on_updateChatHasScheduledMessages(self, u):
        cid = self._chat_field(u, "has_scheduled_messages")
        return [("chat", cid)] + ([("scheduled", cid)] if u.get("has_scheduled_messages") else [])

    def on_updateServiceNotification(self, u):
        return [("service", u)]

    def on_updateChatPosition(self, u):
        self.set_position(u.get("chat_id"), u.get("position") or {})
        return [("order", u.get("chat_id"))]

    def on_updateChatLastMessage(self, u):
        cid = self._chat_field(u, "last_message")
        if "positions" in u:
            self.set_positions(cid, u["positions"])
        return [("order", cid)]

    def on_updateChatDraftMessage(self, u):
        cid = self._chat_field(u, "draft_message")
        if "positions" in u:
            self.set_positions(cid, u["positions"])
        return [("order", cid)]

    def on_updateChatReplyMarkup(self, u):
        cid = u.get("chat_id")
        m = u.get("reply_markup_message")
        self.chats.setdefault(cid, {"id": cid})["reply_markup_message_id"] = (m or {}).get("id", 0)
        return [("keyboard", cid, m)]

    def on_updateNewMessage(self, u):
        m = u.get("message") or {}
        sender = m.get("sender_id") or {}
        # Who sent a message is not typing any more.
        (self.doing.get(m.get("chat_id")) or {}).pop(
            (sender.get("@type", ""), sender.get("user_id") or sender.get("chat_id") or 0), None)
        cid = m.get("chat_id")
        if m.get("scheduling_state"):
            # It stands among the scheduled ones, not in the chat.
            self.keep_scheduled(cid, [m])
            return []
        if self.in_open(m):
            self.messages[m.get("id")] = m
            if self.thread_open() and not m.get("is_outgoing"):
                self.thread["unread_message_count"] = self.thread.get("unread_message_count", 0) + 1
        tid = (m.get("topic_id") or {}).get("forum_topic_id")
        topic = self.topic_record(cid, tid)
        if "notification_settings" not in topic:
            return [("new", m)]
        # TDLib does not say what is the last message of a topic now, nor
        # how many of them are unread.
        topic["last_message"] = m
        if not m.get("is_outgoing") and m.get("id", 0) > topic.get("last_read_inbox_message_id", 0):
            topic["unread_count"] = topic.get("unread_count", 0) + 1
        return [("topic", cid, tid), ("new", m)]

    def _open_message(self, u):
        if u.get("chat_id") == self.open_chat:
            return self.messages.get(u.get("message_id"))
        return None

    def _message_field(self, u, *fields):
        """Changes something of a message: an open one, the last of its
        chat or its topic, one for later."""
        cid, number = u.get("chat_id"), u.get("message_id")
        last = (self.chats.get(cid) or {}).get("last_message") or {}
        m = self._open_message(u)
        for one in [m, last, (self.scheduled.get(cid) or {}).get(number)] + [
                t.get("last_message") for t in (self.topics.get(cid) or {}).values()]:
            if one and one.get("id") == number:
                for field, name in fields:
                    one[field] = u.get(name)
        out = [("changed", u["chat_id"], u["message_id"])] if m is not None else []
        if last.get("id") == u.get("message_id"):
            out.append(("chat", u["chat_id"]))
        return out

    def on_updateMessageContent(self, u):
        return self._message_field(u, ("content", "new_content"))

    def on_updateMessageEdited(self, u):
        return self._message_field(u, ("edit_date", "edit_date"), ("reply_markup", "reply_markup"))

    def on_updateMessageInteractionInfo(self, u):
        return self._message_field(u, ("interaction_info", "interaction_info"))

    def on_updateMessageIsPinned(self, u):
        return self._message_field(u, ("is_pinned", "is_pinned")) + [("pinned", u.get("chat_id"))]

    def on_updateMessageMentionRead(self, u):
        self._chat_field(u, "unread_mention_count")
        m = self._open_message(u)
        if m is not None:
            m["contains_unread_mention"] = False
        return [("chat", u.get("chat_id"))]

    def on_updateMessageContainsUnreadPollVotes(self, u):
        self._chat_field(u, "unread_poll_vote_count")
        return self._message_field(u, ("contains_unread_poll_votes", "contains_unread_poll_votes")) + [
            ("chat", u.get("chat_id"))]

    def on_updateMessageUnreadReactions(self, u):
        self._chat_field(u, "unread_reaction_count")
        return self._message_field(u, ("unread_reactions", "unread_reactions")) + [("chat", u.get("chat_id"))]

    def on_updateMessageContentOpened(self, u):
        """A voice or video message was played, by you or by them."""
        last = (self.chats.get(u.get("chat_id")) or {}).get("last_message") or {}
        m = self._open_message(u)
        for one in (m, last if last.get("id") == u.get("message_id") else None):
            content = (one or {}).get("content") or {}
            field = {"messageVoiceNote": "is_listened", "messageVideoNote": "is_viewed"}.get(content.get("@type"))
            if field:
                content[field] = True
        return self._message_field(u)

    def on_updatePoll(self, u):
        poll = u.get("poll") or {}
        out = []
        for m in self.messages.values():
            content = m.get("content") or {}
            if content.get("@type") == "messagePoll" and (content.get("poll") or {}).get("id") == poll.get("id"):
                content["poll"] = poll
                out.append(("changed", m["chat_id"], m["id"]))
        return out

    def on_updateDeleteMessages(self, u):
        if u.get("from_cache"):
            return []
        cid = u.get("chat_id")
        ids = u.get("message_ids") or []
        if cid == self.open_chat:
            for i in ids:
                self.messages.pop(i, None)
        return [("deleted", cid, ids)]

    def on_updateMessageSendSucceeded(self, u):
        m = u.get("message") or {}
        old = u.get("old_message_id")
        if m.get("scheduling_state"):
            (self.scheduled.get(m.get("chat_id")) or {}).pop(old, None)
            self.keep_scheduled(m.get("chat_id"), [m])
            return []
        if self.in_open(m):
            self.messages.pop(old, None)
            self.messages[m.get("id")] = m
        return self._topic_last(old, m) + [("sent", m.get("chat_id"), old, m)]

    def _topic_last(self, old, m):
        """A message that was the last of a topic has another number."""
        cid, tid = m.get("chat_id"), (m.get("topic_id") or {}).get("forum_topic_id")
        topic = self.topic_record(cid, tid)
        if (topic.get("last_message") or {}).get("id") != old:
            return []
        topic["last_message"] = m
        return [("topic", cid, tid)]

    def on_updateMessageSendFailed(self, u):
        m = u.get("message") or {}
        old = u.get("old_message_id")
        if self.in_open(m) and not m.get("scheduling_state"):
            self.messages.pop(old, None)
            self.messages[m.get("id")] = m
        return self._topic_last(old, m) + [("failed", m.get("chat_id"), old, m, u.get("error") or {})]

    def on_updateFile(self, u):
        f = u.get("file") or {}
        self.files[f.get("id")] = f
        return [("file", f)]


# ---------- attachments ----------

def attachment(message):
    """(file, name) of a message's attachment, or (None, "")."""
    c = (message or {}).get("content") or {}
    kind = c.get("@type", "")
    mid = (message or {}).get("id", 0)
    if kind == "messageDocument":
        d = c.get("document") or {}
        return d.get("document"), d.get("file_name") or "file-%s" % mid
    if kind == "messagePhoto":
        sizes = (c.get("photo") or {}).get("sizes") or []
        if sizes:
            biggest = max(sizes, key=lambda s: s.get("width", 0) * s.get("height", 0))
            return biggest.get("photo"), "photo-%s.jpg" % mid
    if kind == "messageChatChangePhoto":
        sizes = (c.get("photo") or {}).get("sizes") or []
        if sizes:
            biggest = max(sizes, key=lambda s: s.get("width", 0) * s.get("height", 0))
            return biggest.get("photo"), "chat-photo-%s.jpg" % mid
    if kind == "messageVideo":
        v = c.get("video") or {}
        return v.get("video"), v.get("file_name") or "video-%s.mp4" % mid
    if kind == "messageAudio":
        a = c.get("audio") or {}
        return a.get("audio"), a.get("file_name") or "audio-%s.mp3" % mid
    if kind == "messageVoiceNote":
        return (c.get("voice_note") or {}).get("voice"), "voice-message-%s.ogg" % mid
    if kind == "messageVideoNote":
        return (c.get("video_note") or {}).get("video"), "video-message-%s.mp4" % mid
    if kind == "messageAnimation":
        a = c.get("animation") or {}
        return a.get("animation"), a.get("file_name") or "animation-%s.mp4" % mid
    return None, ""


def is_voice(message):
    """Something that somebody said: a voice message, or a video message."""
    return ((message or {}).get("content") or {}).get("@type") in ("messageVoiceNote", "messageVideoNote")


def was_played(message):
    content = (message or {}).get("content") or {}
    return bool(content.get("is_listened") or content.get("is_viewed"))


def editable(message, can=None):
    """What of a message can be edited: ("text", its text), ("caption",
    its caption), or ("", None). can: what Telegram says may be done with
    it (an admin edits the posts of others too); without it, only your own."""
    c = (message or {}).get("content") or {}
    kind = c.get("@type", "")
    if not (can["can_be_edited"] if can and "can_be_edited" in can else (message or {}).get("is_outgoing")):
        return "", None
    if kind == "messageText":
        return "text", c.get("text")
    if kind == "messageAnimatedEmoji":
        return "text", {"@type": "formattedText", "text": c.get("emoji", ""), "entities": []}
    if kind in ("messagePhoto", "messageVideo", "messageDocument", "messageAudio", "messageVoiceNote",
                "messageAnimation"):
        return "caption", c.get("caption") or {"@type": "formattedText", "text": "", "entities": []}
    return "", None
