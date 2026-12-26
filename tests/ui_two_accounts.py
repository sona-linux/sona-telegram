#!/usr/bin/env python3
"""With two accounts: going from one to the other, what each keeps to
itself, new messages of both, and the next start. One of the window
tests: ui_test.py runs them all.

    python3 tests/ui_two_accounts.py tests/standin_td.py [COMMAND]
"""

import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from driver import fail  # noqa: E402
from standin_world import ALICE, BOB  # noqa: E402
from ui_accounts import FIRST, WORK, of, online, settings  # noqa: E402
from ui_lock import setting  # noqa: E402


def to(r, title):
    """The window shows this account, however it is now."""
    if r.title != title:
        r.key("ctrl+shift+%d" % (1 if title == FIRST else 2))
        r.title = title
        r.expect("SAY %s." % title.split(", ")[1], "to " + title.split(", ")[1])
        r.on("list item|", "at its chats")


def unread(r):
    """How many chats with new messages the row says that you are on."""
    found = re.search(r"(\d+) unread", r.last_focus())
    return int(found.group(1)) if found else 0


def going(r):
    """From one to the other: the keys, the menu, the settings."""
    r.requested("setOption", of(1, online(True)), "online with the first one")
    r.key("ctrl+shift+2")
    r.title = WORK
    r.expect("SAY Sam Work.", "Control+Shift+2: the second account")
    r.on("list item|Alice Example", "its chats, and its name in the title")
    r.requested("setOption", of(1, online(False)), "not online with the first any more")
    r.requested("setOption", of(2, online(True)), "but with the second")
    r.key("ctrl+shift+1")
    r.title = FIRST
    r.expect("SAY Sam Tester.", "Control+Shift+1: the first account")
    r.on("list item|Book Club", "its chats")
    r.key("ctrl+shift+1")
    r.expect("SAY Sam Tester is the one you see now.", "the same key again")
    r.key("ctrl+shift+3")
    r.expect("SAY You have only 2 accounts here.", "there is no third")
    words = r.entries("F10")
    if words[:4] != ["My profile", "Sam Tester, 4 unread chats", "Sam Work, 1 unread chat", "Add an account..."]:
        fail("the main menu begins with: %s" % words[:5])
    print("ok: the main menu has both, with what is new in them")
    r.choose("Sam Work", key="F10")
    r.title = WORK
    r.expect("SAY Sam Work.", "the main menu: the second")
    r.on("list item|Alice Example", "its chats")
    r.settings_page("Accounts")
    r.expect("FOCUS list item|Sam Tester, 4 unread chats", "the settings")
    r.key("Down")
    r.expect("FOCUS list item|Sam Work, 1 unread chat, the one you see now", "both are there")
    r.key("Up")
    r.key("Return")
    r.title = FIRST
    r.expect("SAY Sam Tester.", "Enter goes to one")
    r.on("list item|Book Club", "its chats")


def apart(r):
    """What belongs to one account stays with it: the open chat, what you
    were writing there, and a file that is on its way."""
    r.open_chat("Alice Example")
    r.press_to("Home", "list item|", 2)
    r.to_box()
    r.type("Half a sentence")
    r.key("ctrl+shift+2")
    r.title = WORK
    r.expect("SAY Sam Work.", "to the other one, from the middle of a chat")
    r.requested("setChatDraftMessage", of(1, lambda q: q["chat_id"] == ALICE and q["draft_message"]["content"]["text"][
        "text"] == "Half a sentence"), "what you were writing is kept")
    r.requested("closeChat", of(1, lambda q: q["chat_id"] == ALICE), "and the chat is closed")
    r.open_chat("Alice Example")
    r.on("list item|Send it to me, please. Received", "the same person there: other messages")
    r.key("Home", "Down")
    r.expect("FOCUS list item|Is the report ready?", "and only those")
    r.to_box()
    r.type("Yes")
    r.key("Return")
    r.requested("sendMessage", of(2, lambda q: q["chat_id"] == ALICE and q["input_message_content"]["text"][
        "text"] == "Yes"), "the box was empty: only what is typed here is sent, by this account")
    if r.asked("sendMessage", of(1)):
        fail("the first account sent something")
    r.key("ctrl+shift+1")
    r.title = FIRST
    r.expect("SAY Sam Tester.", "back")
    r.open_chat("Alice Example")
    r.to_box()
    r.key("ctrl+End")
    r.type(", now whole")
    r.key("Return")
    r.requested("sendMessage", of(1, lambda q: q["input_message_content"]["text"]["text"] == "Half a sentence, now whole"),
                "what you were writing was in the box again")


def files(r):
    """A file that you save comes, also when you are elsewhere by then."""
    to(r, FIRST)
    r.open_chat("Alice Example")
    r.key("End")
    r.press_to("Up", "File: reading-list.txt", 9, "at a file")
    r.slow("downloadFile")
    r.key("ctrl+s")
    r.expect("SAY Downloading", "saving it takes a while")
    r.key("ctrl+shift+2")
    r.title = WORK
    r.expect("SAY Sam Work.", "to the other account meanwhile")
    r.slow("downloadFile", False)
    r.expect("SAY Saved in ", "it is saved all the same")


def notices(r):
    """New messages of the account that you don't see."""
    to(r, WORK)
    r.new(ALICE, 1701, "Are you there?")
    r.expect("SAY For Sam Tester. Message from Alice Example: Are you there?", "one for the first: whose it is, is said")
    r.settings_page("Accounts")
    r.expect("FOCUS list item|Sam Tester, 4 unread chats", "how many are new")
    r.press_to("End", "list item|Sam Work", 2)
    before = unread(r)
    r.tab_to("check box|New messages of all accounts")
    r.key("space")
    r.wait_for(lambda: settings(r).get("all_accounts") is False, "or only of the one you see")
    r.new(ALICE, 1702, "Hello again")
    r.never("Hello again")
    r.whose = 2
    r.new(BOB, 1703, "Half past?", sender=BOB)
    r.expect("SAY Message from Bob Example: Half past?", "those are told")
    r.whose = 1
    r.press_to("shift+Tab", "list item|", 4)
    r.on("list item|Sam Work", "at its row")
    if unread(r) != before + 1:
        fail("a new message in another chat is not counted: %s" % r.last_focus())
    print("ok: and counted, while you look")
    r.tab_to("check box|New messages of all accounts")
    r.key("space")
    r.wait_for(lambda: settings(r).get("all_accounts") is True, "all of them again")
    r.key("Escape")


def again(r):
    """The next start, and the background."""
    to(r, WORK)
    r.key("ctrl+q")
    r.app.wait(driver.TIMEOUT)
    r.requested("close", of(1), "both are closed")
    r.requested("close", of(2), "one like the other")
    r.app = r.program("--background")
    time.sleep(2)
    r.new(ALICE, 1711, "Good night")
    r.expect("SPEAK For Sam Tester. Message from Alice Example: Good night", "in the background: of the first account")
    r.whose = 2
    r.new(BOB, 1712, "See you", sender=BOB)
    r.expect("SPEAK Message from Bob Example: See you", "and of the second")
    r.whose = 1
    r.program().wait(driver.TIMEOUT)
    r.focus()
    r.expect("PAGE main", "the window")
    r.on("list item|", "shows the account that it showed last")


def locked(r):
    """One passcode is for all of them."""
    to(r, WORK)
    setting(r)
    r.key("ctrl+l")
    r.title = "Sona Telegram"
    r.on("password text|Passcode", "locked, and the title does not say whose chats there are")
    r.key("ctrl+shift+1")
    r.on("password text|Passcode", "no way round it to another account")
    r.new(ALICE, 1721, "Private words")
    r.expect("SAY A new message on Telegram.", "a new message: only that there is one, not of which account")
    r.key("ctrl+a")
    r.type("2468")
    r.key("Return")
    r.expect("PAGE main", "unlocked")
    r.title = WORK
    r.on("", "the same account, and its name in the title again")
    r.key("ctrl+l")
    r.title = "Sona Telegram"
    r.expect("PAGE locked", "locked again")
    r.tab_to("button|I forgot the passcode...")
    r.key("space")
    r.expect("ASK Log out of all your accounts on this computer?", "without the passcode: only logging out of all")
    r.sure("Log out")
    r.requested("logOut", of(1), "the first")
    r.requested("logOut", of(2), "and the second")
    r.expect("FOCUS text|Phone number", "the login page")
    r.wait_for(lambda: not settings(r).get("passcode"), "with no passcode")


def run(r):
    r.setup()
    r.was_logged_in()
    r.another_login(2)
    r.title = FIRST
    r.app = r.program()
    r.focus()
    r.expect("PAGE main", "logged in: the chats of the first account")
    r.on("list item|", "a chat has the keyboard, and the title says whose chats they are")
    time.sleep(0.8)
    driver.through(r, going, apart, files, notices, again, locked)


if __name__ == "__main__":
    driver.main(run, __doc__)
