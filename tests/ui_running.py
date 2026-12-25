#!/usr/bin/env python3
"""More of running a group and a channel: the description, the photo,
reactions, old messages, slow mode, forwarding, the group for comments,
changing an invite link, and a small group that becomes a large one. One
of the window tests: ui_test.py runs them all.

    python3 tests/ui_running.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import NEWS, USERS  # noqa: E402
from ui_manage import button, manage  # noqa: E402
from ui_writing import make_files  # noqa: E402


def switch(r, name, kind, check, back=False):
    """A check box of the page, pressed once; what Telegram is asked."""
    r.tab_to("check box|" + name, back)
    r.key("space")
    r.requested(kind, check, name)
    r.expect("SAY O", "said: On or Off")


def group(r):
    manage(r, "Sona Users")
    r.expect("FOCUS button|Name and description...", "its name and description")
    r.key("space")
    r.tab_to("text|Description")
    r.key("ctrl+a")
    r.type("All about Sona")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setChatDescription", lambda q: q["chat_id"] == USERS and q["description"] == "All about Sona",
                "a new description")
    if r.asked("setChatTitle"):
        driver.fail("the name was sent again, though it is the same")
    r.expect("SAY Saved.", "said")
    folder = os.path.join(r.tmp, "home", "Pictures")
    make_files(folder)
    button(r, "Photo...")
    r.choose_file(os.path.join(folder, "a.png"))
    r.requested("setChatPhoto", lambda q: q["chat_id"] == USERS and q["photo"]["@type"] == "inputChatPhotoStatic" and q[
        "photo"]["photo"]["path"].endswith(".jpg"), "a photo, made fit for Telegram")
    r.expect("SAY The photo is changed.", "said")
    switch(r, "Everybody can react to messages", "setChatAvailableReactions",
           lambda q: q["available_reactions"]["@type"] == "chatAvailableReactionsSome")
    switch(r, "New members see the old messages", "toggleSupergroupIsAllHistoryAvailable",
           lambda q: q["supergroup_id"] == 300 and not q["is_all_history_available"])
    switch(r, "Nobody can forward or save its messages", "toggleChatHasProtectedContent",
           lambda q: q["chat_id"] == USERS and q["has_protected_content"])
    r.tab_to("check box|Topics", back=True)
    r.key("space")
    r.requested("toggleSupergroupIsForum", lambda q: q["supergroup_id"] == 300 and not q["is_forum"], "no topics")
    r.expect("SAY Topics are off.", "said")


def links_and_time(r):
    button(r, "What members may do")
    r.expect("TITLE What members may do", "a page")
    r.press_to("Tab", "toggle button|Time between two messages of a member: Off", 20)
    r.key("space", "Down", "Down", "Return")        # its list: Off, 10 seconds, 30 seconds
    r.requested("setChatSlowModeDelay", lambda q: q["chat_id"] == USERS and q["slow_mode_delay"] == 30, "30 seconds")
    r.expect("SAY Saved.", "said")
    r.on("toggle button|Time between two messages of a member: 30 seconds", "the button says it")
    r.key("Escape")
    r.expect("TITLE Manage Sona Users", "back")
    button(r, "Invite links", back=True)
    r.expect("FOCUS list item|The main link", "the invite links")
    button(r, "New link...")
    r.expect("FOCUS text|Name, only admins see it", "a new one")
    r.type("Guests")
    r.key("Return")
    r.requested("createChatInviteLink", lambda q: q["name"] == "Guests" and q["member_limit"] == 0, "for all")
    r.expect("SAY Saved. The link is copied.", "made")
    r.press_to("shift+Tab", "list item|")
    r.press_to("End", "list item|Guests", 2)
    r.press("Change...")
    r.expect("FOCUS text|Name, only admins see it", "to change it")
    r.tab_to("check box|Admins decide who comes in")
    r.key("space")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("editChatInviteLink", lambda q: q["name"] == "Guests" and q["creates_join_request"], "changed")
    r.expect("SAY Saved. The link is copied.", "said")
    r.key("Escape", "Escape", "Escape")


def channel(r):
    manage(r, "Sona News, channel")
    button(r, "The group for its comments...")
    r.expect("FOCUS list item|No group, no comments", "where the comments go")
    r.key("Down")
    r.expect("FOCUS list item|Sona Users", "a group of yours")
    r.key("Return")
    r.requested("setChatDiscussionGroup", lambda q: q["chat_id"] == NEWS and q["discussion_chat_id"] == USERS, "chosen")
    r.expect("SAY Saved.", "said")
    r.key("Escape", "Escape")


def larger(r):
    """A new small group; topics need a large one."""
    r.key("ctrl+n")
    r.expect("TITLE New message", "a new group")
    button(r, "New group...")
    r.type("Walkers")
    r.key("Return")
    r.expect("FOCUS list item|", "who comes in")
    r.press_to("Down", "list item|Bob Example")
    r.key("space")
    r.tab_to("button|Make the group")
    r.key("Return")
    r.requested("createNewBasicGroupChat", lambda q: q["title"] == "Walkers", "made")
    r.expect("PAGE chat", "and open")
    r.expect("FOCUS list item|", "with a message in it")
    manage(r, "Walkers")
    r.tab_to("check box|Topics")
    r.key("space")
    r.expect("FOCUS button|Cancel", "topics need a large group: a question")
    r.tab_to("button|Make it a large group", back=True)
    r.key("Return")
    r.requested("upgradeBasicGroupChatToSupergroupChat", what="Telegram makes one of it")
    r.requested("toggleSupergroupIsForum", lambda q: q["is_forum"], "and it has topics")
    r.expect("SAY Topics are on.", "said")


def run(r):
    r.open()
    for part in (group, links_and_time, channel, larger):
        print("--", part.__name__)
        part(r)


if __name__ == "__main__":
    driver.main(run, __doc__)
