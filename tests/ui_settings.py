#!/usr/bin/env python3
"""The settings: every page, what it says, and what it changes. One of
the window tests: ui_test.py runs them all.

    python3 tests/ui_settings.py tests/standin_td.py [COMMAND]
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, BOB, CHANNELS, FAMILY  # noqa: E402


def kept(r, name):
    """What is kept of a setting; None while it was never changed."""
    try:
        with open(os.path.join(r.config, "settings.json"), encoding="utf-8") as f:
            return json.load(f).get(name)
    except OSError:
        return None


def pages(r):
    """The list of pages, and that Escape goes back to it and out."""
    r.key("ctrl+comma")
    r.expect("FOCUS list item|My profile", "Control+comma: the settings")
    names = [r.last_focus()[10:]]
    for _ in range(14):
        r.key("Down")
        name = r.last_focus()[10:]
        if name in names:
            break
        names.append(name)
    print("ok: the pages:", ", ".join(names))
    for name in ("Reading and playing", "Notifications and sounds", "Privacy and security", "Data and storage",
                 "Chat folders", "Devices", "Stickers", "Keys", "About Sona Telegram", "Log out"):
        if not any(n.startswith(name) for n in names):
            driver.fail("the settings have no page " + name)
    r.key("Escape")
    r.on("list item|", "Escape: back to the chats")


def profile(r):
    r.settings_page("My profile")
    r.expect("FOCUS button|Name: Sam Tester...", "your name first")
    r.key("space")
    r.expect("FOCUS text|First name", "to change it")
    r.key("ctrl+a")
    r.type("Samuel")
    r.key("Return")
    r.requested("setName", lambda q: q["first_name"] == "Samuel" and q["last_name"] == "Tester", "changed at Telegram")
    r.on("button|Name: Samuel Tester...", "the page says the new one")
    r.button("Username: @sam_tester...")
    r.expect("FOCUS text|Username", "a username")
    r.key("ctrl+a")
    r.type("no")
    r.key("Return")
    r.expect("SAY ", "one that is too short is not taken")
    r.key("ctrl+a")
    r.type("samuel_tester")
    r.key("Return")
    r.requested("setUsername", lambda q: q["username"] == "samuel_tester", "changed")
    r.on("button|Username: @samuel_tester...", "and said")
    r.button("About me: ")
    r.expect("FOCUS text|A few words about you", "a few words about you")
    r.key("ctrl+a")
    r.type("Reads books.")
    r.key("Return")
    r.requested("setBio", lambda q: q["bio"] == "Reads books.", "changed")
    r.on("button|About me: Reads books....", "and said")
    r.button("Birthday: ")
    r.expect("FOCUS ", "a birthday")
    r.key("Escape")
    r.button("Copy my link")
    r.expect("COPIED https://t.me/samuel_tester", "your link, to give to somebody")


def reading(r):
    r.settings_page("Reading and playing")
    r.expect("FOCUS check box|Read new messages of the open chat", "messages that read themselves")
    r.key("space")
    r.wait_for(lambda: kept(r, "read_open") is not None, "Space switches it, and it is kept")
    was = kept(r, "read_open")
    r.key("space")
    r.wait_for(lambda: kept(r, "read_open") == (not was), "and back")
    r.key("Tab")
    r.expect("FOCUS toggle button|Say who sent each message: ", "who sent each message")
    r.button("Translate to: English...")
    r.expect("FOCUS list item|", "the languages")
    r.type("german")
    r.expect("SAY 1 found.", "typing finds one")
    r.key("Down", "Return")
    r.on("button|Translate to: German...", "chosen")
    if kept(r, "translate_to") != "de":
        driver.fail("the language is not kept: %r" % kept(r, "translate_to"))


def notifications(r):
    r.settings_page("Notifications and sounds")
    r.expect("FOCUS toggle button|Say new messages: All chats", "which new messages are said")
    r.key("Tab")
    r.expect("FOCUS check box|A sound for new messages", "a sound")
    r.key("Tab")
    r.expect("FOCUS check box|Start when you log in", "starting when you log in")
    entry = os.path.join(r.env["XDG_CONFIG_HOME"], "autostart", "sona-telegram.desktop")
    r.key("space")
    r.expect("SAY Sona Telegram does not start when you log in any more.", "switched off, and said")
    with open(entry, encoding="utf-8") as f:
        if "Hidden=true" not in f.read():
            driver.fail("the login entry is not switched off")
    r.key("space")
    r.expect("SAY Sona Telegram starts when you log in.", "and on again")
    r.key("Tab")
    r.expect("FOCUS check box|Messages in private chats", "for kinds of chats")
    r.key("space")
    r.requested("setScopeNotificationSettings", lambda q: q["scope"]["@type"] == "notificationSettingsScopePrivateChats"
                and q["notification_settings"]["mute_for"] > 0, "all private chats muted")
    r.key("space")
    r.requested("setScopeNotificationSettings", lambda q: q["notification_settings"]["mute_for"] == 0, "and not muted")
    r.tab_to("check box|Messages that mention me, also in muted groups")
    r.key("space")
    r.requested("setScopeNotificationSettings", lambda q: q["scope"]["@type"] == "notificationSettingsScopeGroupChats"
                and q["notification_settings"]["disable_mention_notifications"], "muted groups are all quiet")
    r.expect("SAY Off.", "said")
    r.key("space")
    r.expect("SAY On.", "and on again")


def privacy(r):
    r.settings_page("Privacy and security")
    r.button("Who sees when I was last online: everybody...")
    r.expect("TITLE Who sees when I was last online", "a page for one rule")
    r.expect("FOCUS toggle button|", "who")
    r.button("Never allow: nobody chosen...")
    r.expect("FOCUS list item|", "somebody who never may")
    r.press_to("Down", "list item|Bob Example")
    r.key("space")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setUserPrivacySettingRules", lambda q: q["setting"]["@type"] == "userPrivacySettingShowStatus" and any(
        x["@type"] == "userPrivacySettingRuleRestrictUsers" and x["user_ids"] == [BOB] for x in q["rules"]["rules"]),
        "everybody but Bob")
    r.on("button|Never allow: Bob Example...", "the page says so")
    r.key("space")
    r.expect("FOCUS list item|Bob Example, last seen recently, chosen", "who is chosen stands first")
    r.key("space")
    r.expect("SAY Not chosen. 0 in all.", "nobody any more")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setUserPrivacySettingRules", lambda q: [x["@type"] for x in q["rules"]["rules"]] == [
        "userPrivacySettingRuleAllowAll"], "that can be saved")
    r.on("button|Never allow: nobody chosen...", "the page says so")
    r.key("Escape")
    r.expect("TITLE Privacy and security", "Escape: back to the page before")
    r.on("button|Who sees when I was last online: ", "at the same button")
    r.button("Blocked people")
    r.expect("TITLE Blocked people", "blocked people")
    r.button("Block somebody...")
    r.expect("FOCUS list item|", "whom to block")
    r.press_to("Down", "list item|Alice Example")
    r.key("Return")
    r.requested("setMessageSenderBlockList", lambda q: q["sender_id"].get("user_id") == ALICE and q["block_list"],
                "blocked")
    r.press_to("shift+Tab", "list item|Dave Stranger")
    r.press_to("Down", "list item|Alice Example", 3)
    r.press("Unblock")
    r.requested("setMessageSenderBlockList", lambda q: not q["block_list"], "and not blocked any more")
    r.expect("SAY Unblocked.", "said")
    r.key("space")
    r.expect("SAY Unblocked.", "Dave too")
    r.expect("SAY Nobody is blocked.", "the empty list says so")
    r.key("Escape")
    r.expect("TITLE Privacy and security", "back")


def folders(r):
    r.settings_page("Chat folders")
    r.expect("FOCUS list item|All chats", "your folders")
    r.press_to("Down", "list item|Channels")
    r.press("Up")
    r.expect("SAY Moved, now number 2.", "a folder goes up")
    r.requested("reorderChatFolders", lambda q: q["chat_folder_ids"] == [CHANNELS, FAMILY], "at Telegram")
    r.press_to("shift+Tab", "list item|Channels", 3)
    r.press("Up")
    r.expect("SAY All chats is always the first one, without Telegram Premium.", "but not above all chats")
    if len(r.asked("reorderChatFolders")) != 1:
        driver.fail("Telegram was asked for what it does not do")
    r.premium()
    r.press("Up")
    r.expect("SAY Moved, now number 1.", "with Premium it does")
    r.requested("reorderChatFolders", lambda q: q["main_chat_list_position"] == 1, "at Telegram")
    r.press_to("shift+Tab", "list item|Channels", 3)
    r.press("Down")
    r.expect("SAY Moved, now number 2.", "and back")
    r.premium(False)
    r.button("New folder...")
    r.expect("FOCUS text|Name", "one that fills itself")
    r.type("Robots")
    r.tab_to("check box|Bots")
    r.key("space", "Return")
    r.expect("FOCUS list item|", "its chats")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("createChatFolder", lambda q: q["folder"]["include_bots"] and not q["folder"]["included_chat_ids"],
                "none has to be chosen")
    r.expect("SAY Saved.", "saved")
    r.button("New folder...")
    r.expect("FOCUS text|Name", "a new one")
    r.type("Friends")
    r.key("Return")
    r.expect("FOCUS list item|", "its chats")
    r.press_to("Down", "list item|Alice Example")
    r.key("space")
    r.tab_to("button|Save")
    r.key("Return")
    r.expect("SAY Saved.", "saved")
    r.requested("createChatFolder", lambda q: q["folder"]["included_chat_ids"] == [ALICE] and q["folder"]["name"][
        "text"]["text"] == "Friends", "with Alice in it")
    r.press_to("shift+Tab", "list item|")
    r.press_to("End", "list item|Friends", 2, "it is in the list")
    r.press("Change...")
    r.expect("FOCUS text|Name", "its name")
    r.key("Return")
    r.expect("FOCUS list item|Alice Example, chosen", "who is in it stands first")
    r.key("Escape")
    r.on("button|Change...", "nothing is changed")
    r.press("Delete...")
    r.expect("FOCUS button|Cancel", "deleting asks first")
    r.tab_to("button|Delete", back=True)
    r.key("Return")
    r.expect("SAY Deleted.", "deleted")


def others(r):
    """Data, devices, stickers, keys, about."""
    r.settings_page("Data and storage")
    r.button("Proxies")
    r.expect("TITLE Proxies", "proxies")
    r.key("Escape")
    r.expect("TITLE Data and storage", "and back")
    r.settings_page("Devices")
    r.expect("FOCUS list item|", "where you are logged in")
    r.settings_page("Stickers")
    r.expect("FOCUS list item|Happy Cat, 3 stickers", "your sticker sets")
    r.key("Return")
    r.expect("FOCUS text|Happy Cat", "what is in one")
    r.key("Escape")
    r.on("list item|Happy Cat", "back at it")
    for name, words in (("About Sona Telegram", "TEXT Sona Telegram "), ("Keys", "TEXT Sona Telegram")):
        r.key("ctrl+comma", "Home")
        r.press_to("Down", "list item|" + name, 14)
        r.key("Return")
        r.expect(words, name + ": words to read")
        r.expect("FOCUS text|", "in a window")
        r.key("Escape")
        r.on("list item|" + name, "Escape: back at it")


def run(r):
    r.open()
    driver.through(r, pages, profile, reading, notifications, privacy, folders, others)


if __name__ == "__main__":
    driver.main(run, __doc__)
