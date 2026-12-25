#!/usr/bin/env python3
"""The menu of a chat, the folders, the archive, and choosing several chats. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_chat_menu.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, BOT, CLUB, USERS  # noqa: E402


def chat_menu(r):
    """What the menu of a chat does."""
    r.to_chat("Alice Example")
    words = r.entries()
    for one in ("Open", "Archive", "Pin", "Add to a folder", "Take out of a folder", "Mute", "Mark as read",
                "Shared media", "Chat info", "Block...", "Clear the history...", "Delete the chat...", "Choose several"):
        if one not in words:
            driver.fail("the menu of a chat has no %r, but %s" % (one, words))
    r.choose("Mute", "For 1 hour")
    r.expect("SAY Muted for 1 hour.", "muted for a while")
    r.requested("setChatNotificationSettings", lambda q: q["chat_id"] == ALICE and
                q["notification_settings"]["mute_for"] == 3600 and not q["notification_settings"]["use_default_mute_for"],
                "one hour")
    r.key("Up", "Down")
    r.expect("FOCUS list item|Alice Example, 2 new messages, muted", "the row says it")
    r.choose("Unmute")
    r.expect("SAY Unmuted.", "unmuted")
    r.choose("Pin")
    r.expect("SAY Pinned.", "pinned")
    r.requested("toggleChatIsPinned", lambda q: q["chat_id"] == ALICE and q["is_pinned"], "pinned at Telegram")
    r.key("Up", "Down")
    r.press_to("Up", "list item|Alice Example, pinned")
    r.choose("Unpin")
    r.expect("SAY Unpinned.", "unpinned")
    r.choose("Mark as read")
    r.requested("viewMessages", lambda q: q["chat_id"] == ALICE and q["force_read"], "marked as read at Telegram")
    r.choose("Mark as unread")
    r.expect("SAY Marked as unread.", "marked as unread")
    r.key("alt+shift+r")
    r.expect("SAY Marked as read.", "Alt+Shift+R marks it as read")
    r.requested("toggleChatIsMarkedAsUnread", lambda q: q["chat_id"] == ALICE and not q["is_marked_as_unread"],
                "the mark is gone")
    # The same menu by its button.
    r.tab_to("button|Chat options")
    r.choose("Mute", "Forever", key="space")
    r.expect("SAY Muted.", "the button Chat options opens the menu too")
    r.key("alt+1")
    r.expect("FOCUS list item|Alice Example, muted", "Alt+1: back in the chats")


def folders(r):
    """The folders: keys, tabs, and putting chats in and out."""
    r.key("ctrl+2")
    r.expect("SAY Family.", "Control+2: the second folder")
    r.expect("FOCUS list item|Alice Example", "with its first chat")
    r.key("End")
    r.expect("FOCUS list item|Bob Example", "it has two chats")
    r.key("ctrl+shift+Down")
    r.expect("SAY Channels.", "Control+Shift+Down: the next folder")
    r.expect("FOCUS list item|Sona News, channel", "with the channel")
    r.key("ctrl+shift+Down")
    r.expect("SAY No more folders.", "there is no other")
    r.key("ctrl+7")
    r.expect("SAY There is no folder 7.", "Control+7: there is none")
    r.key("ctrl+shift+Up", "alt+4")
    r.expect("FOCUS page tab|Family", "Alt+4: the folders, at the shown one")
    r.key("Left")
    r.expect("FOCUS page tab|All chats", "Left: all chats, shown at once")
    r.key("Right")
    r.expect("FOCUS page tab|Family", "Right: back")
    words = r.entries()
    if words != ["Edit the folder...", "Mark all as read", "Add chats...", "Delete the folder..."]:
        driver.fail("the menu of a folder: %s" % words)
    r.tab_order(["list item|Alice Example"])
    r.choose("Take out of a folder", "Family")
    r.expect("SAY Taken out of Family.", "a chat out of a folder")
    r.requested("editChatFolder", lambda q: q["chat_folder_id"] == 1 and ALICE not in q["folder"]["included_chat_ids"],
                "the folder without it")
    r.on("list item|Bob Example", "the keyboard is on the chat beside it")
    r.key("Escape")
    r.expect("SAY All chats.", "Escape: all chats again")
    r.to_chat("Alice Example")
    r.choose("Add to a folder", "Family")
    r.expect("SAY Added to Family.", "and into it again")
    r.requested("addChatToList", lambda q: q["chat_id"] == ALICE and q["chat_list"].get("chat_folder_id") == 1,
                "at Telegram")


def archive(r):
    r.to_chat("Sona Users")
    r.choose("Archive")
    r.expect("SAY Archived.", "archived")
    r.requested("addChatToList", lambda q: q["chat_id"] == USERS and q["chat_list"]["@type"] == "chatListArchive",
                "at Telegram")
    r.key("Home")
    r.expect("FOCUS list item|Archived chats, 2 chats", "the archive has two now")
    r.key("Return")
    r.expect("SAY Archived chats.", "Enter opens the archive")
    r.expect("FOCUS list item|", "one of its chats has the keyboard")
    r.press_to("Down", "list item|Sona Users")
    r.choose("Take out of the archive")
    r.expect("SAY Back in all chats.", "back in all chats")
    r.on("list item|Dave Stranger", "the keyboard is on the chat beside it")
    r.key("Home")
    r.expect("FOCUS list item|Back to all chats", "the first row leads back")
    r.key("Return")
    r.expect("FOCUS list item|", "all chats")
    r.key("ctrl+9")
    r.expect("SAY Archived chats.", "Control+9: the archive")
    r.key("Escape")
    r.expect("SAY All chats.", "Escape: all chats")


def several(r):
    """Several chats at once, by the buttons under them."""
    r.to_chat("Alice Example")
    r.key("ctrl+space")
    r.expect("SAY Chosen. 1 chat in all.", "Control+Space chooses a chat")
    r.to_chat("Bob Example")
    r.key("Return")
    r.expect("SAY Chosen. 2 chats in all.", "Enter chooses more")
    r.key("Up", "Down")
    r.expect("FOCUS list item|Chosen: Bob Example", "the row says it")
    r.key("Return")
    r.expect("SAY Not chosen. 1 chat in all.", "Enter again: not chosen")
    r.key("Return")
    r.expect("SAY Chosen. 2 chats in all.", "and again")
    r.tab_order(["button|Mark as read"])
    r.key("Right")
    r.expect("FOCUS button|Mute", "the buttons are one Tab stop, with the arrows inside")
    r.key("Right")
    r.expect("FOCUS button|Archive", "Right: Archive")
    r.key("space")
    r.expect("SAY 2 chats archived.", "all chosen ones are archived")
    for number in (ALICE, BOB):
        r.requested("addChatToList", lambda q, c=number: q["chat_id"] == c, "chat %d" % number)
    r.key("ctrl+space")
    r.expect("SAY Chosen. 1 chat in all.", "choosing again")
    r.key("Escape")
    r.expect("SAY No chats chosen.", "Escape stops choosing")
    r.to_chat("Book Club")
    r.key("Return")
    r.expect("PAGE chat", "Enter opens a chat again")
    r.key("Escape")
    r.on("list item|Book Club", "Escape closes it")


def dangerous(r):
    """Blocking, clearing and deleting ask first."""
    r.to_chat("Quiz Bot")
    r.choose("Block...")
    r.expect("FOCUS button|Cancel", "blocking asks first, at Cancel")
    r.key("Return")
    r.on("list item|Quiz Bot", "Cancel: nothing happened")
    if r.asked("setMessageSenderBlockList"):
        driver.fail("Cancel blocked somebody")
    r.choose("Block...")
    r.tab_to("button|Block")
    r.key("Return")
    r.expect("SAY Quiz Bot is blocked.", "blocked")
    r.requested("setMessageSenderBlockList", lambda q: q["sender_id"].get("user_id") == BOT and q["block_list"],
                "at Telegram")
    r.choose("Unblock")
    r.expect("SAY Unblocked.", "unblocked")
    r.choose("Clear the history...")
    r.tab_to("button|Clear for me only")
    r.key("Return")
    r.expect("SAY Cleared.", "the history is cleared")
    r.requested("deleteChatHistory", lambda q: q["chat_id"] == BOT and not q["remove_from_chat_list"] and not q["revoke"],
                "for you only, and the chat stays")
    r.key("Delete")
    r.expect("FOCUS button|Cancel", "Delete asks first")
    r.tab_to("button|Delete for me only")
    r.key("Return")
    r.expect("SAY Deleted.", "Delete deletes the chat")
    r.on("list item|", "the keyboard goes to the chat beside it")
    if "Quiz Bot" in r.last_focus():
        driver.fail("the deleted chat is still there")
    r.to_chat("Book Club")
    r.key("Delete")
    r.expect("FOCUS button|Cancel", "Delete on a group asks first")
    r.tab_to("button|Leave the group")
    r.key("Return")
    r.expect("SAY You left Book Club.", "Delete leaves a group")
    r.requested("leaveChat", lambda q: q["chat_id"] == CLUB, "at Telegram")


def run(r):
    r.open()
    for part in (chat_menu, folders, archive, several, dangerous):
        print("--", part.__name__)
        part(r)


if __name__ == "__main__":
    driver.main(run, __doc__)
