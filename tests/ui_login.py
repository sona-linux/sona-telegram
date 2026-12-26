#!/usr/bin/env python3
"""The first start, logging in, the closed window, the background, and
logging out. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_login.py tests/standin_td.py [COMMAND]
"""

import json
import os
import stat
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from driver import ApiStandin, fail  # noqa: E402
from standin_world import ALICE, CLUB, M  # noqa: E402


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def first_start(r):
    """No API ID, and Sona's can't be fetched (the network is down): the
    window says so, and what to do. Then it comes."""
    r.expect("PAGE missing", "with no API ID, the page that says what is missing")
    r.expect("MISSING fetch failed", "it says the fetch did not work")
    r.expect("FOCUS text|What is missing", "its words take the keyboard")
    if ApiStandin.asked < 1:
        fail("Sona's API ID was never asked for")
    own = os.path.join(r.config, "api.json")
    if os.path.exists(own):
        fail("a failed fetch left an api.json")
    ApiStandin.mode = "good"
    r.key("alt+r")
    r.expect("FOCUS text|Phone number", "Try again: the phone number box")
    with open(own) as f:
        if json.load(f) != driver.API_ANSWER:
            fail("the saved api.json is not the answer")
    if (mode(own), mode(r.config), mode(r.data)) != (0o600, 0o700, 0o700):
        fail("the modes of api.json and the folders: %o %o %o" % (mode(own), mode(r.config), mode(r.data)))
    print("ok: the fetched API ID, and TDLib's folder, are only yours")
    r.requested("setTdlibParameters", lambda q: q.get("api_id") == driver.API_ANSWER["api_id"],
                "and Telegram is started with it")


def number_and_code(r):
    r.type("+1 555 555 0100")
    r.key("Return")
    r.expect("text message to +1 555 555 0100", "the code box says where the code went", kind="INFO")
    r.expect("FOCUS text|Code from Telegram", "the code box")


def by_email(r):
    """Telegram sometimes wants an email address besides the phone."""
    def state(kind, **more):
        r.inject({"@type": "updateAuthorizationState", "authorization_state": dict({"@type": kind}, **more)})
    state("authorizationStateWaitEmailAddress", allow_apple_id=False, allow_google_id=False)
    r.expect("FOCUS text|Email address", "Telegram asks for an email address")
    r.type("sam@example.com")
    r.key("Return")
    r.requested("setAuthenticationEmailAddress", lambda q: q["email_address"] == "sam@example.com", "it goes there")
    state("authorizationStateWaitEmailCode", allow_apple_id=False, allow_google_id=False, code_info={
        "@type": "emailAddressAuthenticationCodeInfo", "email_address_pattern": "s***@example.com", "length": 6})
    r.expect("FOCUS text|Code from the email", "and a code comes back")
    r.type("123456")
    r.key("Return")
    r.requested("checkAuthenticationEmailCode", lambda q: q["code"] == {
        "@type": "emailAddressAuthenticationCode", "code": "123456"}, "which is typed")
    state("authorizationStateWaitRegistration", terms_of_service={
        "@type": "termsOfService", "text": world.text("Be kind.")})
    r.expect("INFO This phone number has no Telegram account yet.", "a number without an account: said with the box")
    r.expect("FOCUS text|Phone number", "for the phone number, again")
    state("authorizationStateWaitPremiumPurchase", store_product_id="p", support_email_address="x@example.com",
          support_email_subject="Help")
    r.expect("SAY Telegram asks for a payment to log in with this phone number here.", "a payment: said")
    r.on("text|Phone number", "still at the phone number")
    state("authorizationStateWaitOtherDeviceConfirmation", link="tg://login?token=1")
    r.expect("SAY Telegram asks you to confirm this login on another device.", "on another device")
    state("authorizationStateWaitPhoneNumber")
    r.expect("FOCUS text|Phone number", "the phone number again")


def log_in(r):
    """Phone number, code, two-step password; mistakes are said."""
    r.type("12")
    r.key("Return")
    r.expect("SAY Telegram says this phone number is not right", "a wrong number is said plainly")
    r.key("ctrl+a")
    number_and_code(r)
    r.type("11111")
    r.key("Return")
    r.expect("SAY That code is not right", "a wrong code is said plainly")
    r.tab_to("button|Send the code again")
    r.key("space")
    r.expect("SAY Telegram is sending the code again.", "a new code")
    r.press_to("shift+Tab", "text|Code from Telegram")
    r.type("12345")
    r.key("Return")
    r.expect("FOCUS password text|Two-step password", "the password box")
    r.type("apple")
    r.key("Return")
    r.expect("SAY That password is not right", "a wrong password is said plainly")
    r.type("banana")
    r.key("Return")
    r.expect("PAGE main", "logged in: the chats")
    r.expect("FOCUS list item|Book Club, group, pinned, 1 new message, 1 mention", "the first chat has the keyboard")


def closed(r):
    """Closing the window: it keeps running, and notices still come."""
    r.requested("setOption", lambda q: q["name"] == "online" and q["value"] == {
        "@type": "optionValueBoolean", "value": True}, "in front: others see you online")
    subprocess.run([sys.executable, os.path.join(driver.HERE, "x11_close.py"), r.focus()], env=r.env, check=True)
    r.expect("SPEAK Sona Telegram keeps running", "closing says it keeps running")
    r.requested("setOption", lambda q: q["name"] == "online" and not q["value"].get("value"),
                "closed: not online any more")
    r.inject({"@type": "standinNewMessage", "chat_id": ALICE, "id": M(18), "sender": ALICE,
              "text": "Ping while closed"})
    r.expect("SPEAK Message from Alice Example: Ping while closed", "with the window closed, the notice is spoken")
    r.job("spd-say -P message -- Message from Alice Example: Ping while closed",
          "through speech-dispatcher's stand-in, with no screen reader here")
    if r.app.poll() is not None:
        fail("it stopped when the window closed")
    # Starting it again brings the window back; Control+Q quits.
    r.program().wait(driver.TIMEOUT)
    r.focus()
    r.requested("setOption", lambda q: q["name"] == "online", "in front again")
    time.sleep(2)
    r.key("ctrl+q")
    r.app.wait(driver.TIMEOUT)
    r.requested("close", what="Control+Q closes TDLib and quits")
    if r.asked("setOption", lambda q: q["name"] == "online")[-1]["value"].get("value"):
        fail("others still see you online after quitting")
    print("ok: and others do not see you online any more")


def in_background(r):
    """The login entry: it keeps running with no window, and new messages
    are spoken."""
    r.app = r.program("--background")
    time.sleep(2)
    if r.app.poll() is not None:
        fail("--background stopped although you are logged in")
    print("ok: --background keeps running while you are logged in")
    if r.xdo("search", "--onlyvisible", "--name", "^Sona Telegram$"):
        fail("--background opened a window")
    r.inject({"@type": "standinNewMessage", "chat_id": CLUB, "id": M(44), "sender": ALICE,
              "text": "Started at login"})
    r.expect("SPEAK Book Club, from Alice Example: Started at login", "started at login, a new message is spoken")
    r.program().wait(driver.TIMEOUT)
    r.focus()
    r.expect("FOCUS list item|Book Club, group, pinned, 2 new messages", "opened from there: the chats")


def log_out(r):
    r.choose("Log out...", key="F10")
    r.expect("FOCUS button|Cancel", "a question first")
    r.tab_to("button|Log out")
    r.key("Return")
    r.requested("logOut", what="Log out, after a question")
    r.expect("FOCUS text|Phone number", "after logging out: the phone number again")


def forgot(r):
    """Without the two-step password: a code to the recovery email."""
    number_and_code(r)
    r.key("Return")
    r.expect("SAY Type something first.", "Enter in an empty box")
    r.type("12345")
    r.key("Return")
    r.expect("FOCUS password text|Two-step password", "the password box again")
    r.inject({"@type": "updateAuthorizationState", "authorization_state": {
        "@type": "authorizationStateWaitPassword", "password_hint": "", "has_recovery_email_address": False}})
    time.sleep(0.4)
    r.key("alt+f")
    r.expect("SAY Your account has no recovery email", "no recovery email: said")
    r.inject({"@type": "updateAuthorizationState", "authorization_state": {
        "@type": "authorizationStateWaitPassword", "password_hint": "", "has_recovery_email_address": True}})
    time.sleep(0.4)
    r.tab_to("button|Forgot the password")
    r.key("space")
    r.expect("FOCUS text|Code from your email", "Forgot the password: a code comes by email")
    r.type("123456")
    r.key("Return")
    r.expect("PAGE main", "the code logs you in")


def from_elsewhere(r):
    """You log this computer out from your phone: with the window open,
    and in the background."""
    r.inject({"@type": "standinLogOut"})
    r.expect("SAY Telegram logged this computer out. Log in again to use it here.", "logged out from another device: said")
    r.on("text|Phone number", "the phone number again")
    number_and_code(r)
    r.type("12345")
    r.key("Return")
    r.expect("FOCUS password text|Two-step password", "logging in again")
    r.type("banana")
    r.key("Return")
    r.expect("PAGE main", "works")
    r.key("ctrl+q")
    r.app.wait(driver.TIMEOUT)
    r.app = r.program("--background")
    time.sleep(2)
    r.inject({"@type": "standinLogOut"})
    r.expect("SPEAK Telegram logged this computer out. Log in again to use it here.", "in the background: spoken")
    r.app.wait(driver.TIMEOUT)
    print("ok: and it stops, for there is nothing to listen for")


def nobody(r):
    """The login entry with no session: it stops at once."""
    r.app = r.program("--background")
    try:
        r.app.wait(driver.TIMEOUT)
    except subprocess.TimeoutExpired:
        fail("--background kept running with nobody logged in")
    print("ok: --background stops when nobody is logged in")
    if ApiStandin.asked != 2:
        fail("Sona's API ID was fetched %d times, not 2" % ApiStandin.asked)
    print("ok: once saved, it is never fetched again")


def run(r):
    r.setup()
    r.app = r.program()
    r.focus()
    driver.through(r, first_start, by_email, log_in, closed, in_background, log_out, forgot, from_elsewhere, nobody)


if __name__ == "__main__":
    driver.main(run, __doc__)
