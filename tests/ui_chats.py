#!/usr/bin/env python3
"""The left side: your chats, the search, and going from chat to chat. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_chats.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ME  # noqa: E402

BOOK = "FOCUS list item|Book Club, group, pinned, 1 new message, 1 mention. Bob Example: Chapter three for next week. "


def tab_order(r):
    """Tab goes through the left side as in Unigram; each list and each
    row of tabs is one stop."""
    forward = ["button|Open chat|Shortcut: Enter, in the list of chats.",
               "button|Chat options|Everything you can do with the selected chat. Shortcut: The menu key",
               "page tab|Chats", "button|Open menu|Open menu. Shortcut: F10 or Alt+M.",
               "text|Search|Your chats, people and messages. Shortcut: Control+E or Control+Shift+F.",
               "button|New message|New message. Writes to somebody", "page tab|All chats", "list item|Book Club"]
    r.tab_order(forward)
    r.tab_order(list(reversed(forward))[1:] + ["list item|Book Club"], back=True)


def rows(r):
    """The chats: the archive on top, pinned ones, then the newest."""
    r.key("Up")
    r.expect("FOCUS list item|Archived chats, 1 chat, 1 with new messages", "above the chats: the archive")
    r.key("Down")
    r.expect(BOOK, "a group: what it is, what is new, who wrote what")
    for words in ("Alice Example, 2 new messages. File: reading-list.txt, 2 kilobytes: The list for next month. ",
                  "Sona Users, group, 3 new messages. ", "Quiz Bot, bot. Choose a level. ",
                  "Sona News Chat, group, 60 new messages. Alice Example: Talk number 150. ",
                  "Bob Example, muted. Muted chat message. ", "Sona News, channel. Sona News: hello. "):
        r.key("Down")
        r.expect("FOCUS list item|" + words, "Down: " + words.split(",")[0])
    r.key("Home")
    r.expect("FOCUS list item|Archived chats", "Home: the first row")
    r.key("End")
    r.expect("FOCUS list item|Sona News, channel", "End: the last chat")


def search(r):
    """Chats, people, messages, and what is public on Telegram."""
    r.key("ctrl+e")
    r.expect("FOCUS text|Search", "Control+E: the Search box")
    r.type("book")
    r.expect("SAY 1 chat and 3 messages found.", "how much was found is said")
    r.requested("searchMessages", lambda q: q["query"] == "book", "messages are searched at Telegram")
    r.key("Down")
    r.expect("FOCUS list item|Book Club, group", "Down: the first found")
    r.key("Down")
    r.expect("FOCUS list item|Message in Alice Example. You: ", "a message: where it is, and who wrote it")
    r.key("Down", "Return")
    r.expect("FOCUS list item|Hi Sam! Are you coming to the book club?", "Enter goes to that message in its chat")
    r.key("Escape")
    r.expect("FOCUS list item|Message in Alice Example", "Escape: back at what was found")
    r.key("Escape")
    r.expect("SAY Search cleared.", "Escape: the search is over")
    r.expect("FOCUS list item|Alice Example", "at the chat you were in")
    r.key("ctrl+e")
    r.type("carol")
    r.expect("SAY 1 chat found.", "a contact without a chat")
    r.key("Return")
    r.expect("FOCUS list item|Carol Sample, contact, online", "said as such")
    r.key("Return")
    r.requested("createPrivateChat", lambda q: q["user_id"] == 4, "Enter: a chat with them")
    r.expect("PAGE chat", "it opens")
    r.key("ctrl+e")
    r.key("ctrl+a")
    r.type("erin")
    r.key("Down")
    r.press_to("Down", "list item|Found on Telegram: Erin Public")
    r.key("ctrl+e", "ctrl+a")
    r.type("zzzz")
    r.expect("SAY Nothing found.", "nothing found is said")
    r.key("Down")
    r.expect("SAY Nothing found.", "Down says it again")
    r.key("Escape")
    r.expect("SAY Search cleared.", "Escape clears it")


def moving(r):
    """From chat to chat, from anywhere, and back."""
    r.open_chat("Alice Example")
    r.key("alt+Up")
    r.expect("FOCUS list|Messages in Book Club", "Alt+Up: the chat before it")
    r.key("alt+Up")
    r.expect("SAY No more chats.", "there is none before it")
    r.key("ctrl+Page_Down")
    r.expect("FOCUS list|Messages in Alice Example", "Control+Page Down: the next chat")
    r.key("ctrl+Tab")
    r.expect("FOCUS list|Messages in Book Club", "Control+Tab: the chat you were in before")
    r.key("ctrl+Tab")
    r.expect("FOCUS list|Messages in Alice Example", "and back")
    r.key("alt+t")
    r.expect("SAY Alice Example, last seen ", "Alt+T: which chat this is, and when they were there")
    r.key("alt+Left")
    r.expect("FOCUS list|Messages in Book Club", "Alt+Left: back to where you were")
    r.key("alt+Right")
    r.expect("FOCUS list|Messages in Alice Example", "Alt+Right: forward again")
    r.key("alt+Right")
    r.expect("SAY There is nothing to go forward to.", "nothing further")
    r.key("ctrl+0")
    r.requested("createPrivateChat", lambda q: q["user_id"] == ME, "Control+0: Saved Messages")
    r.expect("Saved Messages", "they open", kind="FOCUS")
    r.key("Escape")
    r.on("list item|", "Escape: back in the chats")


def narrow(r):
    """A narrow window shows one side at a time."""
    window = r.focus()
    r.open_chat("Alice Example")
    r.xdo("windowsize", "--sync", window, "600", "700")
    r.key("Escape")
    r.on("list item|Alice Example", "in a narrow window: Escape shows the chats")
    r.tab_order(["button|Open chat", "button|Chat options", "page tab|Chats", "button|Open menu", "text|Search",
                 "button|New message", "page tab|All chats", "list item|Alice Example"])
    r.key("Return")
    r.expect("FOCUS list|Messages in Alice Example", "Enter shows the chat alone")
    for _ in range(14):
        r.key("Tab")
        if r.last_focus().startswith(("text|Search|", "list item|Alice Example")):
            driver.fail("Tab went to the side that is not there: " + r.last_focus())
    print("ok: Tab stays in the chat, the chats are not there")
    r.xdo("windowsize", "--sync", window, "1000", "700")
    r.key("alt+1")
    r.on("list item|", "wide again: both sides")


def run(r):
    r.open()
    for part in (tab_order, rows, search, moving, narrow):
        print("--", part.__name__)
        part(r)


if __name__ == "__main__":
    driver.main(run, __doc__)
