# SPDX-License-Identifier: GPL-3.0-or-later
"""The sound and the picture of a call between two people.

GStreamer does the work (callaudio.py). What the two programs have to tell
each other first is in callsetup.py, how that is sealed in callkeys.py, and
the way through Telegram's relays in callrelay.py. There is no window here,
and no Telegram: send() gets what is to go to the other side, take() what
came from it.

    engine = Engine(key, outgoing, send, changed)
    engine.start()

changed(what, value) is called on the main thread:
    "state", one of "connecting", "connected", "trouble", "lost", and
        "wrong": who answered there is not the other side
    "muted", True or False: the other side's microphone
    "sound", words: what is wrong with the microphone or the speaker
    "no camera", words: why the other side does not see you, though you want
        that; it is off then
    "their camera", True or False
    "picture", (width, height, bytes in a row, the bytes): what it shows

The picture has its place in the connection from the beginning, and it is
empty until a camera goes on: so nothing has to be agreed on anew with
webrtcbin in the middle of a call. The camera itself is only open while its
picture is sent.

For the tests, SONA_TELEGRAM_CALL_CAMERA names a stand-in for the camera, as
callaudio.py has them for the microphone and the speaker.
"""

import os
import random
import time
from urllib.parse import quote

from gi.repository import GLib

from . import callkeys, callrelay, callsetup
from .callaudio import Audio, Gst, GstWebRTC, devices, log, missing  # noqa: F401

# Without these there are calls, but no pictures in them.
SEEING = ("vp8enc", "vp8dec", "rtpvp8pay", "rtpvp8depay", "videoconvert", "videoscale", "videorate", "appsink",
          "jpegdec")
VP8 = "application/x-rtp,media=video,encoding-name=VP8,clock-rate=90000"
# What is asked of a camera, the best first. Many have their large pictures
# only as JPEG, or else only a few in a second.
WANTED = ["%s,width=%d,height=%d,framerate=[20/1,60/1]" % (kind, width, height)
          for width, height in ((1920, 1080), (1280, 720), (640, 480)) for kind in ("video/x-raw", "image/jpeg")] + [
              "video/x-raw", "image/jpeg"]
# Bits a second for the picture: the least, those to begin with, and the
# most; and from how many on it may be so high.
LEAST, FIRST, MOST = 100000, 1000000, 4000000
HEIGHTS = ((1500000, 1080), (600000, 720), (250000, 480), (0, 240))
# So many seconds without anything from the other side: something is wrong;
# and so many, and the call is lost. Who sends no sound for a while (a call
# on hold) still says every 7.5 seconds at the latest that it is there.
SILENT, PATIENCE = 9, 25


def sees():
    """Whether there can be pictures in calls."""
    return Gst is not None and all(Gst.ElementFactory.find(name) for name in SEEING)


def cameras():
    """The cameras of this computer, as [(name, what opens it)]."""
    if not sees():
        return []
    monitor, out = Gst.DeviceMonitor.new(), {}
    monitor.add_filter("Video/Source", Gst.Caps.from_string("video/x-raw;image/jpeg"))
    if monitor.start():
        for d in monitor.get_devices() or []:
            out.setdefault(d.get_display_name(), d)
        monitor.stop()
    return list(out.items())


class Engine(Audio):
    """key, outgoing, servers, p2p and settings are what TDLib's
    callStateReady and call say. Without p2p, the other side does not get to
    know this computer's address, and everything goes through a relay.
    camera: a name from cameras(), or "" for the first one."""

    def __init__(self, key, outgoing, send, changed, servers=(), p2p=True, settings=None, microphone="", speaker="",
                 clean=True, camera=""):
        self.sees = sees()
        self.agreement = callsetup.Agreement(outgoing, self.tell, sees=self.sees)
        super().__init__(changed, self.agreement.ssrc, microphone, speaker, clean)
        self.post = callkeys.Post(key, outgoing)
        self.outgoing, self.send_out = outgoing, send
        self.servers, self.p2p = servers, p2p
        # Telegram can want both sides to use fixed numbers at its relays.
        self.fixed = (1, 2) if outgoing else (2, 1)
        if not (settings or {}).get("network_standalone_reflectors"):
            self.fixed = (0, 0)
        self.relays = callrelay.Relays(servers, self.at_relay, self.fixed[0])
        self.camera, self.camera_part = camera, None
        self.shows = False              # you want them to see you
        self.next_picture = random.randrange(1 << 15)       # the number of the next packet of it
        self.they_show = self.unseen = False
        self.reported = None            # the last packet of our picture that they told about
        self.bits, self.quickest = FIRST, None      # for the picture; and how fast the line can answer
        self.eye = None                 # what shows their picture
        self.picture_out = self.pay = self.coder = self.size = None
        self.channel = None
        self.waiting = None             # until webrtcbin wants to begin
        self.introduced = False         # our InitialSetup was sent
        self.held = []                  # messages that wait for that
        self.places = []                # the parts of our description
        self.described = False          # webrtcbin knows the other side
        self.early = []                 # addresses that came before that
        self.outside = []               # and places at relays, before the doors can open
        self.second = None              # where webrtcbin listens by IPv6
        self.found = []                 # ours that wait to be sent
        self.alone_since = 0.0          # without a way to the other side

    # ----- words between the two programs -----
    def tell(self, message):
        """To the other side. InitialSetup goes first."""
        if message["@type"] == "InitialSetup":
            self.introduced = True
        elif not self.introduced:
            self.held.append(message)
            return
        log("->", message)
        self.send_out(self.post.seal(callsetup.pack(message)))
        if message["@type"] == "InitialSetup":
            held, self.held = self.held, []
            for m in held:
                self.tell(m)

    def take(self, sealed):
        """What came from the other side, through Telegram."""
        if self.stopped:
            return
        for words in self.post.open(sealed):
            message = callsetup.unpack(words)
            log("<-", message)
            if message is not None:
                self.heed(message)
        packet = self.post.confirm()
        if packet:
            self.send_out(packet)

    def heed(self, message):
        what = message["@type"]
        if what == "InitialSetup":
            self.meet(callsetup.Parts.told(message))
        elif what == "NegotiateChannels":
            self.agreement.take(message)
            self.look_at_camera()
        elif what == "Candidates":
            for c in callsetup.told_candidates(message):
                self.add(c)
        elif what == "MediaState":
            self.their_state(message)

    def their_state(self, message):
        self.say("muted", bool(message.get("muted")))
        shows = self.sees and "active" in (message.get("videoState"), message.get("screencastState"))
        if shows != self.they_show:
            self.they_show = shows
            self.say("their camera", shows)

    # ----- the pipeline -----
    def start(self):
        self.set_up()
        rtc = self.rtc
        self.add_servers()
        rtc.connect("on-ice-candidate", lambda _r, _line, words: self.soon(self.found_mine, words))
        rtc.connect("on-data-channel", lambda _r, channel: self.use_channel(channel))
        if self.outgoing:
            self.use_channel(rtc.emit("create-data-channel", "data", None))
            self.waiting = rtc.connect("on-negotiation-needed", lambda _r: self.soon(self.offer))
        self.now("connecting")
        self.alone_since = time.monotonic()
        self.clock = GLib.timeout_add_seconds(1, self.tick)
        self.relays.start()
        self.pipe.set_state(Gst.State.PLAYING)
        if self.theirs is not None and not self.outgoing:
            self.answer()

    def more_places(self):
        """One picture each way, whatever number VP8 has at the other side."""
        if not self.sees:
            return
        kinds = Gst.Caps.from_string(";".join(
            VP8 + ",payload=%d,rtcp-fb-nack-pli=true,rtcp-fb-ccm-fir=true" % n for n in callsetup.VP8S))
        self.picture_out = self.rtc.request_pad(self.rtc.get_pad_template("sink_%u"), None, kinds)
        self.picture_out.get_property("transceiver").set_property("codec-preferences", kinds)
        # It is told what will come, though nothing comes yet: webrtcbin
        # does not begin before it knows that.
        self.picture_out.send_event(Gst.Event.new_stream_start("picture"))
        self.picture_out.send_event(Gst.Event.new_caps(Gst.Caps.from_string(self.picture_kind())))
        self.eye = Gst.parse_bin_from_description(" ! ".join((
            "queue", "rtpvp8depay", "vp8dec", "videoconvert", "videoscale",
            "video/x-raw,format=BGRx,width=[1,1920],height=[1,1920],pixel-aspect-ratio=1/1",
            "appsink name=shown emit-signals=true sync=false async=false max-buffers=1 drop=true")), True)
        self.eye.get_by_name("shown").connect("new-sample", self.shown)
        self.pipe.add(self.eye)

    def picture_kind(self):
        return VP8 + ",payload=%d,ssrc=(uint)%d" % (callsetup.VP8, self.agreement.picture)

    def shown(self, sink):
        """One picture of theirs has come. On its thread."""
        sample = sink.emit("pull-sample")
        if sample is not None and self.sure and not self.unseen:
            self.unseen = True          # a slow computer leaves some out
            about, buffer = sample.get_caps().get_structure(0), sample.get_buffer()
            width, height = about.get_value("width"), about.get_value("height")
            self.soon(self.see, (width, height, width * 4, buffer.extract_dup(0, buffer.get_size())))
        return Gst.FlowReturn.OK

    def see(self, picture):
        self.unseen = False
        self.changed("picture", picture)

    def add_servers(self):
        for s in self.servers:
            kind = s.get("type") or {}
            if kind.get("@type") != "callServerTypeWebrtc":
                continue
            for host in (s.get("ip_address"), s.get("ipv6_address")):
                if not host:
                    continue
                place = "%s:%d" % ("[%s]" % host if ":" in host else host, s.get("port") or 0)
                if kind.get("supports_stun") and self.p2p and not self.rtc.get_property("stun-server"):
                    self.rtc.set_property("stun-server", "stun://" + place)
                if kind.get("supports_turn"):
                    who = "%s:%s" % (quote(kind.get("username") or "", safe=""), quote(kind.get("password") or "", safe=""))
                    self.rtc.emit("add-turn-server", "turn://%s@%s" % (who, place))

    def use(self, what, name):
        """Another "camera" too."""
        if what != "camera":
            super().use(what, name)
            return
        self.camera = name
        if self.camera_part is not None:
            self.close_camera()
            self.look_at_camera()

    # ----- the camera -----
    def show(self, on):
        """The other side sees you, or no longer."""
        self.shows = on
        if self.pipe is not None and self.sees:
            self.agreement.show(on)
            self.look_at_camera()
            self.tell_muted()

    def look_at_camera(self):
        """It is open as long as you want to be seen, by somebody of whom it
        is sure who that is, and whose program takes the picture."""
        a = self.agreement
        if self.shows and self.sure and a.agreed and not a.taken:
            self.no_camera("Their Telegram does not take your picture.")
        elif self.shows and self.sure and a.taken:
            if self.camera_part is None:
                self.open_camera()
        elif self.camera_part is not None:
            self.close_camera()

    def no_camera(self, words):
        self.show(False)
        self.say("no camera", words)

    def open_camera(self):
        test, source, kind = os.environ.get("SONA_TELEGRAM_CALL_CAMERA"), None, "video/x-raw"
        if not test:
            there = cameras()
            if not there:
                self.no_camera("This computer has no camera that can be used.")
                return
            device = dict(there).get(self.camera, there[0][1])
            source, gives = device.create_element(None), device.get_caps()
            kind = next((k for k in WANTED if gives.can_intersect(Gst.Caps.from_string(k))), kind)
        chain = Gst.parse_bin_from_description(" ! ".join(([test] if test else []) + [
            'capsfilter caps="%s"' % kind, "queue max-size-buffers=2 leaky=downstream"] + (
            ["jpegdec"] if kind.startswith("image") else []) + [
            "videorate drop-only=true max-rate=30", "videoconvert", "videoscale", "capsfilter name=size",
            "vp8enc name=coder deadline=1 cpu-used=8 threads=4 end-usage=cbr keyframe-max-dist=200 "
            "max-intra-bitrate=300 "
            "error-resilient=default lag-in-frames=0",
            "rtpvp8pay name=pay pt=%d ssrc=%d timestamp-offset=%d seqnum-offset=%d picture-id-mode=15-bit" % (
                callsetup.VP8, self.agreement.picture, self.begins, self.next_picture),
            'capsfilter caps="%s"' % self.picture_kind()]), True)
        self.camera_part = Gst.Bin.new(None)
        self.camera_part.add(chain)
        if source is not None:
            self.camera_part.add(source)
            source.link(chain)
        way = Gst.GhostPad.new("src", chain.get_static_pad("src"))
        self.camera_part.add_pad(way)
        self.pay, self.coder, self.size = map(chain.get_by_name, ("pay", "coder", "size"))
        self.fit()
        self.pipe.add(self.camera_part)
        way.link(self.picture_out)
        self.camera_part.sync_state_with_parent()

    def fit(self):
        """The picture is as large and as good as the line can carry."""
        self.coder.set_property("target-bitrate", self.bits)
        height = next(h for bits, h in HEIGHTS if self.bits >= bits)
        caps = Gst.Caps.from_string("video/x-raw,format=I420,width=[1,1920],height=[1,%d],pixel-aspect-ratio=1/1" % height)
        if not caps.is_equal(self.size.get_property("caps")):
            self.size.set_property("caps", caps)

    def line(self, reply):
        """What the other side tells about our picture: how much of it is
        lost, and how long an answer takes."""
        reports, upto = [], []

        def each(_name, value):
            if isinstance(value, Gst.Structure) and value.get_value("ssrc") == self.agreement.picture:
                if value.get_name() == "remote-inbound-rtp":
                    reports.append((value.get_value("fraction-lost") or 0, value.get_value("round-trip-time") or 0))
                elif value.has_field("gst-rtpsource-stats"):
                    upto.append(value.get_value("gst-rtpsource-stats").get_value("rb-exthighestseq"))
            return True
        reply.foreach(each)
        if reports and self.camera_part is not None and upto != self.reported:      # each counts once
            self.reported = upto
            self.carry(*reports[0])

    def carry(self, lost, trip):
        """shortcut: judged once a second from their reports; when that is
        too slow for changing lines, use rtpgccbwe of GStreamer's Rust parts."""
        self.quickest = min(trip, self.quickest or trip)
        if lost > .1 or trip > self.quickest + .3:
            self.bits = max(LEAST, int(self.bits * .7))
        elif lost < .02:
            self.bits = min(MOST, int(self.bits * 1.3))
        self.fit()

    def close_camera(self):
        part, self.camera_part = self.camera_part, None
        part.set_state(Gst.State.NULL)
        self.next_picture = self.pay.get_property("seqnum") + 1 & 0xFFFF        # as in other_source
        part.get_static_pad("src").unlink(self.picture_out)
        self.pipe.remove(part)

    # ----- what comes from the other side -----
    def hear(self, pad, *more):
        """From webrtcbin to the speaker, or to the eye."""
        kind = pad.get_current_caps() or pad.query_caps(None)
        if kind.get_structure(0).get_string("media") == "video":
            pad.link(self.eye.get_static_pad("sink"))
            return None
        return super().hear(pad, *more)

    def expected(self, packet):
        return callsetup.expected(packet.extract_dup(0, 12), self.ssrc, self.agreement.pictures)

    def message(self, bus, msg):
        if msg.type == Gst.MessageType.ERROR and self.camera_part is not None and (
                msg.src.has_as_ancestor(self.camera_part)):
            self.no_camera("The camera does not work, so they can't see you. Another program may be using it.")
        super().message(bus, msg)

    # ----- the two descriptions -----
    def offer(self):
        if self.waiting:
            self.rtc.disconnect(self.waiting)
            self.waiting = None
            self.rtc.emit("create-offer", None, self.promise(self.offered))

    def offered(self, reply):
        ours = reply.get_value("offer")
        self.rtc.emit("set-local-description", ours, None)
        words = ours.sdp.as_text()
        self.places = callsetup.sections(words)
        self.tell(callsetup.Parts.ours(words, "actpass").message())
        self.agreement.ask()
        if self.theirs is not None:
            self.describe()

    def meet(self, parts):
        """Their InitialSetup."""
        if not parts.good or self.theirs is not None:
            return
        self.theirs = parts
        if self.outgoing:
            if self.places:
                self.describe()
        elif self.pipe is not None:
            self.answer()

    def describe(self):
        """We called: they are the answer to our offer."""
        words = callsetup.description(self.theirs, self.places)
        self.remote("answer", words, lambda _r: None)
        self.known()

    def answer(self):
        """They called: they are the offer."""
        self.places = [("audio", "0"), ("application", "1")] + [("video", "2")] * self.sees
        self.remote("offer", callsetup.description(self.theirs, self.places),
                    lambda _r: self.rtc.emit("create-answer", None, self.promise(self.answered)))

    def answered(self, reply):
        words = reply.get_value("answer").sdp.as_text()
        # Who is called waits for the encryption to begin, as in all of
        # Telegram's programs; webrtcbin would like to begin itself.
        words = words.replace("a=setup:active", "a=setup:passive")
        self.rtc.emit("set-local-description", self.words("answer", words), None)
        self.tell(callsetup.Parts.ours(words, "passive").message())
        self.known()

    # ----- addresses -----
    def known(self):
        self.described = True
        early, self.early = self.early, []
        for c in early:
            self.add(c)

    def add(self, candidate):
        """An address of theirs."""
        if not self.described:
            self.early.append(candidate)
        elif candidate.protocol != "udp":
            return
        elif candidate.host.endswith(".reflector"):
            if self.relays.home is None:
                self.outside.append(candidate)
            for host, port in self.relays.meet(candidate.host, candidate.port):
                self.rtc.emit("add-ice-candidate", 0, candidate.at(host, port))
        elif self.p2p or candidate.kind == "relay":
            self.rtc.emit("add-ice-candidate", 0, candidate.line)

    def at_relay(self, relay):
        """We have a place at one of Telegram's relays. On its thread."""
        self.soon(self.found_relay, relay)

    def found_relay(self, relay):
        self.told_mine(callsetup.Candidate.relay(relay.name, relay.port, relay.tcp))
        if self.fixed[1]:
            name = "reflector-%d-%d.reflector" % (relay.server, self.fixed[1])
            self.add(callsetup.Candidate(callsetup.Candidate.relay(name, relay.port, relay.tcp)))

    def found_mine(self, words):
        """An address of ours, from webrtcbin. After the last one it says
        nothing, once."""
        if not words:
            self.settle(self.second)
            return
        ours = callsetup.Candidate(words)
        if not ours.good or ours.protocol != "udp":
            return
        if ours.kind == "host" and "." in ours.host:
            self.settle((ours.host, ours.port))
        elif ours.kind == "host" and not ours.host.lower().startswith("fe80"):
            self.second = self.second or (ours.host, ours.port)
        if self.p2p or ours.kind == "relay":
            self.told_mine(ours.line)

    def settle(self, home):
        """Now the doors to the relays can open."""
        if home and self.relays.home is None:
            self.relays.home = home
            outside, self.outside = self.outside, []
            for c in outside:
                self.add(c)

    def told_mine(self, line):
        """Those that come together are sent together."""
        if not self.found:
            GLib.timeout_add(30, self.send_found)
        self.found.append(line)

    def send_found(self):
        if not self.stopped and self.found:
            found, self.found = self.found, []
            self.tell(callsetup.candidates(found))
        return False

    # ----- the data channel: who is muted, and whose camera is on -----
    def use_channel(self, channel):
        if channel is None or self.channel is not None:
            return
        self.channel = channel
        channel.connect("on-open", lambda _c: self.soon(self.tell_muted))
        channel.connect("on-message-string", lambda _c, words: self.soon(self.told, words))

        def data(_c, got):
            self.soon(self.told, got.get_data() if got is not None else b"")
        channel.connect("on-message-data", data)

    def told(self, words):
        message = callsetup.unpack(words.encode() if isinstance(words, str) else bytes(words))
        log("<- channel", message)
        if message is not None and message["@type"] == "MediaState":
            self.their_state(message)

    def tell_muted(self):
        c = self.channel
        if c is not None and c.get_property("ready-state") == GstWebRTC.WebRTCDataChannelState.OPEN:
            c.emit("send-string", callsetup.pack(callsetup.media_state(
                self.muted, self.agreement.shows)).decode())

    # ----- for the window -----
    def mute(self, on):
        self.muted = bool(on)
        if self.pipe is not None:
            self.quiet()
            self.tell_muted()

    def look(self):
        """How it is with the way to the other side."""
        states = GstWebRTC.WebRTCPeerConnectionState
        state, now = self.rtc.get_property("connection-state"), time.monotonic()
        if state == states.CONNECTED and not self.sure:
            if not self.certain():
                return
            self.look_at_camera()
        if state == states.CONNECTED and now - self.last_packet < SILENT:
            self.alone_since = 0.0
            self.now("connected")
        elif state in (states.CONNECTED, states.DISCONNECTED, states.FAILED, states.CLOSED) and not self.alone_since:
            self.alone_since = self.last_packet or now
            self.now("trouble")
        if self.alone_since and now - self.alone_since > PATIENCE:
            self.now("lost")

    def tick(self):
        """Once a second."""
        packet = self.post.again()
        if packet:
            self.send_out(packet)
        self.look()
        if self.camera_part is not None:
            self.rtc.emit("get-stats", None, self.promise(self.line))
        return True

    def stop(self):
        self.relays.stop()
        super().stop()
        self.channel = self.camera_part = self.eye = self.picture_out = self.pay = self.coder = self.size = None
