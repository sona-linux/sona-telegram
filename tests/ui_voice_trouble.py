#!/usr/bin/env python3
"""Voice chats when something is in the way: the connection goes, Telegram
does not let you in, you are thrown out, somebody calls you meanwhile, or
you want to be in another one; the links to them, and the message that tells
of one; and one with many people. The sound is a stand-in
(standin_engine.py). One of the window tests: ui_test.py runs them all.

    python3 tests/ui_voice_trouble.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOB, CAROL, NEWS, TALK  # noqa: E402
from ui_calls import comes, connected, pause  # noqa: E402
from ui_voice import CLUB_VOICE, gets_in, in_the_club, leaves, over  # noqa: E402

TALK_VOICE = "Voice chat of Sona News Chat"
GONE = "The connection is gone. Trying to get it back."


def joined(r):
    return r.asked("joinVideoChat")


def connection(r):
    """When it goes, the program looks for it again."""
    in_the_club(r)
    r.key("alt+a")
    r.expect("SAY Microphone on.", "your microphone is on")
    r.room("state trouble")
    r.expect("SAY " + GONE, "nothing comes any more")
    r.key("F2")
    r.expect("SAY Voice chat of Book Club. %s Your microphone is on." % GONE, "F2 says that too")
    r.room("state connected")
    r.expect("SAY The connection is back.", "it comes back by itself")
    before = len(joined(r))
    r.room("state lost")
    r.expect("ROOM stop", "it does not come back")
    r.expect("SAY " + GONE, "said")
    r.expect("ROOM start", "the sound begins anew")
    r.expect("ROOM not muted", "with your microphone as it was")
    r.requested("joinVideoChat", lambda q: len(joined(r)) == before + 1 and not q["join_parameters"]["is_muted"],
                "Telegram lets you in once more")
    r.expect("SAY The connection is back.", "said")
    r.room("silence")
    time.sleep(0.2)
    r.voice("changes", is_joined=False, need_rejoin=True)
    r.expect("SAY " + GONE, "Telegram itself wants you to come in once more")
    r.expect("ROOM joined", "so you do")
    r.key("alt+a")
    r.expect("ROOM muted", "your microphone can be switched off all the time")
    r.expect("SAY Microphone off.", "said")
    r.room("state connected")
    r.expect("SAY The connection is back.", "and it is back")
    r.never("SAY", 0.5)
    r.room("sound The microphone is gone.")
    r.expect("SAY The microphone is gone.", "what is wrong with the sound is said")
    over(r)


def refused(r):
    """When Telegram does not let you in."""
    r.voice("starts", people=[ALICE])
    r.to_chat("Book Club")
    for code, message, words in (
            (403, "GROUPCALL_FORBIDDEN", "The voice chat has ended."),
            (400, "Video chat is finished", "The voice chat has ended."),
            (403, "GROUPCALL_ANONYMOUS_FORBIDDEN", "You are an unknown admin here, so you can only speak as the group."),
            (400, "CHANNEL_PRIVATE", "You can't get into the voice chat. ")):
        r.fail_next("joinVideoChat", message, code)
        r.key("alt+shift+c")
        r.expect("ROOM start", "you want to get in")
        r.expect("ROOM stop", "Telegram answers " + message)
        r.expect("SAY " + words, "and you hear why not")
        r.on("list item|Book Club", "back at the chat")
    for words, said in (("wrong", "The voice chat was ended, so that nobody else can listen: who answered was not "
                                  "Telegram."),
                        ("stream", "So many people listen here that Telegram sends all voices as one stream. Sona "
                                   "Telegram can't play that yet.")):
        r.room("silence")
        r.key("alt+shift+c")
        r.expect("ROOM joined", "you are nearly in")
        r.key("alt+a")
        r.expect("SAY Wait a moment, you are not in yet.", "and may not speak yet")
        r.key("F2")
        r.expect("SAY Voice chat of Book Club. Getting in. Your microphone is off.", "F2 says how far it is")
        r.room("state " + words)
        r.requested("leaveGroupCall", lambda q: q["group_call_id"] == joined(r)[-1]["group_call_id"], "you leave")
        r.expect("SAY " + said, "and hear why")
        r.on("list item|Book Club", "back at the chat")
    r.room("silence")
    r.key("alt+shift+c")
    r.expect("ROOM joined", "nearly in")
    r.key("alt+n")
    r.expect("SAY You left the voice chat.", "and you don't want to any more")
    r.room("broken")
    r.key("alt+shift+c")
    r.expect("SAY The sound of the voice chat could not start: no such thing.", "a computer where the sound is broken")
    r.on("list item|Book Club", "back at the chat")
    r.room("")
    r.fail_next("joinVideoChat", "GROUPCALL_SSRC_DUPLICATE_MUCH")
    before = len(joined(r))
    r.key("alt+shift+c")
    gets_in(r)
    if len(joined(r)) != before + 2:
        driver.fail("it did not try again with another number, but asked %d times" % (len(joined(r)) - before))
    r.voice("changes", is_joined=False)
    r.expect("SAY You are not in the voice chat any more.", "you are thrown out")
    r.on("list item|Book Club", "back at the chat")
    r.key("alt+shift+c")
    gets_in(r)
    r.voice("ends")
    r.expect("ROOM stop", "somebody ends it for everybody")
    r.expect("SAY The voice chat has ended.", "said")
    r.voice("starts", NEWS, is_rtmp_stream=True, people=[ALICE])
    r.to_chat("Sona News,")
    r.key("alt+shift+c")
    r.expect("SAY This live stream is sent by another program, mostly with a picture. Sona Telegram can't play that "
             "yet.", "a live stream of another kind")
    r.voice("ends", NEWS)
    r.expect("SAY Sona News: ", "that ends too")


def with_calls(r):
    """Somebody calls you, or you call somebody."""
    in_the_club(r)
    r.they("comes")
    r.on("button|Answer|Then you leave the voice chat. Shortcut: Alt+Y.", "somebody calls",
         "Alice Example is calling you")
    pause(r)
    r.key("alt+n")
    r.expect("CALL over", "you decline")
    r.on("button|Unmute|", "and are still in the voice chat", CLUB_VOICE)
    if r.asked("leaveGroupCall", lambda q: q["group_call_id"] == joined(r)[-1]["group_call_id"]):
        driver.fail("the call that you declined took you out of the voice chat")
    comes(r)
    r.key("Return")
    r.requested("leaveGroupCall", lambda q: q["group_call_id"] == joined(r)[-1]["group_call_id"],
                "you take a call: you leave the voice chat")
    r.expect("ROOM stop", "its sound ends")
    connected(r)
    r.key("Escape")
    r.on("list item|Book Club", "in the chats")
    r.key("alt+shift+c")
    r.on("button|", "in a call, that key leads to its window", "Call with Alice Example")
    pause(r)
    r.key("Escape")
    r.on("list item|Book Club", "in the chats")
    r.key("Return")
    r.on("list item|", "the group")
    r.tab_to("button|Join the voice chat, 2 people|", back=True)
    r.key("space")
    r.expect("SAY You are in a call. Hang up first.", "you can't be in both")
    r.key("alt+n")
    r.expect("CALL over", "you hang up")
    r.to_chat("Book Club")
    r.key("alt+shift+c")
    gets_in(r)
    r.key("Escape")
    r.on("list item|Book Club", "in the chats")
    r.to_chat("Alice Example")
    before = len(r.asked("createCall"))
    r.key("alt+shift+c")
    r.expect("FOCUS button|Cancel", "calling somebody from there is a question")
    r.key("Escape")
    r.on("list item|Alice Example", "you don't")
    r.key("alt+a")
    r.expect("SAY Microphone on.", "and are still in it")
    if len(r.asked("createCall")) != before:
        driver.fail("it called all the same")
    r.key("alt+shift+c")
    r.sure("Leave it, and call")
    r.expect("ROOM stop", "you leave the voice chat")
    r.requested("createCall", lambda q: q["user_id"] == ALICE, "and call")
    r.on("button|Hang up|", "the window of the call", "Calling Alice Example")
    r.key("alt+n")
    r.expect("CALL over", "you hang up")
    r.voice("ends")
    r.expect("SAY Alice Example ended the voice chat", "the voice chat ends")


def another(r):
    """One at a time."""
    r.voice("starts", TALK, people=[BOB])
    in_the_club(r)
    r.key("Escape")
    r.on("list item|Book Club", "in the chats")
    r.to_chat("Sona News Chat")
    r.key("alt+shift+c")
    r.expect("FOCUS button|Cancel", "another one is a question")
    r.key("Escape")
    r.on("list item|Sona News Chat", "you stay")
    r.key("alt+shift+c")
    r.sure("Leave it, and join this one")
    r.requested("leaveGroupCall", what="you leave the first")
    r.expect("ROOM stop", "its sound ends")
    gets_in(r, TALK_VOICE)
    r.key("Escape")
    r.to_chat("Book Club")
    r.key("Return")
    r.on("list item|", "the group with the first one")
    r.tab_to("button|Join the voice chat, 2 people|", back=True)
    r.to_chat("Sona News Chat")
    r.key("alt+shift+c")
    r.on("button|Unmute|", "the key leads to the one that you are in", TALK_VOICE)
    leaves(r)
    r.voice("ends", TALK)
    r.expect("SAY Sona News Chat: ", "it ends")
    r.voice("ends")
    r.expect("SAY Alice Example ended the voice chat", "and so does the other one, in the chat that is open")


def links(r):
    """A link to a voice chat; one of them lets you speak."""
    r.inject({"@type": "updateSupergroup", "supergroup": dict(
        world.supergroups()[201], usernames=world.usernames("sonatalk"))})
    r.voice("starts", TALK, people=[ALICE], mute_new_participants=True)
    r.expect("SAY Sona News Chat: Alice Example started a voice chat", "one that has a name, for links")
    r.follow("https://t.me/sonatalk?voicechat")
    r.requested("joinVideoChat", lambda q: not q["invite_hash"], "a link takes you in")
    r.expect("SAY You are in. 2 people. You may only listen.", "to listen")
    r.on("button|Raise your hand|", "the window of the voice chat", TALK_VOICE)
    leaves(r)
    r.follow("tg://resolve?domain=sonatalk&voicechat=speak1")
    r.requested("joinVideoChat", lambda q: q["invite_hash"] == "speak1", "another one")
    gets_in(r, TALK_VOICE, says="You are in. 2 people. Your microphone is off.")
    leaves(r)
    r.voice("ends", TALK)
    r.expect("SAY Alice Example ended the voice chat", "it ends")
    r.follow("https://t.me/sonatalk?videochat")
    r.expect("SAY There is no voice chat in Sona News Chat now.", "a link that is too old")
    r.voice("starts", NEWS, people=[BOB])
    r.follow("https://t.me/sonanews?livestream")
    gets_in(r, "Live stream of Sona News")
    leaves(r)
    r.voice("ends", NEWS)
    r.expect("ended the live stream", "it ends")


def message(r):
    """The message that somebody has started one leads there."""
    r.open_chat("Book Club")
    r.voice("starts", people=[ALICE])
    r.expect("SAY Alice Example started a voice chat", "somebody starts one")
    r.key("ctrl+End")
    r.on("list item|Alice Example started a voice chat", "at its message")
    if "Join the voice chat, 1 person" not in r.entries():
        driver.fail("its menu does not lead into the voice chat")
    r.press("Join the voice chat, 1 person")
    gets_in(r)
    r.key("Escape")
    r.on("button|Go to the voice chat|", "now its button leads to the window")
    r.key("space")
    r.on("button|Unmute|", "like this", CLUB_VOICE)
    leaves(r)
    r.voice("ends")
    r.expect("SAY Alice Example ended the voice chat", "it ends")
    r.key("ctrl+End")
    r.press_to("Up", "started a voice chat", 4)
    if [e for e in r.entries() if "voice chat" in e]:
        driver.fail("the message still leads into it")
    print("ok: then the message has nothing any more")


def many(r):
    """A large one: a search box, and people are asked for as you go down."""
    r.world_is("first_people", 40)
    r.voice("starts", TALK, people=[ALICE, BOB] + [1000 + n for n in range(1, 61)])
    r.to_chat("Sona News Chat")
    r.key("alt+shift+c")
    gets_in(r, TALK_VOICE, says="You are in. 63 people. Your microphone is off.")
    r.tab_to("text|Search people")
    r.type("bob")
    r.expect("SAY 1 found.", "a search box, for many")
    r.key("Down")
    r.expect("FOCUS list item|Bob Example, microphone off", "Down leads to who was found")
    r.key("shift+Tab")
    r.expect("FOCUS text|Search people", "back")
    r.key("ctrl+a", "BackSpace", "Down")
    r.expect("FOCUS list item|Bob Example", "all of them again")
    r.voice("comes", TALK, who=CAROL)
    r.never("SAY Carol", 2)
    print("ok: with so many, it is not said who comes")
    if r.asked("loadGroupCallParticipants"):
        driver.fail("all people were asked for at once")
    r.key("End")
    r.requested("loadGroupCallParticipants", what="near the end of the list, the next ones are asked for")
    time.sleep(0.5)
    r.key("End")
    r.expect("FOCUS list item|Carol Sample", "and are there")
    leaves(r)
    r.voice("ends", TALK)
    r.expect("SAY Sona News Chat: ", "it ends")


def run(r):
    r.open()
    driver.through(r, connection, refused, with_calls, another, links, message, many)


if __name__ == "__main__":
    driver.main(run, __doc__)
