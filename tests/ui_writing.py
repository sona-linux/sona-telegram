#!/usr/bin/env python3
"""Writing and sending: formatting, drafts, suggestions, sending
silently or later, files, polls, places, contacts, pasting, voice
messages, emoji, stickers and GIFs. One of the window tests: ui_test.py
runs them all.

    python3 tests/ui_writing.py tests/standin_td.py [COMMAND]
"""

import datetime
import os
import shutil
import struct
import subprocess
import sys
import time
import wave
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, CAROL, NEWS  # noqa: E402


def text_of(q):
    return ((q.get("input_message_content") or {}).get("text") or {}).get("text", "")


def kinds_of(q):
    return [(e["type"]["@type"], e["offset"], e["length"]) for e in q["input_message_content"]["text"]["entities"]]


def make_files(folder):
    """Two pictures, a text and a song of nothing."""
    os.makedirs(folder, exist_ok=True)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + b"\x20\x80\xc0" * 40 for _ in range(30))
    for name in ("a.png", "b.png"):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 40, 30, 8, 2, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    with open(os.path.join(folder, "notes.txt"), "w") as f:
        f.write("Some notes.\n")
    with wave.open(os.path.join(folder, "tone.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * 16000)


def formatting(r):
    r.open_chat("Alice Example")
    r.key("alt+d")
    r.expect("FOCUS text|Message", "Alt+D: the message box")
    r.type("Very ")
    r.key("ctrl+b")
    r.expect("SAY Bold on.", "Control+B")
    r.type("big")
    r.key("ctrl+b")
    r.expect("SAY Bold off.", "and again")
    r.type(" news")
    r.key("shift+Return")
    r.type("Second line")
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) == "Very big news\nSecond line" and kinds_of(q) == [
        ("textEntityTypeBold", 5, 3)], "bold where it was on, and a new line")
    r.type("Read this")
    r.key("shift+ctrl+Left", "ctrl+i")
    r.expect("SAY Italic.", "Control+I on chosen words")
    r.key("ctrl+k")
    r.expect("FOCUS text|Words", "Control+K: a link, with the chosen words")
    r.key("Tab")
    r.type("sonalinux.com")
    r.key("Return")
    r.expect("SAY Link added.", "added")
    r.key("End")
    r.type(" now **or** never")
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) == "Read this now or never" and (
        "textEntityTypeTextUrl", 5, 4) in kinds_of(q) and ("textEntityTypeBold", 14, 2) in kinds_of(q),
        "a link, and stars make bold too")


def drafts(r):
    """What you wrote stays when you go to another chat."""
    r.type("Half a thought")
    r.key("Escape")
    r.on("list item|Alice Example", "Escape: back to the chats")
    r.requested("setChatDraftMessage", lambda q: q["chat_id"] == ALICE and q["draft_message"][
        "content"]["text"]["text"] == "Half a thought" if "content" in (q.get("draft_message") or {}) else (
            q.get("draft_message") or {}).get("input_message_text", {}).get("text", {}).get(
                "text") == "Half a thought", "it is kept as a draft")
    r.key("Down", "Up")
    r.expect("Draft: Half a thought", "the row says it", kind="FOCUS")
    r.open_chat("Alice Example")
    r.key("alt+d", "End")
    r.type(", now whole")
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) == "Half a thought, now whole", "it was in the box again")


def suggestions(r):
    r.type("I :heart")
    r.expect("SAY red heart, 1 of ", "a colon and letters: emoji")
    r.key("Tab")
    r.expect("SAY red heart", "Tab takes the first")
    r.type(" this")
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) == "I \u2764 this" or text_of(q) == "I \u2764\ufe0f this",
                "it is in the message")
    r.open_chat("Book Club")
    r.key("alt+d")
    r.type("@al")
    r.expect("SAY Alice Example, @alice_example. Tab takes it.", "an at sign: the members of the group")
    r.key("Tab")
    r.expect("SAY Alice Example", "taken")
    r.type("hello")
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) == "@alice_example hello", "her name is in it")
    r.type("#re")
    r.expect("SAY #reading", "a number sign: the hashtags you used")
    r.key("Escape")
    r.expect("SAY Suggestions closed.", "Escape closes them, not the chat")
    r.key("ctrl+a", "BackSpace")


def inline_bots(r):
    """A bot that helps in any chat: what it finds comes as suggestions,
    and one is sent."""
    r.open_chat("Alice Example")
    r.key("alt+d")
    r.type("@gif cat")
    r.expect("SAY GIF. Dancing cat, 1 of 3. Tab sends it.", "a bot's name and words: what it found")
    r.requested("getInlineQueryResults", lambda q: q["bot_user_id"] == 7 and q["query"] == "cat" and q["chat_id"] == ALICE,
                "asked of the bot")
    r.key("Down")
    r.expect("SAY GIF. Sleeping dog, 2 of ", "Down: the next one")
    r.requested("getInlineQueryResults", lambda q: q["offset"] == "3", "near the end: more of them")
    r.settle()
    r.key("Down", "Down")
    r.expect("SAY GIF. Singing bird, 4 of 6", "they are in the list")
    r.key("Tab")
    r.requested("sendInlineQueryResultMessage", lambda q: q["result_id"] == "gSinging bird" and q["query_id"] == "99" and
                q["chat_id"] == ALICE and not q["hide_via_bot"], "Tab sends it")
    r.expect("SAY Sent.", "said")
    r.on("text|Message", "still in the message box")
    r.type("@quiz_test_bot ")
    r.expect("SAY Make your own quiz, button, 1 of 3. Tab sends it.", "without words: a button of the bot")
    r.type("riv")
    r.expect("SAY Rivers. Five questions.", "words: what fits")
    r.key("Down")
    r.expect("SAY Rivers. Five questions, 1 of 1", "Down says it again")
    r.key("Return")
    r.requested("sendInlineQueryResultMessage", lambda q: q["result_id"] == "a1", "Enter sends the one you went to")
    r.type("@quiz_test_bot zebra")
    r.expect("SAY Nothing found.", "nothing fits")
    r.key("ctrl+a")
    r.type("@quiz_test_bot please fail")
    r.expect("SAY The bot did not answer in time.", "a bot that does not answer")
    r.key("ctrl+a")
    r.type("@quiz_test_bot cap")
    r.expect("SAY Capitals. Ten questions", "another one")
    r.key("Escape")
    r.expect("SAY Suggestions closed.", "Escape closes them")
    r.fail_next("sendInlineQueryResultMessage", "CHAT_SEND_INLINE_FORBIDDEN")
    r.key("BackSpace")
    r.expect("SAY Capitals. Ten questions", "back with the next letter")
    r.key("Tab")
    r.expect("SAY Not sent. ", "one that can't be sent")
    r.key("ctrl+a")
    r.type("@alice_example hello")
    r.never("Nothing found.", 0.8)
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) == "@alice_example hello", "a person's name is no bot's")
    r.type("books")
    r.press_to("shift+Tab", "button|Attach")
    r.choose("With a bot's help...", key="space")
    r.expect("FOCUS list item|Quiz Bot, @quiz_test_bot", "the bots you used come first")
    r.key("Down")
    r.expect("FOCUS list item|GIFs, @gif", "then well known ones")
    r.key("Return")
    r.expect("SAY GIF. Dancing cat, 1 of 3. Tab sends it.", "what was in the box is what it looks for")
    r.requested("getInlineQueryResults", lambda q: q["query"] == "books", "asked")
    r.key("ctrl+a", "BackSpace")
    r.press_to("shift+Tab", "button|Attach")
    r.choose("With a bot's help...", key="space")
    r.expect("FOCUS list item|Quiz Bot", "again")
    r.key("Return")
    r.expect("SAY Type what @quiz_test_bot should look for.", "with an empty box")
    r.expect("SAY Make your own quiz, button", "its button")
    r.key("Tab")
    r.requested("sendBotStartMessage", lambda q: q["parameter"] == "new", "Tab presses it: the bot starts")
    r.expect("FOCUS list|Messages in Quiz Bot", "in its chat")
    r.open_chat("Alice Example")
    r.key("alt+d", "Down", "ctrl+a", "BackSpace")       # its name waited there, as a draft
    r.expect("FOCUS text|Message", "back in the first chat")


def later(r):
    """Without a sound, at a time, when they are online."""
    r.open_chat("Alice Example")
    r.key("alt+d")
    r.type("Quiet words")
    r.press_to("Tab", "button|Send options")
    r.choose("Send without a sound", key="space")
    r.requested("sendMessage", lambda q: text_of(q) == "Quiet words" and q["options"]["disable_notification"],
                "sent without a sound")
    r.key("alt+d")
    r.type("Words for later")
    r.press_to("Tab", "button|Send options")
    r.choose("Send later...", key="space")
    r.expect("|Day", "a day", kind="FOCUS")
    r.tab_to("text|Time")
    r.key("ctrl+a")
    r.type("25 past")
    r.key("Return")
    r.expect("SAY Type a time, like 3:05 PM or 15:05.", "a time it does not understand")
    r.key("shift+Tab", "Down")
    r.tab_to("text|Time")
    r.key("ctrl+a")
    r.type("8:15 am")
    r.key("Return")
    said = r.requested("sendMessage", lambda q: text_of(q) == "Words for later" and time.localtime(
        q["options"]["scheduling_state"]["send_date"])[3:5] == (8, 15), "sent later, at that time")
    # (In an hour it can be tomorrow already.)
    day = datetime.date.fromtimestamp(said["options"]["scheduling_state"]["send_date"])
    day = "Tomorrow" if (day - datetime.date.today()).days == 1 else day.strftime("%A")
    r.tab_to("button|More options", back=True)
    r.choose("Scheduled messages", key="space")
    r.expect("TITLE Scheduled messages", "the page of scheduled messages")
    r.expect("FOCUS list item|", "with it")
    if "Words for later" not in r.last_focus():
        driver.fail("the scheduled message is not in its list: " + r.last_focus())
    r.choose("Another time...")
    r.expect("|Day: " + day, "another time, from the one it has", kind="FOCUS")
    r.tab_to("text|Time")
    r.key("ctrl+a")
    r.type("9:30 am")
    r.key("Return")
    r.expect("SAY Saved.", "saved")
    r.requested("editMessageSchedulingState", lambda q: time.localtime(
        q["scheduling_state"]["send_date"])[3:5] == (9, 30), "at the new time")
    r.on("list item|", "still at the message")
    r.press("Send now")
    r.expect("SAY Sent.", "sent now after all")
    r.requested("editMessageSchedulingState", lambda q: q["scheduling_state"] is None, "at once")
    r.key("Escape")
    r.expect("FOCUS list item|", "back in the chat")


def attach(r):
    """Files: from the menu, with a caption; hidden; as files."""
    folder = os.path.join(r.tmp, "home", "Pictures")
    make_files(folder)
    r.key("alt+shift+a")
    r.expect("FOCUS menu item|Photo or video...", "Alt+Shift+A: what you can send")
    r.choose("Photo or video...", key="")
    r.choose_file(os.path.join(folder, "a.png"))
    r.expect("FOCUS text|Caption", "a caption")
    r.type("A blue square")
    r.tab_to("check box|Hide it until it is pressed")
    r.key("space")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY Sending 1 photo.", "on its way")
    r.requested("sendMessage", lambda q: q["input_message_content"]["@type"] == "inputMessagePhoto" and q[
        "input_message_content"]["caption"]["text"] == "A blue square" and q["input_message_content"]["has_spoiler"],
        "a photo, hidden, with its caption")
    r.key("ctrl+o")
    r.choose_file(os.path.join(folder, "notes.txt"))
    r.expect("FOCUS text|Caption", "Control+O: any file, with a caption")
    r.key("Tab")
    r.expect("FOCUS check box|Without a sound", "a text is no photo: fewer choices")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY Sending 1 file.", "on its way")
    r.requested("sendMessage", lambda q: q["input_message_content"]["@type"] == "inputMessageDocument", "a file")


def pasting(r):
    """Files and pictures from the clipboard; words stay words."""
    if not shutil.which("xclip"):
        print("note: no xclip here, so pasting is not tried")
        return
    folder = os.path.join(r.tmp, "home", "Pictures")

    def clip(data, target):
        p = subprocess.Popen(["xclip", "-selection", "clipboard", "-t", target, "-loops", "0", "-quiet"], env=r.env,
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p.stdin.write(data)
        p.stdin.close()
        r.procs.append(p)
        time.sleep(0.3)
    r.to_box()
    clip("".join("file://%s/%s\r\n" % (folder, n) for n in ("a.png", "b.png")).encode(), "text/uri-list")
    r.key("ctrl+v")
    r.expect("FOCUS text|Caption", "Control+V with two files: a caption")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY Sending 2 photos.", "on their way")
    r.requested("sendMessageAlbum", lambda q: len(q["input_message_contents"]) == 2, "together, as an album")
    with open(os.path.join(folder, "a.png"), "rb") as f:
        clip(f.read(), "image/png")
    r.key("ctrl+v")
    r.expect("FOCUS text|Caption", "Control+V with a picture: a caption")
    r.key("Escape")
    r.expect("FOCUS text|Message", "Escape sends nothing")
    clip(b"plain words", "UTF8_STRING")
    r.key("ctrl+v")
    r.settle()
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) == "plain words", "words are pasted into the box")


def forms(r):
    """A poll, a quiz, a place, a contact."""
    r.key("alt+shift+a")
    if "Poll..." in r.entries(key=""):
        driver.fail("two people are offered a poll, which Telegram does not have for them")
    r.open_chat("Book Club")
    r.key("alt+d", "alt+shift+a")
    r.choose("Poll...", key="")
    r.expect("FOCUS text|Question", "a poll")
    r.type("Tea or coffee?")
    r.key("Return")
    r.expect("SAY Type at least two choices, each on its own line.", "a poll needs choices")
    r.press_to("Tab", "text|Choices, one on each line", 12)
    r.type("Tea")
    r.key("Return")
    r.type("Coffee")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY Poll sent.", "sent")
    r.requested("sendMessage", lambda q: q["input_message_content"]["@type"] == "inputMessagePoll" and [
        o["text"]["text"] for o in q["input_message_content"]["options"]] == ["Tea", "Coffee"], "with both choices")
    r.key("alt+shift+a")
    r.choose("Poll...", key="")
    r.type("Two and two?")
    r.key("Tab")
    r.type("Four")
    r.key("Return")
    r.type("Five")
    r.tab_to("check box|A quiz, with right answers")
    r.key("space")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("FOCUS list item|Four", "a quiz: which answer is right")
    r.key("Return")
    r.expect("FOCUS text|What people read after a wrong answer", "what they read when they are wrong")
    r.type("Count your fingers.")
    r.key("Return")
    r.expect("SAY Poll sent.", "sent")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("type", {}).get(
        "@type") == "inputPollTypeQuiz" and q["input_message_content"]["type"]["correct_option_ids"] == [0], "a quiz")
    r.open_chat("Sona News, channel")
    r.key("alt+d", "alt+shift+a")
    r.choose("Poll...", key="")
    r.expect("FOCUS text|Question", "a poll in a channel")
    if any("Nobody sees who voted" in x for x in r.go_round()):
        driver.fail("in a channel nobody ever sees who voted, but it is asked")
    r.type("Which day?")
    r.press_to("Tab", "text|Choices, one on each line", 12)
    r.type("Monday")
    r.key("Return")
    r.type("Friday")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY Poll sent.", "sent")
    r.requested("sendMessage", lambda q: q["chat_id"] == NEWS and q["input_message_content"]["is_anonymous"],
                "nobody sees who voted")
    r.open_chat("Alice Example")
    r.key("alt+d", "alt+shift+a")
    r.choose("Place...", key="")
    r.expect("FOCUS text|Where", "a place")
    r.type("here")
    r.key("Return")
    r.expect("SAY Type where it is, like 40.7128, -74.0060", "it needs numbers, or a link")
    r.key("ctrl+a")
    r.type("40.7128, -74.0060")
    r.key("Return")
    r.expect("SAY Place sent.", "sent")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("location", {}).get("latitude") == 40.7128,
                "with its place on earth")
    r.key("alt+shift+a")
    r.choose("Contact...", key="")
    r.expect("FOCUS list item|You, your own number", "a contact: you first")
    r.press_to("Down", "list item|Carol Sample")
    r.key("Return")
    r.expect("SAY Contact sent.", "sent")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("contact", {}).get("user_id") == CAROL,
                "Carol's")


def voice(r):
    r.key("ctrl+r")
    r.expect("SAY Recording. Control+R sends it, Escape throws it away.", "Control+R records")
    r.expect("RECORDING started", "the microphone is on")
    r.key("ctrl+p")
    r.expect("SAY Paused.", "Control+P pauses")
    r.key("ctrl+p")
    r.expect("SAY Recording.", "and goes on")
    time.sleep(1.2)
    r.key("ctrl+r")
    r.expect("SAY Voice message sent, ", "Control+R sends it")
    r.requested("sendMessage", lambda q: q["input_message_content"]["@type"] == "inputMessageVoiceNote", "a voice message")
    r.key("ctrl+r")
    r.expect("RECORDING started", "another one")
    r.key("Escape")
    r.expect("SAY Voice message thrown away.", "Escape throws it away")
    time.sleep(0.3)
    if len(r.asked("sendMessage", lambda q: q["input_message_content"]["@type"] == "inputMessageVoiceNote")) != 1:
        driver.fail("a voice message that was thrown away was sent")


def pictures(r):
    """Emoji, stickers, GIFs."""
    r.to_box()
    r.key("ctrl+a", "BackSpace", "ctrl+shift+e")
    r.expect("FOCUS list item|", "Control+Shift+E: emoji")
    r.type("cake")
    r.expect(" found.", "typing looks for some", kind="SAY")
    r.key("Down")
    r.expect("cake", "the first", kind="FOCUS")
    r.key("Return")
    r.expect("FOCUS text|Message", "Enter puts it into the box")
    r.key("Return")
    r.requested("sendMessage", lambda q: text_of(q) in ("\U0001F382", "\U0001F370"), "sent")
    r.key("ctrl+shift+s")
    r.expect("FOCUS list item|Recent stickers", "Control+Shift+S: stickers")
    r.press_to("Down", "list item|Happy Cat, 3 stickers")
    r.key("Return")
    r.expect("FOCUS list item|face with tears of joy, 1 of 3", "what each shows")
    r.key("Return")
    r.expect("SAY Sticker sent.", "sent")
    r.key("ctrl+shift+g")
    r.expect("FOCUS list item|Search for GIFs...", "Control+Shift+G: GIFs")
    r.key("Return")
    r.expect("FOCUS text|What should it show", "a search")
    r.type("cat")
    r.key("Return")
    r.expect("FOCUS list item|GIF 1: Dancing cat", "what was found")
    r.key("Return")
    r.expect("SAY GIF sent.", "sent")
    r.requested("sendInlineQueryResultMessage", lambda q: q["chat_id"] == ALICE, "as the GIF bot has it")


def run(r):
    r.open()
    driver.through(r, formatting, drafts, suggestions, inline_bots, later, attach, pasting, forms, voice, pictures)


if __name__ == "__main__":
    driver.main(run, __doc__)
