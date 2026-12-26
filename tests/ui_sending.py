#!/usr/bin/env python3
"""More ways to write and to send: suggestions with the arrow keys, every
style, music, videos and GIFs, photos and voice messages that go away,
checklists, places with a name, polls that are not right yet, the menus of
the buttons, and what does not go out. One of the window tests:
ui_test.py runs them all.

    python3 tests/ui_sending.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CLUB  # noqa: E402
from ui_writing import kinds_of, make_files, text_of  # noqa: E402


def sent(r, kind, check=lambda c: True, what=None):
    """The content of this kind that was sent."""
    return r.requested("sendMessage", lambda q: q["input_message_content"]["@type"] == kind and check(
        q["input_message_content"]), what or kind)


def stepping(r):
    """Up and Down go through the suggestions, Enter takes one."""
    r.open_chat("Book Club")
    r.key("alt+d")
    r.type("Thanks @")
    r.expect("SAY Alice Example, @alice_example, 1 of 2. Tab takes it.", "an at sign alone: everybody in the group")
    r.key("Down")
    r.expect("SAY Bob Example, 2 of 2", "Down: the next one")
    r.key("Down")
    r.expect("SAY Alice Example, @alice_example, 1 of 2", "Down again: round to the first")
    r.key("Up")
    r.expect("SAY Bob Example, 2 of 2", "Up: back")
    r.key("Return")
    r.expect("SAY Bob Example", "Enter takes it, and sends nothing yet")
    r.type("for all")
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) == "Thanks Bob Example for all" and (
        "textEntityTypeMentionName", 7, 11) in kinds_of(q), "somebody without a username is linked by their name")


def styles(r):
    """Every style by its key, off again, and by the menu."""
    r.to_box()
    for key, words in (("ctrl+u", "Underlined"), ("ctrl+shift+x", "Crossed out"), ("ctrl+shift+m", "Like code"),
                       ("ctrl+shift+p", "Hidden"), ("ctrl+shift+period", "Quote")):
        r.key("ctrl+a", "BackSpace")
        r.type("a word")
        r.key("ctrl+a", key)
        r.expect("SAY %s." % words, key + " on chosen words")
        r.key(key)
        r.expect("SAY Not %s." % words.lower(), "and off again")
        r.key(key)
        r.expect("SAY %s." % words, "on")
        r.key("End", "Return")
        r.expect("SAY Sent.", "sent")
    found = {k[0] for q in r.asked("sendMessage") for k in kinds_of(q)}
    for kind in ("Underline", "Strikethrough", "Code", "Spoiler", "BlockQuote"):
        if "textEntityType" + kind not in found:
            driver.fail("nothing was sent as %s: %s" % (kind, found))
    r.type("plain or not")
    r.key("ctrl+a", "ctrl+b", "ctrl+shift+n")
    r.expect("SAY Plain.", "Control+Shift+N: plain again")
    r.key("End", "Return")
    if kinds_of(r.requested("sendMessage", lambda q: text_of(q) == "plain or not", "sent")):
        driver.fail("it was not plain")
    r.type("by the menu")
    r.key("ctrl+a")
    r.choose("Format", "Italic")
    r.expect("SAY Italic.", "the box's own menu has the styles too")
    r.key("End", "Return")
    r.requested("sendMessage", lambda q: text_of(q) == "by the menu" and kinds_of(q)[0][0] == "textEntityTypeItalic",
                "sent")


def leaving(r):
    """Page Up at the start of the box, and Page Down at its end, go to
    the messages."""
    r.key("Page_Up")
    r.on("list item|", "Page Up in the empty box: the messages")
    r.key("alt+d")
    r.type("one line")
    r.key("Page_Down")
    r.on("list item|", "Page Down at the end")
    r.key("alt+d")
    r.key("ctrl+a", "BackSpace")


def sound_file(path, seconds=2):
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(8000)
        f.writeframes(b"\0\0" * 8000 * seconds)


def media(r):
    """Music, a video, a GIF: each as what it is."""
    folder = os.path.join(r.tmp, "home", "Music")
    os.makedirs(folder, exist_ok=True)
    sound_file(os.path.join(folder, "Quiet song.wav"))
    with open(os.path.join(folder, "clip.mp4"), "wb") as f:
        f.write(b"\0\0\0\x18ftypisom\0\0\0\0isommp42")
    with open(os.path.join(folder, "wave.gif"), "wb") as f:
        f.write(b"GIF89a\1\0\1\0\x80\0\0\0\0\0\xff\xff\xff!\xf9\4\0\0\0\0\0,\0\0\0\0\1\0\1\0\0\2\2D\1\0;")
    r.key("alt+shift+a")
    r.choose("Music...", key="")
    r.choose_file(os.path.join(folder, "Quiet song.wav"))
    r.expect("FOCUS text|Caption", "music")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY Sending 1 song.", "on its way")
    got = sent(r, "inputMessageAudio", what="as music")["input_message_content"]["audio"]
    if (got["duration"], got["title"]) != (2, "Quiet song"):
        driver.fail("its length and title are not right: %s" % got)
    for name, words, kind in (("clip.mp4", "1 video", "inputMessageVideo"), ("wave.gif", "1 GIF", "inputMessageAnimation")):
        r.key("ctrl+o")
        r.choose_file(os.path.join(folder, name))
        r.expect("FOCUS text|Caption", name)
        r.tab_to("button|Send")
        r.key("Return")
        r.expect("SAY Sending %s." % words, "on its way")
        sent(r, kind)


def going_away(r):
    """Between two people: a photo they see once, a voice message they
    hear once."""
    folder = os.path.join(r.tmp, "home", "Pictures")
    make_files(folder)
    r.open_chat("Alice Example")
    r.key("ctrl+o")
    r.choose_file(os.path.join(folder, "a.png"))
    r.expect("FOCUS text|Caption", "a photo")
    r.tab_to("toggle button|After they opened it: it stays")
    r.key("space", "Down", "Return")
    r.on("toggle button|After they opened it: it is gone, they see it once", "it can go away", "Send 1 photo")
    r.tab_to("button|Send")
    r.key("Return")
    sent(r, "inputMessagePhoto", lambda c: (c.get("self_destruct_type") or {}).get(
        "@type") == "messageSelfDestructTypeImmediately", "a photo that they can open once")
    r.expect("SAY Sending 1 photo.", "said")
    r.key("ctrl+r")
    r.expect("RECORDING started", "a voice message")
    time.sleep(0.6)
    r.press_to("Tab", "button|Send options", 12)
    r.choose("Send to be heard only once", key="space")
    sent(r, "inputMessageVoiceNote", lambda c: (c.get("self_destruct_type") or {}).get(
        "@type") == "messageSelfDestructTypeImmediately", "a voice message that they can hear once")
    r.expect("SAY Voice message sent, ", "said")
    r.key("ctrl+r")
    r.expect("RECORDING started", "another one")
    r.press_to("Tab", "button|Send options", 12)
    r.choose("Send without a sound", key="space")
    r.requested("sendMessage", lambda q: q["input_message_content"]["@type"] == "inputMessageVoiceNote" and q[
        "options"]["disable_notification"], "a voice message without a sound")


def forms(r):
    """A checklist; a place with a name; polls that are not right yet."""
    r.inject({"@type": "updateOption", "name": "is_premium", "value": {"@type": "optionValueBoolean", "value": True}})
    time.sleep(0.4)
    r.to_box()
    r.key("alt+shift+a")
    r.choose("Checklist...", key="")
    r.expect("FOCUS text|Title", "a checklist, which Telegram wants Premium for")
    r.key("Return")
    r.expect("SAY Type a title.", "it needs a title")
    r.type("Picnic")
    r.key("Return")
    r.expect("SAY Type at least one task.", "and a task")
    r.press_to("Tab", "text|Tasks, one on each line", 12)
    r.type("Bread")
    r.key("Return")
    r.type("Cheese")
    r.tab_to("check box|Others can add tasks")
    r.key("space")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY Checklist sent.", "sent")
    sent(r, "inputMessageChecklist", lambda c: [t["text"]["text"] for t in c["checklist"]["tasks"]] == [
        "Bread", "Cheese"] and not c["checklist"]["others_can_add_tasks"], "with its tasks")
    r.key("alt+shift+a")
    r.choose("Place...", key="")
    r.type("https://www.openstreetmap.org/#map=17/41.8781/-87.6298")
    r.tab_to("text|Name, if it has one")
    r.type("The library")
    r.key("Tab")
    r.expect("FOCUS text|Street address", "its address")
    r.type("Main Street 1")
    r.key("Return")
    r.expect("SAY Place sent.", "sent")
    sent(r, "inputMessageVenue", lambda c: c["venue"]["title"] == "The library" and c["venue"][
        "address"] == "Main Street 1" and round(c["venue"]["location"]["latitude"], 4) == 41.8781, "with its name")
    r.open_chat("Quiz Bot")
    r.key("alt+d", "alt+shift+a")
    r.choose("Poll...", key="")
    r.expect("FOCUS text|Question", "a poll")
    r.key("Return")
    r.expect("SAY Type the question.", "it needs a question")
    r.type("Which?")
    r.press_to("Tab", "text|Choices, one on each line", 12)
    r.type("x" * 101)
    r.key("Return")
    r.type("y")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY A choice has at most 100 letters, this one has 101.", "choices are short")
    r.press_to("Tab", "text|Choices, one on each line", 12)
    r.key("ctrl+a", "BackSpace")
    for n in range(11):
        r.type(str(n))
        r.key("Return")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY A poll has at most 10 choices.", "and not too many")
    r.key("Escape")
    r.on("text|Message", "Escape: no poll")
    r.open_chat("Alice Example")
    r.key("alt+d", "alt+shift+a")
    r.choose("Contact...", key="")
    r.expect("FOCUS list item|You, your own number", "your own number")
    r.key("Return")
    r.expect("SAY Contact sent.", "sent")


def pictures(r):
    """The emoji button's menu; a GIF that you saved."""
    r.to_box()
    r.press_to("Tab", "button|Emoji, stickers and GIFs", 6)
    r.choose("GIFs...", key="space")
    r.expect("FOCUS list item|Search for GIFs...", "the GIFs")
    r.key("Down")
    r.expect("FOCUS list item|GIF 1: cat, 3 seconds", "one that you saved")
    r.key("Return")
    r.expect("SAY GIF sent.", "sent")
    sent(r, "inputMessageAnimation", lambda c: c["animation"]["animation"]["@type"] == "inputFileId",
         "without sending it again")
    r.to_box()
    r.press_to("Tab", "button|Emoji, stickers and GIFs", 6)
    r.choose("Stickers...", key="space")
    r.press_to("Down", "list item|Favorite stickers", 4)
    r.key("Return")
    r.expect("FOCUS list item|", "your favorite stickers")
    r.key("Escape")
    r.on("text|Message", "Escape sends none")


def failing(r):
    """What does not go out is not lost."""
    r.to_box()
    r.type("please fail")
    r.key("Return")
    r.expect("SAY Your message was not sent. ", "a message that Telegram does not take: said")
    r.key("alt+2")
    r.expect("FOCUS list item|You: please fail. Not sent", "it stands in the chat, not sent")
    r.key("alt+d")
    r.type("please refuse this")
    r.key("Return")
    r.expect("SAY Not sent. ", "one that is refused at once")
    r.key("End")
    r.type(", or not")
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) == "please refuse this, or not", "its words were back in the box")
    r.expect("SAY Not sent. ", "refused again")
    r.key("ctrl+a", "BackSpace")
    r.type("a good one")
    r.key("Return")
    r.expect("SAY Sent.", "a good one goes")
    r.key("Up")
    r.expect("SAY Editing your message: a good one", "Up in the empty box: your last message, to edit")
    r.key("ctrl+a")
    r.type("please refuse")
    r.key("Return")
    r.expect("SAY Not saved. ", "an edit that is refused")
    r.seen -= 1
    r.expect("You are still editing it.", "is still there to change", kind="SAY")
    r.key("ctrl+a", "BackSpace")
    r.type("a better one")
    r.key("Return")
    r.expect("SAY Saved.", "and goes then")


def empty(r):
    r.to_box()
    r.press_to("Tab", "button|Send options", 12)
    if "Nothing is written yet." not in r.entries("space"):
        driver.fail("the send options do not say that nothing is written")
    r.open_chat("Bob Example")
    if not r.asked("setChatDraftMessage", lambda q: q["chat_id"] in (ALICE, BOB, CLUB)):
        print("ok: an empty box leaves no draft")


def run(r):
    r.open()
    driver.through(r, stepping, styles, leaving, media, going_away, forms, pictures, failing, empty)


if __name__ == "__main__":
    driver.main(run, __doc__)
