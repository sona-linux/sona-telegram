#!/usr/bin/env python3
"""Calls: calling somebody, taking a call and not taking it, the microphone,
the window of the call and the row for it, how calls end and what is said
then, the calls so far, and the settings. The sound is a stand-in
(standin_engine.py); the real one has tests of its own. One of the window
tests: ui_test.py runs them all.

    python3 tests/ui_calls.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CLUB  # noqa: E402

WITH_ALICE = "Call with Alice Example"


def pause(r):
    """The keys of a new window of a call do nothing for a second."""
    time.sleep(1.1)


def last_call(r):
    """The number of the call that you took last."""
    return r.asked("acceptCall")[-1]["call_id"]


def comes(r, name="Alice Example", **more):
    """Somebody calls you, and the window for it is ready for keys."""
    r.they("comes", **more)
    r.on("button|Answer|", "somebody calls", name + " is calling you")
    pause(r)


def connected(r):
    """The call that you took: you hear each other."""
    r.expect("ENGINE start", "the sound begins")
    r.their_engine("state connected", last_call(r))
    r.expect("CALL talking", "and is there")


def hang_up(r):
    r.key("alt+n")
    r.expect("CALL over", "hangs up")


def calling(r):
    r.open_chat("Alice Example")
    r.key("alt+5", "Tab")
    r.expect("FOCUS button|Call|Call. Shortcut: Alt+Shift+C.", "a button for it at the top of the chat")
    r.key("space")
    r.requested("createCall", lambda q: q["user_id"] == ALICE and not q["is_video"], "calls")
    r.on("button|Hang up|Shortcut: Alt+N.", "the window of the call", "Calling Alice Example")
    r.key("F2")
    r.expect("SAY Calling Alice Example. Waiting for their Telegram. Your microphone is on.", "how it is")
    r.they("rings")
    r.expect("CALL rings", "it has come to their Telegram")
    r.expect("CALL SOUND calling", "you hear that it rings there")
    r.they("answers")
    r.expect("CALL connecting", "they have taken it")
    r.expect("ENGINE start outgoing=True key=256 servers=2 p2p=True settings={'network_standalone_reflectors': True} "
             "microphone= speaker= clean=True", "the sound begins with all that Telegram said")
    r.requested("sendCallSignalingData", lambda q: q["call_id"] == 1 and q["data"] == "aGVsbG8=",
                "what the two programs say to each other goes through Telegram")
    r.their_engine("state connected")
    r.expect("CALL talking", "you hear each other")
    r.expect("CALL SOUND connected", "a short sound says so")
    r.on("button|Hang up", "the keyboard stays where it was", WITH_ALICE)
    r.key("alt+a")
    r.expect("ENGINE muted", "the microphone is off")
    r.expect("SAY Microphone off.", "said")
    r.their_engine("muted yes")
    r.expect("SAY The microphone of Alice Example is off.", "theirs too")
    r.key("alt+t")
    r.expect("SAY Call with Alice Example. ", "all about it")
    if "Your microphone is off. The microphone of Alice Example is off." not in r.lines()[r.seen - 1]:
        driver.fail("it does not say all: " + r.lines()[r.seen - 1])
    r.key("alt+a")
    r.expect("SAY Microphone on.", "on again")
    pause(r)
    r.tab_order(["button|Emoji to compare: koala, banana, house building, key|When Alice Example has the same four, ",
                 "button|Devices...|", "button|Say how it is|", "button|Write to them|",
                 "button|Go to the chats|The call goes on. Shortcut: Escape.", "button|Keys|", "button|Mute|",
                 "button|Camera on|Shortcut: Alt+V.", "button|Hang up|"])
    r.press_to("Tab", "button|Devices")
    r.key("space")
    r.choose("Microphone", "Headset", key="")
    r.expect("ENGINE microphone: headset", "another microphone, in the middle of the call")
    r.key("Escape")
    r.on("button|Call|", "Escape: the chats, with the keyboard where it was")
    r.key("alt+1")
    r.press_to("Tab", "button|Mute|Shortcut: Alt+A.", 30, "Tab comes to the row for the call")
    r.key("Right")
    r.expect("FOCUS button|Hang up|", "the arrows go from button to button there")
    r.key("Right")
    r.expect("FOCUS button|Go to the call|", "to its window")
    r.key("space")
    r.on("button|Devices", "which is in front again", WITH_ALICE)
    r.key("alt+n")
    r.expect("ENGINE stop", "Alt+N: the sound ends")
    r.expect("CALL SOUND ended", "with a short sound")
    r.requested("discardCall", lambda q: q["call_id"] == 1 and not q["is_disconnected"] and q["duration"] >= 1,
                "Telegram hears how long it was")
    r.expect("SAY The call took ", "said when the chats are in front again")
    r.on("list item|", "they have the keyboard: the row for the call, where it was, is gone")
    r.open_chat("Alice Example")
    r.key("ctrl+End")
    r.on("list item|You: Call, ", "a message about it is in the chat")
    r.press("Call them")
    r.requested("createCall", lambda q: len(r.asked("createCall")) == 2, "its button calls them again")
    r.on("button|Hang up", "the window of the next call", "Calling Alice Example")
    hang_up(r)
    r.on("button|Call them", "back in the chat")
    r.key("shift+Tab")
    r.choose("Call them")
    r.requested("createCall", lambda q: len(r.asked("createCall")) == 3, "so does its menu")
    hang_up(r)


def seeing(r):
    """Calls with a camera: yours is only on when you say so."""
    r.to_chat("Alice Example")
    comes(r, is_video=True)
    r.key("F2")
    r.expect("SAY Alice Example is calling you. It is a video call. Answer leaves your camera off.", "it is one")
    r.key("Return")
    connected(r)
    r.never("ENGINE camera on", 0.3)
    print("ok: Answer leaves the camera off")
    r.their_engine("their_camera yes", last_call(r))
    r.expect("SAY The camera of Alice Example is on.", "theirs is told")
    r.their_engine("picture", last_call(r))
    r.key("alt+v")
    r.expect("ENGINE camera on", "Alt+V: yours goes on")
    r.expect("SAY Camera on.", "said")
    r.key("F2")
    r.expect("SAY Call with Alice Example. ", "all about it")
    if "Your camera is on. The camera of Alice Example is on." not in r.lines()[r.seen - 1]:
        driver.fail("it does not say all: " + r.lines()[r.seen - 1])
    r.press_to("Tab", "button|Devices")
    r.key("space")
    r.choose("Camera", "Desk camera", key="")
    r.expect("ENGINE camera: Desk camera", "another one")
    r.their_engine("no_camera The camera does not work.", last_call(r))
    r.expect("SAY The camera does not work.", "one that breaks is told")
    r.press_to("Tab", "button|Camera on|", 12, "it can go on again")
    r.key("space")
    r.expect("ENGINE camera on", "by its button")
    r.key("Escape")
    r.key("alt+v")
    r.expect("ENGINE camera off", "Alt+V works in the chats too")
    r.expect("SAY Camera off.", "said")
    r.key("alt+n")
    r.expect("CALL over", "hangs up")
    comes(r, is_video=True)
    r.press_to("Tab", "button|Answer with camera", 12)
    r.key("space")
    connected(r)
    r.expect("SAY Your camera is on.", "said, when they can see you")
    hang_up(r)
    r.open_chat("Alice Example")
    r.key("alt+shift+v")
    r.requested("createCall", lambda q: q["user_id"] == ALICE and q["is_video"], "Alt+Shift+V: a video call")
    r.on("button|Hang up", "its window", "Calling Alice Example")
    hang_up(r)


def taking(r):
    """Somebody calls while you are in your chats."""
    r.to_chat("Alice Example")
    r.they("comes")
    r.expect("CALL Alice Example is calling you", "somebody calls")
    r.expect("CALL SOUND ring", "it rings")
    r.on("button|Answer|Shortcut: Alt+Y.", "Answer has the keyboard", "Alice Example is calling you")
    r.key("Return", "space", "a", "Return")
    r.never("CALL connecting", 0.3)
    print("ok: what you were just typing does not take the call")
    pause(r)
    r.tab_order(["button|Decline|", "button|Devices...|", "button|Stop the ringing|", "button|Keys|",
                 "button|Answer|"])
    r.key("Return")
    r.expect("CALL connecting", "after a pause, Enter does")
    r.requested("acceptCall", what="Telegram hears it")
    r.expect("ENGINE start outgoing=False", "the sound begins")
    r.on("button|Mute|", "the keyboard is on Mute", WITH_ALICE)
    r.key("Return")
    r.never("ENGINE muted", 0.4)
    print("ok: a second Enter, too fast, does not switch the microphone off")
    r.their_engine("state connected", last_call(r))
    r.expect("CALL talking", "you hear each other")
    r.their_engine("state trouble", last_call(r))
    r.expect("SAY The connection is gone. Trying to get it back.", "when nothing comes any more")
    r.their_engine("state connected", last_call(r))
    r.expect("SAY The connection is back.", "and when it does again")
    r.their_engine("sound The microphone does not work, so they can't hear you.", last_call(r))
    r.expect("SAY The microphone does not work", "what is wrong with the sound is said")
    r.they("ends", reason="HungUp", duration=125)
    r.expect("ENGINE stop", "they hang up")
    r.expect("SAY Alice Example hung up. The call took ", "said")
    r.on("list item|Alice Example", "the keyboard is where it was")
    r.never("SPEAK", 1)


def not_taking(r):
    r.to_chat("Alice Example")
    comes(r)
    r.key("alt+n")
    r.requested("discardCall", lambda q: q["duration"] == 0, "Alt+N: they hear that you don't take it")
    r.expect("CALL over", "and it is quiet")
    r.never("SAY", 0.8)
    comes(r)
    r.key("Escape")
    r.on("list item|Alice Example", "Escape puts the window away")
    r.never("CALL over", 0.3)
    print("ok: and the call is still there")
    r.press_to("Tab", "button|Answer|Shortcut: Alt+Y.", 30, "Tab comes to the row for it")
    r.key("Right")
    r.expect("FOCUS button|Decline|Shortcut: Alt+N.", "with the same buttons")
    r.key("Escape")
    r.expect("FOCUS ", "Escape goes from the row back to the window")
    r.key("alt+a")
    r.expect("SAY Answer it first. Alt+Y.", "there is nothing to mute yet")
    r.key("alt+y")
    connected(r)
    r.key("alt+y")
    r.expect("SAY You are in the call already.", "Alt+Y again")
    r.key("alt+a")
    r.expect("SAY Microphone off.", "the keys for a call work in the window with the chats")
    r.key("alt+n")
    r.expect("SAY The call took ", "Alt+N hangs up")
    r.key("alt+n")
    r.expect("SAY There is no call.", "and again: there is none")
    r.key("alt+a")
    r.expect("SAY There is no call.", "nothing to mute")
    r.key("alt+y")
    r.expect("SAY Nobody is calling.", "nothing to take")


def missing(r):
    """Calls that you miss, or that somebody takes elsewhere."""
    r.to_chat("Sona News,")
    r.they("comes", user_id=BOB)
    r.expect("CALL SOUND ring", "somebody calls")
    r.they("ends", reason="Missed")
    r.expect("CALL over", "and gives up")
    r.expect("SAY Missed call from Bob Example.", "said, though the chat is muted")
    for reason, words in (("Empty", "took"), ("Declined", "declined")):
        r.they("comes")
        r.expect("CALL SOUND ring", "somebody calls")
        r.they("ends", reason=reason)
        r.expect("SAY You %s the call on another device." % words, "you %s it elsewhere" % words)
    r.never("SAY", 1)
    # A second one while you are in a call.
    comes(r)
    r.key("Return")
    connected(r)
    r.they("comes", user_id=BOB)
    r.requested("discardCall", lambda q: q["call_id"] == last_call(r) + 1, "a second one hears that you are busy")
    r.expect("SAY Bob Example called you while you were in a call.", "and you hear of it")
    r.new(CLUB, 950, "Call me back please")
    r.job("sona-sounds play message-new-instant", "a new message only sounds while you talk")
    r.never("Call me back", 0.6)
    hang_up(r)
    r.expect("SAY The call took ", "you hang up")
    r.expect("SAY 1 new message on Telegram, in 1 chat.", "and hear that there is one")


def going_wrong(r):
    r.open_chat("Alice Example")
    for error, code, words in (
            ("USER_PRIVACY_RESTRICTED", 400, "Alice Example does not want to be called"),
            ("PARTICIPANT_VERSION_OUTDATED", 400, "The Telegram of Alice Example is too old for calls."),
            ("CALL_PROTOCOL_COMPAT_LAYER_INVALID", 400, "The Telegram of Alice Example has other calls than this one"),
            ("Too Many Requests: retry after 5", 429, "The call did not work. Telegram asks you to wait 5 seconds"),
            ("Call timeout expired", 4005000, "The Telegram of Alice Example can't be reached now.")):
        r.key("alt+shift+c")
        r.expect("CALL Calling Alice Example", "calls")
        r.they("wrong", message=error, code=code)
        r.expect("SAY " + words, "it does not work, in plain words")
    r.fail_next("createCall", "USER_PRIVACY_RESTRICTED")
    r.key("alt+shift+c")
    r.expect("SAY Alice Example does not want to be called", "also when Telegram says so at once")
    for reason, words, sound in (("Missed", "did not answer.", "ended"),
                                 ("Declined", "does not take the call now.", "busy")):
        r.key("alt+shift+c")
        r.they("rings")
        r.expect("CALL SOUND calling", "it rings there")
        r.they("ends", reason=reason)
        r.expect("CALL SOUND " + sound, "it ends")
        r.expect("SAY Alice Example " + words, "said why")
    r.key("alt+shift+c")
    r.they("rings")
    r.they("wrong", message="Call timeout expired", code=4005000)
    r.expect("SAY Alice Example did not answer.", "when it rang too long")
    r.key("alt+shift+c")
    r.they("rings")
    r.they("answers")
    r.expect("ENGINE start", "they take it")
    r.their_engine("state lost", number := max(q["call_id"] for q in r.asked("sendCallSignalingData")))
    r.requested("discardCall", lambda q: q["call_id"] == number and q["is_disconnected"], "there is no way to them")
    r.expect("SAY The call with Alice Example could not be connected.", "said")
    r.key("alt+shift+c")
    r.they("answers")
    r.expect("ENGINE start", "they take it")
    number = max(q["call_id"] for q in r.asked("sendCallSignalingData"))
    r.their_engine("state connected", number)
    r.their_engine("state lost", number)
    r.expect("SAY The connection to Alice Example was lost. The call took ", "lost in the middle")
    r.key("alt+shift+c")
    r.they("answers")
    r.expect("ENGINE start", "they take it")
    r.their_engine("state wrong", number := max(q["call_id"] for q in r.asked("sendCallSignalingData")))
    r.requested("discardCall", lambda q: q["call_id"] == number and q["is_disconnected"], "somebody is in between")
    r.expect("SAY The call was ended, so that nobody can listen: who answered was not the Telegram of Alice Example.",
             "said why")
    r.key("alt+shift+c")
    r.they("answers")
    r.expect("ENGINE start", "they take it")
    r.they("ends", reason="UpgradeToGroupCall")
    r.expect("SAY Alice Example made a group call of it.", "something that Sona Telegram does not have")
    r.open_chat("Sona News,")
    r.key("alt+shift+c")
    r.expect("SAY Only a person can be called, not a channel.", "nobody to call")
    r.key("ctrl+0")
    r.on("text|Message", "your own notes")
    r.key("alt+shift+c")
    r.expect("SAY These are your own notes.", "nor yourself")


def too_early(r):
    """What comes in another order than one would think."""
    r.open_chat("Alice Example")
    r.slow("createCall")
    r.key("alt+shift+c")
    r.expect("CALL Calling Alice Example", "you call")
    r.on("button|Hang up|", "the window of the call", "Calling Alice Example")
    hang_up(r)
    r.expect("CALL SOUND ended", "with a short sound")
    if r.asked("discardCall", lambda q: q["call_id"] == 0):
        driver.fail("a call without a number was ended")
    before = len(r.asked("discardCall"))
    r.slow("createCall", False)
    r.requested("discardCall", lambda q: len(r.asked("discardCall")) == before + 1,
                "you hung up before Telegram had the call: it hears that as soon as it has")
    r.never("CALL ", 0.5)
    r.key("alt+shift+c")
    r.they("rings")
    r.expect("CALL SOUND calling", "it rings there")
    r.their_engine("state connected", r.asked("discardCall")[-1]["call_id"] + 1)
    r.never("CALL talking", 0.4)
    r.they("answers")
    r.expect("ENGINE start", "they take it")
    r.expect("CALL talking", "what their program said too early is heard then")
    hang_up(r)


def run(r):
    r.open()
    driver.through(r, calling, seeing, taking, not_taking, missing, going_wrong, too_early)


if __name__ == "__main__":
    driver.main(run, __doc__)
