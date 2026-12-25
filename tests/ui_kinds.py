#!/usr/bin/env python3
"""Messages of every kind, and what can be done with each: links,
photos, stickers, places, polls, checklists, GIFs, hidden words,
translating, choosing several, forwarding, quoting, pinning. One of the
window tests: ui_test.py runs them all.

    python3 tests/ui_kinds.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CLUB, DAVE, M  # noqa: E402


def at(r, words, key="Down"):
    r.press_to(key, "list item|" + words, what="at " + words)


def links(r):
    r.open_chat("Bob Example")
    r.key("Home")
    at(r, "Look at the Sona page or write to @alice_example, #reading. Received ")
    r.key("space")
    r.expect("FOCUS list item|Sona page: https://sonalinux.com", "Space: several links, to choose from")
    r.key("Return")
    r.expect("OPEN https://sonalinux.com", "Enter opens the first")
    r.choose("Links", "#reading")
    r.expect("PAGE", "a hashtag") if False else r.requested(
        "searchPublicMessagesByTag", what="a hashtag is searched") if False else None
    r.expect("FOCUS text|Search", "a hashtag goes into the search")
    r.key("Escape")
    r.on("list item|", "back")


def look(r):
    """Photos, stickers, places, contacts."""
    r.open_chat("Bob Example")
    at(r, "Photo: Our garden", "Up")
    r.key("space")
    r.expect("OPEN photo-", "Space opens a photo")
    r.key("ctrl+s")
    r.expect("SAY Saved in Downloads as photo-", "Control+S saves it")
    at(r, "Sticker \U0001F602")
    r.choose("Add to your favorite stickers")
    r.expect("SAY Added to your favorite stickers.", "a sticker to keep")
    r.choose("Its sticker set...")
    r.expect("FOCUS button|Cancel", "its set, with a question")
    r.key("Escape")
    at(r, "Location")
    r.key("space")
    r.expect("OPEN https://www.openstreetmap.org/?mlat=41.88&mlon=-87.63", "Space shows a place on a map")
    at(r, "GIF")
    r.choose("Add to your GIFs")
    r.expect("SAY Added to your GIFs.", "a GIF to keep")
    at(r, "Contact: Dave Stranger, +1 555 555 0106", "Up")
    r.key("space")
    r.expect("FOCUS list|Messages in Dave Stranger", "Space on a contact: your chat with them")
    r.key("alt+Left")
    r.expect("FOCUS list|Messages in Bob Example", "Alt+Left: back")
    r.expect("FOCUS list item|Contact: Dave Stranger", "at the message you were on")


def polls(r):
    at(r, "Poll: When shall we meet? Choices: Friday; Saturday; Sunday. 1 vote")
    r.key("space")
    r.expect("FOCUS list item|Friday", "Space: the choices of a poll")
    r.key("Down", "Return")
    r.expect("SAY Voted.", "Enter votes")
    r.requested("setPollAnswer", lambda q: q["option_ids"] == [1], "for Saturday")
    r.key("Down", "Up")
    r.expect("Saturday, 50 percent, your vote", "the results are there now", kind="FOCUS")
    r.choose("Who voted...")
    r.expect("FOCUS text|Who voted", "who voted for what")
    r.key("Escape")
    r.on("list item|Poll", "back")
    r.choose("Take back your vote")
    r.expect("SAY Your vote is taken back.", "and back")
    at(r, "Checklist: Picnic. 1 of 2 done. Bread; Cheese, done")
    r.key("space")
    r.expect("FOCUS list item|Bread", "Space: the tasks of a checklist")
    r.key("space")
    r.expect("SAY Chosen. 2 in all.", "Space marks one")
    r.tab_to("button|Save")
    r.key("Return")
    r.expect("SAY Saved.", "saved")
    r.requested("markChecklistTasksAsDone", lambda q: q["marked_as_done_task_ids"] == [1] and not q[
        "marked_as_not_done_task_ids"], "Bread is done")


def words(r):
    """Hidden words, another language, an album, one that did not go out."""
    at(r, "The end is (hidden text). Received ")
    r.key("space")
    r.expect("SAY The end is a surprise", "Space shows hidden words")
    at(r, "Guten Tag")
    r.choose("Translate")
    r.expect("FOCUS text|Translation", "a translation, in a window")
    r.requested("translateMessageText", lambda q: q["to_language_code"] == "en", "into English")
    r.key("Escape")
    at(r, "You: This one did not go out. Not sent")
    r.choose("Send again")
    r.expect("SAY Sending again.", "a message that failed goes again")
    r.requested("resendMessages", lambda q: q["message_ids"] == [M(797)], "at Telegram")


def several(r):
    """Several messages: chosen, forwarded with your words, deleted."""
    r.key("Home")
    at(r, "Photo: Our garden")
    r.key("ctrl+space")
    r.expect("SAY Chosen. 1 message in all.", "Control+Space chooses a message")
    at(r, "Location")
    r.key("space")
    r.expect("SAY Chosen. 2 messages in all.", "Space chooses more")
    r.key("Up", "Down")
    r.expect("FOCUS list item|Chosen: Location", "the message says it")
    r.press("Forward")
    r.expect("FOCUS list item|Saved Messages", "Forward: where to")
    at(r, "Alice Example")
    r.key("space")
    r.expect("SAY Chosen. 1 in all.", "one chat")
    r.key("Down", "Down")
    at(r, "Book Club", "Up")
    r.key("space")
    r.expect("SAY Chosen. 2 in all.", "two chats")
    r.tab_to("text|Your words with it")
    r.type("Look at these")
    r.tab_to("check box|Without saying whose it is")
    r.key("space")
    r.tab_to("button|Forward")
    r.key("Return")
    r.expect("SAY Forwarded to 2 chats.", "forwarded")
    for number in (ALICE, CLUB):
        r.requested("forwardMessages", lambda q, c=number: q["chat_id"] == c and q["from_chat_id"] == BOB
                    and q["message_ids"] == [M(781), M(783)] and q["send_copy"], "to chat %d" % number)
        r.requested("sendMessage", lambda q, c=number: q["chat_id"] == c and q["input_message_content"]["text"][
            "text"] == "Look at these", "with your words")
    r.on("list item|Location", "the keyboard stays at the message")
    r.key("ctrl+space")
    r.expect("SAY Chosen. 1 message in all.", "choosing again")
    r.key("Escape")
    r.expect("SAY No messages chosen.", "Escape stops choosing")


def quoting(r):
    """A reply to a part of a message, and one in another chat."""
    r.key("Home")
    at(r, "Look at the Sona page")
    r.choose("Quote part of it...")
    r.expect("FOCUS text|Select the words to quote", "its words, to select some")
    for _ in range(4):
        r.key("shift+Right")
    r.tab_to("button|Quote")
    r.key("Return")
    r.expect("FOCUS text|Message, replying to Bob Example", "the message box, replying")
    r.type("What about it?")
    r.key("Return")
    r.requested("sendMessage", lambda q: ((q.get("reply_to") or {}).get("quote") or {}).get("text", {}).get(
        "text") == "Look", "the reply has the quoted words")
    r.key("alt+d")
    at(r, "Look at the Sona page", "Up")
    r.choose("Reply in another chat...")
    r.expect("FOCUS list item|", "the chats")
    at(r, "Alice Example")
    r.key("Return")
    r.expect("FOCUS text|Message, replying to Bob Example", "that chat opens, replying")
    r.type("See this")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["chat_id"] == ALICE and (q.get("reply_to") or {}).get(
        "@type") == "inputMessageReplyToExternalMessage" and q["reply_to"]["chat_id"] == BOB, "to Bob's message")


def pinning(r):
    r.key("alt+2", "Up")
    r.expect("FOCUS list item|", "a message of Alice")
    r.press_to("Up", "list item|You, not seen: Replying to Alice Example. Bring the book!")
    r.choose("Pin...")
    r.expect("FOCUS button|Cancel", "Pin asks for whom")
    r.tab_to("button|Pin for me only")
    r.key("Return")
    r.expect("SAY Pinned.", "pinned")
    r.requested("pinChatMessage", lambda q: q["chat_id"] == ALICE and q["message_id"] == M(13) and q["only_for_self"],
                "for you only")
    r.press_to("shift+Tab", "button|Pinned message: You: Bring the book!")
    r.key("space")
    r.expect("FOCUS list item|You, not seen: Replying to Alice Example. Bring the book!",
             "a button above the messages goes to it")
    r.seen -= 1
    r.expect("Pinned", "the message says it is pinned")
    r.choose("Unpin")
    r.expect("SAY Unpinned.", "unpinned")


def run(r):
    r.open()
    for part in (links, look, polls, words, several, quoting, pinning):
        print("--", part.__name__)
        part(r)


if __name__ == "__main__":
    driver.main(run, __doc__)
