# Sona Telegram: what is known about the account, its chats and the open
# chat's messages, kept up to date from TDLib's updates.
#
# No window here, so it can be tested with scripted updates: apply()
# takes one update and returns what changed, as events for the window:
#   ("auth", state)                      the login state changed
#   ("connection", type)                 the connection state changed
#   ("chat", chat_id)                    a chat's row should be redrawn
#   ("order", chat_id)                   ... and the chats sorted again
#   ("new", message)                     a new message, in any chat
#   ("changed", chat_id, message_id)     a message of the open chat changed
#   ("deleted", chat_id, [ids])          messages are gone
#   ("sent", chat_id, old_id, message)   a message went out (new number)
#   ("failed", chat_id, old_id, message, error)
#   ("file", file)                       a download moved on
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

from . import wording

MAIN = "chatListMain"


class Model:
    def __init__(self):
        self.reset()

    def reset(self):
        self.users = {}
        self.chats = {}
        self.scope_mute = {"private": 0, "group": 0, "channel": 0}
        self.me = 0
        self.auth = {"@type": "authorizationStateWaitTdlibParameters"}
        self.connection = "connectionStateConnecting"
        self.open_chat = 0
        self.messages = {}       # the open chat's loaded messages, by number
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
        return (c or {}).get("title") or "a chat"

    # ----- chats -----
    def kind(self, chat_id):
        t = ((self.chats.get(chat_id) or {}).get("type") or {})
        kind = t.get("@type", "")
        if kind in ("chatTypePrivate", "chatTypeSecret"):
            return "private"
        if kind == "chatTypeSupergroup" and t.get("is_channel"):
            return "channel"
        return "group"

    def is_private(self, chat_id):
        return self.kind(chat_id) == "private"

    def is_muted(self, chat_id):
        c = self.chats.get(chat_id) or {}
        s = c.get("notification_settings") or {}
        if not s or s.get("use_default_mute_for", True):
            return self.scope_mute.get(self.kind(chat_id), 0) > 0
        return s.get("mute_for", 0) > 0

    def position(self, chat_id):
        for p in (self.chats.get(chat_id) or {}).get("positions", []):
            if (p.get("list") or {}).get("@type") == MAIN:
                return p
        return None

    def order(self, chat_id):
        p = self.position(chat_id)
        try:
            return int(p.get("order", 0)) if p else 0
        except (TypeError, ValueError):
            return 0

    def pinned(self, chat_id):
        p = self.position(chat_id)
        return bool(p and p.get("is_pinned"))

    def listed(self):
        """The chats of the main list, in Telegram's order."""
        ids = [i for i in self.chats if self.order(i) > 0]
        return sorted(ids, key=lambda i: self.order(i), reverse=True)

    def chat_words(self, chat_id):
        c = self.chats.get(chat_id) or {}
        unread = c.get("unread_count", 0)
        if not unread and c.get("is_marked_as_unread"):
            unread = 1
        preview = wording.preview_words(c.get("last_message"), self, self.is_private(chat_id))
        return wording.chat_words(c.get("title"), unread, c.get("unread_mention_count", 0),
                                  self.pinned(chat_id), self.is_muted(chat_id), preview)

    def set_positions(self, chat_id, positions):
        c = self.chats.setdefault(chat_id, {"id": chat_id})
        for new in positions or []:
            self.set_position(chat_id, new, c)

    def set_position(self, chat_id, new, c=None):
        c = c if c is not None else self.chats.setdefault(chat_id, {"id": chat_id})
        kind = (new.get("list") or {}).get("@type")
        keep = [p for p in c.get("positions", []) if (p.get("list") or {}).get("@type") != kind]
        if str(new.get("order", "0")) != "0":
            keep.append(new)
        c["positions"] = keep

    # ----- messages of the open chat -----
    def find(self, message_id):
        return self.messages.get(message_id)

    def sorted_messages(self):
        return [self.messages[i] for i in sorted(self.messages)]

    def message_words(self, message, now=None):
        return wording.message_words(message, self, self.find, now)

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

    def first_unread(self, chat_id):
        c = self.chats.get(chat_id) or {}
        last = c.get("last_read_inbox_message_id", 0)
        for m in self.sorted_messages():
            if m["id"] > last and not m.get("is_outgoing"):
                return m
        return None

    def unread_up_to(self, chat_id, message_id):
        """The loaded unread messages up to this one: to mark read."""
        c = self.chats.get(chat_id) or {}
        last = c.get("last_read_inbox_message_id", 0)
        return [i for i in sorted(self.messages)
                if last < i <= message_id and not self.messages[i].get("is_outgoing")]

    # ----- new messages -----
    def notice(self, message, speak_setting):
        """(sound, speak) for a new message in a chat that is not being
        read: nothing for your own, or a muted chat; speech by the
        "Speak new messages" setting (all, private, off)."""
        chat_id = message.get("chat_id")
        if message.get("is_outgoing") or self.is_muted(chat_id):
            return False, False
        if speak_setting == "off":
            return True, False
        if speak_setting == "private" and not self.is_private(chat_id):
            return True, False
        return True, True

    def notice_words(self, message):
        chat_id = message.get("chat_id")
        return wording.notice_words(self.chat(chat_id), self.is_private(chat_id), message, self)

    # ----- updates -----
    def apply(self, u):
        kind = u.get("@type", "")
        handler = getattr(self, "on_" + kind, None)
        return handler(u) or [] if handler else []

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
        if u.get("name") == "my_id":
            self.me = int((u.get("value") or {}).get("value", 0) or 0)

    def on_updateUser(self, u):
        user = u.get("user") or {}
        self.users[user.get("id")] = user
        out = []
        for cid, c in self.chats.items():
            if (c.get("type") or {}).get("user_id") == user.get("id"):
                out.append(("chat", cid))
        return out

    def on_updateNewChat(self, u):
        chat = dict(u.get("chat") or {})
        cid = chat.get("id")
        old = self.chats.get(cid, {})
        if old.get("positions") and not chat.get("positions"):
            chat["positions"] = old["positions"]
        self.chats[cid] = chat
        return [("order", cid)]

    def _chat_field(self, u, *fields):
        cid = u.get("chat_id")
        c = self.chats.setdefault(cid, {"id": cid})
        for f in fields:
            if f in u:
                c[f] = u[f]
        return cid

    def on_updateChatTitle(self, u):
        return [("chat", self._chat_field(u, "title"))]

    def on_updateChatReadInbox(self, u):
        return [("chat", self._chat_field(u, "last_read_inbox_message_id", "unread_count"))]

    def on_updateChatReadOutbox(self, u):
        self._chat_field(u, "last_read_outbox_message_id")

    def on_updateChatUnreadMentionCount(self, u):
        return [("chat", self._chat_field(u, "unread_mention_count"))]

    def on_updateChatIsMarkedAsUnread(self, u):
        return [("chat", self._chat_field(u, "is_marked_as_unread"))]

    def on_updateChatNotificationSettings(self, u):
        return [("chat", self._chat_field(u, "notification_settings"))]

    def on_updateScopeNotificationSettings(self, u):
        scope = (u.get("scope") or {}).get("@type", "")
        key = {"notificationSettingsScopePrivateChats": "private",
               "notificationSettingsScopeGroupChats": "group",
               "notificationSettingsScopeChannelChats": "channel"}.get(scope)
        if key:
            self.scope_mute[key] = (u.get("notification_settings") or {}).get("mute_for", 0)
            return [("chat", cid) for cid in self.chats if self.kind(cid) == key]

    def on_updateChatPosition(self, u):
        self.set_position(u.get("chat_id"), u.get("position") or {})
        return [("order", u.get("chat_id"))]

    def on_updateChatLastMessage(self, u):
        cid = self._chat_field(u, "last_message")
        if "positions" in u:
            self.set_positions(cid, u["positions"])
        return [("order", cid)]

    def on_updateChatDraftMessage(self, u):
        if "positions" in u:
            self.set_positions(u.get("chat_id"), u["positions"])
            return [("order", u.get("chat_id"))]

    def on_updateNewMessage(self, u):
        m = u.get("message") or {}
        if m.get("chat_id") == self.open_chat:
            self.messages[m.get("id")] = m
        return [("new", m)]

    def _open_message(self, u):
        if u.get("chat_id") == self.open_chat:
            return self.messages.get(u.get("message_id"))
        return None

    def on_updateMessageContent(self, u):
        m = self._open_message(u)
        if m is not None:
            m["content"] = u.get("new_content")
            return [("changed", u["chat_id"], u["message_id"])]

    def on_updateMessageEdited(self, u):
        m = self._open_message(u)
        if m is not None:
            m["edit_date"] = u.get("edit_date", 0)
            return [("changed", u["chat_id"], u["message_id"])]

    def on_updateMessageInteractionInfo(self, u):
        m = self._open_message(u)
        if m is not None:
            m["interaction_info"] = u.get("interaction_info")
            return [("changed", u["chat_id"], u["message_id"])]

    def on_updateMessageContentOpened(self, u):
        m = self._open_message(u)
        if m is not None and (m.get("content") or {}).get("@type") == "messageVoiceNote":
            m["content"]["is_listened"] = True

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
        if m.get("chat_id") == self.open_chat:
            self.messages.pop(old, None)
            self.messages[m.get("id")] = m
        return [("sent", m.get("chat_id"), old, m)]

    def on_updateMessageSendFailed(self, u):
        m = u.get("message") or {}
        old = u.get("old_message_id")
        if m.get("chat_id") == self.open_chat:
            self.messages.pop(old, None)
            self.messages[m.get("id")] = m
        return [("failed", m.get("chat_id"), old, m, u.get("error") or {})]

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
    return ((message or {}).get("content") or {}).get("@type") == "messageVoiceNote"


def editable_text(message):
    """The text of your own message that can be edited, or None."""
    c = (message or {}).get("content") or {}
    if not (message or {}).get("is_outgoing") or c.get("@type") != "messageText":
        return None
    return wording.text_of(c.get("text"))
