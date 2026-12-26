#!/usr/bin/env python3
"""The other side of a call, for tests with real sound: a program of its own
that Sona Telegram calls, or that calls it. The stand-in for TDLib carries
what the two say to each other: this one reads it in the stand-in's log of
requests (STANDIN_LOG), and answers through the file that the stand-in takes
updates from (STANDIN_INJECT).

    python3 tests/friend.py REQUESTS INJECT CALL [--calls] [--says FILE.wav] [--hears FILE.wav]

CALL is the number of the call. --calls: it is the friend who called. The
friend says FILE.wav over and over, or hums a tone, and keeps what it hears
in the other file. Each line that it writes says how it is:

    STATE connected     as in callengine.py
    MUTED yes           the microphone at the other side
    HEARS something     or nothing
"""

import argparse
import base64
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gi.repository import GLib  # noqa: E402

import standin_calls  # noqa: E402
from sona_telegram import callengine  # noqa: E402

LOUD = -45              # decibels


def tell(*words):
    print(*words, flush=True)


def new_lines(path, read):
    """What was written into a file with JSON lines since; and how far it
    is read now."""
    with open(path, encoding="utf-8") as f:
        f.seek(read)
        new = f.read()
    whole = new[:new.rfind("\n") + 1]
    return [json.loads(line) for line in whole.splitlines()], read + len(whole.encode())


def sound(args):
    """What they say, and what becomes of what they hear."""
    os.environ["SONA_TELEGRAM_CALL_SOURCE"] = (
        'multifilesrc location="%s" loop=true ! wavparse ignore-length=true ! identity sync=true' % args.says if args.says
        else "audiotestsrc is-live=true freq=440 volume=0.5")
    os.environ["SONA_TELEGRAM_CALL_SINK"] = "level interval=100000000 ! " + (
        'wavenc ! filesink location="%s"' % args.hears if args.hears else "fakesink sync=true")


class Friend:
    def __init__(self, args):
        self.args, self.read, self.hears = args, 0, None
        self.engine = callengine.Engine(base64.b64decode(standin_calls.KEY), args.calls, self.send, self.changed,
                                        settings={"network_standalone_reflectors": True})

    def start(self):
        self.engine.start()
        self.engine.pipe.get_bus().connect("message::element", self.level)
        GLib.timeout_add(20, self.look)

    def send(self, packet):
        with open(self.args.inject, "a", encoding="utf-8") as f:
            f.write(json.dumps({"@type": "updateNewCallSignalingData", "call_id": self.args.call,
                                "data": base64.b64encode(packet).decode()}) + "\n")

    def look(self):
        """What the other side said since."""
        requests, self.read = new_lines(self.args.requests, self.read)
        for q in requests:
            if q.get("@type") == "sendCallSignalingData" and q["call_id"] == self.args.call:
                self.engine.take(base64.b64decode(q["data"]))
        return True

    def changed(self, what, value):
        tell(what.upper(), {True: "yes", False: "no"}.get(value, value))

    def level(self, _bus, message):
        s = message.get_structure()
        if s is not None and s.get_name() == "level":
            hears = max(s.get_value("rms")) > LOUD
            if hears != self.hears:
                self.hears = hears
                tell("HEARS", "something" if hears else "nothing")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("requests")
    ap.add_argument("inject")
    ap.add_argument("call", type=int)
    ap.add_argument("--calls", action="store_true")
    ap.add_argument("--says", default="")
    ap.add_argument("--hears", default="")
    args = ap.parse_args()
    sound(args)
    friend = Friend(args)
    friend.start()
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()
