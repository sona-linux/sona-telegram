#!/usr/bin/env python3
"""Running a group and a channel: name, links, what members may do,
admins, removing and letting back in, who wants to join, what happened,
numbers. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_manage.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import NEWS, USERS  # noqa: E402

NAME = "Sona Users"


def button(r, name, back=False):
    """Tab to a button of the page, and press it."""
    r.tab_to("button|" + name, back)
    r.key("space")


def manage(r, name):
    """The page Manage, from the chat's info."""
    r.to_chat(name)
    r.key("ctrl+i")
    r.expect("SAY %s A " % name.split(",")[0], "Control+I: its info")
    r.press_to("Tab", "button|")
    r.press("Manage")
    r.expect("TITLE Manage " + name.split(",")[0], "running it")


def names(r):
    manage(r, NAME)
    r.expect("FOCUS button|Name and description...", "its name first")
    r.key("space")
    r.expect("FOCUS text|Name", "to change it")
    r.key("ctrl+a")
    r.type("Sona Friends")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setChatTitle", lambda q: q["chat_id"] == USERS and q["title"] == "Sona Friends", "changed")
    r.expect("SAY Saved.", "and said")
    button(r, "Public link...")
    r.expect("FOCUS text|Its name", "a public link")
    r.key("ctrl+a")
    r.type("sona_friends")
    r.key("Return")
    r.requested("setSupergroupUsername", lambda q: q["username"] == "sona_friends", "changed")
    r.expect("SAY It is public: t.me/sona_friends.", "and said")


def invites(r):
    button(r, "Invite links")
    r.expect("TITLE Invite links", "its invite links")
    r.expect("FOCUS list item|The main link", "the main one")
    r.key("Return")
    r.expect("COPIED https://t.me/+", "Enter copies it")
    button(r, "New link...")
    r.expect("FOCUS text|Name, only admins see it", "a new link")
    r.type("For the club")
    r.key("Tab")
    r.type("5")
    r.key("Return")
    r.requested("createChatInviteLink", lambda q: q["name"] == "For the club" and q["member_limit"] == 5,
                "with a name, for five people")
    r.expect("SAY Saved. The link is copied.", "made, and copied")
    r.press_to("shift+Tab", "list item|")
    r.press_to("End", "list item|For the club", 2)
    r.press("Switch off...")
    r.expect("FOCUS button|Cancel", "switching it off asks first")
    r.tab_to("button|Switch it off", back=True)
    r.key("Return")
    r.requested("revokeChatInviteLink", what="switched off")
    r.expect("SAY The link is off.", "and said")
    r.key("Escape")
    r.expect("TITLE Manage", "Escape: back")
    r.on("button|Invite links", "at the same button")


def joining(r):
    button(r, "Who wants to join")
    r.expect("FOCUS list item|Erin Public", "who wants to come in")
    r.key("Return")
    r.requested("processChatJoinRequest", lambda q: q["approve"], "Enter lets them in")
    r.expect("SAY Erin Public is in.", "said")
    r.key("Escape")
    r.expect("TITLE Manage", "back")


def members(r):
    button(r, "What members may do")
    r.expect("FOCUS check box|", "what everybody may do")
    r.key("space")
    r.requested("setChatPermissions", what="Space switches one")
    r.expect("SAY Off.", "said")
    r.press_to("Tab", "toggle button|Time between two messages of a member: Off", 20)
    r.key("Escape")
    r.expect("TITLE Manage", "back")
    button(r, "Admins")
    r.expect("FOCUS list item|", "its admins")
    button(r, "New admin...")
    r.expect("FOCUS list item|", "a new one: who")
    who = r.last_focus()[10:].split(",")[0]
    r.key("Return")
    r.expect("FOCUS check box|Change the name and photo", "what they may do")
    r.key("space")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setChatMemberStatus", lambda q: q["status"]["@type"] == "chatMemberStatusAdministrator" and not q[
        "status"]["rights"]["can_change_info"] and q["status"]["rights"]["can_delete_messages"], "with those rights")
    r.expect("SAY %s is an admin." % who, "said")
    r.press_to("shift+Tab", "list item|")
    r.press_to("Down", "list item|" + who, 6) if who not in r.last_focus() else None
    r.press("Take the rights away...")
    r.tab_to("button|Take them away", back=True)
    r.key("Return")
    r.expect("SAY %s is not an admin any more." % who, "and not any more")
    r.key("Escape")
    r.expect("TITLE Manage", "back")


def removing(r):
    """From the list of members: out, and back in."""
    r.key("Escape")
    r.expect("PAGE info", "the info again")
    r.press_to("Tab", "list item|", 12, "its members")
    r.press_to("Down", "list item|Bob Example", 12)
    r.key("Menu")
    r.expect("FOCUS menu item|", "the menu of a member")
    r.choose("Remove...", key="")
    r.expect("FOCUS button|Cancel", "asks first")
    r.tab_to("button|Remove for good", back=True)
    r.key("Return")
    r.requested("banChatMember", what="removed")
    r.expect("SAY Bob Example is not in the group any more.", "said")
    r.expect("FOCUS list item|", "the keyboard goes to the member beside")


def lately(r):
    manage(r, "Sona Friends")
    button(r, "What happened lately")
    r.expect("FOCUS list item|", "what happened in the last two days")
    r.key("Down")
    r.expect("FOCUS list item|", "one after the other")
    r.key("Escape")
    r.expect("TITLE Manage", "back")
    button(r, "Removed people")
    r.expect("FOCUS list item|", "who was removed")
    r.press_to("Down", "list item|Bob Example", 3)
    r.key("Return")
    r.expect("SAY Bob Example may come back.", "Enter lets them come back")
    r.key("Escape", "Escape")


def channel(r):
    manage(r, "Sona News, channel")
    button(r, "The group for its comments...")
    r.expect("FOCUS list item|No group, no comments", "where the comments go")
    r.key("Escape")
    r.tab_to("check box|Sign messages with the admin's name")
    r.key("space")
    r.requested("toggleSupergroupSignMessages", lambda q: q["sign_messages"], "a check box")
    button(r, "Numbers")
    r.expect("TEXT ", "how many read it")
    r.expect("FOCUS text|Numbers", "in a window to read")
    r.requested("getChatStatistics", lambda q: q["chat_id"] == NEWS, "from Telegram")
    r.key("Escape")


def run(r):
    r.open()
    for part in (names, invites, joining, members, removing, lately, channel):
        print("--", part.__name__)
        part(r)


if __name__ == "__main__":
    driver.main(run, __doc__)
