#!/usr/bin/env python3
"""More of running a group and a channel: the description, the photo,
reactions, old messages, slow mode, forwarding, the group for comments,
changing an invite link, what is different in a small group, and one that
becomes a large one. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_running.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CLUB, NEWS, USERS  # noqa: E402
from ui_manage import manage  # noqa: E402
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
    r.key("ctrl+a")
    r.type("x" * 129)
    r.tab_to("button|Save")
    r.key("Return")
    r.expect("SAY A name has at most 128 letters, this one has 129.", "a name that is too long: said, and not sent")
    r.press_to("Tab", "text|Name", 6)
    r.key("ctrl+a")
    r.type("Sona Users")
    r.tab_to("text|Description")
    r.key("ctrl+a")
    r.type("All about Sona")
    r.slow("setChatDescription")
    r.tab_to("button|Save")
    r.key("Return")
    r.never("Saved.", 0.8)
    r.slow("setChatDescription", False)
    r.requested("setChatDescription", lambda q: q["chat_id"] == USERS and q["description"] == "All about Sona",
                "a new description")
    if r.asked("setChatTitle"):
        driver.fail("the name was sent, though it is the same, or too long")
    r.expect("SAY Saved.", "said when Telegram has it, not before")
    folder = os.path.join(r.tmp, "home", "Pictures")
    make_files(folder)
    r.button("Photo...")
    r.choose_file(os.path.join(folder, "a.png"))
    r.requested("setChatPhoto", lambda q: q["chat_id"] == USERS and q["photo"]["@type"] == "inputChatPhotoStatic" and q[
        "photo"]["photo"]["path"].endswith(".jpg"), "a photo, made fit for Telegram")
    r.expect("SAY The photo is changed.", "said")
    switch(r, "Nobody can forward or save its messages", "toggleChatHasProtectedContent",
           lambda q: q["chat_id"] == USERS and q["has_protected_content"])


def topics(r):
    """Without topics, new members may be kept from the old messages. A
    box that Telegram refuses goes back."""
    if any("New members see" in x for x in r.go_round()):
        driver.fail("a group with topics always shows its old messages, but it is asked")
    r.fail_next("toggleSupergroupIsForum", "CHAT_ADMIN_REQUIRED")
    r.tab_to("check box|Topics", back=True)
    r.key("space")
    r.expect("SAY Only admins can do that, with the right for it.", "Telegram refuses: said")
    r.key("space")
    r.expect("SAY Topics are off.", "the box went back, so pressing it again does the same")
    if [q["is_forum"] for q in r.asked("toggleSupergroupIsForum")] != [False, False]:
        driver.fail("the box did not go back: %s" % r.asked("toggleSupergroupIsForum"))
    r.on("check box|Topics", "the keyboard stays")
    switch(r, "New members see the old messages", "toggleSupergroupIsAllHistoryAvailable",
           lambda q: q["supergroup_id"] == 300 and not q["is_all_history_available"], back=True)


def reactions(r):
    """Which reactions are allowed: all, only some, or none."""
    r.button("Reactions to messages: all...", back=True)
    r.expect("FOCUS list item|All, chosen", "all reactions now")
    r.key("Down")
    r.expect("FOCUS list item|Only some", "or only some")
    r.key("Return")
    r.expect("FOCUS list item|thumbs up", "which ones")
    for name in ("red heart", "party popper"):
        r.press_to("Down", "list item|" + name, 9)
        r.key("space")
        r.expect("SAY Chosen. ", name)
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setChatAvailableReactions", lambda q: [x["emoji"] for x in q["available_reactions"].get(
        "reactions", [])] == ["\u2764", "\U0001F389"], "only two")
    r.expect("SAY Saved.", "said")
    r.on("button|Reactions to messages: only red heart, party popper...", "the button says which")
    r.key("space")
    r.expect("FOCUS list item|", "once more")
    r.press_to("Down", "list item|None", 3)
    r.key("Return")
    r.requested("setChatAvailableReactions", lambda q: q["available_reactions"] == {
        "@type": "chatAvailableReactionsSome", "reactions": [], "max_reaction_count": 11}, "none")
    r.on("button|Reactions to messages: none...", "the button says so")
    r.key("Escape")


def channel_reactions(r):
    """In a channel "all" are all that there are, one by one."""
    manage(r, "Sona News, channel")
    r.button("Reactions to messages: all...")
    r.expect("FOCUS list item|All, chosen", "a channel")
    r.key("Return")
    r.requested("setChatAvailableReactions", lambda q: q["chat_id"] == NEWS and q["available_reactions"][
        "@type"] == "chatAvailableReactionsAll", "all are allowed")
    r.expect("SAY Saved.", "said")
    r.on("button|Reactions to messages: all...", "and that is what the button says")
    r.key("Escape")


def links_and_time(r):
    manage(r, "Sona Users")
    r.button("What members may do")
    r.expect("TITLE What members may do", "a page")
    r.press_to("Tab", "toggle button|Time between two messages of a member: Off", 20)
    r.key("space", "Down", "Down", "Return")        # its list: Off, 10 seconds, 30 seconds
    r.requested("setChatSlowModeDelay", lambda q: q["chat_id"] == USERS and q["slow_mode_delay"] == 30, "30 seconds")
    r.expect("SAY Saved.", "said")
    r.on("toggle button|Time between two messages of a member: 30 seconds", "the button says it")
    r.key("Escape")
    r.expect("TITLE Manage Sona Users", "back")
    r.button("Invite links", back=True)
    r.expect("FOCUS list item|The main link", "the invite links")
    r.press("Change...")
    r.expect("SAY The main link stays as it is: anybody can use it, always. Switch it off, and Telegram makes a new "
             "one.", "the main one can't be changed")
    if r.asked("editChatInviteLink"):
        driver.fail("Telegram was asked to change the main link")
    r.press("Switch off...")
    r.sure("Switch it off")
    r.requested("revokeChatInviteLink", lambda q: q["invite_link"] == "https://t.me/+SonaUsers", "but it can go")
    r.expect("SAY The link is off.", "said")
    r.press_to("shift+Tab", "list item|", 4)
    r.press_to("Home", "list item|The main link, https://t.me/+Fresh", 2, "a new main one is there")
    r.button("New link...")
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


def comments(r):
    """A group for comments shows its old messages, and is a large one."""
    r.world_is("for_comments", [USERS, CLUB])
    r.world_is("hides_old", [USERS])
    manage(r, "Sona News, channel")
    r.button("The group for its comments...")
    r.expect("FOCUS list item|No group, no comments", "where the comments go")
    r.key("Down")
    r.expect("FOCUS list item|Sona Users", "a group of yours")
    r.key("Return")
    r.expect("FOCUS button|Cancel", "its new members don't see the old messages: a question")
    r.key("Return")
    r.on("button|The group for its comments...", "Cancel: nothing changes")
    if r.asked("setChatDiscussionGroup"):
        driver.fail("the group was set though you said no")
    r.key("space")
    r.press_to("Down", "list item|Sona Users", 3)
    r.key("Return")
    r.sure("Show them")
    r.requested("toggleSupergroupIsAllHistoryAvailable", lambda q: q["supergroup_id"] == 300 and q[
        "is_all_history_available"], "they are shown first")
    r.requested("setChatDiscussionGroup", lambda q: q["chat_id"] == NEWS and q["discussion_chat_id"] == USERS, "chosen")
    r.expect("SAY Saved.", "said")
    r.key("space")
    r.press_to("Down", "list item|Book Club", 4)
    r.key("Return")
    r.sure("Make it a large group")
    r.requested("upgradeBasicGroupChatToSupergroupChat", lambda q: q["chat_id"] == CLUB, "a small group becomes a large one")
    r.requested("setChatDiscussionGroup", lambda q: q["discussion_chat_id"] < -1000000000000 and q[
        "discussion_chat_id"] != USERS, "and that one is chosen")
    r.expect("SAY Saved.", "said")
    r.on("button|The group for its comments...", "the page stays")
    r.key("Escape", "Escape")


def new_group(r):
    r.key("ctrl+n")
    r.expect("TITLE New message", "a new group")
    r.button("New group...")
    r.type("Walkers")
    r.key("Return")
    r.expect("FOCUS list item|", "who comes in")
    r.press_to("Home", "list item|Alice Example", 2)
    r.key("space")
    r.press_to("Down", "list item|Bob Example")
    r.key("space")
    r.tab_to("button|Make the group")
    r.key("Return")
    r.requested("createNewBasicGroupChat", lambda q: q["title"] == "Walkers", "made")
    r.expect("PAGE chat", "and open")
    r.expect("FOCUS list item|", "with a message in it")


def small(r):
    """In a small group every admin may do all, and nobody can be kept out."""
    manage(r, "Walkers")
    r.button("Admins")
    r.expect("FOCUS list item|You, owner", "its admins")
    r.button("New admin...")
    r.expect("FOCUS list item|Alice Example", "a new one: who")
    r.key("Return")
    r.sure("Make them an admin")
    r.requested("setChatMemberStatus", lambda q: q["member_id"]["user_id"] == ALICE and q["status"][
        "@type"] == "chatMemberStatusAdministrator" and q["status"]["rights"]["can_delete_messages"] and q["status"][
            "rights"]["can_promote_members"], "with all rights, and no boxes to choose some")
    r.expect("SAY Alice Example is an admin.", "said")
    r.press_to("shift+Tab", "list item|", 4)
    r.press_to("End", "list item|Alice Example, admin", 2)
    r.key("Return")
    r.expect("SAY In a small group every admin may do all.", "there is nothing to choose")
    r.key("Escape", "Escape")
    r.expect("PAGE info", "the info of the group")
    r.press_to("Tab", "list item|", 12, "its members")
    r.press_to("Down", "list item|Bob Example", 5)
    r.choose("Remove...")
    r.expect("FOCUS button|Cancel", "removing asks")
    stops = r.go_round()
    if [s for s in stops if s.startswith("button|Remove")] != ["button|Remove"]:
        driver.fail("the ways to remove somebody from a small group: %s" % stops)
    r.tab_to("button|Remove", back=True)
    r.key("Return")
    r.requested("setChatMemberStatus", lambda q: q["member_id"]["user_id"] == BOB and q["status"][
        "@type"] == "chatMemberStatusLeft", "out")
    if r.asked("banChatMember"):
        driver.fail("a small group was asked to keep somebody out")
    r.expect("SAY Bob Example is not in the group any more.", "said")


def larger(r):
    """Topics need a large group."""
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
    driver.through(r, group, topics, reactions, channel_reactions, links_and_time, comments, new_group, small, larger)


if __name__ == "__main__":
    driver.main(run, __doc__)
