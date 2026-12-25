# Sona Telegram: how chats and messages are put into words.
#
# Everything a screen reader reads in the lists comes from here, so it can
# be tested without a window. A message row reads
#     "sender, time: text"
# and then, in plain words, what else there is: the message it replies
# to, where it was forwarded from, that it was edited, its reactions, and
# whether it is still being sent.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import datetime

SHORT = 80          # how much of a message a preview or a reply quote keeps


def shorten(text, limit=SHORT):
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0] or text[:limit]
    return cut + "..."


def plural(n, word, words=None):
    return "%d %s" % (n, word if n == 1 else (words or word + "s"))


def duration_words(seconds):
    seconds = max(0, int(seconds or 0))
    if seconds < 60:
        return plural(seconds, "second")
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        out = plural(minutes, "minute")
        return out + (" " + plural(seconds, "second") if seconds else "")
    hours, minutes = divmod(minutes, 60)
    out = plural(hours, "hour")
    return out + (" " + plural(minutes, "minute") if minutes else "")


def size_words(size):
    size = int(size or 0)
    if size <= 0:
        return ""
    if size < 1000:
        return plural(size, "byte")
    if size < 1000 * 1000:
        return "%d kilobytes" % round(size / 1000)
    if size < 1000 * 1000 * 1000:
        return "%.1f megabytes" % (size / 1e6)
    return "%.1f gigabytes" % (size / 1e9)


def clock(t):
    hour = t.hour % 12 or 12
    return "%d:%02d %s" % (hour, t.minute, "AM" if t.hour < 12 else "PM")


def time_words(stamp, now=None):
    """3:05 PM today, "yesterday 3:05 PM", "December 20, 3:05 PM", and the
    year too when it is not this year."""
    t = datetime.datetime.fromtimestamp(int(stamp or 0))
    now = now or datetime.datetime.now()
    if t.date() == now.date():
        return clock(t)
    if t.date() == now.date() - datetime.timedelta(days=1):
        return "yesterday " + clock(t)
    day = "%s %d" % (t.strftime("%B"), t.day)
    if t.year != now.year:
        day += " %d" % t.year
    return "%s, %s" % (day, clock(t))


def text_of(formatted):
    return (formatted or {}).get("text", "") if isinstance(formatted, dict) else ""


def with_caption(what, content):
    caption = text_of(content.get("caption"))
    return "%s: %s" % (what, caption) if caption else what


def user_list(ids, names):
    people = [names.user(i) for i in ids]
    if len(people) <= 1:
        return "".join(people)
    return ", ".join(people[:-1]) + " and " + people[-1]


def content_words(content, names, sender=""):
    """One message's content in words: its text, or what it is."""
    content = content or {}
    kind = content.get("@type", "")
    if kind == "messageText":
        return text_of(content.get("text"))
    if kind == "messagePhoto":
        return with_caption("Photo", content)
    if kind == "messageVideo":
        video = content.get("video") or {}
        return with_caption("Video, " + duration_words(video.get("duration")), content)
    if kind == "messageVoiceNote":
        voice = content.get("voice_note") or {}
        what = "Voice message, " + duration_words(voice.get("duration"))
        return with_caption(what, content)
    if kind == "messageVideoNote":
        note = content.get("video_note") or {}
        return "Video message, " + duration_words(note.get("duration"))
    if kind == "messageAudio":
        audio = content.get("audio") or {}
        name = ", ".join(x for x in (audio.get("performer"), audio.get("title")) if x) \
            or audio.get("file_name") or "no name"
        return with_caption("Audio: %s, %s" % (name, duration_words(audio.get("duration"))), content)
    if kind == "messageDocument":
        doc = content.get("document") or {}
        size = size_words(((doc.get("document") or {}).get("size")))
        what = "File: " + (doc.get("file_name") or "no name") + (", " + size if size else "")
        return with_caption(what, content)
    if kind == "messageAnimation":
        return with_caption("Animation", content)
    if kind == "messageSticker":
        emoji = (content.get("sticker") or {}).get("emoji", "")
        return ("Sticker " + emoji).strip()
    if kind == "messageAnimatedEmoji":
        return content.get("emoji", "") or "Animated emoji"
    if kind == "messageDice":
        return "Dice %s, %s" % (content.get("emoji", ""), content.get("value", 0))
    if kind == "messageLocation":
        return "Location"
    if kind == "messageVenue":
        venue = content.get("venue") or {}
        return "Place: " + ", ".join(x for x in (venue.get("title"), venue.get("address")) if x)
    if kind == "messageContact":
        c = content.get("contact") or {}
        name = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x)
        return "Contact: " + ", ".join(x for x in (name, c.get("phone_number")) if x)
    if kind == "messagePoll":
        poll = content.get("poll") or {}
        options = [text_of(o.get("text")) for o in poll.get("options", [])]
        return "Poll: %s. Choices: %s." % (text_of(poll.get("question")), "; ".join(options))
    if kind == "messageCall":
        what = "Video call" if content.get("is_video") else "Call"
        reason = (content.get("discard_reason") or {}).get("@type", "")
        if reason == "callDiscardReasonMissed":
            return "Missed " + what.lower()
        if reason == "callDiscardReasonDeclined":
            return what + ", declined"
        return what + ", " + duration_words(content.get("duration"))
    # What happened in the chat.
    if kind == "messageChatAddMembers":
        return "added " + user_list(content.get("member_user_ids", []), names)
    if kind == "messageChatJoinByLink":
        return "joined by a link"
    if kind == "messageChatJoinByRequest":
        return "joined"
    if kind == "messageChatDeleteMember":
        who = names.user(content.get("user_id"))
        return "left the group" if who == sender else "removed " + who
    if kind == "messageChatChangeTitle":
        return "changed the name to " + content.get("title", "")
    if kind == "messageChatChangePhoto":
        return "changed the group photo"
    if kind == "messageChatDeletePhoto":
        return "removed the group photo"
    if kind in ("messageBasicGroupChatCreate", "messageSupergroupChatCreate"):
        return "made the group " + content.get("title", "")
    if kind == "messagePinMessage":
        return "pinned a message"
    if kind == "messageContactRegistered":
        return "joined Telegram"
    if kind == "messageScreenshotTaken":
        return "took a screenshot"
    if kind == "messageExpiredPhoto":
        return "Photo, no longer there"
    if kind == "messageExpiredVideo":
        return "Video, no longer there"
    if kind == "messageUnsupported":
        return "A message this version of Telegram can't show"
    name = kind[len("message"):] if kind.startswith("message") else kind
    return "A message of a kind Sona Telegram can't show yet (%s)" % (name or "unknown")


def reaction_words(message):
    reactions = (((message.get("interaction_info") or {}).get("reactions") or {})
                 .get("reactions") or [])
    parts = []
    for r in reactions:
        kind = r.get("type") or {}
        if kind.get("@type") == "reactionTypeEmoji":
            what = kind.get("emoji", "")
        elif kind.get("@type") == "reactionTypePaid":
            what = "star"
        else:
            what = "custom emoji"
        part = "%s %d" % (what, r.get("total_count", 1))
        if r.get("is_chosen"):
            part += ", yours"
        parts.append(part)
    return "Reactions: " + "; ".join(parts) if parts else ""


def forward_words(message, names):
    info = message.get("forward_info")
    if not info:
        return ""
    origin = info.get("origin") or {}
    kind = origin.get("@type", "")
    if kind == "messageOriginUser":
        who = names.user(origin.get("sender_user_id"))
    elif kind == "messageOriginHiddenUser":
        who = origin.get("sender_name") or "someone"
    elif kind == "messageOriginChat":
        who = names.chat(origin.get("sender_chat_id"))
    elif kind == "messageOriginChannel":
        who = names.chat(origin.get("chat_id"))
    else:
        who = "somewhere"
    return "Forwarded from " + who


def reply_words(message, names, find):
    reply = message.get("reply_to") or {}
    if reply.get("@type") != "messageReplyToMessage":
        if reply.get("@type") == "messageReplyToStory":
            return "In reply to a story"
        return ""
    quote = text_of((reply.get("quote") or {}).get("text"))
    other = None
    if reply.get("chat_id") in (0, None, message.get("chat_id")):
        other = find(reply.get("message_id"))
    if other is not None:
        who = sender_words(other, names)
        said = quote or content_words(other.get("content"), names, who)
        return "In reply to %s: %s" % (who, shorten(said))
    if quote:
        return "In reply to: " + shorten(quote)
    if reply.get("content"):
        return "In reply to: " + shorten(content_words(reply.get("content"), names))
    return "In reply to an earlier message"


def sender_words(message, names):
    if message.get("is_outgoing"):
        return "You"
    sender = message.get("sender_id") or {}
    if sender.get("@type") == "messageSenderUser":
        return names.user(sender.get("user_id"))
    if sender.get("@type") == "messageSenderChat":
        return names.chat(sender.get("chat_id"))
    return "Someone"


def state_words(message):
    state = (message.get("sending_state") or {}).get("@type", "")
    if state == "messageSendingStatePending":
        return "Sending"
    if state == "messageSendingStateFailed":
        return "Not sent"
    return ""


def message_words(message, names, find=lambda _id: None, now=None):
    """A message row: "Alice, 3:05 PM: text. In reply to ...". find(id)
    gives another message of the same chat, if it is loaded."""
    who = sender_words(message, names)
    said = content_words(message.get("content"), names, who)
    out = "%s, %s: %s" % (who, time_words(message.get("date"), now), said or "(empty)")
    extras = [reply_words(message, names, find), forward_words(message, names),
              "Edited" if message.get("edit_date") else "",
              reaction_words(message), state_words(message)]
    for extra in extras:
        if extra:
            out = out.rstrip()
            if out[-1] not in ".!?":
                out += "."
            out += " " + extra
    return out


def preview_words(message, names, private):
    """The last message, short, as the chat list shows it."""
    if not message:
        return ""
    who = sender_words(message, names)
    said = shorten(content_words(message.get("content"), names, who))
    sender = message.get("sender_id") or {}
    own_post = (sender.get("@type") == "messageSenderChat"
                and sender.get("chat_id") == message.get("chat_id"))
    if own_post or (private and not message.get("is_outgoing")):
        return said
    return "%s: %s" % (who, said)


def chat_words(title, unread=0, mentions=0, pinned=False, muted=False, preview=""):
    """A chat row: "Alice, 2 unread, pinned, muted. Hi there"."""
    parts = [title or "No name"]
    if unread:
        parts.append(str(unread) + " unread")
    if mentions:
        parts.append(plural(mentions, "mention"))
    if pinned:
        parts.append("pinned")
    if muted:
        parts.append("muted")
    out = ", ".join(parts)
    if preview:
        out += ". " + preview
    return out


def notice_words(chat_title, private, message, names, limit=300):
    """What is said for a new message in a chat that is not open."""
    who = sender_words(message, names)
    said = shorten(content_words(message.get("content"), names, who), limit)
    if private:
        return "Message from %s: %s" % (who, said)
    return "%s, from %s: %s" % (chat_title, who, said)


# ---------- errors ----------

def error_words(error):
    """A TDLib error in plain words."""
    message = (error or {}).get("message", "") or ""
    code = (error or {}).get("code", 0)
    plain = {
        "PHONE_NUMBER_INVALID": "Telegram says this phone number is not right. "
                                "Type it with the country code, for example +1 for the United States.",
        "PHONE_NUMBER_BANNED": "Telegram has blocked this phone number.",
        "PHONE_NUMBER_FLOOD": "Telegram asked for too many codes for this number. Try again later.",
        "PHONE_CODE_INVALID": "That code is not right. Check it, and type it again.",
        "PHONE_CODE_EMPTY": "Type the code Telegram sent you.",
        "PHONE_CODE_EXPIRED": "That code has run out. Choose Send the code again.",
        "PASSWORD_HASH_INVALID": "That password is not right. Try again.",
        "MESSAGE_NOT_MODIFIED": "The message is the same as before.",
        "MESSAGE_ID_INVALID": "That message can't be changed.",
        "MESSAGE_EDIT_TIME_EXPIRED": "It is too late to edit that message.",
        "MESSAGE_DELETE_FORBIDDEN": "You can't delete that message.",
        "CHAT_WRITE_FORBIDDEN": "You can't write in this chat.",
        "EMAIL_INVALID": "That email address is not right.",
        "CODE_INVALID": "That code is not right. Check it, and type it again.",
    }
    for key, words in plain.items():
        if key in message:
            return words
    if code == 429 or "Too Many Requests" in message:
        seconds = "".join(ch for ch in message.rsplit(" ", 1)[-1] if ch.isdigit())
        if seconds:
            return "Telegram asks you to wait %s before trying again." % duration_words(int(seconds))
        return "Telegram asks you to wait before trying again."
    if code == 401 or "Unauthorized" in message:
        return "Telegram logged this computer out. Log in again."
    if "network" in message.lower() or "connection" in message.lower() or code == -1:
        return "Telegram can't be reached. Check the internet connection."
    return "Telegram said: " + (message or "an error, number %s" % code) + "."


def phone_words(number, execute=None):
    """A phone number in groups, the way its country writes it, so that a
    screen reader says "1 555 555 0100" and not fifteen billion. TDLib
    knows how (execute); without its answer, groups of three."""
    digits = "".join(c for c in str(number or "") if c.isdigit())
    if not digits:
        return ""
    try:
        info = execute({"@type": "getPhoneNumberInfoSync", "language_code": "en",
                        "phone_number_prefix": digits}) if execute else None
    except Exception:  # noqa: BLE001
        info = None
    code, rest = (info or {}).get("country_calling_code", ""), (info or {}).get("formatted_phone_number", "")
    if code and rest and "-" not in rest:
        return "+%s %s" % (code, rest)
    if digits.startswith("1") and len(digits) == 11:
        return "+1 %s %s %s" % (digits[1:4], digits[4:7], digits[7:])
    if len(digits) < 8:
        return "+" + digits
    parts = []
    rest = digits[2:]
    while len(rest) > 4:
        parts.append(rest[:3])
        rest = rest[3:]
    return "+%s %s" % (digits[:2], " ".join(parts + [rest]))


def code_type_words(code_info, execute=None):
    """Where Telegram sent the login code."""
    kind = ((code_info or {}).get("type") or {}).get("@type", "")
    phone = phone_words((code_info or {}).get("phone_number", ""), execute)
    to = " to " + phone if phone else ""
    if kind == "authenticationCodeTypeTelegramMessage":
        return "Telegram sent a code to your Telegram app on your other phone or computer."
    if kind in ("authenticationCodeTypeSms", "authenticationCodeTypeSmsWord",
                "authenticationCodeTypeSmsPhrase"):
        return "Telegram sent a code by text message%s." % to
    if kind == "authenticationCodeTypeCall":
        return "Telegram is calling%s to tell you the code." % to
    if kind in ("authenticationCodeTypeFlashCall", "authenticationCodeTypeMissedCall"):
        return "Telegram will call%s. The code is the last digits of the number that calls." % to
    if kind == "authenticationCodeTypeFragment":
        return "Telegram sent the code to Fragment."
    return "Telegram sent you a code."
