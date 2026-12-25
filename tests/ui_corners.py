#!/usr/bin/env python3
"""The rarer parts of the chat list and of a chat: the archive's own menu,
several chats at once, no folders, places in a chat, messages that go
while you are on them, days, what goes wrong, menus for several messages,
a bot's rarer buttons, and links. One of the window tests: ui_test.py
runs them all.

    python3 tests/ui_corners.py tests/standin_td.py [COMMAND]
"""

import datetime
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOB, BOT, CLUB, DAVE, M, NEWS, TALK  # noqa: E402
from ui_coming import new  # noqa: E402


def fail_next(r, kind, message, code=400):
    """The next request of this kind goes wrong."""
    r.inject({"@type": "standinFail", "kind": kind, "message": message, "code": code})
    time.sleep(0.4)


def gone(r, chat_id, *numbers):
    """Messages that somebody deleted for everyone."""
    r.inject({"@type": "updateDeleteMessages", "chat_id": chat_id, "message_ids": [M(n) for n in numbers],
              "is_permanent": True, "from_cache": False})


def follow(r, address):
    r.program(address).wait(driver.TIMEOUT)


def options(r, *names):
    """An entry of More options, the button by the chat's name."""
    r.tab_to("button|More options", back=True)
    r.choose(*names, key="space")


def nothing_yet(r):
    """Before any chat was open, and the first row's own menu."""
    r.key("ctrl+Tab")
    r.expect("SAY There is no other chat to go back to.", "Control+Tab, with no chat before this one")
    r.key("ctrl+f")
    r.expect("FOCUS text|Search", "Control+F with no chat open: the search of everything")
    r.key("Escape")
    r.on("list item|", "Escape: the chats")
    r.key("Home")
    r.expect("FOCUS list item|Archived chats", "the archive's row")
    words = r.entries()
    if words != ["Open", "Mark all as read"]:
        driver.fail("the menu of the archive's row: %s" % words)
    r.choose("Mark all as read")
    r.requested("readChatList", lambda q: q["chat_list"]["@type"] == "chatListArchive", "the archive, all read")
    r.expect("SAY All marked as read.", "said")
    r.choose("Open")
    r.expect("SAY Archived chats.", "its menu opens the archive")
    r.expect("FOCUS list item|Dave Stranger", "with its chat")
    r.key("Home")
    r.choose("Back to all chats")
    r.expect("FOCUS list item|", "and the first row there leads back")
    r.to_chat("Quiz Bot")
    r.key("Tab")
    r.expect("FOCUS button|Open chat", "the button Open chat")
    r.key("space")
    r.expect("FOCUS list|Messages in Quiz Bot", "opens it")


def one_chat(r):
    """Muted until a time; emptied for both."""
    r.to_chat("Alice Example")
    r.choose("Mute", "Until a time...")
    r.on("toggle button|Day", "until when: the day", "Mute until")
    r.key("space", "Down", "Return", "Tab")
    r.expect("FOCUS text|Time", "and the time")
    r.key("ctrl+a")
    r.type("3:05 PM")
    r.key("Return")
    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
    r.expect("SAY Muted until %s" % tomorrow.strftime("%B"), "muted until then")
    r.requested("setChatNotificationSettings", lambda q: q["chat_id"] == ALICE and 0 < q["notification_settings"][
        "mute_for"] < 48 * 3600, "at Telegram")
    r.choose("Unmute")
    r.choose("Clear the history...")
    r.tab_to("button|Clear for everyone")
    r.key("Return")
    r.requested("deleteChatHistory", lambda q: q["chat_id"] == ALICE and q["revoke"] and not q["remove_from_chat_list"],
                "emptied for both")
    r.expect("SAY Cleared.", "said")
    r.key("Return")
    r.expect("SAY No messages yet.", "it is empty")
    r.on("text|Message", "the message box has the keyboard")
    r.key("alt+2")
    r.expect("SAY No messages yet.", "Alt+2, with no message there")
    r.key("Escape")


def deleting_several(r):
    r.to_chat("Quiz Bot")
    r.key("ctrl+space")
    r.expect("SAY Chosen. 1 chat in all.", "one")
    r.key("ctrl+space")
    r.expect("SAY No chats chosen.", "Control+Space again: none")
    r.key("ctrl+space")
    r.to_chat("Sona News Chat")
    r.key("ctrl+space")
    r.expect("SAY Chosen. 2 chats in all.", "two")
    r.key("Delete")
    r.expect("FOCUS button|Cancel", "Delete asks first")
    r.tab_to("button|Delete")
    r.key("Return")
    r.requested("leaveChat", lambda q: q["chat_id"] == TALK, "the group is left")
    r.requested("deleteChatHistory", lambda q: q["chat_id"] == BOT and q["remove_from_chat_list"] and not q["revoke"],
                "the private chat goes from your list only")
    r.expect("SAY 2 chats deleted.", "said")
    r.on("list item|", "the keyboard is on a chat that is there")


def no_folders(r):
    """The folder you are in goes; no folders, and no archive."""
    r.key("ctrl+2")
    r.expect("SAY Family.", "in a folder")
    r.expect("FOCUS list item|", "at its first chat")
    family = {"@type": "chatFolderInfo", "id": 1, "is_shareable": True, "icon": {
        "@type": "chatFolderIcon", "name": "Custom"}, "name": {
            "@type": "chatFolderName", "text": world.text("Family")}}
    r.inject({"@type": "updateChatFolders", "main_chat_list_position": 0, "chat_folders": [
        dict(family, id=2, name=dict(family["name"], text=world.text("Channels")))]})
    r.expect("SAY That folder is not there any more. All chats.", "deleted on another device: said")
    r.expect("FOCUS list item|", "the keyboard is on one of all chats")
    r.key("alt+4")
    r.expect("FOCUS page tab|All chats", "on the folders")
    r.inject({"@type": "updateChatFolders", "main_chat_list_position": 0, "chat_folders": [family]})
    r.settle()
    r.wait_for(lambda: r.key("Right") or r.last_focus().startswith("page tab|Family"),
               "other folders: the keyboard stays on the folders")
    r.inject({"@type": "updateChatFolders", "chat_folders": [], "main_chat_list_position": 0})
    r.expect("SAY That folder is not there any more. All chats.", "none left: said")
    r.on("list item|", "and the keyboard goes to the chats")
    for key in ("alt+4", "ctrl+shift+Down"):
        r.key(key)
        r.expect("SAY You have no chat folders. Settings, Chat folders, makes one.", key + " with no folders")
    r.inject({"@type": "updateChatPosition", "chat_id": DAVE, "position": {
        "@type": "chatPosition", "list": {"@type": "chatListArchive"}, "order": "0", "is_pinned": False}})
    r.wait_for(lambda: r.key("End", "Home") or "Archived chats" not in r.last_focus(), "nothing is archived: no such row")
    r.key("ctrl+9")
    r.expect("SAY You have no archived chats.", "Control+9 with no archive")


def places(r):
    """Keys that go to a part of the chat, also from a page over it."""
    r.open_chat("Bob Example")
    r.key("alt+3")
    r.expect("SAY There are no unread messages here.", "Alt+3 with nothing new")
    new(r, BOB, 1000, "Something new", BOB)
    r.key("End", "alt+1")
    new(r, BOB, 1001, "And something else", BOB)
    r.settle()
    r.key("ctrl+j")
    r.expect("TITLE Downloads", "a page over the chat")
    r.key("alt+5")
    r.expect("FOCUS button|Bob Example, ", "Alt+5: the chat's name, and the chat is there")
    r.key("ctrl+j")
    r.expect("TITLE Downloads", "a page again")
    r.key("alt+3")
    r.expect("FOCUS list item|", "Alt+3: a message of the chat")
    r.key("ctrl+f")
    r.expect("FOCUS text|Search this chat", "Control+F")
    r.key("Return")
    r.expect("SAY Type what to look for.", "Enter with nothing typed")
    r.key("F3")
    r.expect("SAY Search first, with Control+F.", "F3 with nothing found")
    r.key("Escape")
    r.expect("FOCUS list item|", "Escape: the messages")
    # What the search on the left finds, in the chat that is open already.
    r.key("ctrl+e")
    r.type("guten")
    r.expect("SAY 1 message found.", "found in the chat that is open")
    r.key("Down", "Return")
    r.expect("FOCUS list item|Guten Tag, wie geht es dir?", "Enter goes to it")
    r.key("ctrl+e", "Escape")
    r.expect("SAY Search cleared.", "the search is over")


def deleted(r):
    """Messages that go while you are on them."""
    r.key("alt+2")
    r.press_to("Up", "list item|The end is", 24)
    gone(r, BOB, 788)
    r.expect("FOCUS list item|", "the message you are on is deleted")
    if "all" not in r.last_focus():
        driver.fail("the keyboard should be at the call after it, not on " + r.last_focus())
    r.open_chat("Book Club")
    r.press_to("shift+Tab", "button|Pinned message: ", 8)
    gone(r, CLUB, 37)
    r.wait_for(lambda: "Pinned message" not in r.last_focus() or r.key("Tab"), "a pinned message goes: its button too")
    new(r, CLUB, 500, "Yes to that", BOB, reply_to={"@type": "messageReplyToMessage", "chat_id": CLUB,
                                                    "message_id": M(37)})
    r.expect("SAY Bob Example: ", "a reply to it")
    r.key("alt+2")
    r.expect("FOCUS list item|Bob Example: ", "at the reply")
    r.key("Left")
    r.expect("SAY The message it replies to is not there any more.", "Left says that it is gone")


def days(r):
    """A day before the chat began, and one that has not come."""
    r.key("alt+2")
    for day, focus, words in (("1/1/2020", "Yesterday", ""), ("12/31/2099", "Bob Example: ", "")):
        options(r, "Go to a day...")
        r.expect("FOCUS text|Day", "Go to a day")
        r.type(day)
        r.key("Return")
        r.expect("FOCUS list item|", day)
    r.expect("SAY There is nothing from that day on. This is the last message before it.", "said")


def errors(r):
    """What Telegram can't do is said, and the keyboard stays somewhere."""
    r.key("Escape")
    r.to_chat("Alice Example")
    fail_next(r, "getChatHistory", "CHANNEL_PRIVATE")
    r.key("Return")
    r.expect("SAY ", "messages that can't be loaded: why")
    if "CHANNEL_PRIVATE" in r.lines()[r.seen - 1]:
        driver.fail("Telegram's own word is said: " + r.lines()[r.seen - 1])
    r.key("Escape")
    r.on("list item|Alice Example", "Escape: the chats")
    r.open_chat("Book Club")


def several_messages(r):
    """The menus of a line, and of several messages."""
    r.open_chat("Bob Example")
    r.key("Home")
    r.expect("FOCUS list item|", "the line of a day")
    r.choose("Say this again")
    r.expect("SAY ", "says it again")
    r.press_to("Down", "list item|Guten Tag", 20)
    r.key("space")
    r.expect("SAY Guten Tag, wie geht es dir?", "Space on plain words says them again")
    r.press("Message options")
    r.expect("FOCUS menu item|React...", "the button Message options opens its menu")
    r.choose("Copy", key="")
    r.expect("COPIED Guten Tag, wie geht es dir?", "which does what it says")
    r.key("shift+Tab", "ctrl+space")
    r.expect("SAY Chosen. 1 message in all.", "one chosen")
    r.key("ctrl+space")
    r.expect("SAY No messages chosen.", "and not")
    r.key("ctrl+space")
    r.press_to("Up", "list item|GIF", 5)
    r.key("ctrl+space")
    r.expect("SAY Chosen. 2 messages in all.", "two chosen")
    words = r.entries()
    if words != ["Forward 2 messages...", "Copy 2 messages", "Save the files", "Delete 2 messages...",
                 "Choose this one too, or not", "Stop choosing"]:
        driver.fail("the menu for several messages: %s" % words)
    r.choose("Copy 2 messages")
    r.expect(" PM: GIF Bob Example, " if " PM" in r.last_focus() else " AM: GIF Bob Example, ",
             "both copied, with who wrote them and when, once", kind="COPIED")
    r.expect("SAY 2 messages copied.", "said")


def reactions(r):
    r.open_chat("Bob Example")
    r.key("alt+2")
    r.press_to("Up", "list item|Guten Tag", 20)
    r.choose("React...")
    r.choose("Others...", key="")
    r.expect("FOCUS list item|", "more reactions to choose from")
    r.press_to("Down", "list item|folded hands", 12)
    r.key("Return")
    r.requested("addMessageReaction", lambda q: q["reaction_type"]["emoji"] == "\U0001F64F", "one of the others")
    r.expect("SAY Your reaction: folded hands.", "said")


def pinning(r):
    """Pinned for everybody in a channel, and in your own notes."""
    r.open_chat("Sona News, channel")
    r.choose("Pin...")
    r.expect("FOCUS button|Cancel", "pinning in a channel asks how")
    r.tab_to("button|Pin quietly", back=True)
    r.key("Return")
    r.requested("pinChatMessage", lambda q: q["chat_id"] == NEWS and q["disable_notification"], "quietly")
    r.expect("SAY Pinned.", "said")
    options(r, "Pinned messages...")
    r.expect("TITLE Pinned messages", "all that is pinned")
    r.expect("FOCUS list item|", "in a list")
    r.key("Return")
    r.expect("FOCUS list item|Sona News: ", "Enter: the message in the chat")
    options(r, "Pinned messages...")
    r.expect("TITLE Pinned messages", "and the page again")
    r.press("Unpin")
    r.requested("unpinChatMessage", lambda q: q["chat_id"] == NEWS, "one unpinned from there")
    r.expect("SAY Unpinned.", "said")
    r.key("ctrl+0")
    r.expect("FOCUS text|Message", "Saved Messages")
    r.type("Buy milk")
    r.key("Return")
    r.expect("SAY Sent.", "a note")
    r.key("alt+2")
    r.expect("FOCUS list item|You: Buy milk", "at it")
    r.choose("Pin...")
    r.expect("SAY Pinned.", "in your own notes nothing is asked")


def bot_buttons(r):
    """Buttons that want a password, a game, somebody, or nothing."""
    r.inject({"@type": "standinNewMessage", "chat_id": BOT, "id": M(1500), "sender": BOT, "content": {
        "@type": "messageGame", "game": {"@type": "game", "id": "5", "short_name": "snake", "title": "Snake",
                                         "text": world.text(""), "description": "Eat and grow",
                                         "photo": world.photo(590, 1000)}},
              "more": {"reply_markup": {"@type": "replyMarkupInlineKeyboard", "rows": [world.inline_row(
                  ("Play", "CallbackGame", {}), ("Give it away", "CallbackWithPassword", {"data": "eA=="}),
                  ("Who made it", "User", {"user_id": ALICE}), ("Later", "Disabled", {}), ("Pay", "Buy", {}))]}}})
    r.open_chat("Quiz Bot")
    r.on("list item|Game: Snake. ", "a game")
    r.choose("Buttons", "Play")
    r.requested("getCallbackQueryAnswer", lambda q: q["payload"] == {
        "@type": "callbackQueryPayloadGame", "game_short_name": "snake"}, "its button")
    r.expect("OPEN https://quiz.example/snake", "opens it in the browser")
    r.choose("Buttons", "Give it away")
    r.expect("FOCUS password text|Password", "a button that wants your two-step password")
    r.key("Escape")
    r.choose("Buttons", "Give it away")
    r.type("banana")
    r.key("Return")
    r.requested("getCallbackQueryAnswer", lambda q: q["payload"].get("password") == "banana", "the bot gets it")
    r.expect("SAY It is Alice's now.", "and answers")
    r.choose("Buttons", "Later")
    r.expect("SAY This button is switched off.", "one that is off")
    r.choose("Buttons", "Pay")
    r.expect("SAY This button needs one of Telegram's own programs.", "one that can't be done here")
    r.choose("Buttons", "Who made it")
    r.expect("FOCUS list|Messages in Alice Example", "one that opens a chat")


def not_so(r):
    """A voice message that can't be written down; a vote that stands;
    what can't be deleted."""
    r.open_chat("Bob Example")
    note = {"@type": "messageVoiceNote", "is_listened": True, "voice_note": world.voice(591, 4), "caption": world.text("")}
    new(r, BOB, 1010, note, BOB)
    r.expect("SAY Voice message, 4 seconds", "one comes")
    r.key("alt+2")
    r.expect("FOCUS list item|Voice message, 4 seconds", "a voice message")
    fail_next(r, "recognizeSpeech", "PREMIUM_ACCOUNT_REQUIRED")
    r.choose("Write down what it says")
    r.expect("SAY ", "one that can't be written down")
    r.never("Telegram is listening", 0.5)
    r.choose("Write down what it says")
    r.expect("SAY Telegram could not write it down. It could not make out the words.", "or Telegram gives up")
    poll = world.poll("12", "Tea or coffee?", ("Tea", "Coffee"), 1)
    poll["options"][0].update(is_chosen=True, voter_count=1, vote_percentage=100)
    new(r, BOB, 1011, {"@type": "messagePoll", "poll": dict(poll, allows_revoting=False), "description": world.text("")},
        BOB)
    r.expect("SAY Poll: Tea or coffee? Choices: Tea, 100 percent, your vote", "a poll")
    r.key("alt+2")
    r.expect("FOCUS list item|Poll: Tea or coffee?", "where a vote stands")
    r.key("space")
    r.expect("SAY You voted already.", "Space says so")
    r.inject({"@type": "standinCan", "id": M(1012), "can": {
        "can_be_deleted_only_for_self": False, "can_be_deleted_for_all_users": False}})
    new(r, BOB, 1012, "I stay", BOB)
    r.expect("SAY I stay", "one more")
    r.key("alt+2")
    r.expect("FOCUS list item|I stay", "a message that can't be deleted")
    r.key("Delete")
    r.expect("SAY You can't delete that.", "said")
    r.key("Tab")
    r.expect("FOCUS button|", "its buttons")
    for _ in range(9):
        r.key("Right")
        if r.last_focus().startswith("button|Delete"):
            driver.fail("a message that can't be deleted has a Delete button")
    print("ok: and it has no Delete button")


def details(r):
    """Alt+W on a post: how many saw it."""
    r.open_chat("Sona News, channel")
    new(r, NEWS, 600, "Seen by many", NEWS, is_channel_post=True, interaction_info=dict(
        world.interaction(2500), forward_count=3))
    r.expect("SAY Sona News: Seen by many", "a post comes")
    r.key("alt+2")
    r.expect("FOCUS list item|Sona News: Seen by many", "a post")
    r.key("alt+w")
    r.expect("2,500 views. Forwarded 3 times", "Alt+W: when, how many saw it, how often it went on", kind="SAY")


def links(r):
    """Links that lead nowhere, or to a part of the program."""
    follow(r, "https://t.me/nobody_here")
    r.expect("SAY There is nobody called @nobody_here on Telegram.", "a name that nobody has")
    follow(r, "tg://resolve?phone=15550001111")
    r.expect("COPIED 15550001111", "a number that is not on Telegram")
    r.expect("SAY Nobody with this number is on Telegram, or they don't show it. The number is copied.", "said")
    follow(r, "tg://settings")
    r.expect("FOCUS list item|My profile", "a link to the settings")
    follow(r, "tg://contacts")
    r.expect("TITLE Contacts", "to your contacts")
    follow(r, "tg://new")
    r.expect("TITLE New message", "to a new message")
    follow(r, "tg://saved")
    r.expect("FOCUS list|Messages in Saved Messages", "to your notes")
    follow(r, "tg://boost")
    r.expect("OPEN https://t.me/sonanews?boost", "one for the browser")
    follow(r, "tg://premium_offer")
    r.expect("SAY This link needs one of Telegram's own programs.", "and one that can't be done here")
    follow(r, "tg://msg?text=Hello")
    r.expect("FOCUS list item|", "words to send: to whom")
    r.press_to("Down", "list item|Bob Example")
    r.key("Return")
    r.expect("FOCUS list|Messages in Bob Example", "their chat")
    r.key("alt+d")
    r.expect("FOCUS text|Message", "the message box")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["chat_id"] == BOB and q["input_message_content"]["text"]["text"] == "Hello",
                "the words were in the box, not sent by themselves")
    follow(r, "https://t.me/sonanews/9999")
    r.expect("FOCUS list|Messages in Sona News", "a message that is not there: its chat")


def in_words(r):
    """An email address, a command, a hashtag and a person in a message."""
    said = "Write to sam@example.org or send /help about #radio to Bob"
    new(r, BOB, 1020, {"@type": "messageText", "text": world.text(
        said, ("EmailAddress", "sam@example.org"), ("BotCommand", "/help"), ("Hashtag", "#radio"),
        ("MentionName", "Bob", {"user_id": BOB}))}, BOB)
    r.open_chat("Bob Example")
    r.on("list item|Write to sam@example.org", "a message with all of them")
    r.choose("Links", "sam@example.org")
    r.expect("OPEN mailto:sam@example.org", "an email address: your email program")
    r.choose("Links", "/help")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("text", {}).get("text") == "/help",
                "a command is sent")
    r.press_to("Up", "Write to sam@example.org", 4)
    r.choose("Links", "Bob")
    r.expect("FOCUS list item|", "a person: their chat")


def replies(r):
    """Control+Up and Down in the box; Up with nothing to edit; what you
    were replying to is there when you come back."""
    r.open_chat("Bob Example")
    r.key("Home")
    r.press_to("Down", "list item|Guten Tag", 20)
    r.key("Return")
    r.expect("FOCUS text|Message, replying to Bob Example", "a reply")
    r.type("Gut")
    r.key("alt+Up")
    r.expect("FOCUS list|Messages in ", "another chat, before it is sent")
    r.key("ctrl+Tab")
    r.expect("FOCUS list|Messages in Bob Example", "back again")
    r.key("alt+d")
    r.expect("FOCUS text|Message, replying", "the message box still replies")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("text", {}).get("text") == "Gut" and (
        q.get("reply_to") or {}).get("message_id") == M(790), "to the same message")
    r.key("ctrl+Down")
    r.never("SAY Replying", 0.4)
    r.key("Return")
    r.expect("SAY The message box is empty.", "Enter in the empty box")
    r.key("Up")
    r.expect("SAY Editing your message: Gut", "Up: your last message, to change")
    r.key("ctrl+a", "BackSpace", "Return")
    r.expect("SAY The message box is empty. Delete takes a message away.", "an edit with no words left")
    r.key("Escape")
    r.expect("SAY Edit stopped.", "Escape stops it")


def run(r):
    r.open()
    driver.through(r, nothing_yet, places, deleted, days, errors, several_messages, reactions, pinning, bot_buttons,
                   not_so, details, links, in_words, replies, one_chat, deleting_several, no_folders)


if __name__ == "__main__":
    driver.main(run, __doc__)
