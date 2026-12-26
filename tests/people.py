#!/usr/bin/env python3
"""The others in a voice chat, for tests with real sound: a program of its
own that has Telegram's sound server (standin_sfu.py), and Alice, who is in
the voice chat already. As for friend.py, the stand-in for TDLib carries what
is said about the connection: this one reads it in the log of requests
(STANDIN_LOG), and answers through the file that the stand-in takes updates
from (STANDIN_INJECT). The program that is tested has STANDIN_PEOPLE set, so
that the stand-in waits for these answers.

    python3 tests/people.py REQUESTS INJECT CHAT [--says FILE.wav] [--hears FILE.wav] [--after FILE]

Alice says FILE.wav over and over, or hums a tone, and keeps what she hears
in the other file. With --after, her microphone is off until that file is
there. Each line that this writes says how it is for her:

    STATE connected     as in voiceengine.py
    HEARS yes           somebody speaks, or not any more
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gi.repository import GLib  # noqa: E402

import friend  # noqa: E402
import standin_sfu  # noqa: E402
from sona_telegram import voiceengine, voicesetup  # noqa: E402
from standin_world import ALICE  # noqa: E402


class People:
    def __init__(self, args):
        self.args, self.read = args, 0
        self.server = standin_sfu.Server()
        self.alice = voiceengine.Room(self.alice_comes, self.changed)

    def start(self):
        self.alice.start()
        self.quiet = True
        self.speak()
        # Who asked to come in before we were here: only the last one still waits.
        for payload in self.new()[-1:]:
            self.comes(payload)
        GLib.timeout_add(20, self.look)

    def put(self, what, **more):
        with open(self.args.inject, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict({"@type": "standinVoice", "chat_id": self.args.chat, "what": what}, **more)) + "\n")

    def alice_comes(self, ssrc, payload):
        self.put("is", who=ALICE, mic="off" if self.quiet else "on", sound=voicesetup.signed(ssrc))
        self.alice.joined(self.server.join("Alice", payload))

    def speak(self):
        """She does, when it is time."""
        if self.quiet and (not self.args.after or os.path.exists(self.args.after)):
            self.quiet = False
            self.alice.mute(False)
            self.put("is", who=ALICE, mic="on")

    def comes(self, payload):
        self.put("answers", text=self.server.join("you", payload))

    def new(self):
        """What those said since who want to come in."""
        requests, self.read = friend.new_lines(self.args.requests, self.read)
        return [q["join_parameters"]["payload"] for q in requests if q.get("@type") == "joinVideoChat"]

    def look(self):
        for payload in self.new():
            self.comes(payload)
        self.speak()
        return True

    def changed(self, what, value):
        if what != "speaks":
            friend.tell(what.upper(), value)
        elif value[0]:          # (0 is Alice herself)
            friend.tell("HEARS", "yes" if value[1] else "no")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("requests")
    ap.add_argument("inject")
    ap.add_argument("chat", type=int)
    ap.add_argument("--says", default="")
    ap.add_argument("--hears", default="")
    ap.add_argument("--after", default="")
    args = ap.parse_args()
    friend.sound(args)
    people = People(args)
    people.start()
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()
