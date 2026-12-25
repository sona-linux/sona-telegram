#!/usr/bin/env python3
"""The rarer settings: your birthday, photo and number, the two-step
password and its email, websites, devices, storage, proxies, stickers,
and sharing a folder. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_account.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import FAMILY, NEWS  # noqa: E402
from ui_settings import button  # noqa: E402
from ui_writing import make_files  # noqa: E402


def sure(r, name):
    """A question: the keyboard is on Cancel; Shift+Tab to the answer."""
    r.expect("FOCUS button|Cancel", "asks first")
    r.tab_to("button|" + name, back=True)
    r.key("Return")


def profile(r):
    r.settings_page("My profile")
    button(r, "Birthday: ")
    r.expect("FOCUS text|Birthday", "your birthday")
    r.type("tomorrowish")
    r.key("Return")
    r.expect("SAY Type a day, like December 24, or 12/24/1990.", "what is no day is not taken")
    r.key("ctrl+a")
    r.type("March 5, 1990")
    r.key("Return")
    r.requested("setBirthdate", lambda q: q["birthdate"] == {"@type": "birthdate", "day": 5, "month": 3, "year": 1990},
                "saved")
    r.on("button|Birthday: March 5, 1990...", "the page says it")
    folder = os.path.join(r.tmp, "home", "Pictures")
    make_files(folder)
    button(r, "Photo")
    r.choose_file(os.path.join(folder, "notes.txt"))
    r.expect("SAY This is not a photo.", "a file that is no photo")
    r.key("space")
    r.choose_file(os.path.join(folder, "a.png"))
    r.requested("setProfilePhoto", lambda q: q["photo"]["photo"]["path"].endswith(".jpg"), "a photo of you")
    r.expect("SAY The photo is changed.", "said")
    r.key("space")
    r.expect("FOCUS button|Cancel", "now it asks what to do with it")
    r.tab_to("button|Take it away", back=True)
    r.key("Return")
    r.requested("deleteProfilePhoto", lambda q: str(q["profile_photo_id"]) == "88", "taken away")
    r.expect("SAY The photo is gone.", "said")


def number(r):
    button(r, "Phone number: ")
    r.expect("FOCUS text|New phone number", "another number")
    r.type("+1 555 555 0177")
    r.key("Return")
    r.requested("sendPhoneNumberCode", lambda q: q["phone_number"] == "+1 555 555 0177" and q["type"][
        "@type"] == "phoneNumberCodeTypeChange", "Telegram sends it a code")
    r.expect("FOCUS text|Code", "the code")
    r.type("12345")
    r.key("Return")
    r.requested("checkPhoneNumberCode", lambda q: q["code"] == "12345", "typed")
    r.expect("SAY Your account has the new number.", "said")
    r.on("button|Phone number: +1 555 555 0177", "the page says it")


def password(r):
    r.settings_page("Privacy and security")
    button(r, "Two-step password")
    r.expect("TITLE Two-step password", "a page")
    button(r, "Change the password...")
    r.expect("FOCUS password text|The password now", "to change it")
    r.type("wrong")
    r.key("Tab")
    r.type("cherry")
    r.key("Tab")
    r.type("cherry")
    r.key("Return")
    r.expect("SAY ", "a wrong password is said")
    r.requested("setPassword", lambda q: q["old_password"] == "wrong", "Telegram did not take it")
    r.on("button|Change the password...", "back at the button")
    r.key("space")
    r.expect("FOCUS password text|The password now", "once more")
    r.type("banana")
    r.key("Tab")
    r.type("cherry")
    r.key("Tab")
    r.type("cherry")
    r.key("Return")
    r.requested("setPassword", lambda q: q["old_password"] == "banana" and q["new_password"] == "cherry", "changed")
    r.expect("SAY Saved.", "said")
    r.on("button|Change the password...", "the keyboard stays")
    button(r, "Add a recovery email...")
    r.expect("FOCUS password text|The password now", "a recovery email")
    r.type("cherry")
    r.key("Tab")
    r.type("sam@example.com")
    r.key("Return")
    r.requested("setRecoveryEmailAddress", lambda q: q["new_recovery_email_address"] == "sam@example.com", "asked for")
    r.expect("FOCUS text|Code", "the code from the email")
    r.type("123456")
    r.key("Return")
    r.requested("checkRecoveryEmailAddressCode", lambda q: q["code"] == "123456", "typed")
    r.expect("SAY Saved.", "said")
    r.on("button|Recovery email...", "the page has it now")
    button(r, "Switch it off...")
    r.expect("FOCUS password text|The password now", "switching it off asks for it")
    r.type("cherry")
    r.key("Return")
    r.requested("setPassword", lambda q: q["new_password"] == "", "switched off")
    r.expect("SAY Saved.", "said")
    r.on("button|Set a password...", "the page says so")


def privacy(r):
    r.key("Escape")
    r.expect("TITLE Privacy and security", "back")
    button(r, "Websites you are logged in to with Telegram")
    r.expect("FOCUS list item|quiz.example, Firefox, Testland, last used ", "websites")
    r.key("Return")
    r.requested("disconnectWebsite", lambda q: str(q["website_id"]) == "31", "logged out there")
    r.expect("SAY Logged out there.", "said")
    r.expect("SAY You are not logged in to any website with Telegram.", "and the list is empty")
    r.key("Escape")
    r.expect("TITLE Privacy and security", "back")
    button(r, "New chats delete their messages...")
    r.expect("FOCUS toggle button|Delete their messages: Never", "for new chats")
    r.key("space", "Down", "Down", "Return")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setDefaultMessageAutoDeleteTime", lambda q: q["message_auto_delete_time"]["time"] == 604800, "a week")
    r.expect("SAY Saved.", "said")
    r.tab_to("toggle button|Delete my account when I am away for")
    r.key("space", "Up", "Return")
    r.requested("setAccountTtl", lambda q: q["ttl"]["days"] < 365, "when you are away for long")
    r.expect("SAY Saved.", "said")
    button(r, "Delete all drafts...")
    sure(r, "Delete them")
    r.requested("clearAllDraftMessages", what="all drafts")
    r.expect("SAY Deleted.", "said")
    r.settings_page("Notifications and sounds")
    button(r, "Forget all that is muted...")
    sure(r, "Forget it")
    r.requested("resetAllNotificationSettings", what="nothing is muted any more")
    r.expect("SAY Done.", "said")


def storage(r):
    r.settings_page("Data and storage")
    button(r, "Delete the files...")
    sure(r, "Delete them")
    r.requested("optimizeStorage", lambda q: q["size"] == 0 and q["ttl"] == 0, "the files on this computer")
    r.expect("SAY Deleted.", "said")
    r.on("button|Delete the files...", "the keyboard stays")
    button(r, "Proxies")
    r.expect("TITLE Proxies", "proxies")
    button(r, "New proxy...")
    r.expect("FOCUS toggle button|Kind: SOCKS5", "a new one")
    r.tab_to("text|Server")
    r.type("nowhere.example")
    r.key("Tab")
    r.type("1080")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("addProxy", lambda q: q["proxy"]["server"] == "nowhere.example" and q["proxy"]["port"] == 1080 and q[
        "proxy"]["type"]["@type"] == "proxyTypeSocks5", "added")
    r.expect("SAY Switched on.", "and in use")
    r.press_to("shift+Tab", "list item|nowhere.example")
    r.press("Try it")
    r.requested("pingProxy", what="tried")
    r.expect("SAY ", "Trying it")
    r.expect("SAY ", "and that it does not work")
    r.press_to("shift+Tab", "list item|nowhere.example")
    r.key("Return")
    r.requested("disableProxy", what="Enter: not in use any more")
    r.expect("SAY Switched off.", "said")
    r.on("list item|nowhere.example", "the keyboard stays")
    r.key("Return")
    r.requested("enableProxy", lambda q: q["proxy_id"] == 1, "and in use again")
    r.expect("SAY Switched on.", "said")
    r.press("Delete")
    r.requested("removeProxy", lambda q: q["proxy_id"] == 1, "deleted")
    r.expect("SAY You have no proxies.", "the empty list says so")


def devices(r):
    r.settings_page("Devices")
    r.expect("FOCUS list item|", "where you are logged in")
    r.press_to("End", "list item|Phone", 2)
    r.press("Log it out...")
    sure(r, "Log it out")
    r.requested("terminateSession", lambda q: str(q["session_id"]) == "2", "logged out")
    r.expect("SAY Logged out.", "said")
    r.tab_to("toggle button|Log out devices that nobody uses for")
    r.key("space", "Up", "Return")
    r.requested("setInactiveSessionTtl", lambda q: q["inactive_session_ttl_days"] < 180, "after a shorter time")
    r.expect("SAY Saved.", "said")
    button(r, "Log out all other devices...")
    sure(r, "Log them out")
    r.requested("terminateAllOtherSessions", what="all others")
    r.expect("SAY All others are logged out.", "said")


def stickers(r):
    r.settings_page("Stickers")
    button(r, "Forget the recent stickers")
    r.requested("clearRecentStickers", what="the recent ones")
    r.expect("SAY Forgotten.", "said")
    button(r, "New sets...")
    r.expect("FOCUS list item|Sad Dog, 1 sticker", "sets that many people use")
    r.key("space")
    r.tab_to("button|Add")
    r.key("Return")
    r.requested("changeStickerSet", lambda q: str(q["set_id"]) == "7002" and q["is_installed"], "added")
    r.expect("SAY Added.", "said")


def folders(r):
    r.settings_page("Chat folders")
    r.expect("FOCUS list item|", "your folders")
    r.press_to("Down", "list item|Family", 5)
    r.press("Share...")
    r.requested("getChatsForChatFolderInviteLink", lambda q: q["chat_folder_id"] == FAMILY, "what can be shared")
    r.expect("FOCUS list item|Sona News", "its chats")
    r.tab_to("button|Make the link")
    r.key("Return")
    r.requested("createChatFolderInviteLink", lambda q: q["chat_folder_id"] == FAMILY and q["chat_ids"] == [NEWS], "made")
    r.expect("COPIED https://t.me/addlist/Folder1", "and copied")
    button(r, "Folders Telegram suggests...")
    r.expect("FOCUS list item|Unread. Messages you have not read", "folders that Telegram suggests")
    r.key("Return")
    r.requested("createChatFolder", lambda q: q["folder"]["exclude_read"], "taken")
    r.expect("SAY Added.", "said")


def run(r):
    r.open()
    for part in (profile, number, password, privacy, storage, devices, stickers, folders):
        print("--", part.__name__)
        part(r)


if __name__ == "__main__":
    driver.main(run, __doc__)
