# SPDX-License-Identifier: GPL-3.0-or-later
"""The sound of a voice chat: yours goes to Telegram's server once, and the
server sends the sound of everybody else, each on its own.

    room = Room(ready, changed)
    room.start()

ready(ssrc, payload) is called when Telegram can be asked to let us in; what
it answers goes to room.joined(). changed(what, value) is called on the main
thread:
    "state", one of "connecting", "connected", "trouble", "lost", "wrong"
        (who answered there is not Telegram's server), and "stream": there
        are no single voices here, but one stream (voicestream.py)
    "speaks", (number of the sound, True or False); 0 is your own
    "sound", words: what is wrong with the microphone or the speaker

The sound itself is GStreamer's work (callaudio.py).
"""

import random
import time

from gi.repository import GLib

from . import callsetup, voicesetup
from .callaudio import Audio, Gst, GstWebRTC, Speaker, devices, log, missing  # noqa: F401

try:
    import gi
    gi.require_version("GstRtp", "1.0")
    from gi.repository import GstRtp
except (ImportError, ValueError):
    GstRtp = None

LOUD = -34              # decibels: from here on it is somebody who speaks
STILL = 1.0             # so many seconds without that, and they stopped
LOOK = 200              # milliseconds between two looks at how loud everybody is
EMPTY = 5.0             # so many seconds without a packet of somebody who left, and no more will come
FIRST, AGAIN = 20, 5    # so many seconds there is to find the server, and to find it again


class Voice:
    """Somebody who is heard."""

    def __init__(self, source, chain):
        self.source, self.chain = source, chain
        self.came = time.monotonic()    # when there was any sound of theirs last, also a quiet one
        self.heard = 0.0                # when they were loud last
        self.speaks = False

    def volume(self, factor):
        self.chain.get_by_name("volume").set_property("volume", factor)


class Voices(Speaker):
    """Several who are heard, each as loud as you like, and who of them
    speaks. Each sound has a number (SSRC)."""

    CHANNELS = 2

    def __init__(self, *args):
        super().__init__(*args)
        self.voices = {}                # number of a sound: Voice
        self.gone = {}                  # ... of those who left, and are taken apart a little later
        self.volumes = {}               # ... how loud it is for you; 1 as it comes, 0 not at all

    def stop(self):
        super().stop()
        self.voices, self.gone = {}, {}

    def everybody(self):
        """Those who can speak: (number, Voice)."""
        return list(self.voices.items())

    def loudness(self, ssrc):
        """What the sound of this one goes through, in GStreamer's words."""
        return ("volume name=volume volume=%f" % self.volumes.get(ssrc, 1.0),
                "level name=heard-%d interval=%d" % (ssrc, LOOK * Gst.MSECOND))

    def comes(self, ssrc, voice):
        self.voices[ssrc] = voice
        # You may have changed it in the meantime.
        voice.volume(self.volumes.get(ssrc, 1.0))

    def volume(self, ssrc, factor):
        """How loud somebody is for you, who is there (again)."""
        self.volumes[ssrc] = factor
        voice = self.gone.pop(ssrc, None)
        if voice is not None:
            self.voices[ssrc] = voice
        if ssrc in self.voices:
            self.voices[ssrc].volume(factor)

    def forget(self, ssrc):
        """They have left: from now on they are silent. Some of their packets
        can still be on the way, and when GStreamer has to take a source
        apart while one comes in, it receives nothing at all any more. So
        that waits."""
        self.volumes.pop(ssrc, None)
        voice = self.voices.pop(ssrc, None)
        if voice is not None:
            self.still(ssrc, voice)
            voice.volume(0)
            voice.came = time.monotonic()
            self.gone[ssrc] = voice

    def take_apart(self, _ssrc, voice):
        self.no_more(voice.chain)

    # ----- who speaks -----
    def message(self, bus, msg):
        super().message(bus, msg)
        about = msg.get_structure() if msg.type == Gst.MessageType.ELEMENT else None
        name = msg.src.get_name() if about is not None and about.get_name() == "level" else ""
        if not name.startswith("heard-") or self.stopped:
            return
        ssrc, loud = int(name[6:]), max(about.get_value("peak")) > LOUD
        early = (about.get_value("running-time") - self.pipe.get_current_running_time()) // Gst.MSECOND
        if LOOK < early < 60000:
            # What somebody says first in a stream comes by here two seconds
            # before it is heard.
            GLib.timeout_add(early, self.sounds, ssrc, loud)
        else:
            self.sounds(ssrc, loud)

    def sounds(self, ssrc, loud):
        """There is some sound of this one now."""
        voice = None if self.stopped else dict(self.everybody()).get(ssrc) or self.gone.get(ssrc)
        if voice is not None:
            voice.came = time.monotonic()
            if loud and ssrc not in self.gone:
                voice.heard = voice.came
                if not voice.speaks:
                    voice.speaks = True
                    self.changed("speaks", (ssrc, True))
        return False

    def still(self, ssrc, voice):
        if voice.speaks:
            voice.speaks = False
            self.changed("speaks", (ssrc, False))

    def tick(self):
        now = time.monotonic()
        for ssrc, voice in self.everybody():
            if now - voice.heard > STILL:
                self.still(ssrc, voice)
        for ssrc, voice in list(self.gone.items()):
            if now - voice.came > EMPTY:
                self.take_apart(ssrc, self.gone.pop(ssrc))
        return True

    def no_speaker(self, broken):
        """When it broke, all that waits for it stands still: only a new
        one of us can play again."""
        super().no_speaker(broken)
        if broken:
            self.soon(self.now, "lost")


class Room(Voices, Audio):
    LATENCY = 120

    def __init__(self, ready, changed, microphone="", speaker="", clean=True):
        super().__init__(changed, random.randrange(1, 1 << 31), microphone, speaker, clean)
        self.ready = ready
        self.muted = True
        self.waiting = None             # until webrtcbin wants to begin
        self.places = []                # the parts of our description
        self.own = Voice(None, None)
        self.lost_at = 0.0              # when we stop looking for the server; 0: it is there

    # ----- getting in -----
    def start(self):
        self.set_up()
        self.waiting = self.rtc.connect("on-negotiation-needed", lambda _r: self.soon(self.offer))
        self.now("connecting")
        self.clock = GLib.timeout_add(LOOK, self.tick)
        self.pipe.set_state(Gst.State.PLAYING)

    def offer(self):
        if self.waiting:
            self.rtc.disconnect(self.waiting)
            self.waiting = None
            self.rtc.emit("create-offer", None, self.promise(self.offered))

    def offered(self, reply):
        ours = reply.get_value("offer")
        self.rtc.emit("set-local-description", ours, None)
        words = ours.sdp.as_text()
        log("our description:\n" + words)
        self.places = callsetup.sections(words)
        self.ready(self.ssrc, voicesetup.payload(callsetup.Parts.ours(words, "passive"), self.ssrc))

    def joined(self, words):
        """What Telegram's server answered."""
        if self.stopped:
            return
        answer = voicesetup.Answer(words)
        if not answer.good:
            self.now("lost")
        elif answer.stream:
            self.now("stream")
        else:
            self.theirs = answer.parts
            self.lost_at = time.monotonic() + FIRST
            self.remote("answer", callsetup.description(self.theirs, self.places, setup="active", lite=True),
                        lambda _r: None)
            for line in answer.candidates:
                self.rtc.emit("add-ice-candidate", 0, line)

    # ----- the microphone -----
    def coded(self):
        """While the microphone is off, nothing is sent at all."""
        return ["volume name=mine", "level name=heard-0 interval=%d audio-level-meta=true" % (LOOK * Gst.MSECOND),
                "valve name=gate", "opusenc frame-size=60 bitrate=%d audio-type=%s inband-fec=true "
                "packet-loss-percentage=10" % ((32000, "voice") if self.clean else (64000, "generic"))]

    def speak(self, source, follows=0):
        """The server learns from each packet how loud it is: so it knows
        who speaks."""
        super().speak(source, follows)
        about = GstRtp and GstRtp.RTPHeaderExtension.create_from_uri(voicesetup.AUDIO_LEVEL)
        if about:
            about.set_id(voicesetup.AUDIO_LEVEL_ID)
            self.microphone_part.get_by_name("pay").emit("add-extension", about)

    def quiet(self):
        super().quiet()
        self.microphone_part.get_by_name("gate").set_property("drop", self.muted and self.sure)

    def mute(self, on):
        self.muted = bool(on)
        if self.pipe is not None:
            self.quiet()

    # ----- the others, and how it is -----
    def everybody(self):
        return [(0, self.own)] + super().everybody()

    def hear(self, pad, *more):
        ssrc = int(pad.get_target().get_name().split("_")[4])
        self.comes(ssrc, Voice(pad, super().hear(pad, *more, *self.loudness(ssrc))))

    def take_apart(self, ssrc, voice):
        self.rtc.get_by_name("rtpbin").emit("clear-ssrc", 0, ssrc)
        way = voice.source.get_peer()
        voice.source.unlink(way)
        super().take_apart(ssrc, voice)
        self.speaker_part.remove_pad(way)

    def message(self, bus, msg):
        super().message(bus, msg)
        if msg.type == Gst.MessageType.ERROR and not self.stopped and msg.src.has_as_ancestor(self.rtc):
            # Nothing is received any more, although the server is there. (When
            # that is because of the speaker, that is said first.)
            self.soon(self.now, "lost")

    def look(self):
        """How it is with the way to the server."""
        states = GstWebRTC.WebRTCPeerConnectionState
        state = self.rtc.get_property("connection-state")
        if state == states.CONNECTED:
            if self.certain():
                self.lost_at = 0.0
                self.now("connected")
        elif state in (states.DISCONNECTED, states.FAILED, states.CLOSED) and not self.lost_at:
            self.lost_at = time.monotonic() + AGAIN
            self.now("trouble")
        if self.lost_at and time.monotonic() > self.lost_at:
            self.now("lost")

    def tick(self):
        super().tick()
        self.look()
        return True
