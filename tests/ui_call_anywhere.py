#!/usr/bin/env python3
"""Calls in the middle of something: while a question is open, while
something plays or is recorded, when you don't want to be disturbed, with
the window locked or closed, for the account that you are not in; quitting
in the middle of a call; and a computer that has not all that calls need.
The sound is a stand-in (standin_engine.py). One of the window tests:
ui_test.py runs them all.

    python3 tests/ui_call_anywhere.py tests/standin_td.py [COMMAND]
"""

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB  # noqa: E402
from ui_accounts import FIRST, WORK, of  # noqa: E402
from ui_calls import WITH_ALICE, comes, connected, hang_up, last_call, pause  # noqa: E402
from ui_lock import setting  # noqa: E402


def again(r, **env):
    """Quits, and starts it anew, perhaps with something in its environment."""
    r.key("ctrl+q")
    r.app.wait(driver.TIMEOUT)
    r.env.update(env)
    r.app = r.program()
    r.focus()
    r.expect("PAGE main", "started anew")
    r.on("list item|", "at the chats")


def do_not_disturb(r, on):
    folder = os.path.join(r.env["XDG_CONFIG_HOME"], "sona")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "notifications.json"), "w", encoding="utf-8") as f:
        json.dump({"quiet": on}, f)


def a_question(r):
    """A question waits for its answer in the window with the chats."""
    r.to_chat("Alice Example")
    r.choose("Delete the chat...")
    r.expect("FOCUS button|Cancel", "a question")
    r.they("comes")
    r.on("button|Answer|", "somebody calls: the window of the call has the keyboard", "Alice Example is calling you")
    pause(r)
    r.key("Tab")
    r.expect("FOCUS button|Decline|", "and its keys work")
    r.key("alt+y")
    connected(r)
    r.key("alt+a")
    r.expect("SAY Microphone off.", "all of them")
    r.key("alt+n")
    r.expect("CALL over", "it is over")
    r.expect("FOCUS button|Cancel", "the question is still there")
    r.expect("SPEAK The call took ", "how long it was, is said there too")
    r.key("Escape")
    r.on("list item|Alice Example", "and has its answer now")


def playing(r):
    """What plays, and what is recorded, waits."""
    r.open_chat("Alice Example")
    r.key("End")
    r.press_to("Up", "Voice message, ", 12, "at a voice message")
    r.key("space")
    r.job("voice-player", "Space plays it")
    comes(r)
    r.key("Return")
    connected(r)
    hang_up(r)
    r.on("list item|Voice message, ", "back at the voice message")
    r.expect("SAY The call took ", "said")
    r.key("space")
    r.expect("SAY ", "Space goes on with it")
    if "Paused" in r.lines()[r.seen - 1]:
        driver.fail("it played while you were talking: " + r.lines()[r.seen - 1])
    r.key("Escape")
    r.expect("SAY Stopped.", "Escape stops it")


def undisturbed(r):
    """Sona's "do not disturb": it does not ring, and no window comes."""
    r.to_chat("Alice Example")
    do_not_disturb(r, True)
    r.they("comes")
    r.expect("CALL Alice Example is calling you", "somebody calls")
    r.never("CALL SOUND", 1)
    r.on("list item|Alice Example", "the keyboard stays where it is")
    r.press_to("Tab", "button|Answer|", 30, "but in the window you can take the call")
    r.key("space")
    connected(r)
    r.press_to("Right", "button|Go to the call|", 4)
    r.key("space")
    r.on("button|", "its window", WITH_ALICE)
    pause(r)
    hang_up(r)
    r.on("list item|", "and that was it")
    for page in "Calls", "Notifications and sounds":
        r.settings_page(page)
        r.on("text|Do not disturb is on", "the settings say why nothing rings: " + page)
    do_not_disturb(r, False)
    r.settings_page("Calls")
    r.on("check box|Take calls on this computer", "switched off, it is not there")
    r.key("Escape")


def locked(r):
    """Nobody else is to see who calls you."""
    setting(r)
    r.key("ctrl+l")
    r.title = "Sona Telegram"
    r.expect("PAGE locked", "locked")
    r.they("comes")
    r.expect("CALL Somebody is calling you", "somebody calls: not who")
    r.on("button|Answer|", "the window of the call", "Somebody is calling you")
    pause(r)
    r.key("Escape")
    r.on("password text|Passcode", "back at the passcode")
    r.key("alt+y")
    connected(r)
    r.tab_to("button|Mute|")
    r.press_to("Right", "button|Go to the call|", 4)
    r.key("space")
    r.on("button|", "its window: not who it is", "Call with Somebody")
    r.key("alt+n")
    r.expect("CALL over", "the keys for it work there too")
    r.on("password text|Passcode", "back at the passcode")
    r.never("PAGE main", 0.5)
    print("ok: locked all the time")
    r.they("comes")
    r.expect("CALL Somebody is calling you", "once more")
    r.they("ends", reason="Missed")
    r.expect("SAY A new message on Telegram.", "missed: also not who")
    r.type("2468")
    r.key("Return")
    r.expect("PAGE main", "unlocked")


def closed(r):
    """With the window closed, it still rings."""
    subprocess.run([sys.executable, os.path.join(driver.HERE, "x11_close.py"), r.focus()], env=r.env, check=True)
    r.expect("SPEAK Sona Telegram keeps running", "closed")
    r.they("comes")
    r.on("button|Answer|", "somebody calls", "Alice Example is calling you")
    pause(r)
    r.key("Return")
    connected(r)
    if r.xdo("search", "--onlyvisible", "--name", "^%s$" % r.title):
        driver.fail("the window with the chats came too")
    r.key("Escape")
    r.on("list item|", "Escape: the window with the chats opens")
    r.key("alt+n")
    r.expect("SAY The call took ", "Alt+N there")


def the_other(r):
    """Somebody calls the account that you are not in."""
    r.whose = 2
    r.they("comes")
    r.expect("CALL Alice Example is calling you, for Sam Work", "whom they call, is said")
    r.on("button|Answer|", "the window of the call", "Alice Example is calling you, for Sam Work")
    pause(r)
    r.key("Return")
    r.requested("acceptCall", of(2), "taken, with that account")
    connected(r)
    r.press_to("Tab", "button|Write to them|")
    r.key("space")
    r.title = WORK
    r.on("list item|Send it to me, please.", "Write to them: that account, and the chat with them")
    r.key("alt+n")
    r.requested("discardCall", of(2), "Alt+N hangs up")
    r.expect("SAY The call took ", "said")
    r.whose = 1
    r.they("comes")
    r.on("button|Answer|", "somebody calls the first one", "Alice Example is calling you, for Sam Tester")
    r.they("ends", reason="Missed")
    r.expect("SAY For Sam Tester. Missed call from Alice Example.", "missed")
    r.settings_page("Accounts")
    r.tab_to("check box|New messages of all accounts")
    r.key("space")
    r.they("comes")
    r.never("CALL ", 1)
    print("ok: when you want to hear only of the account that you are in, the other one does not ring")
    r.they("ends", reason="Missed")
    r.never("Missed", 1)
    r.key("space", "ctrl+shift+1")
    r.title = FIRST
    r.on("list item|", "the first account again")


def quitting(r):
    """Control+Q in the middle of a call."""
    comes(r)
    r.key("Return")
    connected(r)
    number = last_call(r)
    r.key("Escape")
    r.on("list item|", "in the window with the chats")
    r.key("ctrl+q")
    r.app.wait(driver.TIMEOUT)
    r.requested("discardCall", lambda q: q["call_id"] == number, "they hear that you hung up")
    every = r.asked("discardCall") + r.asked("close")
    if [q["@type"] for q in every[-3:]] != ["discardCall", "close", "close"]:
        driver.fail("not told, or not closed: %s" % every)
    r.app = r.program()
    r.focus()
    r.expect("PAGE main", "started anew")
    r.on("list item|", "at the chats")


def nothing(r):
    """A computer that lacks parts of GStreamer."""
    again(r, STANDIN_CALLS="nothing")
    r.to_chat("Alice Example")
    r.key("alt+shift+c")
    r.expect("SAY Calls need parts of GStreamer that this computer does not have: webrtcbin.", "said, when you call")
    if r.asked("createCall", lambda q: q["user_id"] == ALICE):
        driver.fail("it called all the same")
    r.they("comes", user_id=BOB)
    r.expect("SAY Bob Example is calling you on Telegram. Calls need parts of GStreamer", "and when somebody calls")
    r.never("CALL ", 0.5)
    r.they("ends", reason="Missed")
    r.expect("SAY Missed call from Bob Example.", "missed")
    r.settings_page("Calls")
    r.expect("FOCUS text|Calls do not work here yet", "the settings say it too")
    r.key("Tab")
    r.expect("FOCUS check box|Take calls on this computer", "and are there all the same")
    again(r, STANDIN_CALLS="")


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
    driver.through(r, a_question, playing, undisturbed, closed, the_other, quitting, nothing, locked)


if __name__ == "__main__":
    driver.main(run, __doc__)
