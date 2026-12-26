#!/usr/bin/env python3
"""Voice chats and the rest of the program: with a second account, with the
window locked or closed, on a computer that has not all that they need,
and quitting in the middle of one. The sound is a stand-in
(standin_engine.py). One of the window tests: ui_test.py runs them all.

    python3 tests/ui_voice_anywhere.py tests/standin_td.py [COMMAND]
"""

import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CAROL  # noqa: E402
from ui_accounts import FIRST, WORK, of  # noqa: E402
from ui_call_anywhere import again  # noqa: E402
from ui_lock import setting  # noqa: E402
from ui_voice import CLUB_VOICE, gets_in, in_the_club, over  # noqa: E402


def playing(r):
    """What plays, waits."""
    r.open_chat("Alice Example")
    r.key("End")
    r.press_to("Up", "Voice message, ", 12, "at a voice message")
    r.key("space")
    r.job("voice-player", "Space plays it")
    in_the_club(r)
    r.key("Escape")
    r.on("list item|", "in the chats")
    r.to_chat("Alice Example")
    r.key("Return")
    r.on("list item|Voice message, ", "back at the voice message")
    r.key("space")
    r.expect("SAY ", "Space goes on with it")
    if "Paused" in r.lines()[r.seen - 1]:
        driver.fail("it played in the voice chat: " + r.lines()[r.seen - 1])
    r.key("Escape")
    r.expect("SAY Stopped.", "Escape stops it")
    over(r)


def closed(r):
    """With the window closed, you stay in it."""
    in_the_club(r)
    time.sleep(1.5)
    r.key("Escape")
    r.on("list item|", "in the chats")
    subprocess.run([sys.executable, os.path.join(driver.HERE, "x11_close.py"), r.focus()], env=r.env, check=True)
    r.on("button|Unmute|", "the window with the chats is closed: that of the voice chat is there", CLUB_VOICE)
    r.voice("comes", who=CAROL)
    r.expect("SAY Carol Sample came.", "and says what happens")
    r.key("Escape")
    r.on("list item|", "Escape: the window with the chats comes back")
    over(r)


def the_other(r):
    """You look at another account meanwhile."""
    in_the_club(r)
    r.key("Escape")
    r.on("list item|", "in the chats")
    r.key("ctrl+shift+2")
    r.title = WORK
    r.on("list item|", "the other account")
    r.tab_to("button|Unmute|Shortcut: Alt+A.")
    r.key("space")
    r.requested("toggleGroupCallParticipantIsMuted", of(1, lambda q: not q["is_muted"]),
                "the row at the top is there too, for the first account")
    r.voice("says", who=ALICE, text="Hello all")
    r.expect("SAY Alice Example: Hello all", "what is written there, is said")
    r.press_to("Right", "button|Go to the voice chat|", 4)
    r.key("space")
    r.on("button|", "its window", CLUB_VOICE)
    r.press_to("Tab", "list item|You, microphone on", 9)
    r.key("Down")
    r.choose("Write to them")
    r.title = FIRST
    r.on("list item|", "Write to them: the first account, and the chat with them")
    r.key("ctrl+shift+2")
    r.title = WORK
    r.on("list item|", "the other account")
    r.key("alt+n")
    r.requested("leaveGroupCall", of(1), "Alt+N there: you leave")
    r.expect("SAY You left the voice chat.", "said")
    r.key("ctrl+shift+1")
    r.title = FIRST
    r.on("list item|", "the first account again")
    r.voice("ends")
    time.sleep(0.5)


def nothing(r):
    """A computer that lacks parts of GStreamer."""
    again(r, STANDIN_CALLS="nothing")
    r.voice("starts", people=[ALICE])
    r.to_chat("Book Club")
    before = len(r.asked("joinVideoChat"))
    r.key("alt+shift+c")
    r.expect("SAY Voice chats need parts of GStreamer that this computer does not have: webrtcbin.", "said")
    if len(r.asked("joinVideoChat")) != before:
        driver.fail("it joined all the same")
    r.voice("ends")
    r.expect("SAY Book Club: ", "it ends")
    again(r, STANDIN_CALLS="")


def quitting(r):
    """Control+Q in the middle of one."""
    in_the_club(r)
    r.key("Escape")
    r.on("list item|", "in the chats")
    r.key("ctrl+q")
    r.app.wait(driver.TIMEOUT)
    every = [q for kind in ("leaveGroupCall", "close") for q in r.asked(kind)]
    if [q["@type"] for q in every[-3:]] != ["leaveGroupCall", "close", "close"]:
        driver.fail("Telegram does not know that you left, or is not closed: %s" % every)
    print("ok: Telegram hears first that you left")
    r.app = r.program()
    r.focus()
    r.expect("PAGE main", "started anew")
    r.on("list item|", "at the chats")


def locked(r):
    """Nobody else is to see who is there."""
    setting(r)
    in_the_club(r)
    r.voice("says", who=ALICE, text="Hello all")
    r.expect("SAY Alice Example: Hello all", "a message there")
    r.tab_to("list item|You, microphone off")
    r.key("Down")
    r.expect("FOCUS list item|Alice Example", "at somebody")
    r.key("Escape")
    r.on("list item|", "in the chats")
    r.key("ctrl+l")
    r.title = "Sona Telegram"
    r.on("password text|Passcode", "locked")
    r.tab_to("button|Unmute|Shortcut: Alt+A.")
    r.press_to("Right", "button|Go to the voice chat|", 4)
    r.key("space")
    r.on("button|Unmute|", "its window: not whose it is", "A voice chat")
    stops = r.go_round()
    wrong = [s for s in stops if s.startswith(("list", "text")) or "Alice" in s or "options" in s]
    if wrong:
        driver.fail("somebody else can see: %s" % wrong)
    print("ok: nor who is there, or what they write")
    r.key("F2")
    r.expect("SAY A voice chat. 3 people. Your microphone is off.", "also when you ask")
    r.key("alt+m")
    r.expect("SAY Sona Telegram is locked. Unlock the window with the chats first.", "and there is no menu")
    r.key("alt+d")
    r.expect("SAY Sona Telegram is locked.", "nor a box to write")
    for what, more in (("says", {"who": BOB, "text": "Secret words"}), ("comes", {"who": CAROL})):
        r.voice(what, **more)
    r.never("SAY", 2)
    print("ok: nothing of it is said")
    r.key("alt+a")
    r.expect("SAY Microphone on.", "the keys for it work")
    r.key("Escape")
    r.on("button|Go to the voice chat|", "back where you were")
    r.tab_to("password text|Passcode")
    r.type("2468")
    r.key("Return")
    r.expect("PAGE main", "unlocked")
    r.title = FIRST
    r.on("list item|", "in the chats")
    r.key("alt+shift+c")
    r.on("", "its window", CLUB_VOICE)
    r.tab_to("list item|")
    r.press_to("Down", "list item|Carol Sample", 6)
    r.tab_to("list item|Bob Example: Secret words. ")
    r.key("alt+n")
    r.requested("leaveGroupCall", lambda q: q["group_call_id"] > 0, "you leave")
    r.expect("SAY You left the voice chat.", "said")


def run(r):
    r.setup()
    r.was_logged_in()
    r.another_login(2)
    r.title = FIRST
    r.app = r.program()
    r.focus()
    r.expect("PAGE main", "logged in: the chats of the first account")
    r.on("list item|", "a chat has the keyboard")
    time.sleep(0.8)
    driver.through(r, playing, closed, the_other, nothing, quitting, locked)


if __name__ == "__main__":
    driver.main(run, __doc__)
