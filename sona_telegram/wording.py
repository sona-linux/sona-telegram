# Sona Telegram: how chats and messages are put into words.
#
# Everything a screen reader reads in the lists comes from here, so it can
# be tested without a window. The order is Unigram's, the Telegram program
# for Windows that blind people know:
#     who: what it replies to, where it is from, what it says, who signed
#     it, that it was edited, when it was sent or received, whether it was
#     seen, how often it was seen, its reactions
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import datetime
import locale
import re
import unicodedata

from . import entities

SHORT = 80          # how much of a message a preview or a quote keeps


def shorten(text, limit=SHORT):
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0] or text[:limit]
    return cut + "..."


def number(n):
    return "{:,}".format(int(n or 0))


def plural(n, word, words=None):
    return "%s %s" % (number(n), word if n == 1 else (words or word + "s"))


def too_long(what, text, limit):
    """What is wrong with a text that has more letters than Telegram
    takes; else ""."""
    n = entities.units((text or "").strip())
    return "%s has at most %s letters, this one has %s." % (what, number(limit), number(n)) if n > limit else ""


def name_wrong(name, about=""):
    """What is wrong with the name of a group, channel or topic, and with
    what is said about it; else ""."""
    if not name.strip():
        return "Type a name."
    return too_long("A name", name, 128) or too_long("A description", about, 255)


def sentences(parts):
    """Parts put one after the other, each ended with a full stop."""
    out = ""
    for part in parts:
        part = (part or "").strip()
        if not part:
            continue
        if out and out[-1] not in ".!?:":
            out += "."
        out += (" " if out else "") + part
    return out


def small(words):
    """For the middle of a sentence: "Photos" is photos, "GIFs" stays."""
    return words if words[1:2].isupper() else words[:1].lower() + words[1:]


def big(words):
    """For the start of one; what comes later stays as it is."""
    return words[:1].upper() + words[1:]


def duration_words(seconds):
    seconds = max(0, int(seconds or 0))
    if seconds < 60:
        return plural(seconds, "second")
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        out = plural(minutes, "minute")
        return out + (" " + plural(seconds, "second") if seconds else "")
    hours, minutes = divmod(minutes, 60)
    if hours < 48:
        out = plural(hours, "hour")
        return out + (" " + plural(minutes, "minute") if minutes else "")
    return plural(hours // 24, "day")


def span_words(seconds):
    """A round span of time, for timers: 1 hour, 1 day, 1 week, 1 month."""
    for size, word in ((31536000, "year"), (2592000, "month"), (604800, "week"), (86400, "day")):
        if seconds and seconds % size == 0:
            return plural(seconds // size, word)
    return duration_words(seconds)


def size_words(size):
    """2 kilobytes, 1.5 megabytes, 8 megabytes."""
    size = int(size or 0)
    if size <= 0:
        return ""
    if size < 1000:
        return plural(size, "byte")
    for unit, name in ((1e3, "kilobyte"), (1e6, "megabyte"), (1e9, "gigabyte")):
        n = round(size / unit, 0 if unit == 1e3 else 1)
        if n < 1000 or unit == 1e9:
            return "%g %s" % (n, name if n == 1 else name + "s")


# ---------- times ----------

def clock(t):
    hour = t.hour % 12 or 12
    return "%d:%02d %s" % (hour, t.minute, "AM" if t.hour < 12 else "PM")


def date_words(day, today):
    words = "%s %d" % (day.strftime("%B"), day.day)
    return words + (", %d" % day.year if day.year != today.year else "")


def time_words(stamp, now=None):
    """3:05 PM today, "yesterday 3:05 PM", "tomorrow 3:05 PM", "December 20,
    3:05 PM", and the year too when it is not this year."""
    t = datetime.datetime.fromtimestamp(int(stamp or 0))
    now = now or datetime.datetime.now()
    if t.date() == now.date():
        return clock(t)
    for days, name in ((-1, "yesterday "), (1, "tomorrow ")):
        if t.date() == now.date() + datetime.timedelta(days=days):
            return name + clock(t)
    return "%s, %s" % (date_words(t.date(), now.date()), clock(t))


def day_words(stamp, now=None):
    """The line between two days in a chat: Today, Yesterday, or
    "Sunday, December 20"."""
    day = datetime.datetime.fromtimestamp(int(stamp or 0)).date()
    today = (now or datetime.datetime.now()).date()
    if day == today:
        return "Today"
    if day == today - datetime.timedelta(days=1):
        return "Yesterday"
    return "%s, %s" % (day.strftime("%A"), date_words(day, today))


def day_of(stamp):
    return datetime.datetime.fromtimestamp(int(stamp or 0)).date()


MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december")


def day_first():
    """Whether this computer writes the day before the month (24/12)."""
    try:
        order = locale.nl_langinfo(locale.D_FMT)
    except (AttributeError, ValueError):
        return False
    day, month = (min((order.find(x) for x in letters if x in order), default=-1)
                  for letters in (("%d", "%e"), ("%m", "%b", "%B")))
    return 0 <= day < month


def parse_day(words, now=None):
    """The day somebody typed: 12/24/2026, December 24, 24 Dec 2026,
    2026-12-24, yesterday. Without a year, the last one there was. None
    when it is no day."""
    today = (now or datetime.datetime.now()).date()
    words = (words or "").strip().lower().replace(",", " ")
    if words in ("today", "yesterday"):
        return today - datetime.timedelta(days=int(words == "yesterday"))
    parts = [re.sub(r"^(\d+)(st|nd|rd|th)$", r"\1", p) for p in re.split(r"[\s/.\-]+", words) if p]
    names = [i for i, p in enumerate(parts) if len(p) >= 3 and any(m.startswith(p) for m in MONTHS)]
    numbers = [int(p) for p in parts if p.isdigit()]
    if len(numbers) + len(names) != len(parts) or len(names) > 1:
        return None
    year = 0
    if names:
        month = next(n for n, m in enumerate(MONTHS, 1) if m.startswith(parts[names[0]]))
        if len(numbers) not in (1, 2):
            return None
        day, year = numbers[0], numbers[1] if len(numbers) == 2 else 0
        if day > 31:
            day, year = year, day
    elif len(numbers) == 3 and numbers[0] > 31:
        year, month, day = numbers
    elif len(numbers) in (2, 3):
        month, day = numbers[:2]
        if month > 12 or day <= 12 and ("." in words or day_first()):
            month, day = day, month
        year = numbers[2] if len(numbers) == 3 else 0
    else:
        return None
    try:
        if year:
            return datetime.date(year + 2000 if year < 100 else year, month, day)
        this = datetime.date(today.year, month, day)
        return this if this <= today else datetime.date(today.year - 1, month, day)
    except ValueError:
        return None


# ---------- small things ----------

def text_of(formatted):
    return (formatted or {}).get("text", "") if isinstance(formatted, dict) else ""


def with_caption(what, content, revealed=False):
    caption = entities.spoken(content.get("caption"), revealed)
    return "%s: %s" % (what, caption) if caption else what


def names_words(people, most=0):
    """ "Alice, Bob and Carol". When there are more than most, the others
    are only counted."""
    if most and len(people) > most:
        people = people[:most - 1] + ["%d others" % (len(people) - most + 1)]
    return ", ".join(people[:-1]) + " and " + people[-1] if len(people) > 1 else "".join(people)


def user_list(ids, names):
    return names_words([names.user(i) for i in ids])


def emoji_name(emoji):
    """An emoji's name, for menus and buttons: "thumbs up"."""
    out = []
    for c in emoji or "":
        if c in "\u200d\ufe0f\ufe0e" or "\U0001f3fb" <= c <= "\U0001f3ff":
            continue
        out.append(unicodedata.name(c, "").lower().replace(" sign", "").replace("heavy black heart", "red heart"))
    return " ".join(x for x in out if x)


def with_name(emoji):
    name = emoji_name(emoji)
    return "%s %s" % (emoji, name) if name else emoji


# ---------- what a message says ----------

def poll_words(poll, description=None):
    quiz = (poll.get("type") or {}).get("@type") == "pollTypeQuiz"
    voted = any(o.get("is_chosen") for o in poll.get("options", []))
    results = voted or poll.get("is_closed")
    choices = []
    for o in poll.get("options", []):
        words = text_of(o.get("text"))
        if results:
            words += ", %d percent" % o.get("vote_percentage", 0)
        if o.get("is_chosen"):
            words += ", your vote"
        choices.append(words)
    return sentences([
        ("Quiz: " if quiz else "Poll: ") + text_of(poll.get("question")),
        text_of(description), "Choices: " + "; ".join(choices) if choices else "",
        plural(poll.get("total_voter_count", 0), "vote"),
        "Closed" if poll.get("is_closed") else ""])


def checklist_words(checklist, names):
    tasks = checklist.get("tasks", [])
    done = sum(1 for t in tasks if t.get("completed_by") or t.get("completion_date"))
    words = ["%s%s" % (text_of(t.get("text")), ", done" if t.get("completed_by") or t.get("completion_date") else "")
             for t in tasks]
    return sentences(["Checklist: " + text_of(checklist.get("title")),
                      "%d of %d done" % (done, len(tasks)), "; ".join(words)])


def audio_name(audio):
    return ", ".join(x for x in (audio.get("performer"), audio.get("title")) if x) \
        or audio.get("file_name") or "no name"


def call_words(content, mine=False):
    """A call that is over; mine: you called."""
    what = "Video call" if content.get("is_video") else "Call"
    reason = (content.get("discard_reason") or {}).get("@type", "")
    if reason == "callDiscardReasonMissed":
        return what + ", not answered" if mine else "Missed " + what.lower()
    if reason == "callDiscardReasonDeclined":
        return what + ", declined"
    return what + (", " + duration_words(content.get("duration")) if content.get("duration") else "")


def call_row_words(message, names):
    """The same in the list of your calls: with whom, and when."""
    content, mine = message.get("content") or {}, message.get("is_outgoing")
    if content.get("@type") == "messageCall":
        words = call_words(content, mine)
        words = ("you called: " + small(words.partition(", ")[2] or "connected") if mine and not content.get("is_video")
                 else small(words))
    else:
        words = small(content_words(content, names))
    return ", ".join((names.chat(message.get("chat_id")), words, time_words(message.get("date"))))


def missed_call(message):
    """Whether it says that somebody called, and nobody answered."""
    content = message.get("content") or {}
    return (content.get("@type") == "messageCall" and not message.get("is_outgoing")
            and (content.get("discard_reason") or {}).get("@type") == "callDiscardReasonMissed")


def story_message_words(content, names):
    """A story that somebody sent you, or was mentioned in."""
    chat_id = content.get("story_poster_chat_id", 0)
    mine = bool(chat_id) and chat_id == getattr(names, "me", 0)
    if content.get("via_mention"):
        return "Mentioned in your story" if mine else "Mentioned you in a story"
    return "Your story" if mine else "Story from " + names.chat(chat_id)


EXPIRED = {
    "messageExpiredPhoto": "Photo, no longer there", "messageExpiredVideo": "Video, no longer there",
    "messageExpiredVideoNote": "Video message, no longer there",
    "messageExpiredVoiceNote": "Voice message, no longer there",
}


def media_words(content, names, revealed=False):
    """The content of a message a person sent, or None."""
    kind = content.get("@type", "")
    if kind == "messageText":
        text = entities.spoken(content.get("text"), revealed)
        title = (content.get("link_preview") or {}).get("title", "")
        return sentences([text, "Link: " + shorten(title) if title and title not in text else ""])
    if kind == "messagePhoto":
        return with_caption("Hidden photo" if content.get("has_spoiler") else "Photo", content, revealed)
    if kind == "messageVideo":
        length = duration_words((content.get("video") or {}).get("duration"))
        return with_caption(("Hidden video, " if content.get("has_spoiler") else "Video, ") + length,
                            content, revealed)
    if kind == "messageVoiceNote":
        voice = content.get("voice_note") or {}
        result = voice.get("speech_recognition_result") or {}
        played = "" if content.get("is_listened", True) else ", not played"
        return sentences([with_caption("Voice message, " + duration_words(voice.get("duration")) + played, content,
                                       revealed),
                          "In words: " + result.get("text", "") if result.get("text") else ""])
    if kind == "messageVideoNote":
        note = content.get("video_note") or {}
        result = note.get("speech_recognition_result") or {}
        played = "" if content.get("is_viewed", True) else ", not played"
        return sentences(["Video message, " + duration_words(note.get("duration")) + played,
                          "In words: " + result.get("text", "") if result.get("text") else ""])
    if kind == "messageAudio":
        audio = content.get("audio") or {}
        return with_caption("Audio: %s, %s" % (audio_name(audio), duration_words(audio.get("duration"))),
                            content, revealed)
    if kind == "messageDocument":
        doc = content.get("document") or {}
        size = size_words((doc.get("document") or {}).get("size"))
        return with_caption("File: " + (doc.get("file_name") or "no name") + (", " + size if size else ""),
                            content, revealed)
    if kind == "messageAnimation":
        return with_caption("GIF", content, revealed)
    if kind == "messageSticker":
        return ("Sticker " + (content.get("sticker") or {}).get("emoji", "")).strip()
    if kind == "messageAnimatedEmoji":
        return content.get("emoji", "") or "Animated emoji"
    if kind == "messageDice":
        return "Dice %s, %s" % (content.get("emoji", ""), content.get("value", 0) or "rolling")
    if kind == "messageLocation":
        return "Location"
    if kind == "messageLiveLocation":
        return "Live location"
    if kind == "messageVenue":
        venue = content.get("venue") or {}
        return "Place: " + ", ".join(x for x in (venue.get("title"), venue.get("address")) if x)
    if kind == "messageContact":
        c = content.get("contact") or {}
        name = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x)
        return "Contact: " + ", ".join(x for x in (name, phone_words(c.get("phone_number"))) if x)
    if kind == "messagePoll":
        return poll_words(content.get("poll") or {}, content.get("description"))
    if kind == "messageChecklist":
        return checklist_words(content.get("list") or {}, names)
    if kind == "messageStory":
        return story_message_words(content, names)
    if kind == "messageGame":
        return "Game: " + ((content.get("game") or {}).get("title") or "")
    if kind == "messageInvoice":
        return "Invoice: " + ((content.get("product_info") or {}).get("title") or "")
    if kind == "messagePaidMedia":
        return with_caption("Paid media, %s" % plural(content.get("star_count", 0), "star"), content, revealed)
    if kind == "messageCall":
        return call_words(content)
    if kind in EXPIRED:
        return EXPIRED[kind]
    if kind == "messageUnsupported":
        return "A message this version of Telegram can't show"
    return None


def service_words(content, names, sender=""):
    """What happened in the chat, after the name of who did it, or None."""
    kind = content.get("@type", "")
    users = content.get("member_user_ids", [])
    title = content.get("title", "")
    simple = {
        "messageChatJoinByLink": "joined by a link", "messageChatJoinByRequest": "joined",
        "messageChatChangePhoto": "changed the group photo", "messageChatDeletePhoto": "removed the group photo",
        "messagePinMessage": "pinned a message", "messageContactRegistered": "joined Telegram",
        "messageScreenshotTaken": "took a screenshot", "messageVideoChatStarted": "started a voice chat",
        "messageForumTopicCreated": "made the topic " + content.get("name", ""),
        "messageForumTopicEdited": ("renamed the topic to " + content.get("name", "")) if content.get("name")
        else "changed the topic's icon",
        "messageChatSetTheme": "changed the chat's theme", "messageChatSetBackground": "changed the wallpaper",
        "messageCustomServiceAction": content.get("text", ""),
        "messageSuggestProfilePhoto": "suggested a photo for your profile",
        "messageGiftedPremium": "gave Telegram Premium", "messageGiftedStars": "gave stars",
        "messageGift": "sent a gift", "messageUpgradedGift": "sent a gift",
        "messageGiveaway": "started a giveaway", "messageGiveawayCreated": "started a giveaway",
        "messageGiveawayCompleted": "finished a giveaway", "messageGiveawayWinners": "finished a giveaway",
        "messageChatUpgradeTo": "made this a larger group", "messageChatUpgradeFrom": "made this a larger group",
        "messagePaymentSuccessful": "paid", "messageBotWriteAccessAllowed": "allowed the bot to write",
        "messageWebAppDataSent": "sent data to the bot", "messageProximityAlertTriggered": "is near",
        "messageChecklistTasksDone": "changed the checklist",
        "messageChecklistTasksAdded": "added to the checklist",
    }
    if kind in simple:
        return simple[kind]
    if kind == "messageChatAddMembers":
        who = user_list(users, names)
        return "joined" if who == sender else "added " + who
    if kind == "messageChatDeleteMember":
        who = names.user(content.get("user_id"))
        return "left the group" if who == sender else "removed " + who
    if kind == "messageChatChangeTitle":
        return "changed the name to " + title
    if kind in ("messageBasicGroupChatCreate", "messageSupergroupChatCreate"):
        return "made the group " + title
    if kind == "messageVideoChatScheduled":
        return "planned a voice chat for " + time_words(content.get("start_date"))
    if kind == "messageVideoChatEnded":
        return "ended the voice chat, " + duration_words(content.get("duration"))
    if kind == "messageInviteVideoChatParticipants":
        return "invited %s to the voice chat" % user_list(content.get("user_ids", []), names)
    if kind == "messageGroupCall":
        return "missed a group call" if content.get("was_missed") else "group call"
    if kind == "messageForumTopicIsClosedToggled":
        return "closed the topic" if content.get("is_closed") else "opened the topic again"
    if kind == "messageForumTopicIsHiddenToggled":
        return "hid the topic" if content.get("is_hidden") else "showed the topic again"
    if kind == "messageChatSetMessageAutoDeleteTime":
        seconds = content.get("message_auto_delete_time", 0)
        return "set messages to delete themselves after " + span_words(seconds) if seconds \
            else "switched off messages that delete themselves"
    if kind == "messageChatBoost":
        return "boosted the group"
    if kind == "messageGameScore":
        return "scored %d" % content.get("score", 0)
    return None


def found_words(result):
    """One of the things that a bot found for you (inline.py)."""
    kind = result.get("@type", "")[len("inlineQueryResult"):]
    field = "voice_note" if kind == "VoiceNote" else kind.lower()
    what = media_words({"@type": "message" + kind, field: result.get(field)}, None)
    return sentences([what, result.get("title"), shorten(result.get("description"))])


def is_service(message):
    content = (message or {}).get("content") or {}
    return media_words(content, _Nobody) is None


class _Nobody:
    """Names for a moment when nobody's name matters."""
    user = chat = staticmethod(lambda _id: "")


def content_words(content, names, sender="", revealed=False):
    """One message's content in words: its text, or what it is."""
    content = content or {}
    words = media_words(content, names, revealed)
    if words is None:
        words = service_words(content, names, sender)
    if words is None:
        kind = content.get("@type", "")
        name = kind[len("message"):] if kind.startswith("message") else kind
        words = "A message of a kind Sona Telegram can't show yet (%s)" % (name or "unknown")
    return words


def said_words(message, names, sender="", revealed=False):
    """The same for a whole message: one that goes away after it was opened
    says that first."""
    content = message.get("content") or {}
    words = call_words(content, message.get("is_outgoing")) if content.get("@type") == "messageCall" else \
        content_words(content, names, sender, revealed)
    if message.get("is_channel_post") and "VideoChat" in content.get("@type", ""):
        words = words.replace("voice chat", "live stream")      # what a channel calls it
    goes = {"messageSelfDestructTypeImmediately": "One-time ", "messageSelfDestructTypeTimer": "Self-destructing "}.get(
        (message.get("self_destruct_type") or {}).get("@type"), "")
    gone = content.get("@type") in EXPIRED
    return goes + small(words) if goes and not gone else words


# ---------- what goes with a message ----------

def reaction_kind(kind):
    kind = kind or {}
    if kind.get("@type") == "reactionTypeEmoji":
        return kind.get("emoji", "")
    return "star" if kind.get("@type") == "reactionTypePaid" else "custom emoji"


def reaction_words(message):
    reactions = (((message.get("interaction_info") or {}).get("reactions") or {})
                 .get("reactions") or [])
    parts = []
    for r in reactions:
        part = "%s %d" % (reaction_kind(r.get("type")), r.get("total_count", 1))
        if r.get("is_chosen"):
            part += ", yours"
        parts.append(part)
    return "Reactions: " + "; ".join(parts) if parts else ""


def origin_words(origin, names):
    origin = origin or {}
    kind = origin.get("@type", "")
    if kind == "messageOriginUser":
        return names.user(origin.get("sender_user_id"))
    if kind == "messageOriginHiddenUser":
        return origin.get("sender_name") or "someone"
    if kind == "messageOriginChat":
        return names.chat(origin.get("sender_chat_id"))
    if kind == "messageOriginChannel":
        return names.chat(origin.get("chat_id"))
    return "somewhere"


def forward_words(message, names):
    info = message.get("forward_info")
    if not info:
        return ""
    return "Forwarded from " + origin_words(info.get("origin"), names)


def reply_words(message, names, find):
    """Whom a message replies to, and the words it quotes."""
    reply = message.get("reply_to") or {}
    if reply.get("@type") == "messageReplyToStory":
        mine = reply.get("story_poster_chat_id") == getattr(names, "me", None)
        return "Replying to your story" if mine else "Replying to a story"
    if reply.get("@type") != "messageReplyToMessage":
        return ""
    quote = reply.get("quote") or {}
    said = ": " + shorten(text_of(quote.get("text"))) if quote.get("is_manual") else ""
    if reply.get("chat_id") in (0, None, message.get("chat_id")):
        other = find(reply.get("message_id"))
        if other is not None:
            return "Replying to %s%s" % (sender_words(other, names), said)
    if reply.get("origin"):
        return "Replying to %s%s" % (origin_words(reply.get("origin"), names), said)
    return "Replying to an earlier message" + said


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


def when_words(message, now=None, brief=False):
    """When it was sent or received, or will be. brief: only the time of one
    that is there, for a row, which says who sent it already."""
    plan = message.get("scheduling_state") or {}
    if plan.get("@type") == "messageSchedulingStateSendAtDate":
        return "Will be sent " + time_words(plan.get("send_date"), now)
    if plan:
        return "Will be sent when they are online"
    if state_words(message):
        return state_words(message)
    if brief or message.get("is_channel_post"):
        return time_words(message.get("date"), now)
    return ("Sent " if message.get("is_outgoing") else "Received ") + time_words(message.get("date"), now)


def buttons_of(message):
    """The buttons under a bot's message, row after row."""
    markup = (message or {}).get("reply_markup") or {}
    if markup.get("@type") != "replyMarkupInlineKeyboard":
        return []
    return [b for row in markup.get("rows", []) for b in row]


def message_words(message, names, find=lambda _id: None, now=None, seen=None, sender=True, revealed=False, when=True):
    """A message row: "Alice: text. 3:05 PM". find(id) gives
    another message of the same chat, if it is loaded. seen: whether your
    own message was seen (None: not known, or not your own). when: with
    its time, which a message that has just come does not need."""
    who = sender_words(message, names)
    content = message.get("content") or {}
    if media_words(content, names) is None:
        return sentences(["%s %s" % (who, said_words(message, names, who)),
                          time_words(message.get("date"), now) if when else "", reaction_words(message)])
    info = message.get("interaction_info") or {}
    replies = ((info.get("reply_info") or {}).get("reply_count") or 0)
    buttons = buttons_of(message)
    own = message.get("is_outgoing") and not state_words(message) and not message.get("scheduling_state")
    body = sentences([
        reply_words(message, names, find), forward_words(message, names),
        said_words(message, names, who, revealed) or "(empty)",
        "By " + message["author_signature"] if message.get("author_signature") else "",
        "Via " + names.user(message["via_bot_user_id"]) if message.get("via_bot_user_id") else "",
        "Edited" if message.get("edit_date") else "",
        when_words(message, now, brief=True) if when else "",
        {True: "Seen", False: "Not seen"}.get(seen, "") if own else "",
        plural(info.get("view_count", 0), "view") if message.get("is_channel_post") and info.get("view_count") else "",
        plural(replies, "comment" if message.get("is_channel_post") else "reply",
               None if message.get("is_channel_post") else "replies") if replies else "",
        "Pinned" if message.get("is_pinned") else "",
        reaction_words(message),
        plural(len(buttons), "button") if buttons else ""])
    if not sender and not message.get("is_outgoing"):
        return body
    return "%s: %s" % (who, body)


# ---------- stories ----------

def story_content_words(story):
    """What a story shows: Photo, or Video, 15 seconds."""
    content = story.get("content") or {}
    kind = content.get("@type", "")
    if kind == "storyContentPhoto":
        return "Photo"
    if kind == "storyContentVideo":
        video = content.get("video") or {}
        words = "Video, " + duration_words(round(video.get("duration") or 0))
        return words + ", without sound" if video.get("is_animation") else words
    if kind == "storyContentLive":
        return "Live stream"
    return "A story this version of Telegram can't show"


def area_words(area, names):
    """Something on a story that can be pressed: a link, a place..."""
    t = area.get("type") or {}
    kind = t.get("@type", "")[len("storyAreaType"):]
    if kind == "Link":
        return "Link: " + t.get("url", "")
    if kind == "Venue":
        venue = t.get("venue") or {}
        return "Place: " + ", ".join(x for x in (venue.get("title"), venue.get("address")) if x)
    if kind == "Location":
        address = t.get("address") or {}
        return "Place: " + (", ".join(x for x in (address.get("street"), address.get("city"), address.get("state"))
                                      if x) or "on a map")
    if kind == "Message":
        return "Shows a message of " + names.chat(t.get("chat_id"))
    if kind == "Weather":
        celsius = t.get("temperature", 0)
        return "Weather: %s, %d degrees Celsius, %d Fahrenheit" % (
            emoji_name(t.get("emoji")) or "now", round(celsius), round(celsius * 1.8 + 32))
    if kind == "SuggestedReaction":
        count = t.get("total_count", 0)
        return "Asks for %s%s" % (reaction_kind(t.get("reaction_type")), ", %s so far" % number(count) if count else "")
    if kind == "UpgradedGift":
        return "A gift, " + t.get("gift_name", "")
    return ""


def who_sees_words(privacy, mine):
    """Who can see a story; of somebody else's, only that it is for few."""
    kind = (privacy or {}).get("@type", "")[len("storyPrivacySettings"):]
    if not mine:
        return {"CloseFriends": "For close friends", "SelectedUsers": "For a few chosen people"}.get(kind, "")
    without = len(privacy.get("except_user_ids") or []) if privacy else 0
    who = {"Everyone": "Everybody can see it", "Contacts": "Your contacts can see it",
           "CloseFriends": "Your close friends can see it",
           "SelectedUsers": "%s can see it" % plural(len((privacy or {}).get("user_ids") or []), "person", "people"),
           }.get(kind, "")
    return who + (", but not %s" % plural(without, "person", "people") if who and without else "")


def story_words(story, names, now=None):
    """A story as a row says it."""
    mine = bool(story.get("can_be_edited") or story.get("can_get_interactions"))
    info = story.get("interaction_info") or {}
    origin = (story.get("repost_info") or {}).get("origin") or {}
    first = names.chat(origin["chat_id"]) if origin.get("chat_id") else origin.get("poster_name", "")
    seen = [plural(info.get(field, 0), word) for field, word in (
        ("view_count", "view"), ("reaction_count", "reaction"), ("forward_count", "forward")) if info.get(field)]
    music = story.get("music")
    yours = story.get("chosen_reaction_type")
    return sentences([
        with_caption(story_content_words(story), story),
        "Music: " + audio_name(music) if music else "",
        "First posted by " + first if first else ""] + [
        area_words(a, names) for a in story.get("areas") or []] + [
        who_sees_words(story.get("privacy_settings"), mine),
        "Kept on the profile" if mine and story.get("is_posted_to_chat_page") else "",
        "Being posted" if story.get("is_being_posted") else time_words(story.get("date"), now),
        "Edited" if story.get("is_edited") else "",
        ", ".join(seen), "Your reaction: " + reaction_kind(yours) if yours else ""])


def story_chat_words(chat_id, active, names, new, now=None):
    """A chat in the list of those with stories."""
    there = active.get("stories") or []
    count = plural(len(there), "story", "stories")
    if new:
        count = plural(new, "new story", "new stories") if new == len(there) else "%s, %d new" % (count, new)
    last = max((s.get("date", 0) for s in there), default=0)
    live = any(s.get("is_live") for s in there)
    return ", ".join(x for x in ("Mine" if chat_id == getattr(names, "me", 0) else names.chat(chat_id),
                                 "live now" if live else "", count, time_words(last, now)) if x)


def stories_words(count, new, mine=False, hidden=False):
    """The row above the chats: how many of them have stories."""
    if not count:
        return ""
    words = "%s, %s" % ("Hidden stories" if hidden else "Stories", "only yours" if mine else plural(count, "chat"))
    return words + (", %d with new ones" % new if new else "")


CANT_POST = {
    "PremiumNeeded": "Telegram lets only Premium members post stories now.",
    "BoostNeeded": "This chat needs more boosts from its members before it can have stories.",
    "ActiveStoryLimitExceeded": "You have as many stories as Telegram allows. Delete one, or wait until one is gone.",
    "LiveStoryIsActive": "There is a live stream now. A story can be posted when it is over.",
}


def cant_post_words(result):
    """Why no story can be posted now, or "" when it can."""
    kind = result.get("@type", "")[len("canPostStoryResult"):]
    if kind == "Ok":
        return ""
    for limit, span in (("WeeklyLimitExceeded", "this week"), ("MonthlyLimitExceeded", "this month")):
        if kind == limit:
            return "You have posted as many stories as Telegram allows %s. You can post the next one in %s." % (
                span, duration_words(result.get("retry_after")))
    return CANT_POST.get(kind, "Telegram lets you post no story now.")


def preview_words(message, names, private):
    """The last message, short, as the chat list shows it."""
    if not message:
        return ""
    who = sender_words(message, names)
    content = message.get("content") or {}
    said = shorten(said_words(message, names, who))
    if media_words(content, names) is None:
        return "%s %s" % (who, said)
    sender = message.get("sender_id") or {}
    own_post = (sender.get("@type") == "messageSenderChat"
                and sender.get("chat_id") == message.get("chat_id"))
    notes = message.get("chat_id") == names.me              # Saved Messages: all are yours
    if own_post or notes or (private and not message.get("is_outgoing")):
        return said
    return "%s: %s" % (who, said)


def chat_words(title, unread=0, mentions=0, pinned=False, muted=False, preview="", kind="", about=(),
               reactions=0, now_doing="", draft="", when=""):
    """A chat's row, its name first: "Book Club, group, pinned, 2 new
    messages, muted. Bob: hi there. 3:05 PM"."""
    parts = [title or "No name", kind] + list(about) + [
        "pinned" if pinned else "", plural(unread, "new message") if unread else "",
        plural(mentions, "mention") if mentions else "",
        "new reaction" if reactions else "", "muted" if muted else ""]
    said = now_doing or ("Draft: " + shorten(draft) if draft else preview)
    return sentences([", ".join(p for p in parts if p), said, when if said else ""])


def notice_words(chat_title, private, message, names, limit=300):
    """What is said for a new message in a chat that is not open."""
    who = sender_words(message, names)
    content = message.get("content") or {}
    said = shorten(said_words(message, names, who), limit)
    if media_words(content, names) is None:
        return "%s: %s %s" % (chat_title, who, said)
    if missed_call(message):
        return "%s from %s." % (said, who)
    if private:
        return "Message from %s: %s" % (who, said)
    return "%s, from %s: %s" % (chat_title, who, said)


# ---------- people ----------

def status_words(status, now=None):
    """When a person was last there."""
    status = status or {}
    kind = status.get("@type", "")
    if kind == "userStatusOnline":
        return "online"
    if kind == "userStatusOffline":
        return "last seen " + time_words(status.get("was_online"), now)
    return {"userStatusRecently": "last seen recently", "userStatusLastWeek": "last seen within a week",
            "userStatusLastMonth": "last seen within a month"}.get(kind, "last seen a long time ago")


ACTIONS = {
    "chatActionTyping": "typing", "chatActionRecordingVoiceNote": "recording a voice message",
    "chatActionUploadingVoiceNote": "sending a voice message", "chatActionRecordingVideo": "recording a video",
    "chatActionUploadingVideo": "sending a video", "chatActionUploadingPhoto": "sending a photo",
    "chatActionUploadingDocument": "sending a file", "chatActionChoosingSticker": "choosing a sticker",
    "chatActionChoosingLocation": "choosing a place", "chatActionChoosingContact": "choosing a contact",
    "chatActionStartPlayingGame": "playing a game", "chatActionRecordingVideoNote": "recording a video message",
    "chatActionUploadingVideoNote": "sending a video message",
    "chatActionWatchingAnimations": "watching an animation",
}


def action_words(actions, names, private):
    """{sender: action} in words: "typing", or "Bob is typing"."""
    parts = []
    for (kind, who), action in actions.items():
        doing = ACTIONS.get(action)
        if doing:
            name = names.user(who) if kind == "messageSenderUser" else names.chat(who)
            parts.append(doing if private else "%s is %s" % (name, doing))
    if len(parts) > 2:
        return "%d people are writing" % len(parts)
    return ", ".join(parts)


# ---------- errors ----------

# What Telegram answers when something can't be done; the first that fits.
ERRORS = (
    ("PHONE_NUMBER_INVALID", "Telegram says this phone number is not right. "
                             "Type it with the country code, for example +1 for the United States."),
    ("PHONE_NUMBER_BANNED", "Telegram has blocked this phone number."),
    ("BOT_RESPONSE_TIMEOUT", "The bot did not answer in time."),
    ("PHONE_NUMBER_FLOOD", "Telegram asked for too many codes for this number. Try again later."),
    ("PHONE_CODE_INVALID", "That code is not right. Check it, and type it again."),
    ("PHONE_CODE_EMPTY", "Type the code Telegram sent you."),
    ("PHONE_CODE_EXPIRED", "That code has run out. Choose Send the code again."),
    ("PASSWORD_HASH_INVALID", "That password is not right. Try again."),
    ("EMAIL_INVALID", "That email address is not right."),
    ("CODE_INVALID", "That code is not right. Check it, and type it again."),
    ("FRESH_RESET_AUTHORISATION_FORBIDDEN", "You logged in here less than a day ago. Telegram lets you log out other "
                                            "devices from here after 24 hours."),
    ("MESSAGE_NOT_MODIFIED", "The message is the same as before."),
    ("MESSAGE_TOO_LONG", "The message is too long."),
    ("CAPTION_TOO_LONG", "The words are too long to go with a photo or a file."),
    ("MESSAGE_ID_INVALID", "That message can't be changed."),
    ("MESSAGE_EDIT_TIME_EXPIRED", "It is too late to edit that message."),
    ("MESSAGE_DELETE_FORBIDDEN", "You can't delete that message."),
    ("MESSAGE_POLL_CLOSED", "This poll is over."),
    ("REACTION_INVALID", "This reaction is not allowed here."),
    ("CHAT_FORWARDS_RESTRICTED", "This chat does not let its messages be forwarded."),
    ("VOICE_MESSAGES_FORBIDDEN", "They do not want voice messages."),
    ("CHAT_SEND_", "You can't send that in this chat."),
    ("CHAT_WRITE_FORBIDDEN", "You can't write in this chat."),
    ("no write access", "You can't write in this chat."),
    ("CHAT_ADMIN_REQUIRED", "Only admins can do that, with the right for it."),
    ("RIGHT_FORBIDDEN", "Only admins can do that, with the right for it."),
    ("PRIVACY_RESTRICTED", "Their privacy settings do not allow that."),
    ("NOT_MUTUAL_CONTACT", "That works only when they have you in their contacts too."),
    ("USER_ALREADY_PARTICIPANT", "They are in it already."),
    ("USERS_TOO_MUCH", "It is full: Telegram takes no more people there."),
    ("CHANNELS_TOO_MUCH", "Too many groups and channels: leave one first."),
    ("INVITE_HASH_EXPIRED", "That invite link does not work any more."),
    ("INVITE_HASH_INVALID", "That invite link is not right."),
    ("IMPORT_TOKEN_INVALID", "That link does not work any more."),
    ("USER_KICKED", "They were removed from it. First let them come back, on the page Removed people."),
    ("ADMINS_TOO_MUCH", "It has as many admins as Telegram allows."),
    ("BOT_GROUPS_BLOCKED", "This bot does not want to be in groups."),
    ("PHONE_NUMBER_OCCUPIED", "Another Telegram account has this number."),
    ("EMAIL_HASH_EXPIRED", "That code has run out. Have the email sent again."),
    ("PINNED_DIALOGS_TOO_MUCH", "Telegram pins no more chats than you have pinned already."),
    ("FILTER_INCLUDE_EMPTY", "A folder needs at least one chat, or one kind of chats."),
    ("FILTERS_TOO_MUCH", "You have as many folders as Telegram allows."),
    ("INVITES_TOO_MUCH", "This has as many links as Telegram allows."),
    ("PHOTO_CROP_SIZE_SMALL", "The photo is too small."),
    ("USERNAME_OCCUPIED", "Somebody has that username already."),
    ("USERNAME_INVALID", "That username is not allowed."),
    ("USERNAME_NOT_OCCUPIED", "Nobody has that username."),
    ("STICKERSET_INVALID", "That sticker set is not there any more."),
    ("PREMIUM_ACCOUNT_REQUIRED", "That needs Telegram Premium."),
    ("TRANSCRIPTION_FAILED", "It could not make out the words."),
    ("MSG_VOICE_TOO_LONG", "The voice message is too long for that."),
    ("PEER_FLOOD", "Telegram does not let you write to more people you don't know, for now."),
    ("PUBLIC_CHANNEL_MISSING", "Only public groups and channels have such a link."),
)


def error_words(error):
    """A TDLib error in plain words."""
    message = (error or {}).get("message", "") or ""
    code = (error or {}).get("code", 0)
    for key, words in ERRORS:
        if key in message:
            return words
    slow = re.search(r"SLOWMODE_WAIT_(\d+)", message)
    if slow:
        return "Everybody has to wait between two messages here. You can write again in %s." % duration_words(
            int(slow.group(1)))
    if code == 429 or "Too Many Requests" in message:
        seconds = "".join(ch for ch in message.rsplit(" ", 1)[-1] if ch.isdigit())
        if seconds:
            return "Telegram asks you to wait %s before trying again." % duration_words(int(seconds))
        return "Telegram asks you to wait before trying again."
    if code == 401 or "Unauthorized" in message:
        return "Telegram logged this computer out. Log in again."
    if "network" in message.lower() or "connection" in message.lower() or code == -1:
        return "Telegram can't be reached. Check the internet connection."
    if re.fullmatch(r"[A-Z0-9_]+", message):
        message = message.replace("_", " ").lower()
    return "Telegram said: " + (message.rstrip(".") or "an error, number %s" % code) + "."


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
