#!/usr/bin/env python3
"""The rarer things in the menu of a message: a voice message as words,
changing a message and a caption, links to messages, who has seen it,
reporting, ending a poll, sticker sets, logging in on a website, deleting all of somebody's
messages, and joining. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_actions.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, BOT, CLUB, M, ME, NEWS, TALK, USERS, photo, sticker, text  # noqa: E402


def as_words(r):
    r.open_chat("Alice Example")
    r.at("Voice message, 7 seconds")
    r.choose("Write down what it says")
    r.expect("SAY Telegram is listening to it.", "a voice message as words")
    r.requested("recognizeSpeech", lambda q: q["chat_id"] == ALICE and q["message_id"] == M(14), "asked for")
    r.expect("SAY It says: See you at six.", "and said when they come")
    r.key("Up", "Down")
    r.expect("See you at six.", "the message has them too", kind="FOCUS")
    r.choose("Write down what it says")
    r.expect("SAY It says: See you at six.", "once more: said at once")
    if len(r.asked("recognizeSpeech")) != 1:
        driver.fail("Telegram was asked twice")


def captions(r):
    """The words with a photo, changed and taken away."""
    folder = os.path.join(r.tmp, "home", "Pictures")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "plan.txt"), "w") as f:
        f.write("one\n")
    r.key("ctrl+o")
    r.choose_file(os.path.join(folder, "plan.txt"))
    r.expect("FOCUS text|Caption", "a file with words")
    r.type("The old plan")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("SAY Sending 1 file.", "sent")
    r.key("alt+2")
    r.expect("FOCUS list item|You, not seen: File: plan.txt, 4 bytes: The old plan. Sent ", "your file")
    r.key("BackSpace")
    r.expect("FOCUS text|Message, editing your message", "Backspace: its words, to change")
    r.key("ctrl+a")
    r.type("The new plan")
    r.key("Return")
    r.requested("editMessageCaption", lambda q: q["caption"]["text"] == "The new plan", "Enter saves them")
    r.expect("SAY Saved.", "said")
    r.key("alt+2")
    r.expect("FOCUS list item|You, not seen: File: plan.txt, 4 bytes: The new plan. Edited. Sent ", "the message has them")


def editing(r):
    """What a changed message keeps: how its link is shown, and where the
    words of a photo stand. A message that is one emoji."""
    def mine(number, content, words):
        r.new(ALICE, number, content, sender=ME, is_outgoing=True)
        r.key("alt+2", "End")
        r.wait_for(lambda: words in r.last_focus() or r.key("End"), "your message: " + words)
        r.key("BackSpace")
        r.expect("FOCUS text|Message, editing your message", "to change")
    r.open_chat("Alice Example")
    look = {"@type": "linkPreviewOptions", "is_disabled": False, "url": "https://sona.example/new",
            "force_small_media": True, "force_large_media": False, "show_above_text": True}
    mine(1620, {"@type": "messageText", "text": text("Read https://sona.example/new now"), "link_preview_options": look},
         "Read https://sona.example/new now")
    r.key("End")
    r.type(" please")
    r.key("Return")
    r.requested("editMessageText", lambda q: q["input_message_content"]["text"]["text"].endswith("now please")
                and q["input_message_content"]["link_preview_options"] == look, "its link is shown as it was")
    r.expect("SAY Saved.", "said")
    r.key("alt+2")
    r.expect("now please", "at the message", kind="FOCUS")
    r.key("BackSpace")
    r.expect("FOCUS text|Message, editing your message", "to change once more")
    r.key("ctrl+a")
    r.type("Nothing to read")
    r.key("Return")
    r.requested("editMessageText", lambda q: q["input_message_content"]["text"]["text"] == "Nothing to read"
                and not q["input_message_content"].get("link_preview_options"), "without the link: nothing about it")
    r.expect("SAY Saved.", "said")
    mine(1621, {"@type": "messagePhoto", "photo": photo(8621, 5000), "caption": text("From the hill"),
               "show_caption_above_media": True, "has_spoiler": False, "is_secret": False}, "From the hill")
    r.key("ctrl+a")
    r.type("From the bridge")
    r.key("Return")
    r.requested("editMessageCaption", lambda q: q["caption"]["text"] == "From the bridge" and q[
        "show_caption_above_media"], "the words of a photo stay above it")
    r.expect("SAY Saved.", "said")
    mine(1622, {"@type": "messageAnimatedEmoji", "emoji": "\U0001F389", "animated_emoji": {
        "@type": "animatedEmoji", "sticker": sticker(8622, "\U0001F389"), "sticker_width": 512, "sticker_height": 512,
        "fitzpatrick_type": 0}}, "\U0001F389")
    r.key("End")
    r.type(" for you")
    r.key("Return")
    r.requested("editMessageText", lambda q: q["input_message_content"]["text"]["text"] == "\U0001F389 for you",
                "one emoji can be changed like other words")
    r.expect("SAY Saved.", "said")


def seen(r):
    """Who has seen it, in a group."""
    r.open_chat("Book Club")
    r.key("alt+d")
    r.type("I bring the tea")
    r.key("Return")
    r.expect("SAY Sent.", "a message in a group")
    r.key("alt+2")
    r.expect("FOCUS list item|You", "at it")
    r.choose("Seen by...")
    r.expect("SAY Seen by Alice Example ", "who has seen it, and when")
    r.requested("getMessageViewers", lambda q: q["chat_id"] == CLUB, "from Telegram")
    r.choose("React...")
    r.choose("red heart", key="")
    r.expect("SAY Your reaction: red heart.", "a reaction")
    r.key("alt+w")
    r.expect("Reactions: You \u2764", "Alt+W says whose reactions there are", kind="SAY")
    r.requested("getMessageAddedReactions", lambda q: q["chat_id"] == CLUB, "from Telegram")


def talk(r):
    """In a big group: a reply to something old, a link, reporting."""
    r.inject({"@type": "standinNewMessage", "chat_id": TALK, "id": M(260), "sender": BOB, "text": "I was there",
              "reply_to": {"@type": "messageReplyToMessage", "chat_id": TALK, "message_id": M(100)}})
    r.open_chat("Sona News Chat")
    r.press_to("End", "Bob Example: Replying to ", 10, "End, until the newest one")
    r.key("Left")
    r.requested("getRepliedMessage", lambda q: q["chat_id"] == TALK and q["message_id"] == M(260),
                "Left on a reply to something old asks for it")
    r.expect("SAY Alice Example: Talk number 1. Received ", "and says it")
    r.twice("Left")
    r.expect("FOCUS list item|Alice Example: Talk number 1.", "Left twice goes there")
    r.choose("Copy its link")
    r.requested("getMessageLink", lambda q: q["message_id"] == M(100), "a link to a message")
    r.expect("COPIED https://t.me/c/201/100", "copied")
    r.expect("SAY Link copied. Only members of this chat can open it.", "and who can open it")
    r.choose("Report...")
    r.expect("FOCUS list item|Spam", "Report: Telegram asks what is wrong")
    r.press_to("Down", "list item|Something else", 2)
    r.key("Return")
    r.expect("FOCUS text|What is wrong", "and wants words for it")
    r.type("It is a test")
    r.tab_to("button|Report")
    r.key("Return")
    r.requested("reportChat", lambda q: q["option_id"] == "Mg==" and q["text"] == "It is a test" and q[
        "message_ids"] == [M(100)], "reported")
    r.expect("SAY Reported. Thank you.", "said")
    r.choose("Who sent it", "Alice Example's info")
    r.expect("SAY Alice Example A private chat", "who sent it: their info")
    r.key("Escape")
    r.expect("PAGE chat", "Escape: back in the group")


def poll(r):
    """Your own poll, ended."""
    r.open_chat("Sona News, channel")
    r.at("Sona News: Poll: Which reader do you use?", "Up")
    r.choose("Stop the poll...")
    r.expect("FOCUS button|Cancel", "ending a poll asks first")
    r.tab_to("button|Stop it", back=True)
    r.key("Return")
    r.requested("stopPoll", lambda q: q["chat_id"] == NEWS and q["message_id"] == M(49), "ended")
    r.expect("SAY The poll is over.", "said")
    r.choose("Copy its link")
    r.expect("COPIED https://t.me/sonanews/49", "the link of a public channel")
    r.expect("SAY Link copied.", "said")


def stickers(r):
    r.open_chat("Bob Example")
    r.key("Home")
    r.at("Sticker \U0001F602")
    r.choose("Its sticker set...")
    r.expect("FOCUS button|Cancel", "a set that you have")
    r.tab_to("button|Take away", back=True)
    r.key("Return")
    r.requested("changeStickerSet", lambda q: str(q["set_id"]) == "7001" and not q["is_installed"], "taken away")
    r.expect("SAY Taken away.", "said")
    r.choose("Its sticker set...")
    r.tab_to("button|Add", back=True)
    r.key("Return")
    r.requested("changeStickerSet", lambda q: str(q["set_id"]) == "7001" and q["is_installed"], "and back again")
    r.expect("SAY Added.", "said")


def website(r):
    """A bot's button that logs you in somewhere."""
    r.open_chat("Quiz Bot")
    r.press_to("Up", "list item|What is the capital of France?")
    r.choose("Buttons", "Log in to the site")
    r.expect("FOCUS button|Cancel", "logging in on a website asks first")
    r.tab_to("button|Log in", back=True)
    r.key("Return")
    r.requested("getLoginUrl", lambda q: q["chat_id"] == BOT and q["button_id"] == 7 and not q["allow_write_access"],
                "Telegram makes the address")
    r.expect("OPEN https://quiz.example/login?id=1&hash=abc", "which opens")
    r.choose("Buttons", "Quiz a friend")
    r.expect("FOCUS text|Message", "a button that puts words in the box")
    r.on("text|Message", "the keyboard is there")
    r.requested("getInlineQueryResults", lambda q: q["query"] == "paris", "and the bot is asked")


def all_from(r):
    """In a group that you run: everything from somebody."""
    r.key("alt+d")
    r.to_chat("Sona Users")
    r.choose("Open")
    r.expect("TITLE Topics of Sona Users", "a group with topics")
    r.tab_to("button|All messages of the group")
    r.key("space")
    r.expect("FOCUS list|Messages in Sona Users", "as one chat")
    r.expect("FOCUS list item|", "with the keyboard in it")
    r.press_to("End", "Bob Example: That was it", 5)
    r.choose("Who sent it", "Delete all messages from Bob Example...")
    r.expect("FOCUS button|Cancel", "asks first")
    r.tab_to("button|Delete them", back=True)
    r.key("Return")
    r.requested("deleteChatMessagesBySender", lambda q: q["chat_id"] == USERS and q["sender_id"]["user_id"] == BOB,
                "all their messages")
    r.expect("SAY Deleted.", "said")
    r.expect("FOCUS list item|Carol Sample: ", "the keyboard goes to the message beside")


def joining(r):
    """A channel that you found by its link: read, then joined."""
    r.inject({"@type": "updateSupergroup", "supergroup": {
        "@type": "supergroup", "id": 201, "is_channel": False, "member_count": 12, "has_linked_chat": True,
        "join_to_send_messages": True, "status": {"@type": "chatMemberStatusLeft"}}})
    r.open_chat("Sona News Chat")
    r.tab_to("button|Join")
    r.key("space")
    r.requested("joinChat", lambda q: q["chat_id"] == TALK, "the button Join, where the message box would be")


def run(r):
    r.open()
    driver.through(r, as_words, captions, editing, seen, talk, poll, stickers, website, all_from, joining)


if __name__ == "__main__":
    driver.main(run, __doc__)
