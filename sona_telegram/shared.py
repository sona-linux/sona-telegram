# Sona Telegram: a chat's shared media, and its info, without a window.
#
# The kinds of shared media are TDLib's message search filters, the way
# the official Telegram apps list them in a chat's info. Each kind is
# counted with getChatMessageCount, and its messages come with
# searchChatMessages (one chat) or searchMessages (all chats), a page at
# a time. MediaList keeps one kind's loaded messages and where the next
# page starts. The words a screen reader reads for each item, and for a
# chat's info and its members, are made here too, so all of it can be
# tested without a window.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

from . import wording

PAGE = 50           # messages asked for at a time

# (key, name, TDLib's filter, works when searching all chats)
KINDS = [
    ("photo", "Photos", "searchMessagesFilterPhoto", True),
    ("video", "Videos", "searchMessagesFilterVideo", True),
    ("photo_video", "Photos and videos", "searchMessagesFilterPhotoAndVideo", True),
    ("file", "Files", "searchMessagesFilterDocument", True),
    ("link", "Links", "searchMessagesFilterUrl", True),
    ("music", "Music", "searchMessagesFilterAudio", True),
    ("voice", "Voice messages", "searchMessagesFilterVoiceNote", True),
    ("video_note", "Video messages", "searchMessagesFilterVideoNote", True),
    ("gif", "GIFs", "searchMessagesFilterAnimation", True),
    ("poll", "Polls", "searchMessagesFilterPoll", True),
    ("mention", "Mentions", "searchMessagesFilterMention", False),
    ("pinned", "Pinned messages", "searchMessagesFilterPinned", False),
    ("chat_photo", "Chat photos", "searchMessagesFilterChatPhoto", True),
]
KIND = {k[0]: k for k in KINDS}


def kinds(all_chats=False):
    """The kinds to list: all of them for one chat, and the ones TDLib's
    searchMessages takes for all chats."""
    return [k for k in KINDS if k[3] or not all_chats]


def kind_name(kind):
    return KIND[kind][1]


def a_filter(kind):
    return {"@type": KIND[kind][2]}


def count_query(chat_id, kind):
    return {"@type": "getChatMessageCount", "chat_id": chat_id, "filter": a_filter(kind),
            "return_local": False}


def kind_words(kind, count=None):
    """A row of the list of kinds: "Photos, 12", "Files, counting"."""
    name = kind_name(kind)
    if count is None:
        return name
    if count < 0:
        return name + ", counting"
    if count == 0:
        return name + ", none"
    return "%s, %d" % (name, count)


class MediaList:
    """One kind of shared media, a page at a time. chat_id 0 means all
    chats. next_query() is the request for the next page, and add() takes
    its answer: the messages new to the list. secret: Telegram does not
    have what is in the chat; words in it are found by TDLib itself."""

    def __init__(self, chat_id, kind, query="", secret=False):
        self.chat_id = chat_id
        self.kind = kind
        self.query = query
        self.by_itself = secret and bool(query)
        self.items = []
        self.ids = set()
        self.next_from = 0          # searchChatMessages: the next from_message_id
        self.next_offset = ""       # searchMessages, searchSecretMessages: the next offset
        self.done = False
        self.loading = False
        self.total = None

    @property
    def all_chats(self):
        return not self.chat_id

    def next_query(self):
        if self.all_chats:
            return {"@type": "searchMessages", "chat_list": None, "query": self.query,
                    "offset": self.next_offset, "limit": PAGE, "filter": a_filter(self.kind),
                    "chat_type_filter": None, "min_date": 0, "max_date": 0}
        if self.by_itself:
            return {"@type": "searchSecretMessages", "chat_id": self.chat_id, "query": self.query,
                    "offset": self.next_offset, "limit": PAGE, "filter": a_filter(self.kind)}
        return {"@type": "searchChatMessages", "chat_id": self.chat_id, "query": self.query,
                "sender_id": None, "from_message_id": self.next_from, "offset": 0,
                "limit": PAGE, "filter": a_filter(self.kind)}

    def add(self, result):
        got = (result or {}).get("messages") or []
        if self.total is None:
            self.total = (result or {}).get("total_count")
        added = []
        for m in got:
            key = (m.get("chat_id"), m.get("id"))
            if m and key not in self.ids:
                self.ids.add(key)
                self.items.append(m)
                added.append(m)
        if self.all_chats or self.by_itself:
            self.next_offset = (result or {}).get("next_offset") or ""
            self.done = not self.next_offset or not got
        else:
            self.next_from = (result or {}).get("next_from_message_id") or 0
            self.done = not self.next_from or not got
        return added

    def forget(self, chat_id, ids):
        """These messages are deleted; whether any of them was here."""
        before = len(self.items)
        self.items = [m for m in self.items if m.get("chat_id") != chat_id or m.get("id") not in ids]
        return len(self.items) != before

    def find(self, chat_id, message_id):
        for m in self.items:
            if m.get("chat_id") == chat_id and m.get("id") == message_id:
                return m
        return None


# ---------- links ----------

def utf16_slice(text, offset, length):
    """Telegram counts text in UTF-16 code units."""
    raw = (text or "").encode("utf-16-le")
    return raw[offset * 2:(offset + length) * 2].decode("utf-16-le", "replace")


def links(message):
    """The web addresses in a message: its text's and its caption's
    links, and its link preview's, each once, in order."""
    content = (message or {}).get("content") or {}
    out = []
    for formatted in (content.get("text"), content.get("caption")):
        if not isinstance(formatted, dict):
            continue
        text = formatted.get("text", "")
        for e in formatted.get("entities") or []:
            kind = (e.get("type") or {}).get("@type", "")
            if kind == "textEntityTypeUrl":
                out.append(utf16_slice(text, e.get("offset", 0), e.get("length", 0)))
            elif kind == "textEntityTypeTextUrl":
                out.append((e.get("type") or {}).get("url", ""))
    preview = content.get("link_preview") or content.get("web_page") or {}
    if preview.get("url"):
        out.append(preview["url"])
    seen = []
    for url in out:
        url = url.strip()
        if url and url not in seen:
            seen.append(url)
    return seen


def link_url(message):
    """The address to open or copy: the first one, with https:// before
    a bare one."""
    found = links(message)
    if not found:
        return ""
    url = found[0]
    if "://" not in url and not url.startswith(("mailto:", "tg:")):
        url = "https://" + url
    return url


def link_title(message):
    preview = ((message or {}).get("content") or {}).get("link_preview") \
        or ((message or {}).get("content") or {}).get("web_page") or {}
    return preview.get("title") or preview.get("site_name") or ""


# ---------- an item, in words ----------

def own_post(message):
    sender = (message or {}).get("sender_id") or {}
    return sender.get("@type") == "messageSenderChat" and sender.get("chat_id") == message.get("chat_id")


def item_words(kind, message, names, all_chats=False, now=None):
    """One item of shared media: what it is first, then who sent it and
    when; in all chats, also the chat it is in."""
    content = message.get("content") or {}
    who = wording.sender_words(message, names)
    when = wording.time_words(message.get("date"), now)
    where = names.chat(message.get("chat_id")) if all_chats else ""
    caption = wording.text_of(content.get("caption"))
    sent = ""
    if not own_post(message) or all_chats:
        sent = "from " + who
    if where and not own_post(message) and where != who:
        sent += " in " + where
    parts = []
    c = content.get("@type", "")
    if c == "messageDocument":
        doc = content.get("document") or {}
        parts = [doc.get("file_name") or "A file with no name",
                 wording.size_words((doc.get("document") or {}).get("size"))]
    elif c == "messageAudio":
        audio = content.get("audio") or {}
        title = audio.get("title") or audio.get("file_name") or "Music with no name"
        parts = [title, "by " + audio["performer"] if audio.get("performer") else "",
                 wording.duration_words(audio.get("duration"))]
    elif c == "messageVoiceNote":
        parts = ["Voice message " + sent if sent else "Voice message", when,
                 wording.duration_words((content.get("voice_note") or {}).get("duration"))]
        sent = when = ""
    elif c == "messageVideoNote":
        parts = ["Video message", wording.duration_words(
            (content.get("video_note") or {}).get("duration"))]
    elif c == "messageVideo":
        video = content.get("video") or {}
        parts = ["Video", wording.duration_words(video.get("duration"))]
    elif c == "messagePhoto":
        parts = ["Photo"]
    elif c == "messageAnimation":
        parts = ["GIF"]
    elif kind == "link" or (c == "messageText" and links(message) and kind not in ("mention", "pinned")):
        url = link_url(message)
        parts = [link_title(message), url]
    elif c == "messagePoll":
        poll = content.get("poll") or {}
        parts = ["Poll: " + wording.text_of(poll.get("question")),
                 wording.plural(len(poll.get("options") or []), "choice")]
    else:
        said = wording.content_words(content, names, who)
        if c.startswith("messageChat"):
            said = "%s %s" % (who, said)
            sent = "in " + where if where else ""
        parts = [wording.shorten(said, 160)]
    out = ", ".join(p for p in parts + [sent, when] if p)
    if caption and c not in ("messageText",):
        out += ". " + wording.shorten(caption, 160)
    return out


# What plays in the window itself, and what it is called then.
PLAYS = {"messageVoiceNote": "voice message", "messageAudio": "music", "messageVideoNote": "video message",
         "messageVideo": "video", "messageDocument": "sound file"}


def has_picture(message):
    """Its sound can play here; its picture needs another program."""
    return ((message or {}).get("content") or {}).get("@type") in ("messageVideo", "messageVideoNote")


def can_play(message):
    """Whether its sound plays in the window itself: voice messages, music,
    videos. A video that can be seen only once is opened instead, with its
    picture."""
    content = (message or {}).get("content") or {}
    if content.get("@type") == "messageDocument":
        return ((content.get("document") or {}).get("mime_type") or "").startswith("audio/")
    return content.get("@type") in PLAYS and not (has_picture(message) and message.get("self_destruct_type"))


def end_words(media):
    if media.items:
        return "That is the end of the list, %s." % wording.plural(len(media.items), "item")
    return "Nothing here."


def none_words(kind, all_chats=False, query=""):
    name = wording.small(kind_name(kind))
    if query:
        return "No %s with %s." % (name, query)
    if all_chats:
        return "No %s in any chat." % name
    return "No %s in this chat." % name


# ---------- chat info ----------

def chat_type_words(model, chat_id):
    chat = model.chats.get(chat_id) or {}
    t = chat.get("type") or {}
    kind = t.get("@type", "")
    if kind in ("chatTypePrivate", "chatTypeSecret"):
        if t.get("user_id") and t.get("user_id") == model.me:
            return "Saved Messages"
        user = model.users.get(t.get("user_id")) or {}
        if (user.get("type") or {}).get("@type") == "userTypeBot":
            return "A bot"
        return "A secret chat" if kind == "chatTypeSecret" else "A private chat"
    if kind == "chatTypeSupergroup":
        return "A channel" if t.get("is_channel") else "A group"
    return "A group"


def public_link(usernames):
    active = (usernames or {}).get("active_usernames") or []
    return "https://t.me/" + active[0] if active else ""


def info_words(title, kind_words, description="", link="", members=None, extra=()):
    """What the About box of Chat info says, one thing a line."""
    lines = [title, kind_words]
    if description:
        lines.append("About: " + description)
    if link:
        lines.append("Link: " + link)
    if members is not None:
        lines.append(wording.plural(members, "member") if kind_words != "A channel"
                     else wording.plural(members, "subscriber"))
    lines += [x for x in extra if x]
    return "\n".join(lines)


STATUS = {
    "chatMemberStatusCreator": "owner",
    "chatMemberStatusAdministrator": "admin",
    "chatMemberStatusRestricted": "restricted",
    "chatMemberStatusBanned": "removed",
    "chatMemberStatusLeft": "left",
}


def member_words(member, names):
    sender = member.get("member_id") or {}
    if sender.get("@type") == "messageSenderChat":
        who = names.chat(sender.get("chat_id"))
        uid = 0
    else:
        uid = sender.get("user_id")
        who = names.user(uid)
    parts = [who]
    status = (member.get("status") or {}).get("@type", "")
    if member.get("tag"):
        parts.append(member["tag"])
    elif STATUS.get(status):
        parts.append(STATUS[status])
    user = names.users.get(uid) if hasattr(names, "users") else None
    if (user or {}).get("type", {}).get("@type") == "userTypeBot":
        parts.append("bot")
    if ((user or {}).get("status") or {}).get("@type") == "userStatusOnline" and uid != getattr(names, "me", 0):
        parts.append("online")
    return ", ".join(parts)


def members_hidden_words(kind_words, full):
    """Why the members are not listed, or "" when they can be."""
    if full.get("has_hidden_members"):
        return "The admins of this group hid its members."
    if not full.get("can_get_members"):
        if kind_words == "A channel":
            return "Only the channel's admins can see who follows it."
        return "Telegram does not let you see the members of this group."
    return ""
