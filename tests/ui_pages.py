#!/usr/bin/env python3
"""The rarer parts of the settings, and of running a group: downloads,
sharing your contact, who is always allowed, a new two-step password,
proxies that are wrong or of another kind, a device's details, folders;
what one member may do, an admin you can't change, a small group that
becomes a large one, its photo, and all that can have happened in it. One
of the window tests: ui_test.py runs them all.

    python3 tests/ui_pages.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOB, CAROL, ME, USERS  # noqa: E402
from ui_manage import manage  # noqa: E402
from ui_writing import make_files  # noqa: E402


def downloads(r):
    """What you saved from Telegram."""
    r.key("ctrl+j")
    r.expect("TITLE Downloads", "Control+J: your downloads")
    r.expect("SAY You have saved nothing from Telegram yet.", "none yet: said")
    r.key("Escape")
    r.open_chat("Alice Example")
    r.press_to("Down", "list item|Forwarded from Bob Example. File: reading-list.txt", 6)
    r.key("ctrl+s")
    r.expect("SAY Saved in Downloads as reading-list.txt.", "a file is saved")
    r.key("ctrl+s")
    r.expect("SAY Saved in Downloads as reading-list (2).txt.", "and again")
    r.key("ctrl+j")
    r.expect("TITLE Downloads", "your downloads")
    r.expect("FOCUS list item|reading-list (2).txt, ", "the newest first, with its size and the time")
    r.key("Return")
    r.expect("OPEN reading-list (2).txt", "Enter opens it")
    r.press("Show its folder")
    r.expect("OPEN Downloads", "or its folder")
    r.press_to("shift+Tab", "list item|")
    r.press("Take it off this list")
    r.expect("SAY Off the list. The file stays in your Downloads folder.", "off the list")
    r.press_to("shift+Tab", "list item|reading-list.txt, ", 3)
    if not os.path.exists(os.path.join(r.env["HOME"], "Downloads", "reading-list (2).txt")):
        driver.fail("the file itself is gone")
    r.press("Delete the file...")
    r.sure("Delete")
    r.expect("SAY Deleted.", "the file itself, after a question")
    if os.path.exists(os.path.join(r.env["HOME"], "Downloads", "reading-list.txt")):
        driver.fail("the file is still there")
    r.expect("SAY You have saved nothing from Telegram yet.", "the list is empty again")
    r.key("Escape")
    r.expect("PAGE chat", "back in the chat")


def storage(r):
    r.settings_page("Data and storage")
    r.tab_to("toggle button|Keep files that you don't open for")
    r.key("space")
    r.expect("FOCUS menu item|", "the list of the choices, at the one of now")
    r.key("Down")
    r.expect("FOCUS menu item|", "the next choice")
    r.key("Return")
    r.requested("setOption", lambda q: q["name"] == "use_storage_optimizer" and q["value"]["value"], "how long files stay")
    r.expect("SAY Saved.", "said")
    for name in ("storage_max_files_size", "storage_max_file_count"):
        r.requested("setOption", lambda q, n=name: q["name"] == n and int(q["value"]["value"]) == 2 ** 31 - 1,
                    "and that only the time counts: " + name)
    r.button("Proxies")
    r.expect("TITLE Proxies", "proxies")
    r.button("New proxy...")
    r.expect("FOCUS toggle button|Kind: SOCKS5", "a new one")
    r.key("space", "Down", "Down", "Return")
    r.tab_to("text|Server")
    r.key("Return")
    r.expect("SAY Type the server's address.", "nothing typed")
    r.type("proxy.example")
    r.key("Tab")
    r.type("many")
    r.key("Return")
    r.expect("SAY The port is a number.", "a port that is no number")
    r.key("ctrl+a")
    r.type("443")
    r.key("Return")
    r.expect("SAY Type the secret.", "MTProto needs a secret")
    r.tab_to("text|Secret")
    r.type("0123456789abcdef0123456789abcdef")
    r.key("Return")
    r.requested("addProxy", lambda q: q["proxy"]["type"] == {
        "@type": "proxyTypeMtproto", "secret": "0123456789abcdef0123456789abcdef"}, "then it is added")
    r.expect("SAY Switched on.", "and in use")
    r.press_to("shift+Tab", "list item|proxy.example")
    r.press("Try it")
    r.expect("SAY Trying it.", "tried")
    r.expect("SAY It works. Telegram answered in ", "it works")
    r.button("New proxy...")
    r.expect("FOCUS toggle button|Kind: SOCKS5", "one more")
    r.key("space", "Down", "Return")
    r.tab_to("text|Server")
    r.type("web.example")
    r.key("Tab")
    r.type("8080")
    r.key("Return")
    r.requested("addProxy", lambda q: q["proxy"]["type"] == {
        "@type": "proxyTypeHttp", "username": "", "password": "", "http_only": False}, "an HTTP one")
    r.key("Escape", "Escape")


def contact(r):
    """Your own number, sent to somebody."""
    r.settings_page("My profile")
    r.button("Send my contact to somebody")
    r.expect("FOCUS list item|", "to whom")
    r.press_to("Down", "list item|Alice Example")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["chat_id"] == ALICE and q["input_message_content"]["contact"][
        "phone_number"] == world.PHONE, "your contact")
    r.expect("SAY Your number was sent.", "said")


def privacy(r):
    """Who is allowed although the others are not."""
    r.settings_page("Privacy and security")
    r.button("Who can call me")
    r.expect("TITLE ", "a page with the rule")
    r.press_to("Tab", "toggle button|", 6)
    r.key("space", "Down", "Down", "Return")
    r.requested("setUserPrivacySettingRules", lambda q: q["rules"]["rules"][-1]["@type"] == (
        "userPrivacySettingRuleRestrictAll"), "nobody")
    r.button("Always allow: nobody chosen...")
    r.expect("FOCUS list item|Alice Example, ", "but these")
    r.key("space")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setUserPrivacySettingRules", lambda q: q["rules"]["rules"][0] == {
        "@type": "userPrivacySettingRuleAllowUsers", "user_ids": [ALICE]}, "somebody is always allowed")
    r.on("button|Always allow: Alice Example...", "the page says it")


def password(r):
    """The first two-step password, with no email and with one."""
    r.settings_page("Privacy and security")
    r.button("Two-step password")
    r.expect("TITLE Two-step password", "a page")
    r.button("Switch it off...")
    r.expect("FOCUS password text|The password now", "off first")
    r.type("banana")
    r.key("Return")
    r.expect("SAY Saved.", "there is none now")
    r.on("button|Set a password...", "a new one")
    r.key("space")
    r.expect("FOCUS password text|New password", "twice")
    r.key("Return")
    r.expect("SAY Type a new password.", "nothing typed")
    r.type("cherry")
    r.key("Tab")
    r.type("cheery")
    r.key("Return")
    r.expect("SAY The two passwords are not the same.", "two different ones")
    r.key("ctrl+a")
    r.type("cherry")
    r.key("Return")
    r.expect("FOCUS button|Cancel", "without an email: asked")
    r.key("Return")
    r.on("button|Set a password...", "Cancel: nothing happened")
    if r.asked("setPassword", lambda q: q["new_password"] == "cherry"):
        driver.fail("the password was set though you said Cancel")
    r.key("space")
    r.expect("FOCUS password text|New password", "again")
    r.type("cherry")
    r.key("Tab")
    r.type("cherry")
    r.tab_to("text|Recovery email")
    r.type("sam@example.com")
    r.key("Return")
    r.requested("setPassword", lambda q: q["new_password"] == "cherry" and q["set_recovery_email_address"]
                and q["new_recovery_email_address"] == "sam@example.com", "with an email")
    r.expect("FOCUS text|Code", "the code from the email")
    r.key("Escape")
    r.expect("SAY It does not count yet. Telegram sent a code to s***@example.com. Your new password counts when you "
             "have typed it here.", "not now: the password does not count, and that is said")
    r.on("button|", "a button of the page")
    if any("Change the password" in x or "Set a password" in x for x in r.go_round()):
        driver.fail("a password that does not count yet is shown as one, or another one is offered")
    r.press_to("Tab", "button|Type the code from the email...", 20)
    r.key("space")
    r.expect("FOCUS text|Code", "now")
    r.type("999999")
    r.key("Return")
    r.expect("SAY That code is not right. Check it, and type it again.", "a wrong code")
    r.press_to("Tab", "button|Type the code from the email...", 20)
    r.key("space")
    r.type("123456")
    r.key("Return")
    r.expect("SAY Saved.", "the right one: now it counts")
    r.press_to("Tab", "button|Change the password...", 20, "and the page says so")


def devices(r):
    r.settings_page("Devices")
    r.expect("FOCUS list item|This computer, Sona, ", "this computer first")
    r.key("Return")
    r.expect("TEXT ", "Enter: all about it")
    r.on("text|", "in a window to read", "Sona")
    r.key("Escape")
    r.on("list item|This computer, ", "closed again")
    r.press("Log it out...")
    r.expect("SAY This is the computer you are at. Log out, in the settings, ends it.", "not from here")
    r.settings_page("Stickers")
    r.expect("FOCUS list item|Happy Cat", "your stickers")
    r.press("Take away")
    r.requested("changeStickerSet", lambda q: str(q["set_id"]) == "7001" and not q["is_installed"], "a set goes")
    r.expect("SAY Taken away.", "said")
    r.expect("SAY You have no sticker sets.", "that was the only one")


def folders(r):
    r.settings_page("Chat folders")
    r.expect("FOCUS list item|All chats", "your folders")
    r.press("Up")
    r.expect("SAY It is the first one.", "the first can't go up")
    r.press_to("shift+Tab", "list item|All chats")
    r.key("Return")
    r.expect("SAY All chats is not a folder of yours: it has no chats to choose, and it stays.", "nor be changed")
    r.key("Down", "Return")
    r.requested("getChatFolder", lambda q: q["chat_folder_id"] == 1, "Enter on a folder: to change it")
    r.expect("FOCUS text|Name", "its name")
    r.key("ctrl+a")
    r.type("A name that is too long")
    r.key("Return")
    r.expect("SAY A name has at most 12 letters.", "too long for Telegram")
    r.key("ctrl+a")
    r.type("Home")
    r.key("Return")
    r.expect("FOCUS list item|", "then its chats")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("editChatFolder", lambda q: q["folder"]["name"]["text"]["text"] == "Home" and sorted(
        q["folder"]["included_chat_ids"]) == [ALICE, BOB], "saved, with the chats it had")
    r.expect("SAY Saved.", "said")
    r.on("list item|Home", "the list has the new name")
    r.button("New folder...")
    r.expect("FOCUS text|Name", "a new one")
    r.key("Return")
    r.expect("SAY Type a name.", "without a name")
    r.type("Empty")
    r.key("Return")
    r.expect("FOCUS list item|", "its chats")
    r.tab_to("button|Save")
    r.key("Return")
    r.expect("SAY Choose at least one. Space chooses.", "none chosen")
    r.key("Escape")
    r.on("button|New folder...", "back")
    # In the menu of a folder's tab: more chats for it.
    r.key("alt+4")
    r.press_to("Right", "page tab|Home", 4)
    r.choose("Add chats...")
    r.expect("FOCUS list item|", "chats that are not in it")
    r.press_to("Down", "list item|Quiz Bot")
    r.key("space")
    r.tab_to("button|Add")
    r.key("Return")
    r.expect("SAY 1 chat added.", "added")
    r.requested("addChatToList", lambda q: q["chat_list"].get("chat_folder_id") == 1 and q["chat_id"] == world.BOT,
                "at Telegram")
    r.key("alt+1", "Escape")
    r.expect("SAY All chats.", "Escape: all chats")


def one_member(r):
    """What one member may do, less than the others."""
    r.to_chat("Sona Users")
    r.key("ctrl+i")
    r.expect("SAY Sona Users A ", "a group you run")
    r.press_to("Tab", "list item|", 14, "its members")
    r.press_to("Down", "list item|Carol Sample", 6)
    r.press("What you can do with them")
    r.choose("What they may do...", key="")
    r.expect("FOCUS check box|Write messages", "what may be taken away from one of them")
    r.key("space")
    r.tab_to("toggle button|For how long: Always")
    r.key("space", "Down", "Return")
    r.tab_to("button|Save")
    r.key("Return")
    said = r.requested("setChatMemberStatus", lambda q: q["member_id"]["user_id"] == CAROL and q["status"][
        "@type"] == "chatMemberStatusRestricted", "for a day")
    if said["status"]["permissions"]["can_send_basic_messages"] or not said["status"]["permissions"][
            "can_send_photos"] or not world.NOW + 80000 < said["status"]["restricted_until_date"] < world.NOW + 90000:
        driver.fail("not what was asked for: %s" % said)
    r.expect("SAY Saved.", "said")
    until = said["status"]["restricted_until_date"]
    r.wait_for(lambda: r.press_to("shift+Tab", "list item|") or "Carol Sample, " in r.last_focus(), "the list says it")
    r.choose("What they may do...")
    r.tab_to("check box|Send photos")
    r.key("space")
    r.tab_to("toggle button|For how long: As now, until ")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setChatMemberStatus", lambda q: q["status"].get("restricted_until_date") == until and not q["status"][
        "permissions"]["can_send_photos"], "one thing more, and it ends when it would have ended")
    r.press_to("shift+Tab", "list item|")
    r.choose("What they may do...")
    r.expect("FOCUS check box|Write messages", "and all of it back")
    r.key("space")
    r.tab_to("check box|Send photos")
    r.key("space")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setChatMemberStatus", lambda q: q["member_id"]["user_id"] == CAROL and q["status"][
        "@type"] == "chatMemberStatusMember", "then they are like the others")
    r.press_to("shift+Tab", "list item|")
    r.choose("Remove...")
    r.expect("FOCUS button|Cancel", "removing asks how")
    r.tab_to("button|Remove, they may come back", back=True)
    r.key("Return")
    r.requested("setChatMemberStatus", lambda q: q["member_id"]["user_id"] == CAROL and q["status"][
        "@type"] == "chatMemberStatusLeft", "out, but not for good")
    r.expect("SAY Carol Sample is not in the group any more.", "said")
    r.key("Escape")


def admins(r):
    """An admin that somebody else made; one that you may change."""
    r.world_is("members", [world.member(ME, world.OWNER), world.member(BOB, world.ADMIN),
                            world.member(ALICE, dict(world.ADMIN, can_be_edited=True))], USERS)
    manage(r, "Sona Users")
    r.button("Admins")
    r.expect("FOCUS list item|You, owner", "its admins")
    r.press_to("Down", "list item|Bob Example, admin", 4)
    r.key("Return")
    r.expect("SAY You can't change the rights of Bob Example.", "somebody else made Bob an admin")
    r.press("Take the rights away...")
    r.expect("SAY You can't change the rights of Bob Example.", "nor take them away")
    r.press_to("shift+Tab", "list item|")
    r.press_to("Down", "list item|Alice Example, admin", 4)
    r.key("Return")
    r.expect("FOCUS check box|Change the name and photo", "one that you may change")
    r.key("space")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setChatMemberStatus", lambda q: q["member_id"]["user_id"] == ALICE and q["status"]["rights"][
        "can_change_info"] and q["status"]["rights"]["can_delete_messages"], "one right more, the others stay")
    r.expect("SAY Saved.", "said")
    r.key("Escape", "Escape", "Escape")
    # Among the members: an admin's rights are what counts for them.
    r.to_chat("Sona Users")
    r.key("ctrl+i")
    r.expect("SAY Sona Users A ", "the group's info")
    r.press_to("Tab", "list item|", 14, "its members")
    r.press_to("Down", "list item|Alice Example, admin", 4)
    said = r.entries()
    if "Admin rights..." not in said or "What they may do..." in said:
        driver.fail("the menu of an admin: %s" % said)
    r.key("Escape")


def small_group(r):
    """A small group of your own: its photo, and a public link, which
    only a large one can have."""
    r.key("ctrl+n")
    r.button("New group...")
    r.expect("FOCUS text|Name of the group", "a new group")
    r.type("Walkers")
    r.key("Return")
    r.expect("FOCUS list item|", "who comes in")
    r.press_to("Down", "list item|Carol Sample")
    r.key("space")
    r.tab_to("button|Make the group")
    r.key("Return")
    r.expect("SAY Carol Sample could not be added.", "who could not be added is said")
    r.expect("FOCUS list|Messages in Walkers", "it is open")
    r.tab_to("button|More options", back=True)
    r.choose("Manage the group...", key="space")
    r.expect("TITLE Manage Walkers", "running it")
    folder = os.path.join(r.tmp, "home", "Pictures")
    make_files(folder)
    r.button("Photo...")
    r.choose_file(os.path.join(folder, "a.png"))
    r.requested("setChatPhoto", lambda q: q["photo"]["photo"]["path"].endswith(".jpg"), "a photo")
    r.expect("SAY The photo is changed.", "said")
    r.on("button|Photo...", "back at the button")
    r.key("space")
    r.sure("Take it away")
    r.requested("setChatPhoto", lambda q: q["photo"] is None, "taken away")
    r.expect("SAY The photo is gone.", "said")
    r.button("Public link...")
    r.expect("FOCUS text|Its name", "a public link")
    r.type("https://t.me/walkers_club")
    r.key("Return")
    r.sure("Make it a large group")
    r.requested("upgradeBasicGroupChatToSupergroupChat", what="Telegram makes a large group of it")
    r.requested("setSupergroupUsername", lambda q: q["username"] == "walkers_club", "with that link")
    r.expect("SAY It is public: t.me/walkers_club.", "said")
    r.on("list item|", "and the new group is open")


def lately(r):
    """All that can have happened in a group."""
    def person(uid):
        return {"@type": "messageSenderUser", "user_id": uid}
    link = {"@type": "chatInviteLink", "invite_link": "https://t.me/+Walk", "name": "Walk", "creator_user_id": ME,
            "date": world.NOW}
    member, banned, admin = (dict({"@type": "chatMemberStatus" + k}, **more) for k, more in (
        ("Member", {}), ("Banned", {}), ("Administrator", {"rights": world.rights("can_delete_messages")})))
    happened = [
        ("MemberJoined", {}, "came in"), ("MemberJoinedByInviteLink", {"invite_link": link}, "came in by the link Walk"),
        ("MemberInvited", {"user_id": BOB, "status": member}, "added Bob Example"),
        ("MemberPromoted", {"user_id": BOB, "old_status": member, "new_status": admin}, "made Bob Example an admin"),
        ("MemberPromoted", {"user_id": BOB, "old_status": admin, "new_status": member},
         "took the admin rights of Bob Example away"),
        ("MemberRestricted", {"member_id": person(BOB), "old_status": member, "new_status": banned}, "removed Bob Example"),
        ("MemberRestricted", {"member_id": person(BOB), "old_status": banned, "new_status": member},
         "let Bob Example come back"),
        ("UsernameChanged", {"old_username": "a", "new_username": "walkers"}, "changed the public link to @walkers"),
        ("UsernameChanged", {"old_username": "walkers", "new_username": ""}, "took the public link away"),
        ("SlowModeDelayChanged", {"old_slow_mode_delay": 0, "new_slow_mode_delay": 60}, "set slow mode to 1 minute"),
        ("SlowModeDelayChanged", {"old_slow_mode_delay": 60, "new_slow_mode_delay": 0}, "set slow mode to off"),
        ("MessageAutoDeleteTimeChanged", {"old_message_auto_delete_time": 0, "new_message_auto_delete_time": 86400},
         "set messages to delete themselves: after 1 day"),
        ("InvitesToggled", {"can_invite_users": False}, "stopped members from adding others"),
        ("IsAllHistoryAvailableToggled", {"is_all_history_available": False}, "hid the old messages from new members"),
        ("HasProtectedContentToggled", {"has_protected_content": True}, "switched off forwarding and saving"),
        ("IsForumToggled", {"is_forum": True}, "switched topics on"),
        ("VideoChatCreated", {"group_call_id": 1}, "started a voice chat")]
    r.world_is("events", [
        {"@type": "chatEvent", "id": str(900 - n), "date": world.NOW - 60 * n, "member_id": person(ALICE),
         "action": dict({"@type": "chatEvent" + kind}, **more)} for n, (kind, more, _words) in enumerate(happened)])
    manage(r, "Sona Users")
    r.button("What happened lately")
    for n, (_kind, _more, words) in enumerate(happened):
        if n:
            r.key("Down")
        r.expect("FOCUS list item|Alice Example %s. " % words, words)
    r.key("Escape")


def refused(r):
    """What Telegram does not allow, or can't give."""
    r.expect("TITLE Manage", "still running the group")
    r.fail_next("getChatEventLog", "CHAT_ADMIN_REQUIRED")
    r.button("What happened lately")
    r.expect("SAY Only admins can do that, with the right for it.", "said, and the page stays")
    r.on("button|What happened lately", "with the keyboard where it was")
    r.key("Escape", "Escape")


def websites(r):
    one = {"@type": "connectedWebsite", "browser": "Firefox", "platform": "Linux", "location": "Testland",
           "last_active_date": world.NOW - 3600, "log_in_date": world.NOW - 7200, "bot_user_id": world.BOT}
    r.world_is("websites", [dict(one, id="31", domain_name="quiz.example"), dict(one, id="32", domain_name="b.example")])
    r.settings_page("Privacy and security")
    r.button("Websites you are logged in to with Telegram")
    r.expect("FOCUS list item|quiz.example", "two websites")
    r.button("Log out of all of them")
    r.requested("disconnectAllWebsites", what="logged out of both")
    r.expect("SAY Logged out.", "said")
    r.expect("TITLE Privacy and security", "and back")


def run(r):
    r.open()
    driver.through(r, downloads, storage, contact, privacy, password, devices, folders, one_member, admins, small_group,
                   lately, refused, websites)


if __name__ == "__main__":
    driver.main(run, __doc__)
