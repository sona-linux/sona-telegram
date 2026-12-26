#!/usr/bin/env python3
"""Several accounts: adding one, how many there can be, and logging out of
one. (ui_two_accounts.py has what goes on between them.) One of the window
tests: ui_test.py runs them all.

    python3 tests/ui_accounts.py tests/standin_td.py [COMMAND]
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from driver import fail  # noqa: E402

FIRST, WORK = "Sona Telegram, Sam Tester", "Sona Telegram, Sam Work"


def of(number, check=lambda q: True):
    """A request that this account made."""
    return lambda q: q.get("@account", 1) == number and check(q)


def folder(r, number):
    return os.path.join(r.data, "accounts", str(number))


def online(on):
    return lambda q: q["name"] == "online" and bool(q["value"].get("value")) == on


def settings(r):
    with open(os.path.join(r.config, "settings.json"), encoding="utf-8") as f:
        return json.load(f)


def number_typed(r, number):
    r.type("+1555555020%d" % number)
    r.key("Return")
    r.expect("FOCUS text|Code from Telegram", "its phone number, and a code")


def adding(r):
    """The login page for one more account, and back again."""
    r.requested("setOption", online(True), "you are online with the only one")
    r.key("ctrl+shift+2")
    r.expect("SAY You have one account here. The main menu, F10, can add another one.", "only one account: said")
    r.choose("Add an account...", key="F10")
    r.expect("FOCUS text|Phone number", "a login page")
    r.requested("setTdlibParameters", lambda q: q["database_directory"] == os.path.join(folder(r, 2), "database"),
                "with a folder of its own")
    r.tab_to("button|Back to Sam Tester")
    r.key("space")
    r.expect("PAGE main", "back")
    r.expect("FOCUS list item|Book Club", "at the chats")
    r.requested("destroy", of(2), "and the other one goes")
    r.wait_for(lambda: not os.path.exists(folder(r, 2)), "nothing of it is left on the computer")
    # In the middle of it, while Telegram takes its time.
    r.choose("Add an account...", key="F10")
    r.expect("FOCUS text|Phone number", "once more")
    r.whose = 2
    r.slow("setAuthenticationPhoneNumber")
    r.type("+15555550202")
    r.key("Return")
    r.key("Escape")
    r.whose = 1
    r.expect("PAGE main", "Escape goes back too")
    r.expect("SAY Sam Tester.", "and says to whom")
    r.on("list item|Book Club", "at the chats", window="Sona Telegram")


def the_same(r):
    """The number of an account that is there already."""
    r.settings_page("Accounts")
    r.expect("FOCUS list item|Sam Tester, 4 unread chats, the one you see now", "the page with your accounts")
    r.button("Add an account...")
    r.expect("FOCUS text|Phone number", "one more, from there")
    if r.asked("setAuthenticationPhoneNumber", of(2)) and r.last_focus().endswith("0202"):
        fail("the number typed before is still there")
    r.type("+1 555 555 0100")
    r.key("Return")
    r.expect("FOCUS button|", "the number of the first one: a question")
    r.tab_to("button|Go to it", back=True)
    r.key("Return")
    r.expect("PAGE main", "back to it")
    if r.asked("setAuthenticationPhoneNumber", lambda q: q["phone_number"].endswith("0100")):
        fail("Telegram was asked to log in to the same account again")


def log_in(r):
    proxy = {"@type": "proxy", "server": "proxy.example", "port": 443, "type": {
        "@type": "proxyTypeMtproto", "secret": "0123456789abcdef0123456789abcdef"}}
    r.world_is("proxies", [{"@type": "addedProxy", "id": n, "last_used_date": 0, "is_enabled": n == 2, "comment": "",
                            "proxy": dict(proxy, server="proxy%d.example" % n)} for n in (1, 2)])
    r.choose("Add an account...", key="F10")
    r.expect("FOCUS text|Phone number", "a third time")
    r.requested("addProxy", of(2, lambda q: q["enable"] and q["proxy"]["server"] == "proxy2.example"),
                "it goes to Telegram through the same proxy")
    if len(r.asked("addProxy")) != 1:
        fail("proxies that are not used were taken along")
    number_typed(r, 2)
    r.type("12345")
    r.key("Return")
    r.expect("FOCUS password text|Two-step password", "its password")
    r.type("banana")
    r.key("Return")
    r.expect("PAGE main", "logged in to the second account")
    r.expect("FOCUS list item|Alice Example", "at its chats")
    r.title = WORK
    r.on("list item|Alice Example", "the title of the window has its name")
    r.wait_for(lambda: settings(r).get("account") == 2, "it is the one you see at the next start")
    r.requested("setOption", of(1, online(False)), "the first one is not online any more")
    r.requested("setOption", of(2, online(True)), "but this one is")
    r.key("End")
    r.expect("FOCUS list item|Bob Example", "it has two chats")
    r.key("Home")


def three(r):
    """Telegram allows three accounts, and one more for each with Premium."""
    r.choose("Add an account...", key="F10")
    r.title = "Sona Telegram"
    r.expect("FOCUS text|Phone number", "a third one")
    number_typed(r, 3)
    r.type("12345")
    r.key("Return")
    r.expect("FOCUS password text|", "its password")
    r.type("banana")
    r.key("Return")
    r.expect("PAGE main", "logged in to a third")
    r.title = "Sona Telegram, Sam Tester, .1 555 555 0203"
    r.focus()
    r.title = "Sona Telegram, Sam Tester, +1 555 555 0203"
    r.on("list item|", "two have the same name: with the phone number")
    if "Add an account..." in r.entries("F10"):
        fail("there can be a fourth, without Premium")
    r.whose = 3
    r.premium()
    r.whose = 1
    if "Add an account..." not in r.entries("F10"):
        fail("there can be no fourth, with Premium")
    print("ok: with Premium there can be one more")


def leaving(r):
    """Logging out: here, of another one; and from your phone."""
    r.settings_page("Accounts")
    r.press_to("Home", "list item|Sam Tester, +1 555 555 0100", 2, "the first account")
    r.press("Log out...")
    r.sure("Log out")
    r.requested("logOut", of(1), "logged out, though you see another")
    r.expect("Logged out of Sam Tester.", "said")
    r.press_to("shift+Tab", "list item|", 4)
    r.press_to("Home", "list item|Sam Work", 2, "its row is gone")
    r.wait_for(lambda: not os.path.exists(os.path.join(r.data, "database")), "and its folder")
    if not os.path.exists(folder(r, 2)):
        fail("the folder of another account is gone too")
    r.title = "Sona Telegram, Sam Tester"
    r.whose = 3
    r.inject({"@type": "standinLogOut"})
    r.expect("SAY Telegram logged this computer out of the account Sam Tester. Log in again to use it here.",
             "from your phone: said")
    r.expect("SAY Sam Work.", "and the window shows the one that is left")
    r.title = "Sona Telegram"
    r.on("list item|", "at its chats; the title is only the program's again")
    r.whose = 2
    if r.asked("logOut", of(2)):
        fail("the second account was logged out")
    r.choose("Log out...", key="F10")
    r.sure("Log out")
    r.expect("FOCUS text|Phone number", "the last one: the phone number")
    if any(x.startswith("button|Back") for x in r.go_round()):
        fail("there is nothing to go back to, but a button for it")
    r.key("ctrl+q")
    r.app.wait(driver.TIMEOUT)


def run(r):
    r.open()
    driver.through(r, adding, the_same, log_in, three, leaving)


if __name__ == "__main__":
    driver.main(run, __doc__)
