#!/usr/bin/env python3
"""When Telegram takes its time, or a thing is not there any more: older
and newer messages that are on their way, a message that is gone, how far
a file is, downloads that go wrong; and going back with Alt+Left, a
group's bots, joining, closing the window while you record, and the right
mouse button. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_slow.py tests/standin_td.py [COMMAND]
"""

import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOT, CLUB, M, ME, TALK  # noqa: E402


def number(r):
    """Which of the numbered messages the keyboard is on."""
    found = re.search(r"Talk number (\d+)", r.last_focus())
    return int(found.group(1)) if found else 0


def top(r):
    """Home, and the number of the first message that is loaded. The first
    row can be the line of a day, and a few messages have no number. Home
    twice: on a busy computer the first one can still be on its way."""
    r.key("Home", "Home")
    steps = 0 if "Received" in r.last_focus() else -1
    while not number(r) and steps < 9:
        r.key("Down")
        steps += 1
    first = number(r) - steps
    r.key("Home")
    return first


def older_and_newer(r):
    """Up at the top and Down at the bottom, while more is on its way:
    the key is not lost."""
    r.open_chat("Sona News Chat")
    r.slow("getChatHistory")
    first = top(r)
    r.key("Up")
    r.never("Talk number %d." % (first - 1), 0.5)
    r.slow("getChatHistory", False)
    r.wait_for(lambda: number(r) == first - 1, "Up at the top: the one above, when it came")
    day = time.strftime("%m/%d/%Y", time.localtime(world.NOW - 2000 * 60))
    r.options("Go to a day...")
    r.type(day)
    r.key("Return")
    r.wait_for(lambda: number(r) == 1, "the first day of the chat")
    r.slow("getChatHistory")
    r.key("End")
    r.wait_for(lambda: number(r) > 1, "End: the last one that is there")
    last = number(r)
    r.key("Down")
    r.never("Talk number %d." % (last + 1), 0.5)
    r.slow("getChatHistory", False)
    r.wait_for(lambda: number(r) == last + 1, "Down at the bottom: the one below, when it came")
    r.press_to("Up", "Talk number 1.", 60)
    r.key("Up", "Up")
    r.expect("SAY This is the first message of the chat.", "Up at the very first")


def folder_later(r):
    """Telegram wants a rest: the chats of a folder come a little later."""
    r.key("alt+1")
    r.fail_next("loadChats", "Too Many Requests: retry after 5", 429)
    r.key("ctrl+2")
    r.requested("loadChats", lambda q: q["chat_list"].get("chat_folder_id") == 1, "a folder, whose chats don't come")
    r.wait_for(lambda: len(r.asked("loadChats", lambda q: q["chat_list"].get("chat_folder_id") == 1)) > 1,
               "asked again by itself")
    r.on("list item|Alice Example", "and they are there")
    r.key("ctrl+1")


def not_all(r):
    """Telegram takes only some of the messages that you forward, or
    none."""
    def forward(before):
        r.open_chat("Book Club")
        r.key("ctrl+End", "ctrl+space")
        r.expect("SAY Chosen. 1 message in all.", "a message")
        r.press_to("Up", "list item|Bob Example: Welcome everyone", 8)
        r.key("space")
        r.expect("SAY Chosen. 2 messages in all.", "and another one")
        before()
        r.key("alt+f")
        r.expect("FOCUS list item|Saved Messages", "to forward")
        r.key("space")
        r.tab_to("button|Forward")
        r.key("Return")
    forward(lambda: r.inject({"@type": "standinCan", "id": M(41), "can": {"can_be_forwarded": False}}) or time.sleep(0.4))
    r.expect("SAY Forwarded to Saved Messages.", "one went")
    r.expect("SAY 1 message could not be forwarded.", "and one did not: both are said")
    r.inject({"@type": "standinCan", "id": M(41), "can": {}})
    said = len(r.lines())
    forward(lambda: r.fail_next("forwardMessages", "CHAT_FORWARDS_RESTRICTED"))
    r.expect("SAY ", "Telegram says no: that is said")
    if any("Forwarded" in x for x in r.lines()[said:]):
        driver.fail("it said that they were forwarded: " + r.lines()[-1])


def gone_messages(r):
    """A reply to a message that is gone, one in another chat, and one
    that you can't see but for its words."""
    r.open_chat("Sona News Chat")
    r.gone(TALK, 120)
    r.new(TALK, 1100, "About that one", ALICE, reply_to={"@type": "messageReplyToMessage", "chat_id": TALK,
                                                        "message_id": M(120)})
    r.expect("About that one", "a reply to a message that is gone", kind="SAY")
    r.key("alt+2", "Left")
    r.expect("SAY The message it replies to is not there any more.", "Left says so")
    r.key("Left")
    r.expect("SAY That message is not in the chat any more.", "Left again too")
    r.wait_for(lambda: number(r) in (20, 22), "at the message beside where it was")
    r.new(TALK, 1101, "Like in the club", ALICE, reply_to={"@type": "messageReplyToMessage", "chat_id": CLUB,
                                                          "message_id": M(37)})
    r.expect("Like in the club", "a reply to a message of another chat", kind="SAY")
    r.key("alt+2")
    r.expect("Like in the club", "at it", kind="FOCUS")
    r.key("Left", "Left")
    r.expect("FOCUS list|Messages in Book Club", "Left twice opens that chat")
    r.expect("FOCUS list item|", "at the message")
    r.new(CLUB, 1102, "Well said", ALICE, reply_to={
        "@type": "messageReplyToMessage", "chat_id": 0, "message_id": 0, "content": world.plain("Far away words"),
        "origin": {"@type": "messageOriginHiddenUser", "sender_name": "Somebody"}})
    r.expect("Well said", "one from where you are not", kind="SAY")
    r.key("alt+2", "Left")
    r.expect("SAY Somebody: Far away words", "Left: who, and what")


def progress(r):
    """How far a file is, going up and coming down."""
    r.open_chat("Alice Example")
    big = world.a_file(1901, 10000000)
    big["remote"].update(is_uploading_active=True, is_uploading_completed=False, uploaded_size=4000000)
    r.new(ALICE, 1103, {"@type": "messageDocument", "caption": world.text(""), "document": {
        "@type": "document", "file_name": "big.zip", "mime_type": "application/zip", "document": big}}, ME,
        is_outgoing=True, sending_state={"@type": "messageSendingStatePending", "sending_id": 5})
    time.sleep(0.5)
    r.key("alt+2")
    r.expect("FOCUS list item|You", "a big file on its way")
    r.key("alt+w")
    r.expect("SAY Sending. 40 percent sent", "Alt+W: how far it is")
    big["remote"]["uploaded_size"] = 9000000
    r.inject({"@type": "updateFile", "file": big})
    time.sleep(0.3)
    r.key("alt+w")
    r.expect("SAY Sending. 90 percent sent", "further on")
    there = world.a_file(1902, 8000000)
    r.new(ALICE, 1104, {"@type": "messageDocument", "caption": world.text(""), "document": {
        "@type": "document", "file_name": "book.zip", "mime_type": "application/zip", "document": there}})
    r.expect("File: book.zip", "a big file for you", kind="SAY")
    r.key("alt+2")
    r.expect("FOCUS list item|File: book.zip", "at it")
    r.slow("downloadFile")
    r.key("space")
    r.expect("SAY Downloading, 8 megabytes.", "it takes its time")
    there["local"].update(is_downloading_active=True, downloaded_size=4000000)
    r.inject({"@type": "updateFile", "file": there})
    r.expect("SAY 50 percent downloaded.", "how far it is, by itself")
    r.key("alt+w")
    r.expect("50 percent downloaded", "Alt+W too", kind="SAY")
    r.slow("downloadFile", False)
    r.expect("OPEN book.zip", "and it opens when it is there")
    r.new(ALICE, 1105, {"@type": "messageDocument", "caption": world.text(""), "document": {
        "@type": "document", "file_name": "gone.zip", "mime_type": "application/zip", "document": world.a_file(1903, 900)}})
    r.expect("File: gone.zip", "another file", kind="SAY")
    r.key("alt+2")
    r.expect("FOCUS list item|File: gone.zip", "at it")
    r.fail_next("downloadFile", "FILE_REFERENCE_EXPIRED")
    r.key("space")
    r.expect("SAY It could not be downloaded. Telegram said: file reference expired.", "one that can't be downloaded")


def pictures(r):
    """A photo and a video open and are saved; a contact; from Shared
    media too."""
    r.open_chat("Alice Example")
    r.new(ALICE, 1106, {"@type": "messagePhoto", "photo": world.photo(1910, 90000), "caption": world.text("Us")})
    r.expect("Photo", "a photo", kind="SAY")
    r.key("alt+2", "space")
    r.expect("OPEN photo-", "Space opens it")
    r.key("ctrl+s")
    r.expect("SAY Saved in Downloads as photo-", "Control+S saves it")
    r.new(ALICE, 1107, {"@type": "messageVideo", "caption": world.text(""), "video": {
        "@type": "video", "duration": 12, "width": 640, "height": 360, "file_name": "", "mime_type": "video/mp4",
        "video": world.a_file(1911, 700000)}})
    r.expect("Video", "a video", kind="SAY")
    r.key("alt+2", "space")
    r.expect("PLAY ", "Space plays its sound")
    r.key("Escape")
    r.expect("SAY Stopped.", "Escape stops it")
    r.choose("Open in another program")
    r.expect("OPEN video-", "the menu opens it with the usual program")
    r.new(ALICE, 1108, {"@type": "messageContact", "contact": {
        "@type": "contact", "phone_number": "15550001111", "first_name": "Nobody", "last_name": "", "vcard": "",
        "user_id": 0}})
    r.expect("Contact", "a contact", kind="SAY")
    r.key("alt+2", "space")
    r.expect("SAY Nobody with this number is on Telegram, or they don't show it. The number is copied.",
             "Space looks for the number")
    r.to_chat("Sona News, channel")
    r.key("ctrl+m")
    r.press_to("Down", "list item|Files, 25", 14)
    r.key("Return")
    r.expect("FOCUS list item|sona-news-25.pdf", "the files of a channel")
    r.key("Return")
    r.expect("OPEN sona-news-25.pdf", "Enter opens one")
    r.key("End", "Down")
    r.wait_for(lambda: "sona-news-05" in r.last_focus() or r.key("Down"), "Down at the end: the next ones")
    r.key("Escape")
    r.to_chat("Book Club")
    r.key("ctrl+m")
    r.press_to("Down", "list item|Links", 14)
    r.key("Return")
    r.expect("FOCUS list item|", "links")
    r.key("ctrl+o")
    r.expect("OPEN https://sonalinux.com/book-club", "Control+O opens one")
    r.key("Escape")


def back_and_forward(r):
    """Alt+Left goes back, from everything; Alt+Right forward again."""
    r.open_chat("Alice Example")
    r.open_chat("Book Club")
    for key, page in (("ctrl+i", "PAGE info"), ("ctrl+m", "PAGE media"), ("ctrl+n", "PAGE page")):
        r.key(key)
        r.expect(page, key)
        r.settle()
        r.key("alt+Left")
        r.expect("PAGE chat", "Alt+Left: back to the chat")
    r.key("alt+Left")
    r.expect("FOCUS list|Messages in Alice Example", "and to the chat before it")
    r.key("alt+Right")
    r.expect("FOCUS list|Messages in Book Club", "Alt+Right: forward again")
    r.key("alt+Right")
    r.expect("SAY There is nothing to go forward to.", "the last one")
    r.key("Escape")
    r.expect("PAGE none", "closed")
    r.key("alt+Right")
    r.expect("FOCUS list|Messages in Book Club", "Alt+Right opens it again")
    r.key("alt+6")
    r.expect("SAY This chat has no topics.", "Alt+6 in a chat without topics")
    r.key("ctrl+d")
    r.expect("SAY Nothing is being recorded.", "Control+D with no recording")


def bots_of_a_group(r):
    """Two bots: their commands say whose they are."""
    bots = [{"@type": "botCommands", "bot_user_id": uid, "commands": [
        {"@type": "botCommand", "command": command, "description": words}]}
        for uid, command, words in ((BOT, "quiz", "A new question"), (7, "gif", "A moving picture"))]
    r.inject({"@type": "standinSet", "what": "bots", "key": -100, "value": bots})
    # A number as the key of JSON would be a string: the stand-in keeps it.
    r.key("Escape", "Escape")
    r.open_chat("Book Club")
    r.key("ctrl+i")
    r.expect("SAY Book Club A group", "its info, which has the bots")
    r.key("Escape", "alt+d")
    r.type("/")
    r.expect("SAY /quiz@quiz_test_bot, A new question, 1 of 2.", "a slash: whose command it is")
    r.key("Down")
    r.expect("SAY /gif@gif, A moving picture, 2 of 2", "the other bot's")
    r.key("Tab")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("text", {}).get("text", "").startswith("/gif@gif"),
                "sent to that bot")


def joining(r):
    """What Telegram says when you want to come in."""
    for kind, words in (("chatJoinResultDeclined", "You were not let in."),
                        ("chatJoinResultGuardBotApprovalRequired", "A bot has to let you in. Write to it first.")):
        answer = {"@type": kind}
        if "Bot" in kind:
            answer.update(bot_user_id=BOT, query_id="1")
        r.answer_next("joinChatByInviteLink", answer)
        r.follow("https://t.me/+AudioGames")
        r.sure("Join")
        r.expect("SAY " + words, words)


def scheduled(r):
    """A message for later is deleted after all."""
    r.open_chat("Alice Example")
    r.key("alt+d")
    r.type("Not today")
    r.press_to("Tab", "button|Send options")
    r.choose("Send later...", key="space")
    r.expect("|Day", "a day", kind="FOCUS")
    r.tab_to("text|Time")
    r.key("Return")
    r.requested("sendMessage", lambda q: (q["options"] or {}).get("scheduling_state"), "for later")
    r.options("Scheduled messages")
    r.expect("TITLE Scheduled messages", "their page")
    r.expect("FOCUS list item|", "with it")
    r.press("Delete...")
    r.sure("Delete")
    r.expect("SAY Deleted.", "deleted")
    r.expect("SAY Nothing is waiting to be sent.", "there are no more")
    r.key("Escape")


def closing(r):
    """The window closes while you record: nothing is sent, and the next
    start shows it again."""
    r.open_chat("Alice Example")
    before = len(r.asked("sendMessage"))
    r.key("ctrl+r")
    r.expect("RECORDING started", "recording")
    r.key("ctrl+w")
    r.expect("SAY Voice message thrown away.", "Control+W throws it away")
    r.wait_for(lambda: not r.xdo("search", "--onlyvisible", "--name", "^Sona Telegram$"), "and the window is gone")
    if len(r.asked("sendMessage")) != before:
        driver.fail("the recording was sent")
    r.program().wait(driver.TIMEOUT)
    r.focus()
    r.on("list item|", "started again: the window, where you were")


def mouse(r):
    """The right button on a chat: the menu of that chat, not of the one
    that is selected."""
    r.key("alt+1", "Home")
    r.on("list item|Stories, ", "at the first row")
    top_row = r.last_focus()
    r.xdo("mousemove", "--window", r.focus(), "120", "300", "click", "3")
    r.expect("FOCUS list item|", "the right button on another chat")
    clicked = r.last_focus()
    if clicked == top_row:
        driver.fail("the click was on the first row: " + clicked)
    r.key("Down")
    r.expect("FOCUS menu item|", "its menu is open")
    r.key("Escape")
    r.expect("FOCUS " + clicked, "Escape: at that chat")
    r.xdo("mousemove", "--window", r.focus(), "120", "300", "click", "1")
    # Which chat is there depends on how large the letters are.
    if "Sona Users" in clicked:
        r.expect("SAY Topics of Sona Users", "the left button opens it")
    else:
        r.expect("FOCUS list|Messages in ", "the left button opens it")


def run(r):
    r.open()
    driver.through(r, older_and_newer, folder_later, gone_messages, not_all, progress, pictures, back_and_forward,
                   bots_of_a_group, joining, scheduled, closing, mouse)


if __name__ == "__main__":
    driver.main(run, __doc__)
