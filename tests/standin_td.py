#!/usr/bin/env python3
"""A stand-in for TDLib, so Sona Telegram can be tested with no network
and no Telegram account.

    python3 tests/standin_td.py        (Sona Telegram starts it itself when
                                        SONA_TELEGRAM_TD_STANDIN names it)

It reads TDLib's JSON requests on standard input, one per line, and
writes made-up answers and updates on standard output, the way TDLib's
td_json_client would. Its world: a made-up account (+1 555 555 0100,
code 12345, two-step password "banana"), two people, a group and a
channel, with a voice message, a reply, a forward, an edit and a
reaction among the messages. The group and the channel have shared
media of every kind (files, music, links, photos, a pinned message, a
mention, a chat photo, videos, GIFs, a video message, a poll), and the
channel 60 readers, for Chat info. Like TDLib, it gives fewer than asked
for at a time (PAGE), so the window has to ask for more.

  STANDIN_LOG=FILE     every request it got is written there, one per line
  STANDIN_INJECT=FILE  lines of JSON put in this file later are sent on as
                       updates (a new message arriving)

Nothing here ever connects anywhere.
"""

import copy
import json
import os
import sys
import threading
import time

PHONE = "15555550100"
CODE = "12345"
PASSWORD = "banana"
API_ID = 12345
ME = 1
NOW = int(time.time())
PAGE = 20           # at most this many found messages at a time
MEMBER_PAGE = 25    # and members
READERS = 60        # the channel's readers, besides Sam


def text(s):
    return {"@type": "formattedText", "text": s, "entities": []}


def msg(mid, chat, sender, content, minutes_ago, outgoing=False, **extra):
    m = {"@type": "message", "id": mid, "chat_id": chat,
         "sender_id": {"@type": "messageSenderUser", "user_id": sender},
         "is_outgoing": outgoing, "date": NOW - minutes_ago * 60, "edit_date": 0,
         "content": content}
    m.update(extra)
    return m


def member(uid, status):
    return {"@type": "chatMember", "member_id": {"@type": "messageSenderUser", "user_id": uid},
            "inviter_user_id": 0, "joined_chat_date": NOW - 86400, "status": {"@type": status}}


def plain(s):
    return {"@type": "messageText", "text": text(s)}


def a_file(fid, size, path=""):
    return {"@type": "file", "id": fid, "size": size, "expected_size": size,
            "local": {"@type": "localFile", "path": path, "can_be_downloaded": True,
                      "is_downloading_completed": bool(path), "downloaded_size": size if path else 0},
            "remote": {"@type": "remoteFile", "id": "r%d" % fid}}


def photo(fid, size):
    return {"@type": "photo", "has_stickers": False, "sizes": [
        {"@type": "photoSize", "type": "x", "width": 800, "height": 600, "photo": a_file(fid, size)}]}


def url_text(s, url):
    start = s.index(url)
    return {"@type": "formattedText", "text": s, "entities": [
        {"@type": "textEntity", "offset": len(s[:start].encode("utf-16-le")) // 2,
         "length": len(url.encode("utf-16-le")) // 2, "type": {"@type": "textEntityTypeUrl"}}]}


def shared_media(M, club, news):
    """What the group and the channel shared, older than their messages."""
    page = "https://sonalinux.com/book-club"
    club_media = [
        msg(M(33), club, 2, {"@type": "messageDocument",
                             "document": {"@type": "document", "file_name": "minutes.pdf",
                                          "mime_type": "application/pdf", "document": a_file(510, 250000)},
                             "caption": text("Notes from the last meeting")}, 5000),
        msg(M(34), club, 3, {"@type": "messageAudio",
                             "audio": {"@type": "audio", "duration": 185, "title": "Reading Music",
                                       "performer": "The Quiet Band", "file_name": "reading.mp3",
                                       "mime_type": "audio/mpeg", "audio": a_file(511, 3000000)},
                             "caption": text("")}, 4800),
        msg(M(35), club, 2, {"@type": "messageVoiceNote", "is_listened": True,
                             "voice_note": {"@type": "voiceNote", "duration": 42, "mime_type": "audio/ogg",
                                            "waveform": "", "voice": a_file(512, 50000)},
                             "caption": text("")}, 4700),
        # A link with a preview, with a letter before it that is two
        # UTF-16 units, as Telegram counts.
        msg(M(36), club, 3, {"@type": "messageText",
                             "text": url_text("📖 Our page: " + page, page),
                             "link_preview": {"@type": "linkPreview", "url": page,
                                              "display_url": "sonalinux.com/book-club",
                                              "site_name": "Sona Linux", "title": "Sona Book Club"}}, 4600),
        msg(M(37), club, 2, {"@type": "messagePhoto", "photo": photo(513, 90000),
                             "caption": text("The cover")}, 4500, is_pinned=True),
        msg(M(38), club, 3, plain("@sam can you bring chairs?"), 4400),
        msg(M(39), club, 2, {"@type": "messageChatChangePhoto", "photo": {
            "@type": "chatPhoto", "id": "77", "added_date": NOW - 4300 * 60,
            "sizes": [{"@type": "photoSize", "type": "c", "width": 640, "height": 640,
                       "photo": a_file(514, 40000)}]}}, 4300),
    ]
    own = {"sender_id": {"@type": "messageSenderChat", "chat_id": news}}
    news_media = [
        msg(M(20) + k, news, 1, {"@type": "messageDocument",
                                 "document": {"@type": "document", "file_name": "sona-news-%02d.pdf" % (k + 1),
                                              "mime_type": "application/pdf",
                                              "document": a_file(700 + k, 1500000)},
                                 "caption": text("")}, 9000 - k * 100, **own)
        for k in range(25)
    ] + [
        msg(M(46), news, 1, {"@type": "messageVideo",
                             "video": {"@type": "video", "duration": 95, "file_name": "tour.mp4",
                                       "video": a_file(520, 9000000)},
                             "caption": text("A tour of Sona")}, 3000, **own),
        msg(M(47), news, 1, {"@type": "messageAnimation",
                             "animation": {"@type": "animation", "duration": 3, "file_name": "wave.mp4",
                                           "animation": a_file(521, 200000)},
                             "caption": text("")}, 2900, **own),
        msg(M(48), news, 1, {"@type": "messageVideoNote",
                             "video_note": {"@type": "videoNote", "duration": 12, "length": 240,
                                            "video": a_file(522, 800000)}}, 2800, **own),
        msg(M(49), news, 1, {"@type": "messagePoll", "poll": {
            "@type": "poll", "id": "9", "question": text("Which reader do you use?"),
            "options": [{"@type": "pollOption", "text": text("Linda")},
                        {"@type": "pollOption", "text": text("Orca")}]}}, 2700, **own),
    ]
    return club_media, news_media


def world():
    users = {
        1: {"@type": "user", "id": 1, "first_name": "Sam", "last_name": "Tester",
            "type": {"@type": "userTypeRegular"}},
        2: {"@type": "user", "id": 2, "first_name": "Alice", "last_name": "Example",
            "usernames": {"@type": "usernames", "active_usernames": ["alice_example"]},
            "phone_number": "15555550102", "type": {"@type": "userTypeRegular"}},
        3: {"@type": "user", "id": 3, "first_name": "Bob", "last_name": "Example",
            "type": {"@type": "userTypeRegular"}},
    }
    alice, bob, club, news = 2, 3, -100, -1000200
    chats = {
        alice: {"@type": "chat", "id": alice, "title": "Alice Example",
                "type": {"@type": "chatTypePrivate", "user_id": 2}, "positions": [],
                "unread_count": 2, "last_read_inbox_message_id": 13 << 20,
                "notification_settings": {"use_default_mute_for": True, "mute_for": 0}},
        bob: {"@type": "chat", "id": bob, "title": "Bob Example",
              "type": {"@type": "chatTypePrivate", "user_id": 3}, "positions": [],
              "unread_count": 0, "last_read_inbox_message_id": 31 << 20,
              "notification_settings": {"use_default_mute_for": False, "mute_for": 2147483647}},
        club: {"@type": "chat", "id": club, "title": "Book Club",
               "type": {"@type": "chatTypeBasicGroup", "basic_group_id": 100}, "positions": [],
               "unread_count": 1, "last_read_inbox_message_id": 41 << 20,
               "notification_settings": {"use_default_mute_for": True, "mute_for": 0}},
        news: {"@type": "chat", "id": news, "title": "Sona News",
               "type": {"@type": "chatTypeSupergroup", "supergroup_id": 200, "is_channel": True},
               "positions": [], "unread_count": 0, "last_read_inbox_message_id": 51 << 20,
               "notification_settings": {"use_default_mute_for": True, "mute_for": 0}},
    }
    M = lambda n: n << 20  # noqa: E731  TDLib's message numbers are big
    messages = {
        alice: [
            msg(M(10), alice, 2, plain("Hi Sam! Are you coming to the book club?"), 300),
            msg(M(11), alice, 1, plain("Yes, I will be there."), 290, outgoing=True),
            msg(M(12), alice, 2, plain("Great, see you Friday"), 280, edit_date=NOW - 270 * 60,
                interaction_info={"@type": "messageInteractionInfo", "view_count": 0,
                                  "forward_count": 0, "reactions": {
                                      "@type": "messageReactions", "reactions": [
                                          {"@type": "messageReaction",
                                           "type": {"@type": "reactionTypeEmoji", "emoji": "\U0001F44D"},
                                           "total_count": 1, "is_chosen": True}]}}),
            msg(M(13), alice, 1, plain("Bring the book!"), 200, outgoing=True,
                reply_to={"@type": "messageReplyToMessage", "chat_id": alice, "message_id": M(12)}),
            msg(M(14), alice, 2, {"@type": "messageVoiceNote", "is_listened": False,
                                  "voice_note": {"@type": "voiceNote", "duration": 7, "mime_type": "audio/ogg",
                                                 "waveform": "", "voice": a_file(501, 12000)}}, 20),
            msg(M(15), alice, 2, {"@type": "messageDocument",
                                  "document": {"@type": "document", "file_name": "reading-list.txt",
                                               "mime_type": "text/plain",
                                               "document": a_file(502, 2100)},
                                  "caption": text("The list for next month")}, 10,
                forward_info={"@type": "messageForwardInfo", "date": NOW - 3000,
                              "origin": {"@type": "messageOriginUser", "sender_user_id": 3}}),
        ],
        bob: [msg(M(31), bob, 3, plain("Muted chat message"), 600)],
        club: [
            msg(M(40), club, 2, {"@type": "messageChatAddMembers", "member_user_ids": [1, 3]}, 1000),
            msg(M(41), club, 3, plain("Welcome everyone"), 900),
            msg(M(42), club, 3, plain("Chapter three for next week"), 30),
        ],
        news: [msg(M(51), news, 1, plain("Sona News: hello"), 2000,
                   sender_id={"@type": "messageSenderChat", "chat_id": news})],
    }
    club_media, news_media = shared_media(M, club, news)
    messages[club] = club_media + messages[club]
    messages[news] = news_media + messages[news]
    order = {alice: "9000", club: "8000", bob: "7000", news: "6000"}
    pinned = {club}
    return users, chats, messages, order, pinned


class Standin:
    def __init__(self, out):
        self.out = out
        self.users, self.chats, self.messages, self.order, self.pinned = world()
        self.state = "authorizationStateWaitTdlibParameters"
        self.next_id = 900 << 20
        self.chats_loaded = False
        self.files_dir = ""
        self.db_dir = ""
        self.lock = threading.Lock()

    # ----- output -----
    def send(self, obj, extra=None):
        obj = copy.deepcopy(obj)
        if extra is not None:
            obj["@extra"] = extra
        self.out(obj)

    def ok(self, extra):
        self.send({"@type": "ok"}, extra)

    def error(self, extra, code, message):
        self.send({"@type": "error", "code": code, "message": message}, extra)

    def auth(self, state, **fields):
        self.state = state
        obj = {"@type": state}
        obj.update(fields)
        self.send({"@type": "updateAuthorizationState", "authorization_state": obj})

    def marker(self):
        return os.path.join(self.db_dir, "standin-logged-in") if self.db_dir else ""

    # ----- the world after logging in -----
    def ready(self):
        self.auth("authorizationStateReady")
        self.send({"@type": "updateOption", "name": "my_id",
                   "value": {"@type": "optionValueInteger", "value": str(ME)}})
        self.send({"@type": "updateConnectionState", "state": {"@type": "connectionStateReady"}})
        for scope in ("PrivateChats", "GroupChats", "ChannelChats"):
            self.send({"@type": "updateScopeNotificationSettings",
                       "scope": {"@type": "notificationSettingsScope" + scope},
                       "notification_settings": {"@type": "scopeNotificationSettings", "mute_for": 0}})
        for u in self.users.values():
            self.send({"@type": "updateUser", "user": u})

    def chat_object(self, cid):
        c = copy.deepcopy(self.chats[cid])
        msgs = self.messages.get(cid) or []
        c["last_message"] = msgs[-1] if msgs else None
        return c

    def position(self, cid):
        return {"@type": "chatPosition", "list": {"@type": "chatListMain"},
                "order": self.order[cid], "is_pinned": cid in self.pinned}

    def load_chats(self, extra):
        if self.chats_loaded:
            return self.error(extra, 404, "Not Found")
        self.chats_loaded = True
        for cid in self.chats:
            self.send({"@type": "updateNewChat", "chat": self.chat_object(cid)})
            self.send({"@type": "updateChatPosition", "chat_id": cid, "position": self.position(cid)})
        self.ok(extra)

    def find(self, cid, mid):
        for m in self.messages.get(cid, []):
            if m["id"] == mid:
                return m
        return None

    def new_message(self, m):
        self.messages.setdefault(m["chat_id"], []).append(m)
        self.send({"@type": "updateNewMessage", "message": m})
        self.order[m["chat_id"]] = str(int(self.order.get(m["chat_id"], "1")) + 10000)
        self.send({"@type": "updateChatLastMessage", "chat_id": m["chat_id"], "last_message": m,
                   "positions": [self.position(m["chat_id"])]})
        if not m.get("is_outgoing"):
            c = self.chats[m["chat_id"]]
            c["unread_count"] = c.get("unread_count", 0) + 1
            self.send({"@type": "updateChatReadInbox", "chat_id": m["chat_id"],
                       "last_read_inbox_message_id": c["last_read_inbox_message_id"],
                       "unread_count": c["unread_count"]})

    # ----- requests -----
    def handle(self, q):
        with self.lock:
            self._handle(q)

    def _handle(self, q):
        kind = q.get("@type")
        extra = q.get("@extra")
        log = os.environ.get("STANDIN_LOG")
        if log:
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps(q) + "\n")
        if kind == "getOption":
            self.send({"@type": "optionValueString", "value": "standin"}, extra)
            if self.state == "authorizationStateWaitTdlibParameters":
                self.auth("authorizationStateWaitTdlibParameters")
            return
        if kind == "setTdlibParameters":
            if q.get("api_id") != API_ID or len(q.get("api_hash", "")) != 32:
                return self.error(extra, 400, "API_ID_INVALID")
            self.db_dir = q.get("database_directory", "")
            self.files_dir = q.get("files_directory", "") or self.db_dir
            self.ok(extra)
            if self.marker() and os.path.exists(self.marker()):
                return self.ready()
            return self.auth("authorizationStateWaitPhoneNumber")
        if kind == "setAuthenticationPhoneNumber":
            digits = "".join(ch for ch in q.get("phone_number", "") if ch.isdigit())
            if digits != PHONE:
                return self.error(extra, 400, "PHONE_NUMBER_INVALID")
            self.ok(extra)
            return self.auth("authorizationStateWaitCode", code_info={
                "@type": "authenticationCodeInfo", "phone_number": "+" + PHONE,
                "type": {"@type": "authenticationCodeTypeSms", "length": 5}, "timeout": 60})
        if kind == "resendAuthenticationCode":
            return self.ok(extra)
        if kind == "checkAuthenticationCode":
            if q.get("code") != CODE:
                return self.error(extra, 400, "PHONE_CODE_INVALID")
            self.ok(extra)
            return self.auth("authorizationStateWaitPassword", password_hint="a fruit",
                             has_recovery_email_address=False)
        if kind == "checkAuthenticationPassword":
            if q.get("password") != PASSWORD:
                return self.error(extra, 400, "PASSWORD_HASH_INVALID")
            self.ok(extra)
            if self.marker():
                open(self.marker(), "w").close()
            return self.ready()
        if kind == "logOut":
            self.ok(extra)
            if self.marker() and os.path.exists(self.marker()):
                os.remove(self.marker())
            self.auth("authorizationStateLoggingOut")
            return self.auth("authorizationStateClosed")
        if kind == "close":
            self.ok(extra)
            self.auth("authorizationStateClosing")
            return self.auth("authorizationStateClosed")
        if self.state != "authorizationStateReady":
            return self.error(extra, 401, "Unauthorized")
        if kind == "loadChats":
            return self.load_chats(extra)
        if kind in ("openChat", "closeChat", "openMessageContent"):
            return self.ok(extra)
        if kind == "getChatHistory":
            cid = q.get("chat_id")
            frm = q.get("from_message_id") or (1 << 62)
            msgs = [m for m in self.messages.get(cid, []) if m["id"] < frm]
            msgs = list(reversed(msgs))[: q.get("limit", 50)]
            return self.send({"@type": "messages", "total_count": len(msgs), "messages": msgs}, extra)
        if kind == "getMessage":
            m = self.find(q.get("chat_id"), q.get("message_id"))
            return self.send(m, extra) if m else self.error(extra, 404, "Not Found")
        if kind == "viewMessages":
            cid = q.get("chat_id")
            c = self.chats[cid]
            newest = max(q.get("message_ids") or [0])
            if newest > c.get("last_read_inbox_message_id", 0):
                c["last_read_inbox_message_id"] = newest
                c["unread_count"] = len([m for m in self.messages[cid]
                                         if m["id"] > newest and not m.get("is_outgoing")])
                self.send({"@type": "updateChatReadInbox", "chat_id": cid,
                           "last_read_inbox_message_id": newest, "unread_count": c["unread_count"]})
            return self.ok(extra)
        if kind == "sendMessage":
            cid = q.get("chat_id")
            content = q.get("input_message_content") or {}
            if content.get("@type") == "inputMessageText":
                body = {"@type": "messageText", "text": content.get("text")}
            elif content.get("@type") == "inputMessageVoiceNote":
                note = content.get("voice_note") or {}
                body = {"@type": "messageVoiceNote", "is_listened": True,
                        "voice_note": {"@type": "voiceNote", "duration": note.get("duration", 0),
                                       "mime_type": "audio/ogg", "waveform": "",
                                       "voice": a_file(600, 100, (note.get("voice_note") or {}).get("path", ""))}}
            else:
                return self.error(extra, 400, "Not supported by the stand-in")
            self.next_id += 1 << 20
            temp = self.next_id + 1
            m = msg(temp, cid, ME, body, 0, outgoing=True,
                    sending_state={"@type": "messageSendingStatePending"})
            reply = q.get("reply_to") or {}
            if reply.get("@type") == "inputMessageReplyToMessage":
                m["reply_to"] = {"@type": "messageReplyToMessage", "chat_id": cid,
                                 "message_id": reply.get("message_id")}
            self.send(m, extra)
            self.send({"@type": "updateNewMessage", "message": m})
            done = dict(m)
            done.pop("sending_state")
            done["id"] = self.next_id
            self.messages.setdefault(cid, []).append(done)
            return self.send({"@type": "updateMessageSendSucceeded", "message": done,
                              "old_message_id": temp})
        if kind == "editMessageText":
            m = self.find(q.get("chat_id"), q.get("message_id"))
            if not m or not m.get("is_outgoing"):
                return self.error(extra, 400, "MESSAGE_ID_INVALID")
            new = (q.get("input_message_content") or {}).get("text")
            m["content"] = {"@type": "messageText", "text": new}
            m["edit_date"] = int(time.time())
            self.send(m, extra)
            self.send({"@type": "updateMessageContent", "chat_id": m["chat_id"],
                       "message_id": m["id"], "new_content": m["content"]})
            return self.send({"@type": "updateMessageEdited", "chat_id": m["chat_id"],
                              "message_id": m["id"], "edit_date": m["edit_date"]})
        if kind == "deleteMessages":
            cid = q.get("chat_id")
            ids = q.get("message_ids") or []
            self.messages[cid] = [m for m in self.messages.get(cid, []) if m["id"] not in ids]
            self.ok(extra)
            return self.send({"@type": "updateDeleteMessages", "chat_id": cid, "message_ids": ids,
                              "is_permanent": True, "from_cache": False})
        if kind == "downloadFile":
            fid = q.get("file_id")
            folder = self.files_dir or "/tmp"
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "standin-file-%d" % fid)
            with open(path, "wb") as f:
                f.write(b"stand-in file %d\n" % fid)
            f = a_file(fid, os.path.getsize(path), path)
            self.send({"@type": "updateFile", "file": f})
            return self.send(f, extra)
        if kind == "searchChatMessages":
            cid = q.get("chat_id")
            frm = q.get("from_message_id") or (1 << 62)
            every = [m for m in reversed(self.messages.get(cid, []))
                     if self.matches(m, q.get("filter"), q.get("query"))]
            found = [m for m in every if m["id"] < frm]
            page = found[: min(q.get("limit", 20), PAGE)]
            more = page[-1]["id"] if len(found) > len(page) else 0
            return self.send({"@type": "foundChatMessages", "total_count": len(every),
                              "messages": page, "next_from_message_id": more}, extra)
        if kind == "getChatMessageCount":
            cid = q.get("chat_id")
            if cid not in self.chats:
                return self.error(extra, 400, "Chat not found")
            if (q.get("filter") or {}).get("@type", "searchMessagesFilterEmpty") == "searchMessagesFilterEmpty":
                return self.error(extra, 400, "Unsupported filter")
            n = len([m for m in self.messages.get(cid, []) if self.matches(m, q.get("filter"), "")])
            return self.send({"@type": "count", "count": n}, extra)
        if kind == "searchMessages":
            f = (q.get("filter") or {}).get("@type", "")
            if f in ("searchMessagesFilterMention", "searchMessagesFilterPinned",
                     "searchMessagesFilterUnreadMention", "searchMessagesFilterFailedToSend"):
                return self.error(extra, 400, "Filter is not supported")
            every = sorted((m for ms in self.messages.values() for m in ms
                            if self.matches(m, q.get("filter"), q.get("query"))),
                           key=lambda m: (m["date"], m["chat_id"], m["id"]), reverse=True)
            start = int(q.get("offset") or 0)
            page = every[start:start + min(q.get("limit", 20), PAGE)]
            nxt = str(start + len(page)) if start + len(page) < len(every) else ""
            return self.send({"@type": "foundMessages", "total_count": len(every), "messages": page,
                              "next_offset": nxt}, extra)
        if kind == "getUser":
            u = self.users.get(q.get("user_id"))
            return self.send(u, extra) if u else self.error(extra, 404, "User not found")
        if kind == "getUserFullInfo":
            if q.get("user_id") not in self.users:
                return self.error(extra, 404, "User not found")
            bio = "Reads a lot. Loves long novels." if q.get("user_id") == 2 else ""
            return self.send({"@type": "userFullInfo", "bio": text(bio), "can_be_called": True,
                              "group_in_common_count": 1}, extra)
        if kind == "getBasicGroupFullInfo":
            if q.get("basic_group_id") != 100:
                return self.error(extra, 400, "Group not found")
            return self.send({"@type": "basicGroupFullInfo", "description": "We read a book a month.",
                              "creator_user_id": 2,
                              "invite_link": {"@type": "chatInviteLink",
                                              "invite_link": "https://t.me/+BookClub123", "is_primary": True},
                              "members": [member(2, "chatMemberStatusCreator"),
                                          member(3, "chatMemberStatusAdministrator"),
                                          member(1, "chatMemberStatusMember")]}, extra)
        if kind == "getSupergroup":
            if q.get("supergroup_id") != 200:
                return self.error(extra, 400, "Supergroup not found")
            return self.send({"@type": "supergroup", "id": 200, "is_channel": True,
                              "member_count": READERS + 1,
                              "usernames": {"@type": "usernames", "active_usernames": ["sonanews"]},
                              "status": {"@type": "chatMemberStatusCreator", "is_member": True}}, extra)
        if kind == "getSupergroupFullInfo":
            if q.get("supergroup_id") != 200:
                return self.error(extra, 400, "Supergroup not found")
            return self.send({"@type": "supergroupFullInfo", "description": "News about Sona Linux.",
                              "member_count": READERS + 1, "can_get_members": True,
                              "has_hidden_members": False}, extra)
        if kind == "getSupergroupMembers":
            if q.get("supergroup_id") != 200:
                return self.error(extra, 400, "Supergroup not found")
            everyone = [member(1, "chatMemberStatusCreator")] + [
                member(1000 + n, "chatMemberStatusMember") for n in range(1, READERS + 1)]
            start = q.get("offset", 0)
            page = everyone[start:start + min(q.get("limit", 50), MEMBER_PAGE)]
            for x in page:
                uid = x["member_id"]["user_id"]
                if uid not in self.users:
                    self.users[uid] = {"@type": "user", "id": uid, "first_name": "Reader",
                                       "last_name": str(uid - 1000), "type": {"@type": "userTypeRegular"},
                                       "status": {"@type": "userStatusOnline" if uid == 1001
                                                  else "userStatusRecently"}}
                self.send({"@type": "updateUser", "user": self.users[uid]})
            return self.send({"@type": "chatMembers", "total_count": len(everyone), "members": page}, extra)
        if kind == "createPrivateChat":
            uid = q.get("user_id")
            u = self.users.get(uid)
            if not u:
                return self.error(extra, 400, "User not found")
            for c in self.chats.values():
                if (c.get("type") or {}).get("user_id") == uid:
                    return self.send(self.chat_object(c["id"]), extra)
            self.chats[uid] = {"@type": "chat", "id": uid, "positions": [],
                               "title": " ".join(x for x in (u.get("first_name"), u.get("last_name")) if x),
                               "type": {"@type": "chatTypePrivate", "user_id": uid}, "unread_count": 0,
                               "last_read_inbox_message_id": 0,
                               "notification_settings": {"use_default_mute_for": True, "mute_for": 0}}
            self.send({"@type": "updateNewChat", "chat": self.chat_object(uid)})
            return self.send(self.chat_object(uid), extra)
        return self.error(extra, 400, "The stand-in does not know " + str(kind))

    @staticmethod
    def matches(m, a_filter, query):
        """Whether a message is found by a search filter and words."""
        words = (query or "").lower()
        if words and words not in json.dumps(m.get("content"), ensure_ascii=False).lower():
            return False
        f = (a_filter or {}).get("@type", "searchMessagesFilterEmpty")
        c = (m.get("content") or {}).get("@type", "")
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
            return c in by_content[f]
        if f == "searchMessagesFilterUrl":
            content = m.get("content") or {}
            return any((e.get("type") or {}).get("@type") in ("textEntityTypeUrl", "textEntityTypeTextUrl")
                       for part in (content.get("text"), content.get("caption")) if isinstance(part, dict)
                       for e in part.get("entities") or [])
        if f == "searchMessagesFilterMention":
            return "@sam" in json.dumps(m.get("content")).lower()
        if f == "searchMessagesFilterPinned":
            return bool(m.get("is_pinned"))
        return f == "searchMessagesFilterEmpty"

    def inject(self, obj):
        """An update from the test: a new message arriving, or anything."""
        with self.lock:
            if obj.get("@type") == "standinNewMessage":
                m = msg(obj["id"], obj["chat_id"], obj.get("sender", 2), plain(obj["text"]), 0)
                self.new_message(m)
            else:
                self.send(obj)


def main():
    lock = threading.Lock()

    def out(obj):
        with lock:
            sys.stdout.write(json.dumps(obj) + "\n")
            sys.stdout.flush()
    s = Standin(out)
    inject = os.environ.get("STANDIN_INJECT")
    if inject:
        def lines_now():
            try:
                with open(inject, encoding="utf-8") as f:
                    return len(f.read().splitlines())
            except OSError:
                return 0
        start = lines_now()     # what was there before this start is old news

        def watch():
            seen = start
            while True:
                try:
                    with open(inject, encoding="utf-8") as f:
                        lines = f.read().splitlines()
                except OSError:
                    lines = []
                for line in lines[seen:]:
                    if line.strip():
                        s.inject(json.loads(line))
                seen = max(seen, len(lines))
                time.sleep(0.2)
        threading.Thread(target=watch, daemon=True).start()
    for line in sys.stdin:
        line = line.strip()
        if line:
            s.handle(json.loads(line))


if __name__ == "__main__":
    main()
