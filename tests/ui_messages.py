#!/usr/bin/env python3
"""A chat: reading, playing, replying, editing, deleting, copying,
reactions, the search in a chat, and new messages. One of the window
tests: ui_test.py runs them all.

    python3 tests/ui_messages.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CLUB, M  # noqa: E402

VOICE = "FOCUS list item|Voice message, 7 seconds, not played. Received "
LIST = "Forwarded from Bob Example. File: reading-list.txt, 2 kilobytes: The list for next month. Received "


def opening(r):
    """At the first unread message; Tab goes on through the chat."""
    r.to_chat("Alice Example")
    r.key("Return")
    r.expect("PAGE chat", "Enter opens the chat")
    r.expect("FOCUS list|Messages in Alice Example", "its messages, while they load")
    r.expect(VOICE, "the first unread message has the keyboard")
    r.requested("openChat", lambda q: q["chat_id"] == ALICE, "Telegram knows that the chat is open")
    r.requested("viewMessages", lambda q: q["chat_id"] == ALICE and M(14) in q["message_ids"], "it is marked read")
    r.key("Up")
    r.expect("FOCUS list item|Unread messages", "Up: the line before the new ones")
    r.key("Up")
    r.expect("FOCUS list item|You, not seen: Replying to Alice Example. Bring the book! Sent ", "your own message")
    r.key("Up")
    r.expect("FOCUS list item|Great, see you Friday. Edited. Received ", "an edited message")
    r.seen -= 1
    r.expect("Reactions: \U0001F44D 1, yours", "and its reactions")
    r.key("Home")
    r.expect("FOCUS list item|Today", "Home: the line of the day")
    r.key("Up")
    r.expect("SAY This is the first message of the chat.", "Up: there is no older one")
    r.key("Down", "Down")
    r.expect("FOCUS list item|You: Yes, I will be there. Sent ", "a message that they have seen")
    r.key("End")
    r.expect("FOCUS list item|" + LIST, "End: the newest, a file, and whose it is")
    forward = ["button|Reply|Shortcut: Enter.", "button|Newest message|Shortcut: Control+End.",
               "button|Attach|", "text|Message", "button|Emoji, stickers and GIFs|", "button|Record a voice message|",
               "button|Send options|", "button|Open menu", "text|Search", "button|New message", "page tab|All chats",
               "list item|Alice Example", "button|Open chat", "button|Chat options", "page tab|Chats",
               "button|Back to chats|", "button|Alice Example, last seen ", "button|Search this chat|",
               "button|More options|", "list item|" + LIST]
    r.tab_order(forward)


def buttons(r):
    """What can be done with the message: one Tab stop, arrows inside."""
    r.key("Tab")
    r.expect("FOCUS button|Reply", "Tab: the buttons of the message")
    for name in ("Forward", "React", "Copy", "Delete", "Open", "Save", "Message options"):
        r.key("Right")
        r.expect("FOCUS button|" + name, "Right: " + name)
    r.key("Left")
    r.expect("FOCUS button|Save", "Left: back")
    r.key("space")
    r.expect("SAY Saved in Downloads as reading-list.txt.", "Save saves the file")
    if not os.path.exists(os.path.join(r.env["HOME"], "Downloads", "reading-list.txt")):
        driver.fail("the file is not in Downloads")
    r.key("shift+Tab")
    r.expect("FOCUS list item|" + LIST, "Shift+Tab: back at the message")
    r.key("ctrl+s")
    r.expect("SAY Saved in Downloads as reading-list (2).txt.", "Control+S saves it too")
    r.key("space")
    r.expect("OPEN reading-list.txt", "Space opens it with the usual program")


def playing(r):
    """Voice messages: Space plays, Escape stops."""
    r.key("Up")
    r.expect(VOICE, "the voice message")
    r.key("space")
    r.job("voice-player", "Space plays it")
    r.expect("SAY Playing. Escape stops.", "said")
    r.requested("openMessageContent", lambda q: q["message_id"] == M(14), "they see that you heard it")
    r.key("alt+p")
    r.expect("SAY Paused.", "Alt+P: a pause")
    r.key("alt+p")
    r.expect("SAY Playing.", "and on")
    r.key("alt+s")
    r.expect("SAY Speed: one and a half times.", "Alt+S: faster")
    r.key("alt+s", "alt+s")
    r.expect("SAY Speed: normal.", "and normal again")
    r.key("ctrl+Right")
    r.expect("SAY 1", "Control+Right: ten seconds on")
    r.key("Escape")
    r.expect("SAY Stopped.", "Escape stops it, and the chat stays")
    r.key("F2")
    r.expect("SAY Voice message, 7 seconds. Received ", "F2 says the message again")
    with open(r.play_seconds, "w") as f:
        f.write("never")
    r.key("space")
    r.expect("SAY The voice message can't be played here.", "a sound that can't be played says so")
    r.expect("OPEN voice-message-", "and opens in another program")
    os.remove(r.play_seconds)
    r.press("Play")
    r.expect("SAY Playing. Escape stops.", "the Play button plays")
    r.key("Right", "Left")
    r.expect("FOCUS button|Stop playing", "it is Stop playing now")
    r.key("space")
    r.expect("SAY Stopped.", "and stops it")
    r.press_to("shift+Tab", "list item|Voice message")


def replying(r):
    """Enter replies; what you type goes into the message box."""
    r.key("Up", "Up", "Up")
    r.expect("FOCUS list item|Great, see you Friday", "an older message")
    r.key("Return")
    r.expect("FOCUS text|Message, replying to Alice Example", "Enter: the message box, replying")
    r.type("Yes, Friday")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["chat_id"] == ALICE and q["reply_to"] == {
        "@type": "inputMessageReplyToMessage", "message_id": M(12), "quote": None}
        and q["input_message_content"]["text"]["text"] == "Yes, Friday", "the reply goes to that message")
    r.expect("SAY Sent.", "sending is said")
    r.key("ctrl+End")
    r.expect("FOCUS list item|You, not seen: Replying to Alice Example. Yes, Friday. Sent ", "Control+End: the reply")
    r.key("Left")
    r.expect("SAY Great, see you Friday. Edited.", "Left says what it replies to")
    r.key("Left")
    r.expect("FOCUS list item|Great, see you Friday", "Left again goes there")
    r.key("Return", "Escape")
    r.expect("SAY Reply stopped.", "Escape in the box stops the reply")
    r.key("alt+d")
    r.on("list item|Great, see you Friday", "Alt+D in the box: back to the messages")
    r.key("Return")
    r.press_to("shift+Tab", "button|Stop replying")
    r.key("space")
    r.expect("SAY Reply stopped.", "the button Stop replying does too")
    r.on("text|Message", "the keyboard is in the box")
    # Control+Up and Down choose the message to reply to.
    r.key("ctrl+Up")
    r.expect("SAY Replying to yourself: Yes, Friday", "Control+Up in the box: the newest message")
    r.key("ctrl+Up")
    r.expect("SAY Replying to Alice Example: ", "and the one before it")
    r.key("ctrl+Down", "ctrl+Down")
    r.expect("SAY Reply stopped.", "Control+Down past the newest: no reply")


def editing(r):
    r.key("alt+2")
    r.expect("FOCUS list item|You, not seen: Replying to Alice Example. Yes, Friday", "Alt+2: the last message")
    r.key("BackSpace")
    r.expect("FOCUS text|Message, editing your message", "Backspace: editing your message")
    r.type(" at six")
    r.key("Return")
    r.requested("editMessageText", lambda q: q["input_message_content"]["text"]["text"] == "Yes, Friday at six",
                "Enter saves the edit")
    r.expect("SAY Saved.", "saving is said")
    r.key("Up")
    r.expect("SAY Editing your message: Yes, Friday at six", "Up in the empty box: your last message, to edit")
    r.key("Escape")
    r.expect("SAY Edit stopped.", "Escape stops the edit")
    r.key("alt+2", "Up")
    r.expect("FOCUS list item|" + LIST, "somebody else's message")
    r.key("BackSpace")
    r.expect("SAY You can only edit your own messages.", "Backspace on it says so")


def deleting(r):
    r.key("ctrl+End")
    r.expect("FOCUS list item|You, not seen: Replying to Alice Example. Yes, Friday at six. Edited", "the newest")
    r.key("Delete")
    r.expect("FOCUS button|Cancel", "Delete asks first, at Cancel")
    r.tab_to("button|Delete for me only")
    r.key("Return")
    r.requested("deleteMessages", lambda q: q["revoke"] is False, "deleted for you only")
    r.expect("SAY Message deleted.", "said")
    r.on("list item|" + LIST, "the keyboard goes to the message beside it")


def copying(r):
    """Copying, its own window, details, and a reaction."""
    r.key("ctrl+c")
    r.expect("COPIED The list for next month", "Control+C copies its words")
    r.key("Home", "Down")
    r.expect("FOCUS list item|Hi Sam! Are you coming to the book club?", "the first message")
    r.key("alt+c")
    r.expect("FOCUS text|Message", "Alt+C: its words in a window")
    r.key("Escape")
    r.on("list item|Hi Sam!", "Escape closes it")
    r.key("Down", "alt+w")
    r.expect("SAY Sent ", "Alt+W: when it was sent")
    r.seen -= 1
    r.expect("Seen ", "and seen")
    r.key("Up")
    r.choose("React...")
    r.expect("FOCUS menu item|thumbs up", "React: a menu of emoji, by name")
    r.choose("red heart", key="")
    r.expect("SAY Your reaction: red heart.", "said")
    r.requested("addMessageReaction", lambda q: q["message_id"] == M(10) and q["reaction_type"]["emoji"] == "\u2764",
                "at Telegram")
    r.key("Down", "Up")
    r.expect("Reactions: \u2764 1, yours", "the message says it")
    r.press("React")
    r.choose("Take back red heart", key="")
    r.expect("SAY Taken back.", "and it can be taken back")


def searching(r):
    r.press_to("shift+Tab", "list item|Hi Sam!")
    r.key("ctrl+f")
    r.expect("FOCUS text|Search this chat", "Control+F: the search box")
    r.type("book")
    r.key("Return")
    r.expect("SAY 2 messages found. F3 goes to the next.", "Enter finds")
    r.expect("FOCUS list item|You, not seen: Replying to Alice Example. Bring the book!", "at the newest found")
    r.key("F3")
    r.expect("FOCUS list item|Hi Sam! Are you coming", "F3: the next older one")
    r.key("F3")
    r.expect("SAY No more found.", "there is none")
    r.key("shift+F3")
    r.expect("Bring the book!", "Shift+F3: the newer one", kind="FOCUS")
    r.press_to("shift+Tab", "button|Find")
    r.key("Right")
    r.expect("FOCUS button|Next older match|Shortcut: F3.", "the same as buttons")
    r.key("space")
    r.expect("FOCUS list item|Hi Sam! Are you coming", "Next older match")
    r.key("Escape")
    r.never("PAGE none", 0.6)
    r.key("ctrl+f")
    r.expect("FOCUS text|Search this chat", "Escape closed the search; Control+F opens it again")
    r.type("zebra")
    r.key("Return")
    r.expect("SAY Nothing found.", "nothing found is said")
    r.key("Escape")
    r.on("list item|", "Escape: back to the messages")


def arriving(r):
    """The open chat's new messages are read out; another chat's gives a
    sound and a notice; a muted one stays quiet."""
    r.key("ctrl+End")
    r.inject({"@type": "standinNewMessage", "chat_id": ALICE, "id": M(17), "sender": ALICE,
              "text": "Are you still there?"})
    if r.expect("SAY Are you still there?", "a new message in the open chat is said") != "SAY Are you still there?":
        driver.fail("a message that has just come needs no time")
    r.requested("viewMessages", lambda q: M(17) in q["message_ids"], "and marked read")
    r.key("Down")
    r.expect("FOCUS list item|Are you still there?", "it stands at the end")
    r.key("alt+l")
    r.expect("SAY New messages of the open chat are not read out.", "Alt+L: not read out any more")
    r.inject({"@type": "standinNewMessage", "chat_id": ALICE, "id": M(18), "sender": ALICE, "text": "Hello?"})
    r.never("SAY Hello?")
    r.key("alt+l")
    r.expect("SAY New messages of the open chat are read out.", "Alt+L: read out again")
    r.inject({"@type": "standinNewMessage", "chat_id": CLUB, "id": M(43), "sender": BOB, "text": "Who brings snacks?"})
    r.expect("SOUND message-new-instant", "another chat's message: a sound")
    r.expect("SAY Book Club, from Bob Example: Who brings snacks?", "and a notice")
    r.inject({"@type": "standinNewMessage", "chat_id": BOB, "id": M(832), "sender": BOB, "text": "Quiet one"})
    r.never("Quiet one")
    r.inject({"@type": "updateChatAction", "chat_id": ALICE, "topic_id": None, "sender_id": {
        "@type": "messageSenderUser", "user_id": ALICE}, "action": {"@type": "chatActionTyping"}})
    time.sleep(0.5)
    r.key("alt+t")
    r.expect("SAY Alice Example, typing", "Alt+T: she is typing")


def run(r):
    r.open()
    driver.through(r, opening, buttons, playing, replying, editing, deleting, copying, searching, arriving)


if __name__ == "__main__":
    driver.main(run, __doc__)
