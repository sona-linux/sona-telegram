#!/usr/bin/env python3
"""What the menus of a chat, a folder, a topic and a contact have that no
other test uses: messages that go by themselves, unpinning, adding
members, what Telegram asks above a chat, groups you share, and deleting
all sorts of things. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_tools.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOB, CAROL, CLUB, DAVE, HELP, IDEAS, M, NEWS, USERS  # noqa: E402


def header(r):
    r.open_chat("Alice Example")
    r.options("Delete messages by themselves", "After 1 day")
    r.requested("setChatMessageAutoDeleteTime", lambda q: q["chat_id"] == ALICE and q[
        "message_auto_delete_time"] == 86400, "messages that go by themselves")
    r.expect("SAY After 1 day.", "said")
    for number, words in ((M(10), "Hi Sam"), (M(12), "Great")):
        r.key("alt+2")
        r.press_to("Up", "list item|" + words, 12)
        r.choose("Pin...")
        r.tab_to("button|Pin for both of us", back=True)
        r.key("Return")
        r.requested("pinChatMessage", lambda q, n=number: q["message_id"] == n, "pinned")
        r.expect("SAY Pinned.", "said")
    r.options("Pinned messages...")
    r.expect("TITLE Pinned messages", "all that is pinned")
    r.expect("FOCUS list item|", "in a list")
    r.tab_to("button|Unpin all...")
    r.key("space")
    r.tab_to("button|Unpin all", back=True)
    r.key("Return")
    r.requested("unpinAllChatMessages", lambda q: q["chat_id"] == ALICE, "all unpinned")
    r.expect("SAY Unpinned.", "said")
    r.expect("PAGE chat", "and back in the chat")


def adding(r):
    """Members: to a big group with one request, to a small one by one."""
    r.open_chat("Book Club")
    r.options("Add members...")
    r.expect("FOCUS list item|", "who comes in")
    r.press_to("Down", "list item|Carol Sample")
    r.key("space")
    r.tab_to("button|Add")
    r.key("Return")
    r.requested("addChatMember", lambda q: q["chat_id"] == CLUB and q["user_id"] == CAROL, "added to a small group")
    r.expect("SAY Added.", "said")
    r.to_chat("Sona News, channel")
    r.key("Return")
    r.expect("FOCUS list|Messages in Sona News", "a channel")
    r.expect("FOCUS list item|", "with its messages")
    r.options("Add members...")
    r.expect("FOCUS list item|", "who comes in")
    r.press_to("Down", "list item|Bob Example")
    r.key("space")
    r.tab_to("button|Add")
    r.key("Return")
    r.requested("addChatMembers", lambda q: q["chat_id"] == NEWS and q["user_ids"] == [BOB], "added to a channel")
    r.expect("SAY Bob Example could not be added. Send them the link of the channel.", "who could not be added is said")


def many(r):
    """Telegram takes twenty people at a time into a group."""
    people = [dict(world.reader(1000 + n), is_contact=True) for n in range(1, 23)]
    for u in people:
        r.inject({"@type": "standinSet", "what": "users", "key": u["id"], "value": u})
        r.inject({"@type": "updateUser", "user": u})
    time.sleep(0.6)
    r.to_chat("Sona Users")
    r.key("ctrl+i")
    r.expect("SAY Sona Users A ", "a large group")
    r.press_to("Tab", "button|")
    r.press("Add members...")
    r.expect("FOCUS list item|", "who comes in")
    r.press_to("Down", "list item|Reader 1, ")
    for _ in people:
        r.key("space", "Down")
    r.expect("SAY Chosen. 22 in all.", "many")
    r.fail_next("addChatMembers", "PEER_FLOOD")
    r.tab_to("button|Add")
    r.key("Return")
    r.expect("could not be added. Telegram does not let you write to more people you don't know, for now.",
             "the first ones could not be added: said, and why", kind="SAY")
    said = r.lines()[r.seen - 1]
    asked = r.asked("addChatMembers", lambda q: q["chat_id"] == USERS)
    if [len(q["user_ids"]) for q in asked] != [20, 2] or len({u for q in asked for u in q["user_ids"]}) != 22:
        driver.fail("they were not added in parts: %s" % asked)
    print("ok: twenty at a time, and the others were added")
    if said.count("Reader") != 20:
        driver.fail("it is not said who is missing: " + said)
    r.press_to("Tab", "list item|", 8)
    r.press_to("End", "list item|Reader ", 3, "who came in is in the list of members")
    r.key("Escape")
    for u in people:
        r.inject({"@type": "standinSet", "what": "users", "key": u["id"], "value": dict(u, is_contact=False)})
        r.inject({"@type": "updateUser", "user": dict(u, is_contact=False)})
    time.sleep(0.6)


def bars(r):
    """What Telegram asks above a chat."""
    r.key("ctrl+9")
    r.expect("FOCUS list item|Dave Stranger", "a stranger, in the archive")
    r.key("Return")
    r.expect("FOCUS list|Messages in Dave Stranger", "their chat")
    r.expect("FOCUS list item|", "with a message")
    r.tab_to("button|Hide this", back=True)
    r.key("space")
    r.requested("removeChatActionBar", lambda q: q["chat_id"] == DAVE, "Hide this")
    r.on("list item|", "the button is gone, the keyboard goes to the messages")
    r.inject({"@type": "updateChatActionBar", "chat_id": DAVE, "action_bar": {
        "@type": "chatActionBarSharePhoneNumber"}})
    r.tab_to("button|Share my phone number", back=True)
    r.key("space")
    r.requested("sharePhoneNumber", lambda q: q["user_id"] == DAVE, "sharing your number")
    r.expect("SAY Shared.", "said")
    r.key("alt+1")
    r.expect("FOCUS list item|Dave Stranger", "Alt+1: the archive")
    r.key("Escape")
    r.expect("SAY All chats.", "Escape: back to all chats")


def info(r):
    """From somebody's info: the groups you share."""
    r.to_chat("Alice Example")
    r.key("ctrl+i")
    r.expect("SAY Alice Example A private chat", "her info")
    r.press_to("Tab", "button|")
    r.press("3 groups you share")
    r.requested("getGroupsInCommon", lambda q: q["user_id"] == ALICE, "the groups you share")
    r.expect("TITLE Groups you share with Alice Example", "a page")
    r.expect("FOCUS list item|Book Club", "with a list of them")
    r.key("Return")
    r.expect("FOCUS list|Messages in Book Club", "Enter opens one")


def contact(r):
    r.key("ctrl+n")
    r.expect("FOCUS list item|Alice Example, ", "your contacts")
    r.press_to("Down", "list item|Carol Sample")
    r.choose("Change the name...")
    r.expect("FOCUS text|First name", "a contact's name")
    r.key("ctrl+a")
    r.type("Caroline")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("addContact", lambda q: q["user_id"] == CAROL and q["contact"]["first_name"] == "Caroline", "changed")
    r.expect("SAY Saved.", "said")
    r.key("Up", "Down")
    r.expect("FOCUS list item|Caroline Sample, online", "the list has the new name")
    r.choose("Delete the contact...")
    r.tab_to("button|Delete", back=True)
    r.key("Return")
    r.requested("removeContacts", lambda q: q["user_ids"] == [CAROL], "and deleted")
    r.expect("SAY Caroline Sample is not in your contacts any more.", "said")
    r.expect("FOCUS list item|Bob Example", "the keyboard goes to the one beside")
    r.key("Escape")


def secret(r):
    """A secret chat ends when it is deleted."""
    r.to_chat("Alice Example")
    r.key("Return")
    r.expect("FOCUS list|Messages in Alice Example", "Alice")
    r.expect("FOCUS list item|", "her messages")
    r.options("Secret chat")
    r.requested("createNewSecretChat", lambda q: q["user_id"] == ALICE, "a secret chat")
    r.expect("FOCUS text|Message", "opens, with no messages yet")
    r.type("Meet me at noon")
    r.key("Return")
    r.expect("SAY Sent.", "a secret message")
    r.key("ctrl+f")
    r.type("noon")
    r.key("Return")
    r.expect("SAY 1 message found.", "found: Telegram can't look into it, but this computer can")
    r.requested("searchSecretMessages", lambda q: q["query"] == "noon", "asked here")
    r.key("Escape")
    r.key("alt+1")
    r.expect("FOCUS list item|Alice Example, secret chat", "its row says that it is secret")
    r.key("Delete")
    r.expect("FOCUS button|Cancel", "Delete asks first")
    r.tab_to("button|Delete for me only")
    r.key("Return")
    r.requested("closeSecretChat", what="the secret chat ends")
    r.requested("deleteChatHistory", lambda q: q["remove_from_chat_list"] and not q["revoke"], "and then goes, here")
    r.expect("SAY Deleted.", "said")
    r.to_chat("Alice Example")
    r.key("Return")
    r.expect("FOCUS list|Messages in Alice Example", "Alice again")
    r.expect("FOCUS list item|", "her messages")
    r.options("Secret chat")
    r.expect("FOCUS text|Message", "another secret chat")
    r.key("alt+1")
    r.expect("FOCUS list item|Alice Example, secret chat", "at its row")
    r.key("Delete")
    r.tab_to("button|Delete for both of us")
    r.key("Return")
    r.requested("deleteChat", what="for both: it ends and goes at once")
    r.expect("SAY Deleted.", "said")


def topics(r):
    r.to_chat("Sona Users")
    r.key("Return")
    r.expect("TITLE Topics of Sona Users", "a group with topics")
    r.press_to("Down", "list item|Help", 5)
    r.choose("Pin")
    r.requested("toggleForumTopicIsPinned", lambda q: q["forum_topic_id"] == HELP and q["is_pinned"], "a topic, pinned")
    r.expect("FOCUS list item|", "the list again")
    r.press_to("Down", "list item|Ideas", 5)
    r.choose("Mute")
    r.requested("setForumTopicNotificationSettings", lambda q: q["forum_topic_id"] == IDEAS and q[
        "notification_settings"]["mute_for"] > 0, "one that is quiet")
    r.expect("SAY Muted.", "said")
    r.choose("Delete...")
    r.expect("FOCUS button|Cancel", "deleting one asks first")
    r.tab_to("button|Delete", back=True)
    r.key("Return")
    r.requested("deleteForumTopic", lambda q: q["forum_topic_id"] == IDEAS, "deleted")
    r.expect("SAY Deleted.", "said")
    r.expect("FOCUS list item|", "the keyboard is in the list")
    r.tab_to("button|All messages of the group")
    r.key("space")
    r.expect("FOCUS list|Messages in Sona Users", "all messages")
    r.expect("FOCUS list item|", "as one chat")
    r.options("Show as one chat")
    r.requested("toggleChatViewAsTopics", lambda q: q["chat_id"] == USERS and not q["view_as_topics"],
                "always as one chat")
    r.expect("SAY Shown as one chat.", "said")


def folders(r):
    """Reading everything at once."""
    r.key("alt+4")
    r.expect("FOCUS page tab|All chats", "the chat folders")
    r.choose("Mark all as read")
    r.requested("readChatList", lambda q: q["chat_list"]["@type"] == "chatListMain", "everything read")
    r.expect("SAY All marked as read.", "said")
    r.inject({"@type": "updateChatUnreadReactionCount", "chat_id": CLUB, "unread_reaction_count": 1})
    r.to_chat("Book Club")
    r.key("alt+shift+r")
    r.requested("readAllChatMentions", lambda q: q["chat_id"] == CLUB, "one chat: its mentions")
    r.requested("readAllChatReactions", lambda q: q["chat_id"] == CLUB, "and its reactions")
    r.expect("SAY Marked as read.", "said")


def end(r):
    """Your own group, gone for everyone."""
    r.to_chat("Sona Users")
    r.key("Delete")
    r.expect("FOCUS button|Cancel", "Delete on your own group asks")
    r.tab_to("button|Delete the group for everyone")
    r.key("Return")
    r.requested("deleteChat", lambda q: q["chat_id"] == USERS, "gone for everyone")
    r.expect("SAY Deleted.", "said")
    r.on("list item|Quiz Bot", "the keyboard goes to the chat beside")


def run(r):
    r.open()
    driver.through(r, header, adding, many, bars, info, contact, secret, topics, folders, end)


if __name__ == "__main__":
    driver.main(run, __doc__)
