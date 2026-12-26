"""A stand-in for the sound of calls (callengine.py), for the window tests:
no microphone, no speaker, no other side. What it is told to do goes into
the test's log. The other side is the test: what it sends as signaling data
is taken as what the real engine would say, like "state connected" or
"muted yes".

SONA_TELEGRAM_CALL_STANDIN names this file. STANDIN_CALLS=nothing makes a
computer of it that has no parts for calls.
"""

import os

from sona_telegram import notices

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
