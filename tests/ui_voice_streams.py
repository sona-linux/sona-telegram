#!/usr/bin/env python3
"""Voice chats and live streams that Telegram sends as one stream: because
many listen, or because somebody sends with another program. The sound is a
stand-in (standin_engine.py); the real one has tests of its own
(test_voicestream.py). One of the window tests: ui_test.py runs them all.

    python3 tests/ui_voice_streams.py tests/standin_td.py [COMMAND]
"""

import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, ME, NEWS, TALK, USERS  # noqa: E402
from ui_voice import CLUB_VOICE, leaves, over  # noqa: E402

TALK_VOICE = "Voice chat of Sona News Chat"
SHOW = "The big show, live stream of Sona News"
PROGRAM = "Server and key for the program that sends..."
SERVER = "rtmps://dc9-1.rtmp.example/s/"


def key(n):
    return "%d:key%d" % (-NEWS, n)


def joined(r):
    return r.asked("joinVideoChat")


def many(r):
    """Many listen, and you are one of them; until you may speak."""
    r.voice("starts", TALK, people=[ALICE, BOB], mute_new_participants=True, as_stream=0)
    r.to_chat("Sona News Chat")
    r.key("alt+shift+c")
    r.expect("ROOM joined, a stream", "Telegram sends all voices as one stream")
    r.expect("ROOM stop", "so there is no microphone")
    r.expect("ROOM stream speaker= film=False", "the stream is heard")
    r.expect("SAY You are in. 3 people. You may only listen. Alt+A raises your hand.", "you are in")
    alice = int(re.search(r"(\d+) 1.0", r.expect("ROOM volume ", "how loud somebody is, as always")).group(1))
    r.on("button|Raise your hand|", "the keyboard is on the button for your hand", TALK_VOICE)
    r.room("speaks %d yes" % alice)
    r.requested("setGroupCallParticipantIsSpeaking", lambda q: q["audio_source"] == alice and q["is_speaking"],
                "who speaks is known here too")
    r.wait_for(lambda: speaks(r), "F2 says who speaks")
    r.room("speaks %d no" % alice)
    r.tab_to("list item|You, only listens")
    r.at("Alice Example, ")
    r.key("Left")
    r.expect("ROOM volume %d 0.9" % alice, "how loud somebody is, is yours to choose")
    r.expect("SAY 90 percent.", "said")
    r.key("alt+a")
    r.expect("SAY Your hand is up. An admin can let you speak.", "you want to speak")
    before = len(joined(r))
    r.voice("is", TALK, who=ME, mic="off", hand=False)
    r.expect("SAY You may speak now. Alt+A switches your microphone on.", "you may")
    r.expect("ROOM stop", "for that the stream ends")
    r.expect("ROOM start ", "and you get in the usual way")
    r.expect("ROOM joined", "there you are")
    r.never("SAY", 0.7)
    r.key("alt+a")
    r.expect("ROOM not muted", "your microphone is on")
    r.expect("SAY Microphone on.", "said")
    if len(joined(r)) != before + 1:
        driver.fail("it got in %d times more" % (len(joined(r)) - before))
    r.voice("is", TALK, who=ME, mic="not allowed")
    r.expect("ROOM muted", "an admin does not want that any more")
    r.expect("SAY An admin has switched your microphone off. Alt+A raises your hand.", "said")
    r.room("state lost")
    r.expect("SAY The connection is gone. Trying to get it back.", "the connection is gone")
    r.expect("ROOM joined, a stream", "getting in again")
    r.expect("ROOM stream ", "it comes as a stream again")
    r.expect("SAY The connection is back.", "said")
    r.voice("changes", TALK, need_rejoin=True)
    r.expect("ROOM stop", "Telegram wants that you get in again")
    r.expect("ROOM stream ", "the stream goes on")
    r.expect("SAY The connection is back.", "said")
    leaves(r)
    r.voice("ends", TALK)
    r.expect("SAY Sona News Chat: ", "it ends")


def speaks(r):
    r.key("F2")
    return "SAY Voice chat of Sona News Chat. 3 people. Alice Example speaks now. You may only listen." in r.lines()[-2:]


def speakers(r):
    """Who may speak has it the usual way, also where many listen."""
    r.voice("starts", people=[ALICE, BOB], as_stream=1)
    r.to_chat("Book Club")
    r.key("alt+shift+c")
    start = len(r.lines())
    r.expect("ROOM joined, a stream", "at first it is a stream")
    r.expect("ROOM start ", "but you may speak: you get in once more")
    r.expect("ROOM joined", "there you are")
    r.expect("SAY You are in. 3 people. Your microphone is off. Alt+A switches it on.", "said once")
    r.never("SAY", 0.7)
    if any(x.startswith("ROOM stream") for x in r.lines()[start:]):
        driver.fail("it played the stream in between")
    r.on("button|Unmute|", "the keyboard is on the button for your microphone", CLUB_VOICE)
    over(r)
    r.voice("starts", people=[ALICE], as_stream=9)
    r.key("alt+shift+c")
    r.expect("ROOM joined, a stream", "another one: a stream")
    r.expect("ROOM joined, a stream", "and once more, though you may speak")
    r.expect("ROOM stream ", "then it stays with that")
    r.expect("SAY You are in. 2 people. You only listen.", "said")
    r.never("ROOM st", 0.7)
    r.on("button|Say how it is|", "there is no button for a microphone", CLUB_VOICE)
    r.key("alt+a")
    r.expect("SAY You can only listen at the moment.", "Alt+A says why")
    leaves(r)
    r.voice("ends")


def film(r):
    """Somebody sends with another program."""
    r.voice("starts", NEWS, people=[ALICE, BOB], is_rtmp_stream=True, title="The big show")
    r.world_is("speakers", [NEWS], key=NEWS)
    r.to_chat("Sona News,")
    r.key("alt+shift+c")
    r.expect("ROOM stream speaker= film=True", "what it sends is heard")
    r.expect("SAY You are in. 3 people. You only listen.", "you are in, and nobody asked as whom")
    r.on("button|Say how it is|", "there is no button for a microphone", SHOW)
    time.sleep(0.8)
    stops = r.go_round()
    if any("Unmute" in x or "hand" in x or x.startswith("list") for x in stops):
        driver.fail("here nobody can speak, but Tab goes to: " + " / ".join(stops))
    r.key("alt+a")
    r.expect("SAY Nobody can speak here. Another program sends what you hear.", "Alt+A says why")
    r.room("sends no")
    r.expect("SAY Nothing is sent at the moment. It begins by itself.", "nothing comes")
    r.key("F2")
    r.expect("SAY %s. 3 people. Nothing is sent at the moment. It begins by itself. You only listen." % SHOW,
             "F2 says so too")
    r.room("sends yes")
    r.never("SAY", 0.7)
    r.key("F2")
    r.expect("SAY %s. 3 people. You only listen." % SHOW, "now something comes")
    r.room("sound Nothing on this computer can play the sound.")
    r.expect("SAY Nothing on this computer can play the sound.", "what is wrong with the sound is said")
    r.key("Escape")
    r.on("list item|Sona News, ", "Escape: the chats")
    stops = r.go_round()
    if not any(x.startswith("button|Leave|") for x in stops) or any("Unmute" in x for x in stops):
        driver.fail("the row for it at the top has other buttons: " + " / ".join(stops))
    r.key("alt+shift+c")
    r.on("button|", "its window again", SHOW)
    r.key("F10")
    r.choose(PROGRAM, key="")
    r.expect("FOCUS text|Server", "what the other program has to know")
    r.key("Escape")
    r.on("button|", "back in its window", SHOW)
    leaves(r)
    r.voice("ends", NEWS)


def program(r):
    """You start one that another program sends."""
    r.to_chat("Sona News,")
    r.key("alt+shift+c")
    r.expect("FOCUS text|Title", "you start one")
    r.type("The big show")
    r.key("Tab", "Tab")
    r.expect("FOCUS check box|Send with another program, like OBS|Everybody hears and sees", "with another program")
    r.key("space", "Return")
    r.expect("FOCUS text|Server", "what that has to know")
    r.key("Tab")
    r.expect("FOCUS button|Copy the server", "to copy it")
    r.key("space")
    r.expect("COPIED " + SERVER, "copied")
    r.expect("SAY Server copied.", "said")
    r.key("Tab")
    r.expect("FOCUS text|Stream key", "the key")
    r.key("Tab", "space")
    r.expect("COPIED " + key(1), "copied")
    r.tab_to("button|Make a new key")
    r.key("space")
    r.sure("Make a new key")
    r.expect("FOCUS text|Server", "another key")
    r.tab_to("button|Copy the stream key")
    r.key("space")
    r.expect("COPIED " + key(2), "the new one")
    if r.asked("createVideoChat"):
        driver.fail("it started too early")
    r.tab_to("button|Start")
    r.key("space")
    r.requested("createVideoChat", lambda q: q["is_rtmp_stream"] and q["title"] == "The big show" and not q["start_date"],
                "now it starts")
    r.expect("ROOM stream speaker= film=True", "you hear what is sent")
    r.on("button|Say how it is|", "in its window", SHOW)
    r.key("F10")
    r.choose("End the live stream for everybody...", key="")
    r.sure("End it")
    r.expect("SAY The live stream has ended.", "it ends")


def planned(r):
    """... or later."""
    r.to_chat("Sona Users")
    r.choose("Start a voice chat...")
    r.expect("FOCUS text|Title", "for later")
    r.key("Tab", "space", "Tab", "space", "Return")
    r.expect("FOCUS toggle button|Day: Today", "which day")
    r.tab_to("text|Time")
    r.key("Return")
    r.requested("createVideoChat", lambda q: q["is_rtmp_stream"] and q["start_date"] and q["chat_id"] == USERS,
                "planned, with another program")
    r.expect("SAY Planned for ", "said")
    r.key("alt+shift+c")
    r.choose(PROGRAM, key="")
    r.expect("FOCUS text|Server", "what the other program has to know")
    r.fail_next("getVideoChatRtmpUrl", "CHAT_ADMIN_REQUIRED")
    r.key("Escape")
    r.on("list item|Sona Users", "back")
    r.key("alt+shift+c")
    r.choose(PROGRAM, key="")
    r.expect("SAY ", "when Telegram does not say it, you hear why")


def run(r):
    r.open()
    driver.through(r, many, speakers, film, program, planned)


if __name__ == "__main__":
    driver.main(run, __doc__)
