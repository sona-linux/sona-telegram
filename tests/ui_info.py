#!/usr/bin/env python3
"""The rarer parts of Shared media and Chat info: a chat that shared
nothing, what is deleted while it is listed, going to a message of the
open chat, what can't be loaded, the buttons of a chat's info and of a
member, your own notes, a bot; and people: a contact that is on Telegram,
adding and inviting. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_info.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CLUB, M, NEWS, photo, text  # noqa: E402


def media(r, name):
    """Shared media of a chat, from the list of chats."""
    r.to_chat(name)
    r.key("ctrl+m")
    r.expect("PAGE media", "Control+M: its shared media")


def info(r, name):
    r.to_chat(name)
    r.key("ctrl+i")
    r.expect("FOCUS text|About " + name.split(",")[0], "Control+I: its info")
    r.expect("SAY Loading the chat's info.", "a moment")
    r.expect("SAY " + name.split(",")[0], "said")


def nothing_shared(r):
    media(r, "Quiz Bot")
    r.expect("SAY Nothing has been shared in Quiz Bot yet.", "a chat with nothing shared: said")
    r.on("text|Search", "the keyboard is in the search box")
    r.key("Return")
    r.expect("SAY Nothing has been shared in Quiz Bot yet.", "Enter there says it again")
    r.tab_to("button|Clear search")
    r.key("space")
    r.expect("SAY The search box is empty.", "nothing to clear")
    r.key("shift+Tab")
    r.on("text|Search", "in the search box again")
    r.key("Escape")
    r.on("list item|Quiz Bot", "Escape there: back, as there is nothing to go to")


def listed(r):
    """Kinds by their buttons, a poll, what is deleted while it is
    listed, and the message in the chat that is open."""
    r.open_chat("Sona News, channel")
    r.key("ctrl+m")
    r.both("PAGE media", "FOCUS list item|Videos, 1", "its shared media")
    r.wait_for(lambda: len(r.asked("getChatMessageCount", lambda q: q["chat_id"] == NEWS)) >= 13, "all counted")
    r.settle()
    r.tab_to("toggle button|Videos")
    for _ in range(12):
        r.key("Right")
    r.expect("FOCUS toggle button|", "the last kind")
    last = r.last_focus()
    r.key("Right")
    if r.last_focus() != last:
        driver.fail("Right on the last kind went somewhere: " + r.last_focus())
    r.press_to("Left", "toggle button|Files, 25", 12)
    r.key("space")
    r.expect("SAY Showing files.", "files")
    r.tab_to("list item|sona-news-25.pdf")
    r.inject({"@type": "updateDeleteMessages", "chat_id": NEWS, "message_ids": [M(20) + 24], "is_permanent": True,
              "from_cache": False})
    r.expect("FOCUS list item|sona-news-24.pdf", "a deleted file goes, the keyboard is on the one beside it")
    r.key("Home", "ctrl+g")
    r.both("PAGE chat", "File: sona-news-24.pdf", "Control+G, in the chat that is open: at the message", kind="FOCUS")
    r.key("ctrl+m")
    r.expect("FOCUS list item|Videos, 1", "again")
    r.press_to("Down", "list item|Polls", 14)
    r.key("Return")
    r.expect("FOCUS list item|", "a poll")
    r.key("ctrl+o")
    r.expect("SAY This has nothing to open. Control+G goes to the message.", "nothing to open")
    r.key("ctrl+s")
    r.expect("SAY This has no file to save.", "nor to save")
    r.key("ctrl+l")
    r.expect("SAY This has no link.", "nor a link")
    r.key("Return")
    r.both("PAGE chat", "Poll: Which reader do you use?", "Enter goes to it", kind="FOCUS")
    r.key("Escape")


def all_chats(r):
    media(r, "Book Club")
    r.expect("FOCUS list item|Photos", "its photos")
    r.wait_for(lambda: len(r.asked("getChatMessageCount", lambda q: q["chat_id"] == CLUB)) >= 13, "all counted")
    r.key("alt+a")
    r.expect("SAY Searching all your chats.", "from all chats")
    r.key("alt+a")
    r.expect("SAY Only Book Club.", "and only this one again")
    r.tab_to("text|Search photos", back=True)
    r.type("nowhere to be found")
    r.expect("SAY No ", "nothing found is said")
    r.key("Return")
    r.expect("SAY No ", "and again")
    r.tab_to("button|Clear search")
    r.key("space")
    r.expect("SAY Search cleared.", "the button clears it")
    r.key("Escape")


def items(r):
    """What can be done with an item: its menu, forwarding, deleting."""
    media(r, "Book Club")
    r.press_to("Down", "list item|Files", 6)
    r.key("Return")
    r.expect("FOCUS list item|", "its files")
    name = r.last_focus()[10:].split(",")[0]
    said = r.entries()
    if said != ["Open", "Save", "Go to the message", "Forward...", "Delete..."]:
        driver.fail("the menu of a file: %s" % said)
    r.on("list item|" + name, "the keyboard is on the file")
    r.key("alt+r")
    r.expect("FOCUS list item|Saved Messages", "Alt+R, Forward: to which chats")
    r.press_to("Down", "list item|Bob Example", 12)
    r.key("space")
    r.tab_to("button|Forward")
    r.key("Return")
    r.requested("forwardMessages", lambda q: q["from_chat_id"] == CLUB and q["chat_id"] == BOB and len(
        q["message_ids"]) == 1, "it goes there")
    r.expect("SAY Forwarded to Bob Example.", "said")
    r.on("list item|" + name, "back at the file")
    r.key("Delete")
    r.expect("FOCUS button|Cancel", "Delete asks first")
    r.key("Return")
    r.on("list item|" + name, "nothing is deleted")
    r.choose("Delete...")
    r.expect("ASK Delete this message? Alice Example: File: ", "from the menu too")
    r.seen -= 1
    r.expect("It goes only for you: the others keep it.", "somebody else's, in a group", kind="ASK")
    r.sure("Delete")
    r.requested("deleteMessages", lambda q: q["chat_id"] == CLUB and not q["revoke"], "then it goes")
    r.expect("SAY No files in this chat.", "it was the only one: the list says so")
    r.on("list|Files in Book Club", "the keyboard is there")
    r.tab_to("list item|Files, none", back=True)
    r.key("Escape")


def protected(r):
    """A photo that nobody may save."""
    r.new(CLUB, 640, {"@type": "messagePhoto", "photo": photo(8640, 5000), "caption": text("Just for you"),
                      "show_caption_above_media": False, "has_spoiler": False, "is_secret": False}, sender=BOB,
          can_be_saved=False)
    media(r, "Book Club")
    r.expect("FOCUS list item|Photos", "its photos")
    r.press_to("Tab", "list item|Photo, from Bob Example", 8)
    r.key("ctrl+s")
    r.expect("SAY This can't be saved: whoever sent it, or this chat, does not allow it.", "Control+S says why not")
    r.never("SAVED", 0.5)
    said = r.entries()
    if said != ["Open", "Go to the message", "Delete..."]:
        driver.fail("the menu of a protected photo: %s" % said)
    r.key("alt+r")
    r.expect("SAY This chat does not let its messages be forwarded.", "nor forwarded")
    r.key("Escape")


def not_loaded(r):
    """What Telegram can't give is said in words."""
    r.fail_next("searchChatMessages", "FILE_REFERENCE_EXPIRED")
    media(r, "Book Club")
    r.expect("SAY Telegram said: file reference expired.", "shared media that can't be loaded")
    r.key("Escape")
    r.on("list item|Book Club", "back")
    for name, kind in (("Book Club", "getBasicGroupFullInfo"), ("Quiz Bot", "getUserFullInfo"),
                       ("Sona Users", "getSupergroup"), ("Sona Users", "getSupergroupFullInfo")):
        r.fail_next(kind, "CHANNEL_PRIVATE")
        r.to_chat(name)
        r.key("ctrl+i")
        r.expect("SAY The chat's info could not be loaded. ", kind + " goes wrong: said")
        r.key("Escape")
        r.on("list item|" + name, "back")
    r.fail_next("getSupergroupMembers", "CHAT_ADMIN_REQUIRED")
    info(r, "Sona News Chat")
    r.expect("SAY The members could not be loaded. Only admins can do that, with the right for it.", "members too")
    r.key("Escape")


def buttons(r):
    """The buttons of a chat's info."""
    info(r, "Alice Example")
    r.press_to("Tab", "button|", 4)
    r.press("Mute")
    r.choose("For 8 hours", key="")
    r.expect("SAY Muted for 8 hours.", "Mute opens its choices")
    r.key("Right")
    r.press_to("Left", "button|Unmute", 2, "then it is Unmute")
    r.key("space")
    r.expect("SAY Unmuted.", "which does it at once")
    r.press("More")
    r.choose("Pin", key="")
    r.expect("SAY Pinned.", "More: the menu of the chat")
    r.press("Open")
    r.expect("FOCUS list|Messages in Alice Example", "Open the chat")
    r.expect("FOCUS list item|", "it opens")
    r.key("ctrl+i")
    r.expect("PAGE info", "its info again")
    r.expect("SAY Alice Example", "said")
    r.press_to("Tab", "button|", 4)
    r.press("3 groups you share")
    r.expect("TITLE Groups you share with Alice Example", "the groups you are both in")
    r.expect("FOCUS list item|", "in a list")
    r.key("Escape")
    r.expect("PAGE info", "Escape: the info")
    r.key("Escape")
    r.expect("PAGE chat", "Escape: the chat")


def own(r):
    """Your notes have an info too; a bot says what it does; a group
    without a link."""
    r.key("ctrl+0")
    r.expect("FOCUS text|Message", "Saved Messages, empty")
    r.key("alt+5")
    r.expect("FOCUS button|Saved Messages", "their name")
    r.key("space")
    r.expect("SAY Saved Messages", "Enter there: their info")
    if "Your own messages, notes and files, kept for you on all your devices." not in r.lines()[r.seen - 1]:
        driver.fail("the info does not say what they are: " + r.lines()[r.seen - 1])
    r.key("ctrl+l")
    r.expect("SAY This chat has no link.", "Control+L with no link")
    r.key("ctrl+m")
    r.expect("PAGE media", "Control+M there: its shared media")
    r.expect("SAY Nothing has been shared in Saved Messages yet.", "nothing yet")
    r.key("Escape")
    info(r, "Quiz Bot")
    if "Asks questions" not in " ".join(r.lines()[-6:]):
        driver.fail("the bot's own words are not in its info")
    print("ok: a bot's info has its own words")
    r.key("Escape")


def members(r):
    """A member: the buttons, yourself, one that can't be opened, more
    than one page."""
    info(r, "Sona News, channel")
    r.press_to("Tab", "list item|You, owner", 14)
    r.key("Return")
    r.expect("SAY That is you.", "Enter on yourself")
    r.press("Open a chat with this member")
    r.expect("SAY That is you.", "and the button")
    r.press_to("shift+Tab", "list item|", 4)
    r.key("Down")
    r.fail_next("createPrivateChat", "USER_PRIVACY_RESTRICTED")
    r.key("Return")
    r.expect("SAY The chat could not be opened. Their privacy settings do not allow that.", "one that can't be opened")
    r.press("What you can do with them")
    r.expect("FOCUS menu item|Write to Reader 1", "the button opens the menu of a member")
    r.choose("Info", key="")
    r.expect("SAY Reader 1", "their info")
    r.key("ctrl+m")
    r.expect("PAGE media", "Control+M: what you shared with them")
    r.expect("SAY Nothing has been shared in Reader 1 yet.", "nothing")
    r.key("ctrl+i")
    r.both("PAGE info", "SAY About Reader 1", "Control+I there: back to their info")
    r.key("Escape")
    r.both("SAY About Sona News", "FOCUS button|What you can do with them", "Escape: the channel's, where you were")
    r.press_to("shift+Tab", "list item|Reader 1, online", 4)
    r.key("Down", "Return")
    r.expect("FOCUS text|Message", "Enter on another: the chat with them")


def by_requests(r):
    """All of a list that is loaded, then more, by the button."""
    info(r, "Sona News Chat")
    r.press_to("Tab", "list item|", 14)
    r.press("More members")
    r.expect("SAY That is the end of the list, ", "no more of them")
    r.key("Escape")


def going_back(r):
    """Escape goes one page back, however you came: the page is as it was,
    and the keyboard where it was."""
    r.open_chat("Sona News, channel")
    r.key("ctrl+m")
    r.expect("FOCUS list item|Videos, 1", "shared media")
    r.press_to("Down", "list item|Files, 2", 14)
    r.key("Return")
    r.press_to("Down", "list item|sona-news-20.pdf", 9)
    r.key("ctrl+i")
    r.expect("SAY Sona News A channel", "the chat's info from there")
    r.key("ctrl+m")
    r.both("SAY Shared media in Sona News", "FOCUS list item|sona-news-20.pdf", "Control+M: back at the file")
    r.key("ctrl+i")
    r.expect("SAY Sona News A channel", "the info again")
    r.press_to("Tab", "text|Search the members", 9)
    r.type("reader 3")
    r.expect("SAY 11 subscribers found.", "some of its members")
    r.key("Down")
    r.press_to("Down", "list item|Reader 31", 5)
    r.choose("Info")
    r.expect("SAY Reader 31 ", "one member's info")
    r.key("Escape")
    r.both("SAY About Sona News", "FOCUS list item|Reader 31", "Escape: the channel's, at that member")
    r.press_to("shift+Tab", "text|Search the members", 2)
    r.never("found.", 0.6)
    r.key("Escape")
    r.both("SAY Shared media in Sona News", "FOCUS list item|sona-news-20.pdf", "Escape: the shared media")
    r.key("Escape")
    r.both("PAGE chat", "FOCUS list item|", "Escape: the chat")
    # From the left side it starts anew.
    r.key("ctrl+i")
    r.expect("SAY Sona News A channel", "its info")
    r.to_chat("Alice Example")
    r.key("ctrl+i")
    r.expect("SAY Alice Example A private chat", "another one's, from the chats")
    r.key("Escape")
    r.both("PAGE chat", "FOCUS list item|Alice Example", "Escape: the chats, at that one")


def settings_too(r):
    """A page of the settings with a chat open: Escape goes back to the
    settings; a page that changes by itself leaves the keyboard alone."""
    r.open_chat("Alice Example")
    r.settings_page("Chat folders")
    r.expect("FOCUS list item|", "a page of the settings")
    r.key("Escape")
    r.expect("FOCUS list item|Chat folders", "Escape: the settings, where you were")
    r.key("Return")
    r.expect("TITLE Chat folders", "again")
    r.expect("FOCUS list item|", "in it")
    r.key("alt+1")
    r.expect("FOCUS list item|Alice Example", "Alt+1: the chats")
    before = len(r.lines())
    r.inject({"@type": "updateChatFolders", "chat_folders": [], "main_chat_list_position": 0, "are_tags_enabled": False})
    r.settle()
    time.sleep(0.5)
    moved = [line for line in r.lines()[before:] if line.startswith("FOCUS")]
    if moved:
        driver.fail("a page that changed took the keyboard: %s" % moved)
    print("ok: a page that changes by itself leaves the keyboard alone")


def takes_time(r):
    """Telegram is slow: what is said, and what comes later."""
    r.slow("getUserFullInfo")
    r.to_chat("Alice Example")
    r.key("ctrl+i")
    r.expect("SAY Loading the chat's info.", "the info takes its time")
    r.key("ctrl+m")
    r.expect("PAGE media", "Control+M meanwhile")
    r.key("Escape")
    r.expect("SAY Loading the chat's info.", "back: still loading")
    r.key("Escape")
    r.on("list item|Alice Example", "Escape: the chats")
    r.slow("getUserFullInfo", False)
    r.never("A private chat", 0.8)
    r.slow("searchChatMessages")
    media(r, "Book Club")
    r.key("Return")
    r.expect("SAY Loading photos.", "Enter on a kind that is not there yet")
    r.slow("searchChatMessages", False)
    r.expect("FOCUS list item|", "the keyboard goes to it when it comes")
    if "|Photo" not in r.last_focus():
        driver.fail("not on a photo: " + r.last_focus())
    r.slow("getSupergroupMembers")
    info(r, "Sona News Chat")
    r.press_to("Tab", "text|Search the members", 14)
    r.key("Return")
    r.expect("SAY Loading the members.", "its members take their time")
    r.slow("getSupergroupMembers", False)
    r.expect("FOCUS list item|", "the keyboard goes to them when they come")
    r.key("Escape")
    r.slow("getSupergroupMembers")
    info(r, "Sona News Chat")
    r.key("ctrl+m")
    r.expect("PAGE media", "Control+M while they are on their way")
    r.slow("getSupergroupMembers", False)
    r.key("Escape")
    r.expect("SAY About Sona News Chat", "back")
    r.press_to("Tab", "text|Search the members", 14)
    r.press_to("Tab", "list item|", 2, "they have come")


def contacts(r):
    """A contact who is on Telegram; one that comes with no number."""
    r.key("ctrl+n")
    r.expect("TITLE New message", "a new contact")
    r.button("New contact...")
    r.expect("FOCUS text|Phone number", "with a number")
    r.key("Return")
    r.expect("SAY Type the phone number with its country code.", "without one")
    r.type("+1 555 555 0199")
    r.key("Tab")
    r.type("Frieda")
    r.key("Return")
    r.expect("SAY Frieda is in your contacts.", "somebody who is on Telegram")
    r.expect("FOCUS text|Message", "the chat with them opens")
    r.key("ctrl+n")
    r.expect("TITLE New message", "by a username")
    r.button("Write to a username...")
    r.expect("FOCUS text|", "or a link")
    r.type("https://t.me/sonanews")
    r.key("Return")
    r.expect("FOCUS list|Messages in Sona News", "a link works there too")


def bars(r):
    """What stands above a chat with somebody new, or a new group."""
    r.open_chat("Alice Example")
    for bar, name, what in (
            ({"@type": "chatActionBarAddContact"}, "Add Alice Example to contacts", "somebody new"),
            ({"@type": "chatActionBarReportSpam", "can_unarchive": False}, "Report", "a group you did not ask for"),
            ({"@type": "chatActionBarInviteMembers"}, "Invite members", "a new group")):
        r.inject({"@type": "updateChatActionBar", "chat_id": ALICE, "action_bar": bar})
        r.settle()
        r.wait_for(lambda n=name: r.key("shift+Tab") or r.last_focus().startswith("button|" + n), what + ": " + name)
        r.key("alt+2")
    r.press_to("shift+Tab", "button|Invite members", 8)
    r.tab_to("button|Hide this")
    r.key("space")
    r.requested("removeChatActionBar", lambda q: q["chat_id"] == ALICE, "the bar can be closed")
    r.on("list item|", "the keyboard goes to the messages")


def run(r):
    r.open()
    driver.through(r, nothing_shared, listed, all_chats, items, protected, not_loaded, buttons, own, members,
                   by_requests, going_back, settings_too, takes_time, contacts, bars)


if __name__ == "__main__":
    driver.main(run, __doc__)
