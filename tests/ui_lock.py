#!/usr/bin/env python3
"""The passcode of the window: setting it, locking, unlocking, and
starting locked. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_lock.py tests/standin_td.py [COMMAND]
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, M  # noqa: E402


def setting(r):
    r.key("ctrl+l")
    r.expect("SAY Sona Telegram has no passcode.", "Control+L without a passcode says where to set one")
    r.settings_page("Privacy and security")
    r.tab_to("button|Passcode of this window")
    r.key("space")
    r.expect("FOCUS button|Set a passcode", "its page")
    r.key("space")
    r.expect("FOCUS password text|New passcode", "a box for it")
    r.type("2468")
    r.key("Tab")
    r.type("2469")
    r.key("Return")
    r.expect("SAY The two are not the same.", "two different ones are said")
    r.key("ctrl+a")
    r.type("2468")
    r.key("Return")
    r.expect("SAY Saved. Control+L locks.", "set")
    with open(os.path.join(r.config, "settings.json")) as f:
        kept = json.load(f)
    # Any four digits can be somewhere in a hash.
    if not re.fullmatch(r"[0-9a-f]{32}:[0-9a-f]{64}", kept.pop("passcode")) or "2468" in json.dumps(kept):
        driver.fail("the passcode itself is in the settings, or nothing is")
    print("ok: only a hash of it is kept")


def locking(r):
    r.open_chat("Alice Example")
    r.key("ctrl+l")
    r.expect("PAGE locked", "Control+L locks the window")
    r.expect("FOCUS password text|Passcode", "a box for the passcode")
    for key in ("Escape", "F10", "ctrl+n", "alt+1", "ctrl+f"):
        r.key(key)
    if not r.last_focus().startswith("password text|Passcode"):
        driver.fail("a key got past the lock: " + r.last_focus())
    print("ok: no key gets past the lock")
    r.inject({"@type": "standinNewMessage", "chat_id": ALICE, "id": M(17), "sender": ALICE, "text": "Secret words"})
    r.never("Secret words")
    r.key("ctrl+a")
    r.type("1111")
    r.key("Return")
    r.expect("SAY That is not the passcode.", "a wrong one is said")
    r.type("2468")
    r.key("Return")
    r.expect("PAGE main", "the right one opens it")
    r.expect("FOCUS list item|", "back in the chat, at a message")


def a_link_meanwhile(r):
    """Another program hands over a link while it is locked."""
    r.key("ctrl+l")
    r.expect("PAGE locked", "locked again")
    r.follow("https://t.me/sonanews")
    r.never("Sona News", 0.8)
    r.type("2468")
    r.key("Return")
    r.expect("PAGE main", "unlocked")
    r.expect("FOCUS list|Messages in Sona News", "the link opens then")
    r.expect("FOCUS list item|", "at a message")


def starting(r):
    """After quitting: it starts locked."""
    r.key("ctrl+q")
    r.app.wait(driver.TIMEOUT)
    r.app = r.program()
    r.focus()
    r.expect("PAGE locked", "it starts locked")
    r.expect("FOCUS password text|Passcode", "at the box")
    r.type("2468")
    r.key("Return")
    r.expect("PAGE main", "the passcode opens it")
    r.settings_page("Privacy and security")
    r.tab_to("button|Passcode of this window")
    r.key("space")
    r.tab_to("button|Switch it off...")
    r.key("space")
    r.expect("FOCUS password text|", "asks for it once more")
    r.type("2468")
    r.key("Return")
    r.expect("SAY The passcode is off.", "no passcode any more")


def forgotten(r):
    """Without the passcode, there is only logging out."""
    r.tab_to("button|Set a passcode")
    r.key("space")
    r.type("1357")
    r.key("Tab")
    r.type("1357")
    r.key("Return")
    r.expect("SAY Saved. Control+L locks.", "a new one")
    r.key("ctrl+l")
    r.expect("PAGE locked", "locked")
    r.tab_to("button|I forgot the passcode...")
    r.key("space")
    r.expect("FOCUS button|Cancel", "a question first")
    r.tab_to("button|Log out")
    r.key("Return")
    r.requested("logOut", what="logging out is the only way")
    r.expect("FOCUS text|Phone number", "the phone number again")


def run(r):
    r.open()
    driver.through(r, setting, locking, a_link_meanwhile, starting, forgotten)


if __name__ == "__main__":
    driver.main(run, __doc__)
