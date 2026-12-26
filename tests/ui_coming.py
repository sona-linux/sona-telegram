#!/usr/bin/env python3
"""What comes by itself: many messages at once, messages from while the
computer was away, who is online, who has seen yours, mentions and
reactions, voice messages one after the other, and what goes away. One of
the window tests: ui_test.py runs them all.

    python3 tests/ui_coming.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOB, CLUB, M, NEWS  # noqa: E402


def many(r):
    """Many at once: the first ones are said, then how many more."""
    for n in range(7):
        r.new(CLUB, 100 + n, "Number %d" % n)
    r.expect("SAY Book Club, from Alice Example: Number 0", "the first is said")
    r.expect("SAY Book Club, from Alice Example: Number 3", "and the fourth")
    r.expect("SAY And 3 more new messages on Telegram.", "then only how many more there were")
    if any("Number 4" in x for x in r.lines() if x.startswith("SAY ")):
        driver.fail("the fifth message was said too")


def back_again(r):
    """After the computer was away: one count, not each message."""
    r.connection("Updating")
    r.new(CLUB, 120, "While you were away")
    r.new(CLUB, 121, "And one more")
    r.new(ALICE, 122, "Are you there?")
    r.new(BOB, 1000, "Muted, not counted", BOB)
    r.never("While you were away")
    r.connection("Ready")
    r.expect("SAY 3 new messages on Telegram, in 2 chats.", "how many came, and in how many chats")
    r.connection("Updating")
    r.new(CLUB, 123, "Read on the phone", BOB)
    r.new(CLUB, 124, "Written yesterday", BOB, date=world.NOW - 86400)
    r.inject({"@type": "updateChatReadInbox", "chat_id": CLUB, "last_read_inbox_message_id": M(123), "unread_count": 1})
    r.connection("Ready")
    r.expect("SAY 1 new message on Telegram, in 1 chat.", "but not what you read on another device")


def from_telegram(r):
    """What Telegram itself wants you to know."""
    def tell(kind, words):
        r.inject({"@type": "updateServiceNotification", "type": kind, "content": world.plain(words)})
    tell("NEWS", "New terms of service.")
    r.expect("TEXT New terms of service.", "what Telegram says")
    r.expect("FOCUS text|Telegram says", "in a window")
    r.key("Escape")
    r.on("list item|", "Escape closes it")
    tell("AUTH_KEY_DROP_DUPLICATE", "Somebody else may use this login.")
    r.expect("FOCUS button|Cancel", "when somebody else may have this login: a question")
    r.tab_to("button|Log out", back=True)
    r.key("Escape")
    r.on("list item|", "Escape: you stay")


def people(r):
    """Who is online, and who has seen what you wrote."""
    def status(kind, **more):
        r.inject({"@type": "updateUserStatus", "user_id": ALICE, "status": dict({"@type": kind}, **more)})
    r.to_chat("Alice Example")
    status("userStatusOnline", expires=world.NOW + 300)
    r.wait_for(lambda: r.key("Down", "Up") or "Alice Example, online, " in r.last_focus(), "online: the row says it")
    r.key("Return")
    r.expect("PAGE chat", "the chat")
    r.expect("FOCUS list item|", "with the keyboard in it")
    r.key("alt+t")
    r.expect("SAY Alice Example, online", "Alt+T says it")
    status("userStatusOffline", was_online=world.NOW - 60)
    r.wait_for(lambda: r.key("alt+t") or "SAY Alice Example, last seen " in r.lines()[-1], "and when they left")
    r.press_to("Up", "list item|You, not seen: Replying to Alice Example. Bring the book!")
    r.inject({"@type": "updateChatReadOutbox", "chat_id": ALICE, "last_read_outbox_message_id": M(13)})
    r.wait_for(lambda: r.key("Up", "Down") or r.last_focus().startswith(
        "list item|You: Replying to Alice Example. Bring the book! Sent ") and "Seen" in r.last_focus(),
        "she has seen it: the message says so")
    r.key("Escape")
    r.on("list item|Alice Example", "Escape: the chats")
    r.inject({"@type": "updateChatOnlineMemberCount", "chat_id": CLUB, "online_member_count": 2})
    r.open_chat("Book Club")
    r.key("alt+t")
    r.expect("SAY Book Club, 3 members, 2 online", "how many of a group are online")


def mentions(r):
    """Buttons go to where you were mentioned, and to new reactions."""
    r.press_to("Tab", "button|Next mention, 1 new", 20)
    r.key("space")
    r.expect("FOCUS list item|Bob Example: @sam_tester can you bring chairs?", "Next mention goes there")
    r.requested("searchChatMessages", lambda q: (q.get("filter") or {}).get("@type") == "searchMessagesFilterUnreadMention"
                and q["chat_id"] == CLUB, "Telegram knows where")
    r.requested("viewMessages", lambda q: q["chat_id"] == CLUB and q["message_ids"] == [M(38)],
                "you are on it: seen, though newer ones were read before")
    r.key("Tab")
    r.expect("FOCUS button|", "the buttons of the message")
    r.wait_for(lambda: not any("Next mention" in x for x in r.go_round()), "and the button is gone")
    r.inject({"@type": "updateMessageUnreadReactions", "chat_id": CLUB, "message_id": M(42),
              "unread_reaction_count": 1, "unread_reactions": [
                  {"@type": "unreadReaction", "type": {"@type": "reactionTypeEmoji", "emoji": "\u2764"},
                   "sender_id": world.user_id(ALICE), "is_big": False}]})
    time.sleep(0.5)
    r.press_to("Tab", "button|Next reaction, 1 new", 20)
    r.key("space")
    r.expect("SAY There are no more.", "nothing there after all: said")


def voices(r):
    """New voice messages play one after the other."""
    with open(r.play_seconds, "w") as f:
        f.write("1")
    r.open_chat("Alice Example")
    for n in (200, 201):
        r.new(ALICE, n, {"@type": "messageVoiceNote", "is_listened": False, "voice_note": world.voice(560 + n, n - 195),
                          "caption": world.text("")})
    r.expect("SAY Voice message, 5 seconds, not played", "a new voice message: not played yet")
    r.expect("SAY Voice message, 6 seconds, not played", "and another one")
    r.key("End", "Up")
    r.expect("FOCUS list item|Voice message, 5 seconds, not played. Received ", "at the first")
    r.key("space")
    r.expect("SAY Playing. Escape stops.", "Space plays it")
    r.requested("openMessageContent", lambda q: q["message_id"] == M(201), "then the next one plays by itself")
    r.expect("SAY End of the voice message.", "the end of the last one is said")
    r.key("Down", "Up")
    r.expect("FOCUS list item|Voice message, 5 seconds. Received ", "played: it does not say not played")
    os.remove(r.play_seconds)


def once(r):
    """What goes away after it was opened, and what may not be kept."""
    r.new(ALICE, 210, {"@type": "messagePhoto", "photo": world.photo(570, 5000), "caption": world.text("")},
        self_destruct_type={"@type": "messageSelfDestructTypeTimer", "self_destruct_time": 10}, can_be_saved=False)
    r.expect("SAY Self-destructing photo", "a photo that goes away says so")
    r.new(ALICE, 211, {"@type": "messageVoiceNote", "is_listened": False, "voice_note": world.voice(571, 3),
                        "caption": world.text("")},
        self_destruct_type={"@type": "messageSelfDestructTypeImmediately"}, can_be_saved=False)
    r.expect("SAY One-time voice message, 3 seconds, not played", "a voice message to hear only once")
    r.key("End", "Up")
    r.expect("FOCUS list item|Self-destructing photo. Received ", "at the photo")
    r.key("ctrl+s")
    r.expect("SAY This can't be saved", "it can't be saved")
    r.key("ctrl+c")
    r.expect("SAY This can't be copied", "nor copied")
    r.key("space")
    r.expect("OPEN photo-", "it can be seen")
    r.requested("openMessageContent", lambda q: q["message_id"] == M(210), "then its time runs")
    r.inject({"@type": "updateMessageContent", "chat_id": ALICE, "message_id": M(210), "new_content": {
        "@type": "messageExpiredPhoto"}})
    r.wait_for(lambda: r.key("Down", "Up") or r.last_focus().startswith("list item|Photo, no longer there"),
               "and then it is gone")


def edits(r):
    """An admin edits a post that another admin wrote."""
    r.open_chat("Sona News, channel")
    r.new(NEWS, 300, "A post with a mistke", NEWS, is_channel_post=True)
    r.key("End")
    r.press_to("End", "A post with a mistke", 5)
    r.key("BackSpace")
    r.expect("FOCUS text|Message, editing your message", "Backspace edits it, though it is not yours")
    r.key("BackSpace", "BackSpace", "BackSpace")
    r.type("take")
    r.key("Return")
    r.requested("editMessageText", lambda q: q["message_id"] == M(300) and q["input_message_content"]["text"][
        "text"] == "A post with a mistake", "saved")
    r.expect("SAY Saved.", "said")


def run(r):
    r.open()
    driver.through(r, many, back_again, from_telegram, people, mentions, voices, once, edits)


if __name__ == "__main__":
    driver.main(run, __doc__)
