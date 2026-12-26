#!/usr/bin/env python3
"""A call with its real sound engine: Sona Telegram's window on one side, and
a program of its own on the other (friend.py). There is a tone in place of
the microphone, and nobody hears it. One of the window tests: ui_test.py
runs them all.

It needs the parts of GStreamer for calls, and a network address, as the two
find each other by it. Without these it is left out; Sona Telegram's flake
runs it with a network of its own (checks.calls), and tools/test-fedora.py
on Fedora.

    python3 tests/ui_call_real.py tests/standin_td.py [COMMAND]
"""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from ui_calls import WITH_ALICE, comes, hang_up, pause  # noqa: E402

PYTHON = os.environ.get("TEST_PYTHON") or sys.executable
CAN = ("import sys; sys.path[:0] = sys.argv[1:]; from sona_telegram import callengine; import test_callengine; "
       "sys.exit(bool(callengine.missing()) or not test_callengine.address())")
TONE = "audiotestsrc is-live=true freq=600 volume=0.5"
SOUND = "audio/x-raw,format=S16LE,rate=48000,channels=1"


class Friend:
    """friend.py, and what it wrote."""

    def __init__(self, r, number, calls):
        self.r, self.file = r, os.path.join(r.tmp, "friend-%d.log" % number)
        with open(self.file, "wb") as f:
            self.p = r.start([PYTHON, os.path.join(driver.HERE, "friend.py"), r.requests, r.inject_file, str(number)]
                             + (["--calls"] if calls else []), stdout=f, stderr=subprocess.STDOUT)
        self.seen = 0

    def says(self, line, what):
        def there():
            with open(self.file, encoding="utf-8") as f:
                lines = f.read().splitlines()
            if line in lines[self.seen:]:
                self.seen += lines[self.seen:].index(line) + 1
                return True
            return False
        try:
            self.r.wait_for(there, what)
        except SystemExit:
            with open(self.file, encoding="utf-8") as f:
                print("The friend: " + f.read(), file=sys.stderr)
            raise

    def goes(self):
        self.p.terminate()
        self.p.wait(driver.TIMEOUT)


def we_hear(r):
    """Whether something is heard at our side now: in the last fifth of a
    second of what goes to the speaker, which is a file here."""
    try:
        with open(r.env["EAR"], "rb") as f:
            f.seek(0, 2)
            f.seek(max(44, (f.tell() - 19200) // 2 * 2))
            sound = f.read()
    except OSError:
        return False
    sound = memoryview(sound[:len(sound) // 2 * 2]).cast("h")
    return max(sound, default=0) > 1000


def they_call(r):
    comes(r)
    r.key("Return")
    r.requested("acceptCall", what="you take it")
    friend = Friend(r, 1, True)
    r.expect("CALL talking", "they have found each other")
    friend.says("STATE connected", "at the other side too")
    friend.says("HEARS something", "they hear you")
    r.wait_for(lambda: we_hear(r), "you hear them")
    r.key("alt+a")
    r.expect("SAY Microphone off.", "the microphone off")
    friend.says("MUTED yes", "they get to know it")
    friend.says("HEARS nothing", "and hear nothing")
    r.key("alt+a")
    friend.says("MUTED no", "on again")
    friend.says("HEARS something", "and they hear you")
    r.key("F2")
    r.expect("SAY Call with Alice Example. ", "how it is")
    hang_up(r)
    r.expect("SAY The call took ", "you hang up")
    friend.goes()


def you_call(r):
    r.open_chat("Alice Example")
    before = len(r.asked("discardCall"))
    r.key("alt+shift+c")
    r.on("button|Hang up|", "you call", "Calling Alice Example")
    r.they("rings")
    r.expect("CALL rings", "it rings there")
    friend = Friend(r, before + 1, False)
    r.they("answers")
    r.expect("CALL talking", "they take it, and you have found each other")
    friend.says("HEARS something", "they hear you")
    r.wait_for(lambda: we_hear(r), "you hear them")
    r.on("button|Hang up|", "the keyboard stays where it was", WITH_ALICE)
    pause(r)
    friend.goes()
    r.expect("CALL trouble", "their computer is gone: that is noticed")
    r.expect("SAY The connection is gone. Trying to get it back.", "and said")
    r.wait_for(lambda: not we_hear(r), "you hear nothing")
    hang_up(r)


def begin(r, **env):
    """Starts the program with the real sound; False: that can't be here."""
    r.setup()
    if subprocess.run([PYTHON, "-c", CAN, os.path.join(driver.HERE, ".."), driver.HERE], check=False,
                      stderr=subprocess.DEVNULL).returncode:
        print("ok: left out: this computer has no network address, or lacks a part for calls")
        return False
    r.was_logged_in()
    del r.env["SONA_TELEGRAM_CALL_STANDIN"]
    r.env["EAR"] = os.path.join(r.tmp, "ear.wav")
    r.env.update(env, SONA_TELEGRAM_CALL_SOURCE=TONE,
                 SONA_TELEGRAM_CALL_SINK='%s ! wavenc ! filesink location="%s"' % (SOUND, r.env["EAR"]))
    r.app = r.program()
    r.focus()
    r.expect("PAGE main", "logged in: the chats")
    r.on("list item|", "a chat has the keyboard")
    return True


def run(r):
    if begin(r):
        driver.through(r, they_call, you_call)


if __name__ == "__main__":
    driver.main(run, __doc__)
