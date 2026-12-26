# SPDX-License-Identifier: GPL-3.0-or-later
"""What a call between two people (callengine.py), the voice chat of a group
(voiceengine.py) and a live stream (voicestream.py) have in common: the
speaker; and, for the first two, the microphone and GStreamer's webrtcbin
between them and the network.

webrtcbin finds the way to the other side, encrypts the sound and sends it.
webrtcdsp takes out the echo and the noise. There is no window here, and no
Telegram.

For the tests, SONA_TELEGRAM_CALL_SOURCE and SONA_TELEGRAM_CALL_SINK name
stand-ins for the microphone and the speaker, in GStreamer's words.
"""

import os
import random
import sys
import time

from gi.repository import GLib

from . import callsetup

try:
    import gi
    gi.require_version("Gst", "1.0")
    gi.require_version("GstSdp", "1.0")
    gi.require_version("GstWebRTC", "1.0")
    from gi.repository import Gst, GstSdp, GstWebRTC
    Gst.init(None)
except (ImportError, ValueError):
    Gst = GstSdp = GstWebRTC = None

NEEDED = ("webrtcbin", "nicesrc", "nicesink", "dtlsenc", "dtlsdec", "srtpenc", "srtpdec", "opusenc", "opusdec",
          "rtpopuspay", "rtpopusdepay")
SOUND = "audio/x-raw,format=S16LE,layout=interleaved,rate=48000,channels=%d"
SILENCE = "audiotestsrc is-live=true wave=silence"
# Something always goes to the speaker. When it is called silence, it does not go
# there at all, and then nobody knows whether what comes next is there in time.
# So it is a tone, much less loud than the smallest number: all of it is zero.
NOTHING = "audiotestsrc is-live=true volume=0.00001 samplesperbuffer=480"
# Here the sound waits for the speaker.
WAITS = "queue name=waits max-size-buffers=0 max-size-bytes=0 max-size-time=%d" % (10 * 10 ** 9)
MIXED = 10              # milliseconds: so long it takes to put together what is heard
LOOKS = 100             # ... between two looks whether it is there in time (enough() in Speaker)
IN_VAIN = 5             # so often it gets more time without any help, and then something else must be wrong


def missing():
    """The parts of GStreamer that are not there; empty when calls work."""
    if Gst is None:
        return ["GStreamer"]
    return [name for name in NEEDED if Gst.ElementFactory.find(name) is None]


def devices():
    """The microphones and the speakers of this computer, as {"microphone":
    [(name, words)], "speaker": ...}, the one that is used by itself first.
    None when that can't be told: then there is nothing to choose."""
    found = Gst and Gst.DeviceProviderFactory.find("pulsedeviceprovider")
    provider = found and found.get()
    if not provider or not provider.start():
        return None
    out = {"microphone": [], "speaker": []}
    for d in provider.get_devices():
        about = d.get_properties()
        if about.get_string("device.class") == "monitor":
            continue                    # what a speaker plays is no microphone
        made = d.create_element(None)
        one = (made.get_property("device"), d.get_display_name())
        usual = about.has_field("is-default") and about.get_value("is-default")
        out["microphone" if d.has_classes("Audio/Source") else "speaker"].insert(0 if usual else 99, one)
    provider.stop()
    return out


def more_time(left, ahead, exact):
    """At the last looks, the sound was so many milliseconds early at the
    speaker, and it should be as many as ahead says. So many milliseconds
    later everything has to be heard, or, below 0, earlier; None when that is
    not sure yet. exact: a little matters, too."""
    last = sorted(left[-3:] if exact else left[-8:])
    if len(last) < (3 if exact else 8) or exact and last[-1] - last[0] > 20:
        return None
    more = ahead - last[len(last) // 2]
    if exact:
        return more if abs(more) > 10 else 0
    return more if last[-1] < ahead / 4 or more < -100 else 0


def log(*words):
    if os.environ.get("SONA_TELEGRAM_CALL_LOG"):
        print("call:", *words, file=sys.stderr, flush=True)


class Speaker:
    """What is heard, and the pipeline for it. speaker: a name from
    devices(), or "" for the usual one. changed(what, value) is called on the
    main thread; "sound" with words is what is wrong with the speaker."""

    CHANNELS = 1                # of what the speaker plays
    LATENCY = 0                 # so many milliseconds may a packet be late
    AHEAD = 50                  # ... and so many earlier than it has to be there is even a sound that is so late
    STORE = 60                  # ... and so many of sound the computer's sound system takes at once
    ENDS = ("lost", "wrong", "stream")      # states after which there is no other

    def __init__(self, changed, speaker=""):
        self.changed, self.speaker = changed, speaker
        self.pipe = self.mix = self.speaker_part = self.waits = self.out = None
        self.deaf = False               # the speaker does not work
        self.state = ""
        self.stopped = False
        self.watch = self.clock = self.looks = None
        self.lefts, self.handed = [], 0         # what left() said at the last looks, and how many pieces were played
        self.begun = False              # whether the time of the sound was set, or somebody is heard already
        self.given, self.in_vain = 0, 0         # what enough() gave, in milliseconds; and so often that did not help

    # ----- for all that comes from another thread -----
    def say(self, what, value):
        """On the main thread, and never after the end."""
        self.soon(self.changed, what, value)

    def soon(self, f, *args):
        def now():
            if not self.stopped:
                f(*args)
            return False
        GLib.idle_add(now)

    def now(self, state):
        if state != self.state and self.state not in self.ENDS:
            self.state = state
            self.changed("state", state)

    # ----- the pipeline -----
    def plan(self):
        """So many milliseconds after its own time is each sound heard. That
        never changes, whoever is heard and whoever goes."""
        return self.LATENCY + MIXED + self.AHEAD + self.STORE

    def set_up(self):
        self.pipe = Gst.Pipeline.new(None)
        self.pipe.use_clock(Gst.SystemClock.obtain())       # not the one of a sound card, whichever is first
        self.pipe.set_latency(self.plan() * Gst.MSECOND)
        self.pipe.connect("deep-element-added", self.tune)
        bus = self.pipe.get_bus()
        bus.add_signal_watch()
        self.watch = bus.connect("message", self.message)
        self.look_for_sound()
        self.loud()
        self.looks = GLib.timeout_add(LOOKS, self.enough)

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        for clock in (self.clock, self.looks):
            if clock:
                GLib.source_remove(clock)
        if self.pipe is not None:
            self.pipe.set_state(Gst.State.NULL)
            bus = self.pipe.get_bus()
            bus.disconnect(self.watch)
            bus.remove_signal_watch()
            # We hold on to its parts, and they to us. When one of us does not
            # let go, all of it stays for ever, with its threads and open files.
            self.pipe = self.mix = self.speaker_part = self.waits = self.out = None

    def look_for_sound(self):
        """One that is not plugged in now is not waited for. The devices
        that are there, or None when that can't be told."""
        test = os.environ.get("SONA_TELEGRAM_CALL_SOURCE") or os.environ.get("SONA_TELEGRAM_CALL_SINK")
        here = None if test else devices()
        if here is not None and self.speaker not in [name for name, _words in here["speaker"]]:
            self.speaker = ""
        return here

    @staticmethod
    def usual(kind, name):
        """What opens a microphone or a speaker, in GStreamer's words."""
        test = os.environ.get({"pulsesrc": "SONA_TELEGRAM_CALL_SOURCE", "pulsesink": "SONA_TELEGRAM_CALL_SINK"}[kind])
        if test or name == SILENCE:
            return test or name
        return '%s device="%s"' % (kind, name) if name else {"pulsesrc": "autoaudiosrc",
                                                             "pulsesink": "autoaudiosink"}[kind]

    def use(self, what, name):
        """Another "speaker", or "microphone", also in the middle of a call;
        "" is the usual one again. How many there were to change."""
        kind, usual = {"microphone": ("pulsesrc", "@DEFAULT_SOURCE@"), "speaker": ("pulsesink", "@DEFAULT_SINK@")}[what]
        setattr(self, what, name)
        self.deaf = self.deaf and what != "speaker"
        if self.pipe is None:
            return 0
        found = self.pipe.iterate_all_by_element_factory_name(kind)
        there = 0
        while found.next()[0] == Gst.IteratorResult.OK:
            there += 1
        found.resync()
        found.foreach(lambda element: element.set_property("device", name or usual))
        return there

    def loud(self):
        """To the speaker. It is open from the beginning, and quiet until
        there is something to hear."""
        sound = SOUND % self.CHANNELS
        parts = ["audiomixer name=mix", sound] + self.beside() + [
            "audioconvert", "audioresample", WAITS, self.usual("pulsesink", self.speaker)]
        chain = Gst.parse_bin_from_description(" ! ".join(parts) + " %s ! %s ! mix." % (NOTHING, sound), False)
        self.mix, self.waits = chain.get_by_name("mix"), chain.get_by_name("waits")
        self.pipe.add(chain)
        self.speaker_part = chain

    def beside(self):
        """What all that is heard goes through."""
        return []

    def play(self, *parts):
        """One more sound that is heard, beside the others: a chain, in
        GStreamer's words. It does not run yet."""
        chain = Gst.parse_bin_from_description(" ! ".join(parts), True)
        self.speaker_part.add(chain)
        # A place of its own. chain.link(self.mix) could take one that was made
        # for somebody else, who is heard for the first time at the same moment.
        chain.get_static_pad("src").link(self.mix.request_pad_simple("sink_%u"))
        return chain

    def no_more(self, chain):
        """Takes such a chain away again."""
        chain.set_state(Gst.State.NULL)
        out = chain.get_static_pad("src")
        place = out.get_peer()
        out.unlink(place)
        self.mix.release_request_pad(place)
        self.speaker_part.remove(chain)

    def tune(self, _pipe, _bin, element):
        """What can only be set on parts that others make."""
        if element.get_factory() and element.get_factory().get_name() in ("pulsesink", "pulsesrc"):
            element.set_property("buffer-time", 1000 * self.STORE)
            element.set_property("latency-time", 10000)
            element.set_property("client-name", "Sona Telegram")
            element.set_property("stream-properties", Gst.Structure.new_from_string("props,media.role=phone"))
        if element.find_property("slave-method") and element.find_property("ts-offset"):
            # By itself it would look when the sound comes out at the end, and
            # want it to be heard at a certain time. With headphones that
            # need a quarter of a second for it, like many with Bluetooth, all
            # of it would come too late then, and the sound system throws that
            # away without a word. So how long the way is does not count here;
            # that the sound is there when it is taken does (enough()).
            Gst.util_set_object_arg(element, "slave-method", "none")
            element.set_property("alignment-threshold", 10 * Gst.MSECOND)
            element.set_property("discont-wait", 0)
            element.set_property("ts-offset", self.given * Gst.MSECOND)
            element.set_property("enable-last-sample", True)
            self.out = element

    def left(self):
        """So many milliseconds too early is the sound at the speaker now,
        also when it comes there as late as it may. None when nothing is
        played."""
        before, self.handed = self.handed, self.out.get_property("stats").get_value("rendered")
        played = self.out.get_property("last-sample")
        if self.handed == before or played is None:
            return None
        about = Gst.Query.new_latency()
        self.waits.get_static_pad("sink").peer_query(about)
        needs = max((self.LATENCY + MIXED) * Gst.MSECOND, about.parse_latency()[1])
        taken = self.pipe.get_current_running_time() - played.get_buffer().pts
        # When nothing waits, it comes too late, whatever the plan says.
        return min(self.waits.get_property("current-level-time"), taken - needs) // Gst.MSECOND

    def enough(self):
        """Is the sound there in time, always? A speaker does not begin at
        once: so that is set right exactly, before anybody is heard. Later each
        change would be heard, and what takes out the echo would have to begin
        anew. So then it only happens when it must: the clock of a sound card is
        always a little faster or slower than ours, and after an hour or so that
        matters."""
        left = None if self.out is None else self.left()
        if left is None:
            return True
        self.lefts = self.lefts[-7:] + [left]
        more = more_time(self.lefts, self.AHEAD, not self.begun)
        if more is None:
            return True
        self.begun = True
        if left >= self.AHEAD / 4:
            self.in_vain = 0
        elif more > 0:
            more = more << self.in_vain if self.in_vain < IN_VAIN else 0
            self.in_vain += 1
        if more:
            self.given += more
            log("everything is heard %d milliseconds later than planned now; it was early by %s" % (
                self.given, self.lefts))
            self.lefts = []
            self.out.set_property("ts-offset", self.given * Gst.MSECOND)
        return True

    def lag(self):
        """So many milliseconds later than planned does the sound card play,
        as far as the sound system tells. What enough() gave comes on top.
        None when that is not known: it is not open."""
        clock = self.out and self.out.provide_clock()
        if not clock:
            return None
        there, here, _times, _parts = clock.get_calibration()       # the same moment, for both clocks
        passed = self.pipe.get_pipeline_clock().get_time() - here
        return (passed - (clock.get_internal_time() - there)) // Gst.MSECOND

    def message(self, _bus, msg):
        if msg.type in (Gst.MessageType.ERROR, Gst.MessageType.WARNING):
            bad = msg.type == Gst.MessageType.ERROR
            error, more = msg.parse_error() if bad else msg.parse_warning()
            log("error" if bad else "warning", msg.src.get_path_string(), error.message, more)
            self.not_right(msg.src, bad)
        elif msg.type == Gst.MessageType.LATENCY:
            self.pipe.recalculate_latency()

    def not_right(self, part, bad):
        """Something is wrong in a part of the pipeline. bad: it does not
        work any more."""
        if part.has_as_ancestor(self.speaker_part) and (bad or part.get_factory().get_name() == "autoaudiosink"):
            self.no_speaker(bad)

    def no_speaker(self, _broken):
        """It does not work, or there is none (then the sound goes nowhere)."""
        if not self.deaf:
            self.deaf = True
            self.say("sound", "The speaker does not work, so you can't hear them.")


class Audio(Speaker):
    """With the microphone, and webrtcbin. microphone: a name from devices()
    too. clean: whether echo and noise are taken out of what it hears."""

    LATENCY = 80

    def __init__(self, changed, ssrc, microphone="", speaker="", clean=True):
        super().__init__(changed, speaker)
        self.ssrc = ssrc                # the number of the sound that we send
        self.microphone, self.clean = microphone, clean
        self.rtc = self.way_out = self.mine = self.microphone_part = None
        self.probe = "heard%d" % id(self)
        self.lagged = None              # what lag() said at the last look
        self.echo_late = None           # so many milliseconds later is the echo, as the filter was told
        self.begins = random.randrange(1 << 32)     # where the time of our packets begins
        self.muted = False
        self.theirs = None              # callsetup.Parts of the other side
        self.sure = False               # who is there is the other side, and nobody in between
        self.last_packet = 0.0          # when something came from there

    def set_up(self):
        super().set_up()
        rtc = self.rtc = Gst.ElementFactory.make("webrtcbin", "rtc")
        rtc.set_property("bundle-policy", GstWebRTC.WebRTCBundlePolicy.MAX_BUNDLE)
        rtc.set_property("latency", self.LATENCY)
        self.pipe.add(rtc)
        self.way_out = rtc.request_pad_simple("sink_%u")
        rtc.connect("pad-added", self.pad_added)
        rtc.connect("notify::connection-state", lambda *_a: self.soon(self.look))
        self.speak(self.usual("pulsesrc", self.microphone))
        self.pipe.set_state(Gst.State.READY)

    def stop(self):
        super().stop()
        self.rtc = self.way_out = self.mine = self.microphone_part = None

    def look(self):
        """How it is with the way to the other side."""
        raise NotImplementedError

    def certain(self):
        """Whether who is at the other end is the one that Telegram told us
        of. webrtcbin does not listen to one with another certificate, but
        it would speak to it."""
        if not self.sure:
            receiver = self.rtc.emit("get-transceiver", 0).get_property("receiver")
            if not self.theirs.fits(receiver.get_property("transport").get_property("remote-certificate")):
                self.now("wrong")
                return False
            self.sure = True
            self.quiet()
        return True

    # ----- the microphone -----
    def look_for_sound(self):
        here = super().look_for_sound()
        if here is None:
            return
        if self.microphone not in [name for name, _words in here["microphone"]]:
            self.microphone = ""
        if not here["microphone"]:
            # What would be taken instead is what the speaker plays.
            self.microphone = SILENCE
            self.say("sound", "This computer has no microphone, so they can't hear you.")

    def use(self, what, name):
        there = super().use(what, name)
        if what == "microphone" and not there and self.pipe is not None:
            self.other_source(self.usual("pulsesrc", name))     # until now there was none that works

    def cleans(self):
        """Whether echo and noise are taken out."""
        return self.clean and all(Gst.ElementFactory.find(name) for name in ("webrtcdsp", "webrtcechoprobe"))

    def beside(self):
        """What takes out the echo has to hear it."""
        return ["webrtcechoprobe name=" + self.probe] if self.cleans() else []

    def enough(self):
        """The echo is as late as the sound that comes out of the speaker,
        and that can be much later than planned, like with a box that is
        connected by Bluetooth. The filter does not find it by itself then.
        But whenever it is told, it has to begin anew, and for some seconds
        there can be an echo. So it is told as soon as that is known, and later
        only when it would not find it."""
        super().enough()
        before, self.lagged = self.lagged, self.lag()
        if None in (before, self.lagged) or abs(self.lagged - before) > 20:
            return True                 # the speaker is just being opened, or another one is
        late = self.lagged + self.given
        if self.echo_late is None or not -60 < late - self.echo_late < 150:
            log("the echo is %d milliseconds late" % late)
            self.echo_late = late
            self.tell_filter()
        return True

    def tell_filter(self):
        probe = self.pipe.get_by_name(self.probe)
        if probe is not None and self.echo_late is not None:
            late = max(0, self.plan() + self.echo_late)
            probe.get_static_pad("src").send_event(Gst.Event.new_latency(late * Gst.MSECOND))

    def message(self, bus, msg):
        super().message(bus, msg)
        if msg.type == Gst.MessageType.LATENCY:
            self.tell_filter()          # the pipeline has just told all of its parts only what is planned

    def coded(self):
        """What the microphone's sound goes through before it is packed. A
        part with the name "mine" keeps it back when it has to (quiet)."""
        return ["volume name=mine",
                "opusenc bitrate=32000 audio-type=voice inband-fec=true packet-loss-percentage=10" if self.clean else
                "opusenc bitrate=64000 audio-type=generic inband-fec=true packet-loss-percentage=10"]

    def quiet(self):
        """The microphone is not heard when you don't want that, and as long
        as it is not sure who would hear it."""
        self.mine.set_property("mute", self.muted or not self.sure)

    def speak(self, source, follows=0):
        """From the microphone to webrtcbin. follows: the number of the
        first packet, after another source."""
        parts = [source, "queue max-size-time=100000000 leaky=downstream", "audioconvert", "audioresample", SOUND % 1]
        if self.cleans():
            parts.append("webrtcdsp probe=" + self.probe)
        parts += self.coded() + [
            "rtpopuspay name=pay pt=%d ssrc=%d timestamp-offset=%d seqnum-offset=%d" % (
                callsetup.OPUS, self.ssrc, self.begins, follows),
            'capsfilter caps="application/x-rtp,media=audio,encoding-name=OPUS,payload=%d,clock-rate=48000,'
            'encoding-params=(string)2,ssrc=(uint)%d"' % (callsetup.OPUS, self.ssrc)]
        chain = self.microphone_part = Gst.parse_bin_from_description(" ! ".join(parts), True)
        self.mine = chain.get_by_name("mine")
        self.quiet()
        self.pipe.add(chain)
        chain.get_static_pad("src").link(self.way_out)

    def other_source(self, source):
        """The microphone does not work, or works again: the call goes on
        with another source, and the other side hears no gap in it."""
        old = self.microphone_part
        old.set_state(Gst.State.NULL)
        # Only now is it sure which packet was its last. The encryption does not
        # take another one with the same number, and would not go on.
        follows = old.get_by_name("pay").get_property("seqnum") + 1 & 0xFFFF
        old.get_static_pad("src").unlink(self.way_out)
        self.pipe.remove(old)
        self.speak(source, follows)
        self.microphone_part.sync_state_with_parent()

    def pad_added(self, _rtc, pad):
        """Somebody is heard, on another thread."""
        if pad.get_direction() == Gst.PadDirection.SRC and not self.stopped:
            self.hear(pad)

    def hear(self, pad, *more):
        """From webrtcbin to the speaker. more: what the sound goes through
        on its way."""
        self.begun = True
        # A lost packet leaves a gap that opusdec fills. It could do better with
        # what the next one says of it (use-inband-fec). But then it waits for
        # the next one always, and Telegram's own programs send 60 milliseconds
        # in each, and 120 in a voice chat.
        chain = self.play("queue", "rtpopusdepay", "opusdec plc=true", "audioconvert",
                          "audioresample", 'capsfilter caps="%s"' % (SOUND % self.CHANNELS), *more)
        way = Gst.GhostPad.new(None, chain.get_static_pad("sink"))
        way.set_active(True)
        self.speaker_part.add_pad(way)
        chain.sync_state_with_parent()
        pad.link(way)
        self.pipe.post_message(Gst.Message.new_latency(self.pipe))      # so the mixer waits for what comes late, too
        return chain

    def tune(self, pipe, inside, element):
        super().tune(pipe, inside, element)
        kind = element.get_factory().get_name() if element.get_factory() else ""
        if kind == "rtpjitterbuffer":
            element.set_property("do-lost", True)
        elif kind == "nicesrc":
            element.get_static_pad("src").add_probe(
                Gst.PadProbeType.BUFFER | Gst.PadProbeType.BUFFER_LIST, self.packet)

    def packet(self, pad, info):
        """Something came from the other side. What we did not agree on stops
        here: when GStreamer gets a packet that it does not know, it receives
        nothing at all any more."""
        self.last_packet = time.monotonic()
        if info.type & Gst.PadProbeType.BUFFER:
            return Gst.PadProbeReturn.OK if self.expected(info.get_buffer()) else Gst.PadProbeReturn.DROP
        several = info.get_buffer_list()        # newer versions of nicesrc always hand on a list
        packets = [several.get(i) for i in range(several.length())]
        good = [packet for packet in packets if self.expected(packet)]
        if len(good) == len(packets):
            return Gst.PadProbeReturn.OK
        for packet in good:
            pad.push(packet)            # it comes by here once more, alone
        return Gst.PadProbeReturn.DROP

    def expected(self, packet):
        return callsetup.expected(packet.extract_dup(0, 12), self.ssrc)

    def not_right(self, part, bad):
        if not part.has_as_ancestor(self.microphone_part):
            super().not_right(part, bad)
        elif bad:
            self.other_source(SILENCE)
            self.microphone = SILENCE
            self.say("sound", "The microphone does not work, so they can't hear you.")
        elif part.get_factory().get_name() == "autoaudiosrc":
            self.say("sound", "This computer has no microphone, so they can't hear you.")

    # ----- the two descriptions -----
    def promise(self, done):
        """For an answer of webrtcbin's; done(reply) on the main thread."""
        def came(promise, *_more):
            reply = promise.get_reply()
            self.soon(done, reply)
        return Gst.Promise.new_with_change_func(came)

    @staticmethod
    def words(kind, text):
        _result, sdp = GstSdp.SDPMessage.new_from_text(text)
        return GstWebRTC.WebRTCSessionDescription.new(
            GstWebRTC.WebRTCSDPType.OFFER if kind == "offer" else GstWebRTC.WebRTCSDPType.ANSWER, sdp)

    def remote(self, kind, text, done):
        log("their description:\n" + text)
        self.rtc.emit("set-remote-description", self.words(kind, text), self.promise(done))
