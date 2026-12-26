#!/usr/bin/env python3
"""Around calls: every place from where you can call somebody, the page with
your calls so far, the settings for calls, and what Telegram asks after some
of them. The sound is a stand-in (standin_engine.py). One of the window
tests: ui_test.py runs them all.

    python3 tests/ui_call_pages.py tests/standin_td.py [COMMAND]
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CAROL  # noqa: E402
from ui_calls import comes, connected, hang_up  # noqa: E402


NAMES = {ALICE: "Alice Example", BOB: "Bob Example", CAROL: "Carol Sample"}


def calls_out(r, user_id, times):
    """You called this person, so many times by now."""
    r.requested("createCall", lambda q: q["user_id"] == user_id and len(r.asked("createCall")) == times, "calls them")
    r.on("button|Hang up|", "the window of the call", "Calling " + NAMES[user_id])
    hang_up(r)


def ended(r, user_id, reason, **more):
    """A call that is over."""
    r.they("comes", user_id=user_id)
    r.expect("CALL SOUND ring", "somebody calls")
    r.they("ends", reason=reason, **more)
    r.expect("CALL over", "and it is over")


def kept(r):
    with open(os.path.join(r.config, "settings.json"), encoding="utf-8") as f:
        return json.load(f)


def pick(r, name):
    """One of a box with choices."""
    r.key("space")
    r.press_to("Down", "menu item|" + name, 9)
    r.key("Return")
    r.expect("FOCUS toggle button|", "chosen: " + name)


def places(r):
    """Wherever there is a person, there is Call."""
    r.to_chat("Alice Example")
    r.choose("Call")
    calls_out(r, ALICE, 1)
    r.on("list item|Alice Example", "from its menu in the list of chats, and back there")
    for name, words in (("Book Club", "Only a person can be called, not a group."),
                        ("Quiz Bot", "You can't call a bot.")):
        r.to_chat(name)
        if "Call" in r.entries():
            driver.fail("the menu of %s has Call" % name)
        r.key("alt+shift+c")
        r.expect("SAY " + words, "nobody to call there")
    r.open_chat("Alice Example")
    r.key("ctrl+i")
    r.expect("PAGE info", "Chat info")
    r.tab_to("button|Open the chat")
    r.press("Call")
    calls_out(r, ALICE, 2)
    r.on("button|Call|Shortcut: Alt+Shift+C.", "a button there")
    r.choose("Contacts", key="F10")
    r.expect("FOCUS list item|", "your contacts")
    r.at("Carol Sample")
    r.press("Call")
    calls_out(r, CAROL, 3)
    r.on("button|Call", "a button there too")
    r.key("shift+Tab")
    r.choose("Call")
    calls_out(r, CAROL, 4)


def so_far(r):
    """The page with your calls."""
    for user_id, reason, more in ((BOB, "Missed", {}), (ALICE, "HungUp", {"duration": 125}), (ALICE, "Declined", {}),
                                  (BOB, "Missed", {})):
        ended(r, user_id, reason, **more)
    before = len(r.asked("createCall"))
    r.choose("Calls", key="F10")
    r.expect("TITLE Your calls", "the main menu: your calls")
    r.expect("FOCUS list item|Bob Example, missed call, ", "the last one first")
    r.key("Down")
    r.expect("FOCUS list item|Alice Example, call, declined, ", "the one before")
    r.key("Down")
    r.expect("FOCUS list item|Alice Example, call, 2 minutes 5 seconds, ", "with how long it was")
    r.key("Down")
    r.expect("FOCUS list item|Bob Example, missed call, ", "more of them come as you go down")
    r.key("End")
    r.expect("FOCUS list item|Bob Example, call, 1 minute 5 seconds, ", "down to the first of all")
    r.key("Return")
    calls_out(r, BOB, before + 1)
    r.on("list item|Bob Example, call, 1 minute", "Enter calls them")
    r.key("Home")
    r.press("Go to it in the chat")
    r.on("list item|Missed call. ", "to the message about it")
    r.key("Escape")
    r.choose("Calls", key="F10")
    r.expect("FOCUS list item|", "the page again")
    r.tab_to("check box|Only missed calls")
    r.key("space")
    r.requested("searchCallMessages", lambda q: q["only_missed"], "only the ones that you missed")
    r.on("check box|Only missed calls", "the page again, with those")
    r.press_to("shift+Tab", "list item|Bob Example, missed call, ")
    r.press("Delete")
    r.sure("Delete for both of us")
    r.requested("deleteMessages", lambda q: q["chat_id"] == BOB and q["revoke"], "one is deleted")
    for _ in range(2):      # one that you declined counts as missed too
        r.on("button|Delete...", "the keyboard stays there, for the next one")
        r.key("space")
        r.sure("Delete for me only")
        r.requested("deleteMessages", lambda q: not q["revoke"], "deleted")
    r.on("list box|Calls", "the last of them is gone")
    r.wait_for(lambda: "SAY You missed no calls." in r.lines()[-3:], "it says that there are none")
    r.tab_to("button|Call somebody...")
    r.key("space")
    r.expect("FOCUS list item|", "your contacts")
    r.type("carol")
    r.expect("SAY 1 found.", "typing finds one")
    r.key("Return")
    r.expect("FOCUS list item|Carol Sample", "Enter: to the one that was found")
    r.key("Return")
    calls_out(r, CAROL, before + 2)
    r.on("button|Call somebody...", "back on the page")
    r.tab_to("check box|Only missed calls", back=True)
    r.key("space")
    r.on("check box|Only missed calls", "all of them again")
    r.tab_to("button|Delete all calls...")
    r.key("space")
    r.sure("Delete for both sides")
    r.requested("deleteAllCallMessages", lambda q: q["revoke"], "all are deleted")
    r.expect("SAY Deleted.", "said")
    r.press_to("Tab", "list box|Calls", what="nothing is left, and Tab still comes to the list")
    r.wait_for(lambda: "SAY There are no calls yet." in r.lines()[-3:], "which says so")
    r.key("Escape")
    r.on("list item|", "Escape: back")


def its_settings(r):
    """The settings page."""
    r.settings_page("Calls")
    r.expect("FOCUS check box|Take calls on this computer", "whether this computer rings at all")
    r.key("space")
    r.requested("toggleSessionCanAcceptCalls", lambda q: q["session_id"] == "0" and not q["can_accept_calls"],
                "Telegram knows that")
    r.expect("SAY Calls ring only on your other devices.", "said")
    r.key("space")
    r.expect("SAY Calls ring on this computer.", "and here again")
    r.tab_to("button|Who can call me: everybody...")
    r.key("space")
    r.expect("TITLE Who can call me", "who may call you")
    r.expect("FOCUS toggle button|Who can call me: Everybody", "a choice")
    pick(r, "My contacts")
    r.requested("setUserPrivacySettingRules", lambda q: q["setting"]["@type"] == "userPrivacySettingAllowCalls",
                "Telegram knows that too")
    r.expect("SAY Saved.", "said")
    r.key("Escape")
    r.expect("FOCUS button|Who can call me: my contacts...", "the page has the new words")
    r.key("Tab")
    r.expect("FOCUS button|Direct connection in calls with: everybody...", "whether they may see your address")
    r.tab_to("check box|Ring when somebody calls")
    r.key("space")
    r.wait_for(lambda: kept(r)["ring"] is False, "without a sound")
    r.they("comes")
    r.on("button|Answer|", "somebody calls", "Alice Example is calling you")
    r.they("ends", reason="Declined")
    r.expect("CALL over", "and it is over")
    if any(x == "CALL SOUND ring" for x in r.lines()[-12:]):
        driver.fail("it rang")
    r.on("check box|Ring when somebody calls", "back on the page")
    r.key("space")
    r.wait_for(lambda: kept(r)["ring"] is True, "with a sound again")
    r.key("Tab")
    r.expect("FOCUS toggle button|Microphone for calls: The usual one", "a microphone for calls")
    pick(r, "Headset")
    r.wait_for(lambda: kept(r)["microphone"] == "headset", "another one")
    r.key("Tab")
    r.expect("FOCUS toggle button|Speaker for calls: The usual one", "a speaker")
    pick(r, "Speakers")
    r.wait_for(lambda: kept(r)["speaker"] == "speakers", "another one")
    r.key("Tab")
    r.expect("FOCUS toggle button|Camera for calls: The usual one", "a camera")
    r.key("Tab")
    r.expect("FOCUS check box|Take out echo and noise", "the last one")
    r.key("space")
    r.wait_for(lambda: kept(r)["clean_sound"] is False, "off")
    comes(r)
    r.key("Return")
    r.expect("ENGINE start outgoing=False key=256 servers=2 p2p=True settings={'network_standalone_reflectors': True} "
             "microphone=headset speaker=speakers clean=False", "a call has all of that")
    r.key("alt+n")
    r.expect("CALL over", "hangs up")


def how_was_it(r):
    """Telegram asks for it now and then."""
    r.to_chat("Alice Example")
    comes(r)
    r.key("Return")
    connected(r)
    pause = time.monotonic() + 1.2
    r.wait_for(lambda: time.monotonic() > pause, "you talk for a moment")
    r.they("ends", reason="HungUp", duration=1, need_rating=True)
    r.expect("CALL over", "they hang up")
    r.on("toggle button|The sound was: Very good", "a question about it", "How was the call with Alice Example?")
    pick(r, "Bad")
    r.key("Tab")
    r.expect("FOCUS text|What was wrong, if anything", "more about it")
    r.type("Echo")
    r.key("Return")
    r.requested("sendCallRating", lambda q: q["rating"] == 2 and q["comment"] == "Echo", "Telegram hears it")
    r.on("list item|Alice Example", "back")
    r.never("SAY Alice Example hung up", 1)
    print("ok: how it ended was in the window with the question, and is not said once more")


def run(r):
    r.open()
    driver.through(r, places, so_far, its_settings, how_was_it)


if __name__ == "__main__":
    driver.main(run, __doc__)
