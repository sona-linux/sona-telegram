#!/usr/bin/env python3
"""Telegram's own links, given to the program that runs: to a message, a
bot, stickers, a chat folder, a proxy, and what is no link it knows; and
phone numbers. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_links.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOT, M, TALK, USERS  # noqa: E402


def message(r):
    r.follow("https://t.me/sonausers/421")
    r.requested("getMessageLinkInfo", lambda q: q["url"].endswith("sonausers/421"), "a link to a message")
    r.expect("FOCUS list|Messages in Sona Users", "opens its chat")
    r.expect("FOCUS list item|Bob Example: My sound is gone", "at the message")
    r.requested("openChat", lambda q: q["chat_id"] == USERS, "it is open")


def bot(r):
    """A link that starts a bot tells it something: it asks first, but for
    bots that Telegram says may start by themselves."""
    link = "https://t.me/quiz_test_bot?start="
    r.follow(link + "level1")
    r.expect("FOCUS list|Messages in Quiz Bot", "a link to a bot opens its chat")
    r.expect("FOCUS button|Cancel", "and asks")
    if r.asked("sendBotStartMessage"):
        driver.fail("the bot was started before you said so")
    r.key("Escape")
    r.on("list item|", "Cancel: its messages")
    r.follow(link + "level2")
    r.expect("FOCUS button|Cancel", "once more")
    r.tab_to("button|Start", back=True)
    r.key("Return")
    r.requested("sendBotStartMessage", lambda q: q["bot_user_id"] == BOT and q["parameter"] == "level2",
                "Start tells it what the link says")
    r.world_is("started", ["quiz_test_bot"])
    r.follow(link + "level3")
    r.requested("sendBotStartMessage", lambda q: q["parameter"] == "level3", "one that may start by itself does")
    if [q["parameter"] for q in r.asked("sendBotStartMessage")] != ["level2", "level3"]:
        driver.fail("Cancel started it too")


def person(r):
    """A link that somebody made of themselves."""
    r.follow("https://t.me/contact/erin-token")
    r.requested("searchUserByToken", lambda q: q["token"] == "erin-token", "a link to a person")
    r.expect("FOCUS list|Messages in Erin Public", "opens the chat with them")
    r.key("alt+t")
    r.expect("SAY Erin Public", "it is Erin")
    r.follow("https://t.me/contact/old-token")
    r.expect("SAY That link does not work any more.", "one that has ended: said")


def stickers(r):
    r.follow("https://t.me/addstickers/SadDog")
    r.expect("FOCUS button|Cancel", "a link to stickers asks")
    r.tab_to("button|Add", back=True)
    r.key("Return")
    r.requested("searchStickerSet", lambda q: q["name"] == "SadDog", "looked for by their name")
    r.requested("changeStickerSet", lambda q: str(q["set_id"]) == "7002" and q["is_installed"], "and added")
    r.expect("SAY Added.", "said")


def folder(r):
    r.follow("https://t.me/addlist/Reading1")
    r.expect("FOCUS list item|Sona News Chat", "a link to a chat folder: its chats, all chosen")
    r.tab_to("button|Add")
    r.key("Return")
    r.requested("addChatFolderByInviteLink", lambda q: q["chat_ids"] == [TALK], "added")
    r.expect("SAY Folder added.", "said")


def proxy(r):
    r.follow("https://t.me/proxy?server=proxy.example&port=443&secret=0123456789abcdef0123456789abcdef")
    r.expect("FOCUS button|Cancel", "a link to a proxy asks first")
    if r.asked("addProxy"):
        driver.fail("the proxy was added before you said so")
    r.tab_to("button|Use it", back=True)
    r.key("Return")
    r.requested("addProxy", lambda q: q["proxy"]["server"] == "proxy.example" and q["proxy"]["port"] == 443, "added")


def other(r):
    r.follow("tg://something?new=1")
    r.expect("SAY Telegram does not know this link.", "a link that Telegram does not know")
    r.never("OPEN ")        # it would come back to Sona Telegram, for ever


def numbers(r):
    """A phone number in a message."""
    r.open_chat("Quiz Bot")
    number = "+1 555 555 0102"
    r.inject({"@type": "standinNewMessage", "chat_id": BOT, "id": M(1400), "sender": BOT, "content": {
        "@type": "messageText", "text": {"@type": "formattedText", "text": "Call " + number, "entities": [
            {"@type": "textEntity", "offset": 5, "length": len(number),
             "type": {"@type": "textEntityTypePhoneNumber"}}]}}})
    r.expect("SAY Call +1 555 555 0102", "a phone number, from the bot that is open")
    r.key("alt+2")
    r.expect("FOCUS list item|Call +1 555 555 0102", "at it")
    r.key("space")
    r.requested("searchUserByPhoneNumber", lambda q: q["phone_number"] == number, "Space on a phone number")
    r.expect("FOCUS list|Messages in Alice Example", "opens the chat with who has it")
    r.key("alt+t")
    r.expect("SAY Alice Example", "it is Alice")
    r.requested("createPrivateChat", lambda q: q["user_id"] == ALICE, "their chat")


def run(r):
    r.open()
    driver.through(r, message, bot, person, stickers, folder, proxy, other, numbers)


if __name__ == "__main__":
    driver.main(run, __doc__)
