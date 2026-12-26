#!/usr/bin/env python3
"""The real TDLib, loaded the way the program loads it, with nobody
logged in.

    python3 tests/real_tdlib.py

It finds the library (or SONA_TELEGRAM_TDJSON), asks its version, and
takes it to the point where it waits for a phone number, in a new folder
of its own, with a made-up API ID. No phone number is ever given, so
nothing is logged in anywhere. tools/test-fedora.py runs it on Fedora,
where TDLib is Fedora's own package.
"""

import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sona_telegram import td  # noqa: E402

NEEDS = (1, 8, 70)
TIMEOUT = 30


def fail(words):
    print("FAIL:", words, file=sys.stderr)
    raise SystemExit(1)


def parameters(folder):
    return {"@type": "setTdlibParameters", "use_test_dc": False,
            "database_directory": os.path.join(folder, "database"),
            "files_directory": os.path.join(folder, "files"),
            "database_encryption_key": "", "use_file_database": True, "use_chat_info_database": True,
            "use_message_database": True, "use_secret_chats": True, "api_id": 12345,
            "api_hash": "0123456789abcdef0123456789abcdef", "system_language_code": "en",
            "device_model": "Test", "system_version": "", "application_version": "0"}


class Real:
    """The library, with one client that waits for a phone number."""

    def __init__(self, folder, lib=None):
        self.lib = lib or td.TdJson()
        self.lib.execute({"@type": "setLogVerbosityLevel", "new_verbosity_level": 0})
        self.number = self.lib.new_client()
        self.folder = folder
        self.count = 0
        self.version = self.ask({"@type": "getOption", "name": "version"}).get("value", "")
        self.state = ""

    def ask(self, query):
        """A request, and its answer."""
        self.count += 1
        extra = "t%d" % self.count
        self.lib.send(self.number, dict(query, **{"@extra": extra}))
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            got = self.heard()
            if got is None:
                continue
            self.note(got)
            if got.get("@extra") == extra:
                return got
        fail("TDLib never answered %s" % query["@type"])

    def heard(self):
        """What the library says next, when it says it to this client."""
        got = self.lib.receive(1.0)
        return got[1] if got is not None and got[0] == self.number else None

    def note(self, got):
        if got.get("@type") == "updateAuthorizationState":
            self.state = got["authorization_state"]["@type"]

    def wait_for(self, state):
        deadline = time.time() + TIMEOUT
        while self.state != state and time.time() < deadline:
            got = self.heard()
            if got is not None:
                self.note(got)
        if self.state != state:
            fail("TDLib is at %r, not %r" % (self.state, state))


def two_accounts(lib, folder):
    """Two accounts in the one library, as the program has them, with its
    own Library and Client: each waits for a phone number of its own, one
    that closes leaves the other alone, and it can start anew."""
    library, clients, states, answers = td.Library(lib), {}, {}, []

    def begin(name):
        def update(u):
            if u.get("@type") == "updateAuthorizationState":
                states[name] = u["authorization_state"]["@type"]
                if states[name] == "authorizationStateWaitTdlibParameters":
                    clients[name].request(parameters(os.path.join(folder, name)), answers.append)
        clients[name] = td.Client(library, update)
        clients[name].start()

    def wait(what, check):
        deadline = time.time() + TIMEOUT
        while not check():
            if time.time() > deadline:
                fail("two accounts: %s; %s, %s" % (what, states, answers))
            time.sleep(0.05)
        print("ok:", what)
    waits = "authorizationStateWaitPhoneNumber"
    for name in ("one", "two"):
        begin(name)
    wait("two accounts, and each waits for a phone number", lambda: list(states.values()) == [waits] * 2)
    clients["one"].request({"@type": "close"})
    wait("one of them is closed", lambda: states["one"] == "authorizationStateClosed")
    heard = []
    clients["two"].request({"@type": "getOption", "name": "version"}, heard.append)
    wait("the other one still answers", lambda: heard and heard[0].get("value"))
    if states["two"] != waits:
        fail("closing one account did something to the other: %s" % states)
    clients["one"].start()
    wait("and the first one starts anew", lambda: states["one"] == waits)
    if any(a.get("@type") != "ok" for a in answers):
        fail("TDLib did not take the parameters: %s" % answers)
    for client in clients.values():
        client.request({"@type": "close"})
    wait("both are closed", lambda: set(states.values()) == {"authorizationStateClosed"})
    library.stop()


def main():
    folder = tempfile.mkdtemp(prefix="tg-real-")
    try:
        real = Real(folder)
        print("ok: TDLib %s is loaded" % real.version)
        if tuple(int(x) for x in real.version.split(".")) < NEEDS:
            fail("Sona Telegram needs TDLib %s or newer" % ".".join(map(str, NEEDS)))
        answer = real.ask(parameters(folder))
        if answer.get("@type") != "ok":
            fail("TDLib did not take the program's parameters: %s" % answer)
        real.wait_for("authorizationStateWaitPhoneNumber")
        print("ok: it waits for a phone number")
        real.ask({"@type": "close"})
        real.wait_for("authorizationStateClosed")
        two_accounts(real.lib, folder)
        print("PASS")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
