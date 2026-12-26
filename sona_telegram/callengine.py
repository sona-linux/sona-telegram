# SPDX-License-Identifier: GPL-3.0-or-later
"""The sound of a call between two people.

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
"""

import time
from urllib.parse import quote

from gi.repository import GLib

from . import callkeys, callrelay, callsetup
from .callaudio import Audio, Gst, GstWebRTC, devices, log, missing  # noqa: F401

# So many seconds without anything from the other side: something is wrong;
# and so many, and the call is lost. Who sends no sound for a while (a call
# on hold) still says every 7.5 seconds at the latest that it is there.
SILENT, PATIENCE = 9, 25


class Engine(Audio):
    """key, outgoing, servers, p2p and settings are what TDLib's
    callStateReady and call say. Without p2p, the other side does not get to
    know this computer's address, and everything goes through a relay."""

    def __init__(self, key, outgoing, send, changed, servers=(), p2p=True, settings=None, microphone="", speaker="",
                 clean=True):
        self.agreement = callsetup.Agreement(outgoing, self.tell)
        super().__init__(changed, self.agreement.ssrc, microphone, speaker, clean)
        self.post = callkeys.Post(key, outgoing)
        self.outgoing, self.send_out = outgoing, send
        self.servers, self.p2p = servers, p2p
        # Telegram can want both sides to use fixed numbers at its relays.
        self.fixed = (1, 2) if outgoing else (2, 1)
        if not (settings or {}).get("network_standalone_reflectors"):
            self.fixed = (0, 0)
        self.relays = callrelay.Relays(servers, self.at_relay, self.fixed[0])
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
        elif what == "Candidates":
            for c in callsetup.told_candidates(message):
                self.add(c)
        elif what == "MediaState":
            self.their_state(message)

    def their_state(self, message):
        self.say("muted", bool(message.get("muted")))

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
        self.places = [("audio", "0"), ("application", "1")]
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

    # ----- the data channel: who is muted -----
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
            c.emit("send-string", callsetup.pack(callsetup.media_state(self.muted)).decode())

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
        if state == states.CONNECTED and not self.certain():
            return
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
        return True

    def stop(self):
        self.relays.stop()
        super().stop()
        self.channel = None
