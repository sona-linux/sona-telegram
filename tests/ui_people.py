#!/usr/bin/env python3
"""People: your contacts, new groups, channels and secret chats, the bar
above a stranger's chat, tg: links, and joining. One of the window
tests: ui_test.py runs them all.

    python3 tests/ui_people.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CAROL, DAVE  # noqa: E402


def contacts(r):
    r.key("ctrl+n")
    r.expect("TITLE New message", "Control+N: writing to somebody")
    r.expect("FOCUS list item|Alice Example, ", "your contacts, by their names")
    r.key("c")
    r.expect("FOCUS text|Search contacts", "a letter goes to the search")
    r.type("ar")
    r.expect("SAY 1 found.", "and finds")
    r.key("Down")
    r.expect("FOCUS list item|Carol Sample, online", "Down: who was found")
    r.key("Menu")
    r.expect("FOCUS menu item|Write to Carol Sample", "the menu key: what you can do with them")
    r.key("Escape")
    r.expect("MENU closed", "closed")
    r.key("Return")
    r.requested("createPrivateChat", lambda q: q["user_id"] == CAROL, "Enter: a chat with them")
    r.expect("PAGE chat", "it opens")
    r.on("text|Message", "with no messages yet: the message box")
    r.type("Hello Carol")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["chat_id"] == CAROL, "the first message")


def new_contact(r):
    r.key("ctrl+n")
    r.expect("TITLE New message", "again")
    r.button("New contact...")
    r.expect("FOCUS text|Phone number", "a new contact")
    r.type("+1 555 555 0109")
    r.key("Tab")
    r.expect("FOCUS text|First name", "with a name")
    r.type("Nobody")
    r.key("Return")
    r.requested("importContacts", lambda q: q["contacts"][0]["first_name"] == "Nobody", "asked of Telegram")
    r.expect("SAY Nobody is not on Telegram yet.", "who is not there is said")
    r.key("Escape")


def groups(r):
    r.key("ctrl+n")
    r.expect("TITLE New message", "again")
    r.button("New group...")
    r.expect("FOCUS text|Name of the group", "a new group")
    r.type("Walkers")
    r.key("Return")
    r.expect("FOCUS list item|", "who comes in")
    r.press_to("Down", "list item|Alice Example")
    r.key("space")
    r.expect("SAY Chosen. 1 in all.", "one")
    r.press_to("Down", "list item|Bob Example")
    r.key("space")
    r.expect("SAY Chosen. 2 in all.", "two")
    r.tab_to("button|Make the group")
    r.key("Return")
    r.requested("createNewBasicGroupChat", lambda q: q["title"] == "Walkers" and sorted(q["user_ids"]) == [ALICE, BOB],
                "made")
    r.expect("PAGE chat", "and open")
    r.key("alt+t")
    r.expect("SAY Walkers", "Alt+T says it")
    r.key("ctrl+n")
    r.button("New channel...")
    r.expect("FOCUS text|Name of the channel", "a new channel")
    r.type("Garden news")
    r.key("Return")
    r.requested("createNewSupergroupChat", lambda q: q["title"] == "Garden news" and q["is_channel"], "made")
    r.expect("PAGE chat", "and open")
    r.key("ctrl+n")
    r.button("New secret chat...")
    r.expect("FOCUS list item|", "a secret chat: with whom")
    r.press_to("Down", "list item|Bob Example")
    r.key("Return")
    r.requested("createNewSecretChat", lambda q: q["user_id"] == BOB, "asked for")
    r.expect("PAGE chat", "and open")


def alone(r):
    """A group that nobody else is in yet."""
    r.key("ctrl+n")
    r.button("New group...")
    r.expect("FOCUS text|Name of the group", "a new group")
    r.key("Return")
    r.expect("SAY Type a name.", "it needs a name")
    r.type("Only me")
    r.key("Return")
    r.expect("FOCUS list item|", "who comes in")
    r.tab_to("button|Make the group")
    r.key("Return")
    r.requested("createNewBasicGroupChat", lambda q: q["title"] == "Only me" and q["user_ids"] == [], "nobody has to")
    r.expect("FOCUS list|Messages in Only me", "it is open")


def stranger(r):
    """Somebody who is not in your contacts wrote: what Telegram asks."""
    r.key("ctrl+9")
    r.expect("FOCUS list item|Dave Stranger", "Control+9: the archive, with a stranger")
    r.key("Return")
    r.expect("FOCUS list|Messages in Dave Stranger", "their chat")
    r.expect("FOCUS list item|", "with a message")
    r.press_to("shift+Tab", "button|Add to contacts")
    r.key("space")
    r.expect("FOCUS text|First name", "the bar above it: Add to contacts")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("addContact", lambda q: q["user_id"] == DAVE, "added")
    r.expect("SAY Dave is in your contacts.", "and said")


def links(r):
    """tg: and t.me links, given to the program that is running."""
    r.program("tg://resolve?domain=erin_public").wait(driver.TIMEOUT)
    r.expect("FOCUS list|Messages in Erin Public", "a tg: link opens in the window that is there")
    r.key("alt+t")
    r.expect("SAY Erin Public", "the chat it names")
    r.program("https://t.me/+JoinMe123").wait(driver.TIMEOUT)
    r.expect("FOCUS button|Cancel", "an invitation asks first")
    r.tab_to("button|Join", back=True)
    r.key("Return")
    r.requested("joinChatByInviteLink", lambda q: "JoinMe123" in q["invite_link"], "joined")


def run(r):
    r.open()
    driver.through(r, contacts, new_contact, groups, alone, stranger, links)


if __name__ == "__main__":
    driver.main(run, __doc__)
