#!/usr/bin/env python3
"""A voice chat with its real sound engine: Sona Telegram's window on one
side, and a program of its own (people.py) with Telegram's sound server and
Alice on the other. There is a tone in place of the microphone, and nobody
hears it. And streams, whose parts the stand-in TDLib makes. One of the
window tests: ui_test.py runs them all.

It needs what ui_call_real.py needs, or is left out.

    python3 tests/ui_voice_real.py tests/standin_td.py [COMMAND]
"""

import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import ALICE, CLUB, NEWS  # noqa: E402
from ui_call_real import PYTHON, Friend, begin, we_hear  # noqa: E402
from ui_voice import CLUB_VOICE  # noqa: E402

FILMS = ("import gi; gi.require_version('Gst', '1.0'); from gi.repository import Gst; Gst.init(None); "
         "raise SystemExit(not (Gst.ElementFactory.find('fdkaacenc') and any(map(Gst.ElementFactory.find, "
         "('fdkaacdec', 'faad', 'avdec_aac')))))")


class People(Friend):
    """people.py, and what it wrote."""

    def __init__(self, r, number):
        self.r, self.file, self.seen = r, os.path.join(r.tmp, "people-%d.log" % number), 0
        with open(self.file, "wb") as f:
            self.p = r.start([PYTHON, os.path.join(driver.HERE, "people.py"), r.requests, r.inject_file, str(CLUB)],
                             stdout=f, stderr=subprocess.STDOUT)


def talking(r):
    r.voice("starts", people=[ALICE])
    people = People(r, 1)
    people.says("STATE connected", "Alice is in a voice chat")
    r.to_chat("Book Club")
    r.key("alt+shift+c")
    r.expect("SAY You are in. 2 people. Your microphone is off.", "and so are you")
    r.wait_for(lambda: we_hear(r), "you hear her")
    r.wait_for(lambda: speaking(r), "and know who speaks")
    r.on("button|Unmute|", "the window of the voice chat", CLUB_VOICE)
    r.key("F2")
    r.expect("SAY Voice chat of Book Club. 2 people. Alice Example speaks now.", "F2 says it")
    r.key("alt+a")
    r.expect("SAY Microphone on.", "your microphone is on")
    people.says("HEARS yes", "she hears you")
    r.key("alt+a")
    r.expect("SAY Microphone off.", "off")
    people.says("HEARS no", "she does not")
    r.key("alt+a")
    people.says("HEARS yes", "on again, and she hears you")
    r.tab_to("list item|")
    r.press_to("Down", "list item|Alice Example", 3)
    r.choose("Mute for me")
    r.wait_for(lambda: not we_hear(r), "you don't want to hear her any more, and don't")
    r.choose("Hear them again")
    r.wait_for(lambda: we_hear(r), "you hear her again")
    people.goes()
    r.wait_for(lambda: not we_hear(r), "the server is gone")
    r.expect("SAY The connection is gone. Trying to get it back.", "you are told")
    people = People(r, 2)
    people.says("STATE connected", "it is there again")
    r.expect("SAY The connection is back.", "the way back is found")
    people.says("HEARS yes", "with the microphone still on")
    r.wait_for(lambda: we_hear(r), "you hear each other again")
    r.key("alt+a")
    people.says("HEARS no", "the microphone off, she does not hear you")
    goes(r)
    people.goes()


def speaking(r):
    """What Telegram was told of who begins to speak."""
    return r.asked("setGroupCallParticipantIsSpeaking", lambda q: q["is_speaking"])


def goes(r):
    """You leave, and there is no sound any more."""
    r.key("alt+n")
    r.expect("SAY You left the voice chat.", "you leave")
    time.sleep(0.5)
    before = os.path.getsize(r.env["EAR"])
    time.sleep(0.5)
    if os.path.getsize(r.env["EAR"]) != before:
        driver.fail("the sound still goes on")
    print("ok: and there is no sound any more")


def streams(r):
    """All voices as one stream."""
    r.voice("starts", people=[ALICE], mute_new_participants=True, as_stream=0)
    r.to_chat("Book Club")
    r.key("alt+shift+c")
    r.expect("SAY You are in. 2 people. You may only listen. Alt+A raises your hand.", "you are in, and only listen")
    time.sleep(1)
    if we_hear(r):
        driver.fail("something is heard, and nobody speaks")
    before = len(speaking(r))
    r.voice("is", who=ALICE, mic="on")
    r.wait_for(lambda: we_hear(r), "you hear her")
    r.wait_for(lambda: speaking(r)[before:], "and know who speaks")
    r.key("F2")
    r.expect("SAY Voice chat of Book Club. 2 people. Alice Example speaks now. You may only listen.", "F2 says it")
    r.tab_to("list item|")
    r.press_to("Down", "list item|Alice Example", 3)
    r.choose("Mute for me")
    r.wait_for(lambda: not we_hear(r), "you don't want to hear her any more, and don't")
    r.choose("Hear them again")
    r.wait_for(lambda: we_hear(r), "you hear her again")
    goes(r)


def film(r):
    """What another program sends."""
    if subprocess.run([PYTHON, "-c", FILMS], env=r.env, check=False).returncode:
        print("ok: no film, there is no AAC here")
        return
    r.voice("starts", NEWS, people=[ALICE], is_rtmp_stream=True)
    r.voice("is", NEWS, who=ALICE, mic="on")
    r.to_chat("Sona News,")
    r.key("alt+shift+c")
    r.expect("SAY You are in. 2 people. You only listen.", "you are in")
    r.wait_for(lambda: we_hear(r), "you hear what is sent")
    r.voice("ends", NEWS)
    r.expect("SAY The live stream has ended.", "it ends")


def run(r):
    driver.TIMEOUT = 60         # a computer notices after half a minute that the server is gone
    if begin(r, STANDIN_PEOPLE="yes"):
        driver.through(r, talking, streams, film)


if __name__ == "__main__":
    driver.main(run, __doc__)
