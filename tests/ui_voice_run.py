#!/usr/bin/env python3
"""Voice chats in groups that you run, and live streams of your channel:
starting them, planning them, letting people speak, and ending them for
everybody. The sound is a stand-in (standin_engine.py). One of the window
tests: ui_test.py runs them all.

    python3 tests/ui_voice_run.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CAROL, ME, NEWS, TALK, USERS, chat_sender, user_id  # noqa: E402
from ui_voice import gets_in, leaves  # noqa: E402

USERS_VOICE = "Voice chat of Sona Users"


def starts(r, title="", name="Sona Users"):
    """You start one, from the list of chats."""
    r.to_chat(name)
    r.key("alt+shift+c")
    r.expect("FOCUS text|Title|", "a window asks for the title")
    r.type(title)
    r.key("Return")


def running(r):
    """A group with topics: it has a button on the page with the topics."""
    r.open_chat("Sona Users")
    r.tab_to("button|Start a voice chat...|Shortcut: Alt+Shift+C.")
    r.key("space")
    r.expect("FOCUS text|Title|Not needed. Without it, it is called like the group.", "its title, if you want one")
    r.tab_order(["check box|Plan it for later|"])
    r.key("shift+Tab")
    r.type("Reading evening")
    r.key("Return")
    r.requested("createVideoChat", lambda q: q["chat_id"] == USERS and q["title"] == "Reading evening"
                and not q["start_date"] and not q["is_rtmp_stream"], "you start one")
    gets_in(r, "Reading evening, voice chat of Sona Users", says="You are in. 1 person. Your microphone is off.")
    time.sleep(1.5)
    r.key("Escape")
    r.on("button|Go to the voice chat|", "Escape: the topics, and the button now leads to it")
    r.key("space")
    r.on("button|Unmute|", "like this", "Reading evening, voice chat of Sona Users")
    r.inject(*({"@type": "standinVoice", "what": "comes", "chat_id": USERS, "who": who, "mic": mic} for who, mic in (
        (ALICE, "on"), (BOB, "on"), (CAROL, "not allowed"))))
    r.expect("SAY Alice Example, Bob Example and Carol Sample came.", "people come")
    r.voice("is", USERS, who=CAROL, hand=True)
    r.expect("SAY Carol Sample wants to speak.", "one of them may not speak, and wants to")
    r.tab_to("list item|You, microphone off")
    r.key("Down")
    r.expect("FOCUS list item|Carol Sample, wants to speak, only listens", "they come first")
    names = r.entries()
    if names != ["Let them speak", "Lower their hand", "Volume", "Write to them", "Info",
                 "Remove them from the group..."]:
        driver.fail("the menu of somebody who only listens has: %s" % names)
    r.choose("Let them speak")
    r.requested("toggleGroupCallParticipantIsMuted", lambda q: q["participant_id"] == user_id(CAROL)
                and not q["is_muted"], "you let them speak")
    r.expect("SAY Carol Sample may speak now.", "said")
    r.voice("is", USERS, who=CAROL, hand=True)
    r.expect("SAY Carol Sample wants to speak.", "their hand is up again")
    r.choose("Lower their hand")
    r.expect("SAY Their hand is down.", "you lower it")
    r.press_to("Up", "list item|Alice Example, microphone on")
    r.choose("Mute for everybody")
    r.requested("toggleGroupCallParticipantIsMuted", lambda q: q["participant_id"] == user_id(ALICE) and q["is_muted"],
                "you mute somebody for everybody")
    r.expect("SAY Alice Example is muted.", "said")
    r.press_to("Down", "list item|Bob Example, microphone on")
    r.key("Left")
    r.requested("setGroupCallParticipantVolumeLevel", lambda q: q["volume_level"] == 9000, "quieter, for everybody")
    r.choose("Remove them from the group...")
    r.expect("FOCUS button|Cancel", "taking somebody out of the group is a question")
    r.key("Escape")
    r.key("alt+shift+c")
    r.on("list item|Bob Example", "back to the voice chat", "Reading evening, voice chat of Sona Users")
    r.choose("Write to them")
    r.on("list item|", "opens the chat with them")
    r.type("H")
    r.expect("FOCUS text|Message", "where you write to them")
    r.key("BackSpace")
    leaves(r)
    r.voice("ends", USERS)
    r.expect("SAY Sona Users: ", "it ends")


def options(r):
    """What you can switch, as its owner."""
    starts(r)
    gets_in(r, USERS_VOICE)
    time.sleep(1.5)
    r.voice("comes", USERS, who=ALICE)
    r.expect("SAY Alice Example came.", "somebody comes")
    r.key("F10")
    names = r.entries(key="")
    if names != ["Invite people...", "Copy its link", "Its title...", "Who comes may speak", "People may write here",
                 "Record it...", "End the voice chat for everybody...", "Say who comes and goes",
                 "Say what people write"]:
        driver.fail("the menu of the voice chat has: %s" % names)
    r.key("F10")
    r.choose("Its title...", key="")
    r.expect("FOCUS text|Title", "another title")
    r.type("Cooking")
    r.key("Return")
    r.requested("setVideoChatTitle", lambda q: q["title"] == "Cooking", "at Telegram")
    title = "Cooking, voice chat of Sona Users"
    r.on("button|", "the window is called like that", title)
    r.key("F10")
    r.choose("Who comes may speak", key="")
    r.expect("SAY Who comes only listens, until you let them speak.", "not everybody may speak")
    r.requested("toggleVideoChatMuteNewParticipants", lambda q: q["mute_new_participants"], "at Telegram")
    r.key("alt+m")
    r.choose("Copy a link to speak", key="")
    r.expect("COPIED https://t.me/sonausers?voicechat=speak1", "a link for those who may speak")
    r.key("F10")
    r.choose("Copy a link to listen", key="")
    r.expect("COPIED https://t.me/sonausers?voicechat", "and one for the others")
    r.key("F10")
    r.choose("Who comes may speak", key="")
    r.expect("SAY Who comes may speak.", "back")
    r.key("F10")
    r.choose("People may write here", key="")
    r.expect("SAY Nobody can write here now.", "no messages")
    r.key("F10")
    r.choose("People may write here", key="")
    r.expect("SAY People may write here.", "or messages")
    r.key("F10")
    r.choose("Record it...", key="")
    r.expect("FOCUS text|Name of the recording", "a recording has a name")
    r.type("Soup")
    r.key("Return")
    r.requested("startGroupCallRecording", lambda q: q["title"] == "Soup" and not q["record_video"], "it is recorded")
    r.expect(" It is recorded now.", "everybody hears that")
    r.key("F2")
    r.expect("SAY Cooking, voice chat of Sona Users. 2 people. It is recorded. Your microphone is off.", "and can ask")
    r.key("F10")
    r.choose("Stop the recording", key="")
    r.expect("SAY It is not recorded any more.", "until you stop it")
    r.key("F10")
    r.choose("Invite people...", key="")
    r.expect("FOCUS list item|Bob Example", "those of the group who are not there")
    r.key("space", "Down")
    r.expect("FOCUS list item|Carol Sample", "you can choose several")
    r.key("space")
    r.tab_to("button|Invite")
    r.key("space")
    r.requested("inviteVideoChatParticipants", lambda q: q["user_ids"] == [BOB, CAROL], "you invite them")
    r.expect("SAY Invited.", "said")
    r.key("F10")
    r.choose("Say who comes and goes", key="")
    r.voice("comes", USERS, who=BOB)
    r.never("SAY Bob", 2)
    r.key("F10")
    r.choose("Say what people write", key="")
    r.voice("says", USERS, who=BOB, text="Are you there?")
    r.never("SAY Bob", 0.6)
    r.key("alt+d", "shift+Tab")
    r.expect("FOCUS list item|Bob Example: Are you there? ", "it is in the list")
    r.key("F10")
    r.choose("End the voice chat for everybody...", key="")
    r.sure("End it")
    r.requested("endGroupCall", what="it ends for everybody")
    r.expect("SAY The voice chat has ended.", "said")
    r.settings_page("Calls")
    r.tab_to("check box|In voice chats, say who comes and goes")
    r.key("space")
    r.tab_to("check box|In voice chats, say what people write")
    r.key("space")
    r.key("Escape")


def planning(r):
    """For later."""
    r.to_chat("Sona Users")
    r.choose("Start a voice chat...")
    r.expect("FOCUS text|Title", "from the menu of the group")
    r.type("Quiz night")
    r.key("Tab")
    r.expect("FOCUS check box|Plan it for later|You choose the day and the time then", "for later")
    r.key("space", "Return")
    r.expect("FOCUS toggle button|Day: Today", "which day")
    r.key("space")
    r.press_to("Down", "menu item|Tomorrow", 9)
    r.key("Return")
    r.tab_to("text|Time")
    r.key("ctrl+a")
    r.type("7 pm")
    r.key("Return")
    q = r.requested("createVideoChat", lambda q: q["title"] == "Quiz night", "it is planned")
    if not 86400 / 2 < q["start_date"] - time.time() < 2 * 86400:
        driver.fail("planned for a strange time: %s" % q)
    r.expect("SAY Planned for tomorrow 7:00 PM.", "said")
    r.choose("Voice chat planned for tomorrow 7:00 PM, Quiz night", "Tell me when it starts")
    r.requested("toggleVideoChatEnabledStartNotification", lambda q: q["enabled_start_notification"],
                "you want to hear when it starts")
    r.expect("SAY You will be told when it starts.", "said")
    r.key("Return")
    r.expect("FOCUS list item|General", "the topics of the group")
    r.tab_to("button|Voice chat planned for tomorrow 7:00 PM, Quiz night|What you can do about it. Shortcut: ")
    r.key("space")
    names = r.entries(key="")
    if names != ["Tell me when it starts", "Copy its link", "Start it now", "Its title...", "Call it off..."]:
        driver.fail("the menu of a planned one has: %s" % names)
    r.key("space")
    r.choose("Its title...", key="")
    r.expect("FOCUS text|Title", "another title")
    r.type("Quiz")
    r.key("Return")
    r.expect("SAY Saved.", "at Telegram")
    r.key("space")
    r.choose("Copy its link", key="")
    r.expect("COPIED https://t.me/sonausers?voicechat", "its link")
    r.key("space")
    r.choose("Start it now", key="")
    r.requested("startScheduledVideoChat", what="it starts now")
    gets_in(r, "Quiz, voice chat of Sona Users")
    leaves(r)
    r.voice("ends", USERS)
    r.expect("SAY Sona Users: ", "it ends")
    r.key("alt+shift+c")
    r.expect("FOCUS text|Title", "one more")
    r.key("Tab", "space", "Return")
    r.expect("FOCUS toggle button|Day: Today", "which day")
    r.tab_to("text|Time")
    r.key("Return")
    r.expect("SAY Planned for 4:00 PM.", "today")
    r.key("alt+shift+c")
    r.choose("Call it off...", key="")
    r.sure("Call it off")
    r.expect("SAY It is called off.", "and called off")
    r.key("alt+shift+c")
    r.expect("FOCUS text|Title", "there is none any more")
    r.key("Escape")
    # One of a group where you are a member; its message is muted, it is said all the same.
    begins = int(time.time()) + 3600
    r.voice("starts", TALK, title="Talk", scheduled_start_date=begins, enabled_start_notification=True)
    r.open_chat("Sona News Chat")
    r.tab_to("button|Voice chat planned for %s, Talk|" % time.strftime("%-I:%M %p", time.localtime(begins)), back=True)
    r.key("space")
    names = r.entries(key="")
    if names != ["Tell me when it starts"]:
        driver.fail("the menu of a planned one of others has: %s" % names)
    r.inject({"@type": "updateChatNotificationSettings", "chat_id": TALK, "notification_settings": {
        "@type": "chatNotificationSettings", "use_default_mute_for": False, "mute_for": 2147483647}})
    r.voice("begins", TALK)
    r.expect("SAY The voice chat of Sona News Chat has begun.", "it starts, and you are told")


def stream(r):
    """In a channel it is called a live stream, and you can be there as the
    channel."""
    r.world_is("speakers", [NEWS], key=NEWS)
    r.open_chat("Sona News,")
    r.key("alt+5")
    r.tab_to("button|Start a live stream|Start a live stream. Shortcut: Alt+Shift+C.")
    r.key("space")
    r.expect("FOCUS text|Title|Not needed. Without it, it is called like the channel.", "a channel has live streams")
    r.key("Return")
    r.expect("FOCUS list item|Yourself", "as whom do you want to be there?")
    r.key("Down")
    r.expect("FOCUS list item|Sona News, channel", "as yourself, or as the channel")
    r.key("Return")
    r.requested("setVideoChatDefaultParticipant", lambda q: q["default_participant_id"] == chat_sender(NEWS),
                "Telegram keeps that")
    r.requested("joinVideoChat", lambda q: q["participant_id"] == chat_sender(NEWS), "the channel is there")
    gets_in(r, "Live stream of Sona News")
    r.tab_to("list item|You, as Sona News, microphone off")
    r.choose("Be here as somebody else...", key="Return")
    r.expect("FOCUS list item|Yourself", "you can change that")
    r.key("Return")
    r.requested("joinVideoChat", lambda q: q["participant_id"] == user_id(ME), "and are there as yourself")
    r.expect("SAY You are here as yourself now.", "said")
    r.expect("ROOM joined", "after getting in anew")
    r.key("F10")
    r.choose("End the live stream for everybody...", key="")
    r.sure("End it")
    r.expect("SAY The live stream has ended.", "it ends")
    r.key("ctrl+End")
    r.expect("ended the live stream", "its message is in the channel")


def run(r):
    r.open()
    driver.through(r, running, options, planning, stream)


if __name__ == "__main__":
    driver.main(run, __doc__)
