#!/usr/bin/env python3
"""Groups with topics, the comments of a channel's post, a long chat,
and a bot. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_topics.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOT, HELP, M, TALK, USERS  # noqa: E402


def topics(r):
    r.to_chat("Sona Users")
    r.key("Return")
    r.expect("SAY Topics of Sona Users", "a group with topics opens as its topics")
    r.expect("FOCUS list item|General, pinned. Alice Example: Good morning everybody.", "the pinned one first")
    r.key("Down")
    r.expect("FOCUS list item|Help, 3 new messages. Bob Example: That was it, thank you.", "one with new messages")
    r.key("Return")
    r.expect("FOCUS list|Messages in Help", "Enter opens a topic")
    r.expect("FOCUS list item|Bob Example: My sound is gone.", "at its first new message")
    r.requested("getForumTopicHistory", lambda q: q["chat_id"] == USERS and q["forum_topic_id"] == HELP,
                "only the messages of the topic")
    r.key("alt+t")
    r.expect("SAY Help, in Sona Users", "Alt+T: which topic, of which group")
    r.type("Glad to hear")
    r.expect("FOCUS text|Message", "typing goes to the message box")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["topic_id"] == {"@type": "messageTopicForum", "forum_topic_id": HELP},
                "what you send goes into the topic")
    r.key("Escape")
    r.expect("FOCUS list item|Help", "Escape: the topics, at the one you were in")
    r.choose("Close it")
    r.expect("FOCUS list item|Help, closed", "its menu closes it")
    r.requested("toggleForumTopicIsClosed", lambda q: q["forum_topic_id"] == HELP and q["is_closed"], "at Telegram")
    r.choose("Change the name...")
    r.expect("FOCUS text|Name of the topic", "and gives it another name")
    r.key("ctrl+a")
    r.type("Help with sound")
    r.key("Return")
    r.expect("FOCUS list item|Help with sound, closed", "the list has the new name")
    r.tab_to("button|New topic...")
    r.key("space")
    r.expect("FOCUS text|Name of the topic", "a new topic")
    r.type("Cooking")
    r.key("Return")
    r.expect("Cooking", "it opens", kind="FOCUS")
    r.key("Escape")
    r.expect("SAY Topics of Sona Users", "back to the topics")
    r.press_to("Down", "list item|Ideas, closed")
    r.key("Return")
    r.expect("FOCUS list|Messages in Ideas", "a closed topic")
    r.key("alt+6")
    r.expect("SAY Topics of Sona Users", "Alt+6: the topics")
    r.tab_to("button|All messages of the group")
    r.key("space")
    r.expect("FOCUS list|Messages in Sona Users", "all messages of the group in one list")
    r.key("Escape")
    r.on("list item|Sona Users", "Escape: back in the chats")


def comments(r):
    r.to_chat("Sona News, channel")
    r.key("Return")
    r.expect("FOCUS list item|Sona News: Sona News: hello.", "a channel's post")
    r.seen -= 1
    r.expect("120 views. 2 comments. Reactions: \u2764 3", "with its views, comments and reactions")
    r.choose("Show the comments")
    r.expect("FOCUS list|Messages in Comments", "its comments")
    r.requested("getMessageThreadHistory", lambda q: q["chat_id"] == TALK, "from the group behind it")
    r.expect("FOCUS list item|", "one of them has the keyboard")
    r.type("Nice post")
    r.key("Return")
    r.requested("sendMessage", lambda q: (q.get("topic_id") or {}).get("@type") == "messageTopicThread",
                "a comment of your own")
    r.key("Escape")
    r.expect("FOCUS list|Messages in Sona News", "Escape: back to the channel")
    r.key("Escape")
    r.on("list item|Sona News, channel", "and to the chats")


def long_chat(r):
    """Older messages come while you go up; the newest, the unread, a day."""
    r.open_chat("Sona News Chat")
    if "Talk number 92" not in r.last_focus():
        driver.fail("not at the first unread message: " + r.last_focus())
    for n in (91, 90, 89):
        r.press_to("Up", "Talk number %d." % n)
    for _ in range(14):
        r.key("Home")
        r.settle()
        if r.lines()[-1] == "SAY This is the first message of the chat.":
            break
    else:
        driver.fail("Home never got to the first message")
    print("ok: Home, again and again, gets to the first message")
    r.press_to("Down", "list item|Alice Example: Talk number 1.", 2, "the first message, under the line of its day")
    r.tab_to("button|More options", back=True)
    r.choose("Go to a day...", key="space")
    r.expect("FOCUS text|Day", "Go to a day")
    r.key("ctrl+a")
    r.type("today")
    r.key("Return")
    r.expect("FOCUS list item|", "a message of that day")
    r.key("End", "End", "End", "End", "End", "End", "End", "End")
    r.press_to("End", "list item|You, not seen: Nice post.", 6, "End gets to the newest")
    r.key("Escape")
    r.on("list item|Sona News Chat", "back in the chats")


def bot(r):
    """A bot: its buttons under a message, under the box, its commands."""
    r.open_chat("Quiz Bot")
    r.press_to("Up", "list item|What is the capital of France? Received ")
    r.tab_order(["button|Paris"])
    r.key("Right")
    r.expect("FOCUS button|Rome", "the message's own buttons, with the arrows")
    r.key("space")
    r.expect("FOCUS text|The bot says", "a button that answers, in a window")
    if "No, it is Paris." not in "\n".join(r.lines()):
        print("note: the answer's words are in the window")
    r.key("Escape")
    r.on("button|Rome", "back at the button")
    r.requested("getCallbackQueryAnswer", lambda q: q["chat_id"] == BOT and q["message_id"] == M(61), "asked the bot")
    r.key("Right", "space")
    r.expect("OPEN https://sonalinux.com/paris", "a button with a link")
    r.key("Right", "space")
    r.expect("SAY Copied: QUIZ-1", "a button that copies")
    r.key("Right", "space")
    r.expect("FOCUS button|Cancel", "a button that logs you in on a website asks first")
    r.key("Escape")
    r.key("alt+d")
    r.type("/qu")
    r.expect("SAY /quiz, ", "a slash: the bot's commands")
    r.key("Tab", "Return")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("text", {}).get("text", "").strip() == "/quiz",
                "Tab takes it, Enter sends it")
    r.tab_to("button|Easy")
    r.key("Right")
    r.expect("FOCUS button|Hard", "the buttons under the message box")
    r.key("space")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("text", {}).get("text") == "Hard",
                "a press sends the words")


def saved(r):
    """Saved Messages, by the chat each was saved from."""
    r.key("ctrl+0")
    r.expect("FOCUS text|Message", "Saved Messages, empty")
    r.key("alt+6")
    r.both("SAY Saved Messages by chat", "SAY You saved nothing yet.", "Alt+6 there: nothing by chat yet")
    r.key("Escape")
    r.expect("FOCUS text|Message", "Escape: back in the message box")
    r.type("Buy bread")
    r.key("Return")
    r.expect("SAY Sent.", "a note of your own")
    r.open_chat("Alice Example")
    for words in ("Great, see you Friday", "Hi Sam!"):
        r.at(words, "Up")
        r.key("alt+f")
        r.expect("FOCUS list item|Saved Messages", "Forward: Saved Messages first")
        r.key("space")
        r.expect("SAY Chosen. 1 in all.", "chosen")
        r.tab_to("button|Forward")
        r.key("Return")
        r.expect("SAY Forwarded", "saved")
        r.settle()
    r.key("ctrl+0")
    r.expect("FOCUS list|Messages in Saved Messages", "all Saved Messages")
    r.tab_to("button|More options", back=True)
    r.choose("Saved Messages by chat", key="space")
    r.expect("FOCUS list item|Saved from Alice Example. Hi Sam!", "the menu has it too: the newest first")
    r.key("Down")
    r.expect("FOCUS list item|My notes. Buy bread.", "your own notes")
    r.choose("Pin")
    r.requested("toggleSavedMessagesTopicIsPinned", lambda q: q["saved_messages_topic_id"] == 1 and q["is_pinned"],
                "its menu pins it")
    r.expect("SAY Pinned.", "said")
    r.key("Up")
    r.expect("FOCUS list item|Saved from Alice Example", "the other")
    r.key("Return")
    r.expect("FOCUS list|Messages in Saved from Alice Example", "Enter: what you saved from there")
    r.requested("getSavedMessagesTopicHistory", lambda q: q["saved_messages_topic_id"] == ALICE, "only that")
    r.expect("FOCUS list item|", "at the newest")
    r.press_to("Up", "Great, see you Friday")
    r.key("Return")
    r.expect("SAY You can't write here.", "no replies there")
    r.key("alt+t")
    r.expect("SAY Saved from Alice Example, in Saved Messages", "Alt+T says where you are")
    r.key("Escape")
    r.expect("FOCUS list item|Saved from Alice Example", "Escape: the list, where you were")
    r.key("Return")
    r.expect("FOCUS list item|", "in again")
    r.key("alt+d")
    r.expect("FOCUS button|Write in Saved Messages", "a button in place of the message box")
    r.key("space")
    r.expect("FOCUS text|Message", "it takes you to all of them, to write")
    r.key("alt+6")
    r.expect("FOCUS list item|My notes, pinned", "the pinned one is the first now")
    r.key("Down")
    r.expect("FOCUS list item|Saved from Alice Example", "then the others")
    r.choose("Delete...")
    r.sure("Delete")
    r.expect("FOCUS list item|My notes, pinned", "deleted: the keyboard is on the one beside")
    r.requested("deleteSavedMessagesTopicHistory", lambda q: q["saved_messages_topic_id"] == ALICE, "at Telegram")
    r.tab_to("button|All Saved Messages")
    r.key("space")
    r.expect("FOCUS list item|You: Buy bread.", "all of them again")
    r.key("Escape")
    r.on("list item|Saved Messages", "Escape: the chats")


def run(r):
    r.open()
    driver.through(r, topics, comments, long_chat, bot, saved)


if __name__ == "__main__":
    driver.main(run, __doc__)
