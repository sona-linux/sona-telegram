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


class Engine:
    def __init__(self, key, outgoing, send, changed, servers=(), p2p=True, settings=None, microphone="", speaker="",
                 clean=True):
        self.send, self.changed = send, changed
        self.words = "outgoing=%s key=%d servers=%d p2p=%s settings=%s microphone=%s speaker=%s clean=%s" % (
            outgoing, len(key), len(servers), p2p, settings, microphone, speaker, clean)

    def log(self, words):
        notices.test_log("ENGINE", words)

    def start(self):
        self.log("start " + self.words)
        self.changed("state", "connecting")
        self.send(b"hello")

    def take(self, data):
        what, _, value = data.decode().partition(" ")
        self.changed(what, value == "yes" if what == "muted" else value)

    def mute(self, on):
        self.log("muted" if on else "not muted")

    def use(self, what, name):
        self.log("%s: %s" % (what, name or "the usual one"))

    def stop(self):
        self.log("stop")
