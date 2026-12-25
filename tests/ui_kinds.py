#!/usr/bin/env python3
"""Messages of every kind, and what can be done with each: links,
photos, stickers, places, polls, checklists, GIFs, hidden words,
translating, choosing several, forwarding, quoting, pinning. One of the
window tests: ui_test.py runs them all.

    python3 tests/ui_kinds.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOB, CAROL, CLUB, M  # noqa: E402


def links(r):
    r.open_chat("Bob Example")
    r.key("Home")
    r.at("Look at the Sona page or write to @alice_example, #reading. Received ")
    r.key("space")
    r.expect("FOCUS list item|Sona page: https://sonalinux.com", "Space: several links, to choose from")
    r.key("Return")
    r.expect("OPEN https://sonalinux.com", "Enter opens the first")
    r.choose("Links", "#reading")
    r.expect("SAY 1 message found. F3 goes to the next.", "a hashtag is searched for in this chat")
    r.requested("searchChatMessages", lambda q: q["query"] == "#reading", "the search has it")
    r.key("Escape")
    r.on("list item|", "Escape ends the search")


def look(r):
    """Photos, stickers, places, contacts."""
    r.at("Photo: Our garden")
    r.key("space")
    r.expect("OPEN photo-", "Space opens a photo")
    r.key("ctrl+s")
    r.expect("SAY Saved in Downloads as photo-", "Control+S saves it")
    r.at("Sticker \U0001F602")
    r.choose("Add to your favorite stickers")
    r.expect("SAY Added to your favorite stickers.", "a sticker to keep")
    r.choose("Its sticker set...")
    r.expect("FOCUS button|Cancel", "its set, with a question")
    r.key("Escape")
    r.at("Location")
    r.key("space")
    r.expect("OPEN https://www.openstreetmap.org/?mlat=41.88&mlon=-87.63", "Space shows a place on a map")
    r.at("GIF")
    r.choose("Add to your GIFs")
    r.expect("SAY Added to your GIFs.", "a GIF to keep")
    r.at("Contact: Dave Stranger, +1 555 555 0106", "Up")
    r.key("space")
    r.expect("FOCUS list|Messages in Dave Stranger", "Space on a contact: your chat with them")
    r.key("alt+Left")
    r.expect("FOCUS list|Messages in Bob Example", "Alt+Left: back")
    r.expect("FOCUS list item|Contact: Dave Stranger", "at the message you were on")


def polls(r):
    r.at("Poll: When shall we meet? Choices: Friday; Saturday; Sunday. 1 vote")
    r.key("space")
    r.expect("FOCUS list item|Friday", "Space: the choices of a poll")
    r.key("Down", "Return")
    r.expect("SAY Voted.", "Enter votes")
    r.requested("setPollAnswer", lambda q: q["option_ids"] == [1], "for Saturday")
    r.key("Down", "Up")
    r.expect("Saturday, 100 percent, your vote", "the results are there now", kind="FOCUS")
    r.choose("Who voted...")
    r.expect("FOCUS text|Who voted", "who voted for what")
    r.key("Escape")
    r.on("list item|Poll", "back")
    r.choose("Take back your vote")
    r.expect("SAY Your vote is taken back.", "and back")


def many_voters(r):
    """Telegram tells fifty at a time who voted: all are asked for, up to
    200 for each choice; and a page that does not come is said."""
    poll = world.poll("77", "Come to the picnic?", ("Yes", "No", "Perhaps"), 235, mine=True)
    r.new(BOB, 1077, {"@type": "messagePoll", "poll": poll, "description": world.text("")}, BOB)
    r.expect("SAY Poll: Come to the picnic?", "a poll with many votes")
    r.world_is("voters", list(range(1001, 1231)), ["77", 0])
    r.world_is("voters", list(range(1301, 1306)), ["77", 1])
    r.key("alt+2")
    r.expect("FOCUS list item|Poll: Come to the picnic?", "at it")
    r.choose("Who voted...")
    r.expect("FOCUS text|Who voted", "who voted for what")
    said = "\n".join(r.lines()[-12:])
    # (The stand-in tells fifteen at a time: 210 are the first that are enough.)
    for words in ("Yes: Reader 1, ", "Reader 210, and 20 more", "No: Reader 301, Reader 302, Reader 303, Reader 304, "
                  "Reader 305", "Perhaps: nobody"):
        if words not in said:
            driver.fail("%r is not among who voted: %s" % (words, said[-1500:]))
    print("ok: up to 200 of each choice, and how many more")
    asked = [q for q in r.asked("getPollVoters") if q["message_id"] == M(1077)]
    if any(q["limit"] > 50 for q in asked) or len({(q["option_id"], q["offset"]) for q in asked}) != len(asked):
        driver.fail("the voters were not asked for one after the other: %s" % asked)
    r.key("Escape")
    r.fail_next("getPollVoters", "Too Many Requests: retry after 5", 429)
    r.choose("Who voted...")
    r.expect("SAY Telegram asks you to wait 5 seconds before trying again.", "when Telegram does not tell: said")
    r.gone(BOB, 1077)


def tasks(r):
    """The tasks of a checklist. Only with Telegram Premium can they be
    marked."""
    r.key("Home")
    r.at("Checklist: Picnic. 1 of 2 done. Bread; Cheese, done")
    if "Tasks..." in r.entries():
        driver.fail("tasks are offered without Telegram Premium")
    r.key("space")
    r.expect("SAY Only people with Telegram Premium can mark tasks as done.", "without Premium Space says so")
    r.premium()
    r.choose("Tasks...")
    r.expect("FOCUS list item|Bread", "with it: the tasks of a checklist")
    r.key("space")
    r.expect("SAY Chosen. 2 in all.", "Space marks one")
    r.tab_to("button|Save")
    r.key("Return")
    r.expect("SAY Saved.", "saved")
    r.requested("markChecklistTasksAsDone", lambda q: q["marked_as_done_task_ids"] == [1] and not q[
        "marked_as_not_done_task_ids"], "Bread is done")
    r.on("list item|Checklist: Picnic. 1 of 2 done", "back at it")
    r.key("space")
    r.expect("FOCUS list item|Bread, chosen", "both are done now")
    r.key("space", "Down", "space")
    r.expect("SAY Not chosen. 0 in all.", "none is done after all")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("markChecklistTasksAsDone", lambda q: q["marked_as_not_done_task_ids"] == [1, 2] and not q[
        "marked_as_done_task_ids"], "that can be saved too")
    r.inject({"@type": "standinCan", "id": M(1078), "can": {"can_mark_tasks_as_done": False}})
    r.new(BOB, 1078, {"@type": "messageChecklist", "list": {
        "@type": "checklist", "title": world.text("My own"), "tasks": [
            {"@type": "checklistTask", "id": 1, "text": world.text("Rest")}]}}, BOB)
    r.expect("SAY Checklist: My own. 0 of 1 done. Rest", "a checklist that only they may mark")
    r.key("alt+2")
    r.expect("FOCUS list item|Checklist: My own.", "at it")
    r.key("space")
    r.expect("SAY You can't mark the tasks of this checklist.", "Space says so")
    r.gone(BOB, 1078)
    r.premium(False)
    r.key("Home")


def words(r):
    """Hidden words, another language, an album, one that did not go out."""
    r.at("The end is (hidden text). Received ")
    r.key("space")
    r.expect("SAY The end is a surprise", "Space shows hidden words")
    r.at("Guten Tag")
    r.choose("Translate")
    r.expect("FOCUS text|Translation", "a translation, in a window")
    r.requested("translateMessageText", lambda q: q["to_language_code"] == "en", "into English")
    r.key("Escape")
    r.at("You: This one did not go out. Not sent")
    r.choose("Send again")
    r.expect("SAY Sending again.", "a message that failed goes again")
    r.requested("resendMessages", lambda q: q["message_ids"] == [M(797)], "at Telegram")


def to_a_contact(r):
    """Forwarding to a contact that you have no chat with yet."""
    r.at("Location", "Up")
    r.key("alt+f")
    r.expect("FOCUS list item|Saved Messages", "Alt+F: where to")
    r.type("carol")
    r.expect("SAY 1 found.", "typing searches: also your contacts without a chat")
    r.key("Return")
    r.expect("FOCUS list item|Carol", "there they are")
    r.key("space")
    r.expect("SAY Chosen. 1 in all.", "chosen")
    r.tab_to("button|Forward")
    r.key("Return")
    r.expect("SAY Forwarded to Carol", "forwarded")
    r.requested("createPrivateChat", lambda q: q["user_id"] == CAROL, "the chat is made first")
    r.requested("forwardMessages", lambda q: q["chat_id"] == CAROL and q["message_ids"] == [M(783)], "then it goes there")


def several(r):
    """Several messages: chosen, forwarded with your words, deleted."""
    r.key("Home")
    r.at("Photo: Our garden")
    r.key("ctrl+space")
    r.expect("SAY Chosen. 1 message in all.", "Control+Space chooses a message")
    r.at("Location")
    r.key("space")
    r.expect("SAY Chosen. 2 messages in all.", "Space chooses more")
    r.key("Up", "Down")
    r.expect("FOCUS list item|Chosen: Location", "the message says it")
    r.press("Forward")
    r.expect("FOCUS list item|Saved Messages", "Forward: where to")
    r.at("Alice Example")
    r.key("space")
    r.expect("SAY Chosen. 1 in all.", "one chat")
    r.key("Down", "Down")
    r.at("Book Club", "Up")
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
    r.at("Look at the Sona page")
    r.choose("Quote part of it...")
    r.expect("FOCUS text|Select the words to quote", "its words, to select some")
    for _ in range(4):
        r.key("shift+Right")
    r.tab_to("button|Quote")
    r.key("Return")
    r.expect("FOCUS text|Message, replying to Bob Example", "the message box, replying")
    r.type("What about it?")
    r.open_chat("Alice Example")
    r.open_chat("Bob Example")
    r.key("alt+d")
    r.expect("FOCUS text|Message, replying to Bob Example", "the draft knows whom it answers")
    r.key("Return")
    r.requested("sendMessage", lambda q: ((q.get("reply_to") or {}).get("quote") or {}).get("text", {}).get(
        "text") == "Look", "the reply has the quoted words")
    r.key("alt+d")
    r.at("Look at the Sona page", "Up")
    r.choose("Reply in another chat...")
    r.expect("FOCUS list item|", "the chats")
    r.at("Alice Example")
    r.key("Return")
    r.expect("FOCUS text|Message, replying to Bob Example", "that chat opens, replying")
    r.type("See this")
    r.open_chat("Bob Example")
    r.open_chat("Alice Example")
    r.key("alt+d")
    r.expect("FOCUS text|Message, replying to Bob Example", "the draft knows it, also in another chat")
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
    r.press_to("shift+Tab", "button|Pinned message: Bring the book!")
    r.key("space")
    r.expect("FOCUS list item|You, not seen: Replying to Alice Example. Bring the book!",
             "a button above the messages goes to it")
    r.seen -= 1
    r.expect("Pinned", "the message says it is pinned")
    r.choose("Unpin")
    r.expect("SAY Unpinned.", "unpinned")


def run(r):
    r.open()
    driver.through(r, links, look, polls, many_voters, tasks, words, to_a_contact, several, quoting, pinning)


if __name__ == "__main__":
    driver.main(run, __doc__)
