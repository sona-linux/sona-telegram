#!/usr/bin/env python3
"""Secret chats: what is written there stays there. Nothing of it goes to
Telegram's own computers to be translated, quoted or searched; it waits
until the other one was online, and it ends. One of the window tests:
ui_test.py runs them all.

    python3 tests/ui_secret.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE  # noqa: E402
from ui_writing import make_files, text_of  # noqa: E402

ONLY_ELSEWHERE = ("React...", "Quote part of it...", "Translate")


def state(r, kind):
    r.inject({"@type": "updateSecretChat", "secret_chat": {
        "@type": "secretChat", "id": r.number, "user_id": ALICE, "is_outbound": True, "state": {"@type": kind}}})
    time.sleep(0.4)


def begin(r):
    """A secret chat with Alice."""
    r.open_chat("Alice Example")
    r.press_to("Up", "Great, see you Friday", 6)
    there = r.entries()
    missing = [w for w in ONLY_ELSEWHERE if w not in there]
    if missing:
        driver.fail("a message in another chat has no %s, but %s" % (missing, there))
    r.tab_to("button|More options", back=True)
    r.choose("Secret chat", key="space")
    r.requested("createNewSecretChat", lambda q: q["user_id"] == ALICE, "a secret chat")
    r.expect("FOCUS text|Message", "ready to write")
    r.secret = [q for q in r.asked("openChat")][-1]["chat_id"]
    r.number = r.secret + 2000000000000


def reading(r):
    """A message there can't be translated, quoted in part or reacted to."""
    r.new(r.secret, 1500, "Der Schl\u00fcssel liegt unter der Matte", ALICE)
    r.expect("SAY Der Schl\u00fcssel liegt", "a message comes")
    r.key("alt+2")
    r.expect("FOCUS list item|Der Schl\u00fcssel liegt", "at it")
    there = r.entries()
    wrong = [w for w in ONLY_ELSEWHERE if w in there]
    if wrong or "Reply" not in there or "Copy" not in there:
        driver.fail("the menu of a message in a secret chat: %s" % there)
    print("ok: its menu has no reactions, no quoting, no translation")
    r.key("Tab")
    r.expect("FOCUS button|", "its buttons")
    for _ in range(9):
        if r.last_focus().startswith("button|React"):
            driver.fail("a message in a secret chat has a React button")
        r.key("Right")
    r.key("alt+2", "Return")
    r.expect("FOCUS text|Message, replying to Alice Example", "Enter: a reply")
    r.type("I found it")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["chat_id"] == r.secret and text_of(q) == "I found it" and q[
        "reply_to"]["message_id"] == world.M(1500), "sent")


def sending(r):
    """What can't be sent there is not offered."""
    r.premium()
    r.to_box()
    r.key("alt+shift+a")
    there = r.entries(key="")
    wrong = [w for w in ("Poll...", "Checklist...", "With a bot's help...") if w in there]
    if wrong or "Photo or video..." not in there:
        driver.fail("what can be sent in a secret chat: %s" % there)
    print("ok: no polls, checklists or bots in a secret chat")
    folder = os.path.join(r.tmp, "home", "Pictures")
    make_files(folder)
    r.to_box()
    r.key("ctrl+o")
    r.choose_file(os.path.join(folder, "a.png"))
    r.expect("FOCUS text|Caption", "a photo")
    r.type("The door")
    stops = r.go_round()
    if any("Hide it" in s for s in stops) or not any("Without a sound" in s for s in stops):
        driver.fail("the choices for a photo in a secret chat: %s" % stops)
    print("ok: a photo there can't be hidden until it is pressed")
    r.tab_to("button|Send")
    r.key("Return")
    q = r.requested("sendMessage", lambda q: q["input_message_content"]["@type"] == "inputMessagePhoto", "sent")
    if q["input_message_content"].get("has_spoiler"):
        driver.fail("a photo was sent hidden")


def searching(r):
    """Words are looked for on this computer."""
    r.to_box()
    r.key("ctrl+m")
    r.expect("PAGE media", "Control+M: what was shared here")
    r.key("ctrl+f")
    r.expect("FOCUS text|Search ", "its search")
    r.type("door")
    r.requested("searchSecretMessages", lambda q: q["chat_id"] == r.secret and q["query"] == "door",
                "looked for on this computer")
    r.key("Return")
    r.expect("FOCUS list item|Photo", "found")
    r.key("Escape")
    r.on("text|Message", "Escape: back in the chat")
    r.key("ctrl+f")
    r.expect("FOCUS text|", "Control+F: a search in the chat")
    r.type("liegt")
    r.key("Return")
    r.requested("searchSecretMessages", lambda q: q["query"] == "liegt", "on this computer too")
    r.expect("FOCUS list item|Der Schl\u00fcssel liegt", "found")
    if r.asked("searchChatMessages", lambda q: q["chat_id"] == r.secret and q["query"]):
        driver.fail("Telegram was asked for words in a secret chat")
    if r.asked("translateMessageText") or r.asked("translateText"):
        driver.fail("something was translated")


def waiting(r):
    """It waits for the other one, and ends."""
    state(r, "secretChatStatePending")
    r.key("alt+d")
    r.expect("SAY They have to be online once to start the secret chat.", "it waits for them")
    state(r, "secretChatStateClosed")
    r.key("alt+d")
    r.expect("SAY This secret chat has ended.", "they ended it")


def run(r):
    r.open()
    driver.through(r, begin, reading, sending, searching, waiting)


if __name__ == "__main__":
    driver.main(run, __doc__)
