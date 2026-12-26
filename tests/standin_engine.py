"""A stand-in for the sound of calls (callengine.py) and of voice chats
(voiceengine.py), for the window tests: no microphone, no speaker, no other
side. What it is told to do goes into the test's log.

In a call, the other side is the test: what it sends as signaling data is
taken as what the real engine would say, like "state connected" or "muted
yes". For a voice chat, it writes that into the file that STANDIN_ROOM
names, a line each: "state trouble", or "speaks 2001 yes" (who speaks, by
the number of their sound).

SONA_TELEGRAM_CALL_STANDIN names this file. STANDIN_CALLS=nothing makes a
computer of it that has no parts for calls.
"""

import os

from gi.repository import GLib

from sona_telegram import notices

# What Telegram gets and answers when you join: the same in standin_voice.py.
PAYLOAD, ANSWER = '{"made": "up"}', '{"transport": {"made": "up"}}'

DEVICES = {"microphone": [("desk", "Desk microphone"), ("headset", "Headset")],
           "speaker": [("speakers", "Speakers"), ("headset", "Headset")]}


def missing():
    return ["webrtcbin"] if os.environ.get("STANDIN_CALLS") == "nothing" else []


def devices():
    return DEVICES


def sees():
    return True


def cameras():
    return [("Front camera", None), ("Desk camera", None)]


class Engine:
    def __init__(self, key, outgoing, send, changed, servers=(), p2p=True, settings=None, microphone="", speaker="",
                 clean=True, camera=""):
        self.send, self.changed = send, changed
        self.words = "outgoing=%s key=%d servers=%d p2p=%s settings=%s microphone=%s speaker=%s clean=%s camera=%s" % (
            outgoing, len(key), len(servers), p2p, settings, microphone, speaker, clean, camera)

    def log(self, words):
        notices.test_log("ENGINE", words)

    def start(self):
        self.log("start " + self.words)
        self.changed("state", "connecting")
        self.send(b"hello")

    def take(self, data):
        what, _, value = data.decode().partition(" ")
        what = what.replace("_", " ")
        if what == "picture":
            value = (2, 2, 8, b"\0\0\xff\0" * 4)
        self.changed(what, value == "yes" if what in ("muted", "their camera") else value)

    def mute(self, on):
        self.log("muted" if on else "not muted")

    def show(self, on):
        self.log("camera on" if on else "camera off")

    def use(self, what, name):
        self.log("%s: %s" % (what, name or "the usual one"))

    def stop(self):
        self.log("stop")


class Room:
    """You are connected as soon as Telegram has let you in, unless the
    file says "silence" by then. "broken": it can't even start."""
    MINE = 4000000001       # the number of your sound
    deaf = False

    def __init__(self, ready, changed, microphone="", speaker="", clean=True):
        self.ready, self.changed = ready, changed
        self.words = "microphone=%s speaker=%s clean=%s" % (microphone, speaker, clean)
        self.seen, self.watch = len(self.lines()), 0

    @staticmethod
    def lines():
        try:
            with open(os.environ["STANDIN_ROOM"], encoding="utf-8") as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def log(self, words):
        notices.test_log("ROOM", words)

    def start(self):
        self.log("start " + self.words)
        if self.lines()[-1:] == ["broken"]:
            raise ValueError("no such thing")
        self.watch = GLib.timeout_add(50, self.look)
        self.changed("state", "connecting")
        self.ready(self.MINE, PAYLOAD)

    def look(self):
        new = self.lines()[self.seen:]
        self.seen += len(new)
        for line in new:
            what, _, value = line.partition(" ")
            if what == "speaks":
                who, on = value.split()
                self.changed(what, (int(who), on == "yes"))
            elif what not in ("silence", "broken", ""):
                self.changed(what, value)
        return True

    def joined(self, words):
        self.log("joined" if words == ANSWER else "joined with something wrong: " + words)
        if self.lines()[-1:] != ["silence"]:
            self.changed("state", "connected")

    def mute(self, on):
        self.log("muted" if on else "not muted")

    def volume(self, ssrc, factor):
        self.log("volume %d %s" % (ssrc, factor))

    def forget(self, ssrc):
        self.log("forget %d" % ssrc)

    def use(self, what, name):
        self.log("%s: %s" % (what, name or "the usual one"))

    def stop(self):
        if self.watch:
            GLib.source_remove(self.watch)
        self.log("stop")
