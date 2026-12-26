#!/usr/bin/env python3
"""Voice chats of groups: getting in, who is there, your microphone, what
people write, and what goes wrong. The sound is a stand-in
(standin_engine.py); the real one has tests of its own. One of the window
tests: ui_test.py runs them all.

    python3 tests/ui_voice.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CAROL, user_id  # noqa: E402

CLUB_VOICE = "Voice chat of Book Club"
MINE = 4000000001 - (1 << 32)       # the number of your sound, as Telegram writes it


def gets_in(r, title=CLUB_VOICE, mute="Unmute", says="You are in."):
    """You are on the way in, and then there."""
    r.expect("VOICE joins " + title, "on the way in")
    r.expect("ROOM start", "the sound begins")
    r.expect("SAY " + says, "you are in")
    r.on("button|" + mute + "|", "the keyboard is on the button for your microphone", title)
    time.sleep(0.8)         # Enter and Space do nothing there for a moment


def leaves(r):
    r.key("alt+n")
    r.expect("ROOM stop", "Alt+N: the sound ends")
    r.expect("SAY You left the ", "you hear that you left")


def in_the_club(r):
    """In a new voice chat of Book Club, with Alice and Bob."""
    r.voice("starts", people=[ALICE, BOB])
    r.to_chat("Book Club")
    r.key("alt+shift+c")
    gets_in(r)


def over(r):
    """You leave, and it ends."""
    leaves(r)
    r.voice("ends")
    r.expect("ended the voice chat", "and it ends")


def listening(r):
    """Where you are one of the members."""
    r.to_chat("Book Club")
    r.voice("starts", people=[ALICE, BOB])
    r.voice("is", who=ALICE, mic="on")
    r.expect("SAY Book Club: Alice Example started a voice chat", "somebody starts a voice chat")
    r.key("Down", "Up")
    r.expect("voice chat now", "the row of the group says so")
    r.key("Return")
    r.on("list item|", "opens the group")
    r.tab_to("button|Join the voice chat, 2 people|Shortcut: Alt+Shift+C.", back=True)
    r.key("space")
    q = r.requested("joinVideoChat", what="its button above the messages takes you in")
    how = q["join_parameters"]
    if how["audio_source_id"] != MINE or not how["is_muted"] or how["is_my_video_enabled"] or (
            q["participant_id"] != user_id(1)):
        driver.fail("joined in a wrong way: %s" % q)
    r.expect("ROOM start microphone= speaker= clean=True", "the sound begins")
    r.expect("ROOM muted", "with your microphone off")
    r.expect("ROOM joined", "it hears what Telegram answered")
    r.expect("CALL SOUND connected", "a short sound says that you are there")
    r.expect("SAY You are in. 3 people. Your microphone is off. Alt+A switches it on.", "and words say more")
    r.on("button|Unmute|Your microphone is off. Shortcut: Alt+A.", "the window of the voice chat", CLUB_VOICE)
    time.sleep(0.8)
    r.tab_order(["button|Leave|Shortcut: Alt+N.", "button|Say how it is|", "list item|You, microphone off",
                 "button|Quieter|Shortcut: Left arrow.", "text|Message to everybody here", "button|Send|",
                 "button|Microphone and speaker...|", "button|Voice chat options|", "button|Go to the chats|",
                 "button|Keys|", "button|Unmute|"])
    r.tab_to("list item|You, microphone off")
    r.key("Down")
    r.expect("FOCUS list item|Alice Example, microphone on", "who can speak comes first")
    r.key("Down")
    r.expect("FOCUS list item|Bob Example, microphone off", "the others after them")
    r.key("alt+a")
    r.expect("ROOM not muted", "Alt+A: your microphone is on")
    r.requested("toggleGroupCallParticipantIsMuted", lambda q: not q["is_muted"] and q["participant_id"] == user_id(1),
                "the others see it")
    r.expect("SAY Microphone on.", "said")
    r.key("shift+Tab", "shift+Tab", "shift+Tab")
    r.on("button|Mute|Your microphone is on.", "the button says it too", CLUB_VOICE)
    r.room("speaks 2001 yes")
    r.requested("setGroupCallParticipantIsSpeaking", lambda q: q["audio_source"] == 2001 and q["is_speaking"],
                "Alice speaks")
    r.room("speaks 0 yes")
    r.requested("setGroupCallParticipantIsSpeaking", lambda q: q["audio_source"] == 0 and q["is_speaking"],
                "and so do you")
    time.sleep(0.3)
    r.key("F2")
    r.expect("SAY Voice chat of Book Club. 3 people. You and Alice Example speak now. Your microphone is on.",
             "F2: how it is")
    r.room("speaks 0 no")
    time.sleep(0.4)
    r.key("alt+t")
    r.expect("SAY Voice chat of Book Club. 3 people. Alice Example speaks now. Your microphone is on.",
             "Alt+T too")
    r.tab_to("list item|")
    r.press_to("Up", "list item|Alice Example, speaks now, microphone on")
    seen = len(r.lines())
    for on in ("no", "yes", "no"):
        r.room("speaks 2001 " + on)
        time.sleep(0.25)
    if [x for x in r.lines()[seen:] if x.startswith(("FOCUS", "SAY"))]:
        driver.fail("something is said while somebody speaks: %s" % r.lines()[seen:])
    print("ok: nothing is said while somebody speaks, also when you are on them")
    r.key("Left")
    r.requested("setGroupCallParticipantVolumeLevel", lambda q: q["volume_level"] == 9000
                and q["participant_id"] == user_id(ALICE), "Left arrow: quieter, for you")
    r.expect("ROOM volume 2001 0.9", "the sound does it")
    r.expect("SAY 90 percent.", "said")
    r.key("Right", "Right")
    r.expect("SAY 110 percent.", "Right arrow: louder")
    r.choose("Volume", "50 percent", key="Return")
    r.expect("SAY 50 percent.", "Enter opens the menu, with more steps")
    r.choose("Mute for me")
    r.expect("ROOM volume 2001 0.0", "not to be heard at all")
    r.expect("SAY You don't hear Alice Example any more.", "said")
    r.key("Left")
    r.expect("SAY Alice Example is muted for you.", "then there is nothing quieter")
    r.choose("Hear them again")
    r.expect("ROOM volume 2001 0.5", "as loud as before")
    r.press_to("Up", "list item|You, microphone on")
    r.key("Left")
    r.expect("SAY That is you.", "you don't hear yourself")
    r.voice("comes", who=CAROL)
    r.expect("SAY Carol Sample came.", "one more comes")
    r.voice("leaves", who=CAROL)
    r.expect("SAY Carol Sample left.", "and leaves")
    r.voice("comes", who=CAROL)
    time.sleep(0.2)
    r.voice("leaves", who=CAROL)
    r.never("SAY", 1.8)
    r.voice("comes", who=CAROL, hand=True)
    r.expect("SAY Carol Sample came.", "somebody whose hand is up")
    r.press_to("Down", "list item|Carol Sample, wants to speak, microphone off")
    r.key("Escape")
    r.on("list item|", "Escape: the chats")
    if any("Join the voice chat" in stop for stop in r.go_round()):
        driver.fail("there is still a button to join it")
    r.tab_to("button|Mute|Shortcut: Alt+A.")
    r.key("Right")
    r.expect("FOCUS button|Leave|Shortcut: Alt+N.", "the row at the top has the buttons for it")
    r.key("Right")
    r.expect("FOCUS button|Go to the voice chat|", "and the way back")
    r.key("space")
    r.on("list item|Carol Sample", "with the keyboard where it was", CLUB_VOICE)
    r.key("Escape")
    r.on("button|Go to the voice chat|", "back in the chats")
    r.key("alt+a")
    r.expect("SAY Microphone off.", "its keys work here too")
    over(r)


def writing(r):
    """What people write there."""
    in_the_club(r)
    r.voice("says", who=ALICE, text="Hello all")
    r.expect("SAY Alice Example: Hello all", "somebody writes something: it is said")
    r.key("alt+d")
    r.expect("FOCUS text|Message to everybody here", "Alt+D: the box for a message")
    r.key("Return")
    r.expect("SAY Type something first.", "an empty one does not go out")
    r.type("Good evening")
    r.key("Return")
    r.requested("sendGroupCallMessage", lambda q: q["text"]["text"] == "Good evening", "Enter sends it")
    r.expect("SAY Sent.", "said")
    r.key("shift+Tab")
    r.expect("FOCUS list item|You: Good evening. ", "a list with what was written, at the newest")
    r.key("Up")
    r.expect("FOCUS list item|Alice Example: Hello all. ", "the ones before it")
    r.type("x")
    r.expect("FOCUS text|Message to everybody here", "what you type in the list goes into the box")
    r.key("BackSpace")
    r.fail_next("a message there", "Too Many Requests: retry after 3", 429)
    r.type("Again")
    r.key("Return")
    r.expect("SAY Your message was not sent. Telegram asks you to wait 3 seconds", "one that did not go out")
    r.key("shift+Tab", "End")
    r.expect("FOCUS list item|You: Good evening. ", "is not in the list")
    r.key("alt+d")
    r.expect("FOCUS text|", "Alt+D: the box")
    r.key("alt+d")
    r.expect("FOCUS list item|You, microphone off", "and again: the people")
    r.voice("changes", can_send_messages=False, are_messages_allowed=False)
    time.sleep(0.4)
    r.key("alt+d")
    r.expect("SAY Nobody can write here now.", "when an admin does not want messages")
    over(r)


def hand(r):
    """Where not everybody may speak."""
    before = len(r.asked("toggleGroupCallParticipantIsMuted"))
    r.voice("starts", mute_new_participants=True, people=[ALICE, BOB])
    r.to_chat("Book Club")
    r.key("alt+shift+c")
    r.expect("SAY You are in. 3 people. You may only listen. Alt+A raises your hand.", "you may only listen")
    r.on("button|Raise your hand|You may only listen. Shortcut: Alt+A.", "the button for that", CLUB_VOICE)
    r.key("alt+a")
    r.requested("toggleGroupCallParticipantIsHandRaised", lambda q: q["is_hand_raised"], "raises your hand")
    r.expect("SAY Your hand is up. An admin can let you speak.", "said")
    r.key("F2")
    r.expect("SAY Voice chat of Book Club. 3 people. You only listen, and your hand is up.", "how it is")
    r.key("alt+a")
    r.expect("SAY Your hand is down.", "down again")
    if len(r.asked("toggleGroupCallParticipantIsMuted")) != before:
        driver.fail("the microphone went on")
    r.voice("is", who=1, mic="off")
    r.expect("SAY You may speak now. Alt+A switches your microphone on.", "an admin lets you speak")
    r.key("alt+a")
    r.expect("ROOM not muted", "so you do")
    r.expect("SAY Microphone on.", "said")
    r.voice("is", who=1, mic="off")
    r.expect("ROOM muted", "an admin switches your microphone off")
    r.expect("SAY An admin has switched your microphone off. Alt+A switches it on.", "you can go on")
    r.key("alt+a")
    r.expect("SAY Microphone on.", "and do")
    r.voice("is", who=1, mic="not allowed")
    r.expect("ROOM muted", "an admin does not let you speak any more")
    r.expect("SAY An admin has switched your microphone off. Alt+A raises your hand.", "said")
    r.key("ctrl+w")
    r.requested("leaveGroupCall", what="Control+W: you leave")
    r.expect("SAY You left the voice chat.", "said")
    r.voice("ends")
    r.expect("ended the voice chat, 1 minute 5 seconds", "it ends without you")


def run(r):
    r.open()
    driver.through(r, listening, writing, hand)


if __name__ == "__main__":
    driver.main(run, __doc__)
