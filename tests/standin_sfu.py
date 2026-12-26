# SPDX-License-Identifier: GPL-3.0-or-later
"""A stand-in for Telegram's sound server, for voice chats: everybody sends
their sound to it, and it hands each packet on to all the others, as it is.

It answers the search for a way like Telegram's (ICE-lite: it is found, and
does not search itself), begins the encryption (it is the "active" side of
DTLS), and does not know what is in a packet. All of it runs in this program,
on GLib's main loop.

    server = Server()
    answer = server.join(who, payload)      # the words for joinVideoChat, and what it returns
    server.leave(who)
    server.lose = lambda who, packet: ...   # True: this packet from them is lost
"""

import fcntl
import hashlib
import hmac
import json
import os
import re
import socket
import ssl
import struct
import zlib

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
from gi.repository import GLib, Gst, GstApp  # noqa: E402, F401

COOKIE = 0x2112A442             # in every STUN message
BINDING, SUCCESS = 0x0001, 0x0101
USERNAME, INTEGRITY, MAPPED, PRINT = 0x0006, 0x0008, 0x0020, 0x8028


def address():
    """An address of this computer that is not only for itself."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for _number, name in socket.if_nameindex():
            try:
                got = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name.encode()[:15]))     # SIOCGIFADDR
            except OSError:
                continue
            found = socket.inet_ntoa(got[20:24])
            if not found.startswith("127."):
                return found
    return ""


def attributes(packet):
    """What a STUN message says, as {type: (where it begins, value)}."""
    out, at = {}, 20
    while at + 4 <= len(packet):
        kind, long = struct.unpack_from("!HH", packet, at)
        out.setdefault(kind, (at, packet[at + 4:at + 4 + long]))
        at += 4 + (long + 3 & ~3)
    return out


def signed(head, body, password):
    """A STUN message with what proves that we know the password."""
    begin = struct.pack("!HH", head, len(body) - 16 + 24) + body
    begin += struct.pack("!HH", INTEGRITY, 20) + hmac.new(password, begin, hashlib.sha1).digest()
    begin = begin[:2] + struct.pack("!H", len(begin) - 20 + 8) + begin[4:]
    return begin + struct.pack("!HHI", PRINT, 4, zlib.crc32(begin) ^ 0x5354554E)


class Place:
    """The server's end of the line to one of them."""

    def __init__(self, server, who, payload):
        self.server, self.who, self.payload = server, who, payload
        self.ufrag, self.password = os.urandom(4).hex(), os.urandom(12).hex()
        self.peer = None                # where they are
        self.packets = {}               # how many came: {number of the sound: count}
        self.last = b""                 # the newest packet, open
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((server.home, 0))
        self.sock.setblocking(False)
        self.watch = GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_HIGH, GLib.IOCondition.IN, self.arrives)
        number = "%x" % id(self)
        self.pipe = Gst.parse_launch(
            "appsrc name=wire is-live=true format=time do-timestamp=true ! dtlssrtpdec name=open connection-id=%s "
            "open.rtp_src ! appsink name=sound emit-signals=true sync=false async=false "
            "open.rtcp_src ! fakesink sync=false async=false "
            "appsrc name=voices is-live=true format=time do-timestamp=true "
            "caps=application/x-rtp,media=audio,payload=111,clock-rate=48000,encoding-name=OPUS ! shut.rtp_sink_0 "
            "dtlssrtpenc name=shut connection-id=%s is-client=true ! "
            "appsink name=out emit-signals=true sync=false async=false" % (number, number))
        self.wire, self.voices = self.pipe.get_by_name("wire"), self.pipe.get_by_name("voices")
        self.pipe.get_by_name("sound").connect("new-sample", self.sounds)
        self.pipe.get_by_name("out").connect("new-sample", self.sends)
        pem = self.pipe.get_by_name("open").get_property("pem")
        certificate = re.search("-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", pem, re.S).group(0)
        digest = hashlib.sha256(ssl.PEM_cert_to_DER_cert(certificate + "\n")).hexdigest().upper()
        self.fingerprint = ":".join(digest[i:i + 2] for i in range(0, 64, 2))

    def answer(self):
        """What Telegram gives back for joinVideoChat."""
        host, port = self.sock.getsockname()
        return json.dumps({"transport": {
            "ufrag": self.ufrag, "pwd": self.password,
            "fingerprints": [{"hash": "sha-256", "setup": "active", "fingerprint": self.fingerprint}],
            "candidates": [{
                "port": str(port), "protocol": "udp", "network": "1", "generation": "0", "id": "1", "component": "1",
                "foundation": "1", "priority": "2130706431", "ip": host, "type": "host"}],
            "xmlns": "urn:xmpp:jingle:transports:ice-udp:1", "rtcp-mux": True}, "video": {"endpoint": "x", "payload-types": []}})

    # ----- from them -----
    def arrives(self, _fd, _condition):
        try:
            packet, peer = self.sock.recvfrom(4000)
        except OSError:
            return True
        if not packet or self.server.lose(self.who, packet):
            return True
        if packet[0] < 4:
            self.found(packet, peer)
        elif peer == self.peer:
            self.wire.emit("push-buffer", Gst.Buffer.new_wrapped(packet))
        return True

    def found(self, packet, peer):
        """They look for us: a STUN question, with our password."""
        if len(packet) < 20 or struct.unpack_from("!HxxI", packet) != (BINDING, COOKIE):
            return
        said = attributes(packet)
        if INTEGRITY not in said or said.get(USERNAME, (0, b""))[1].split(b":")[0] != self.ufrag.encode():
            return
        at, proof = said[INTEGRITY]
        words = packet[:2] + struct.pack("!H", at - 20 + 24) + packet[4:at]
        if not hmac.compare_digest(hmac.new(self.password.encode(), words, hashlib.sha1).digest(), proof):
            return
        host = struct.unpack("!I", socket.inet_aton(peer[0]))[0] ^ COOKIE
        self.sock.sendto(signed(SUCCESS, packet[4:20] + struct.pack(
            "!HHBBHI", MAPPED, 8, 0, 1, peer[1] ^ COOKIE >> 16, host), self.password.encode()), peer)
        if self.peer is None:
            self.pipe.set_state(Gst.State.PLAYING)
        self.peer = peer

    def sounds(self, sink):
        """A packet with sound, open now: on to the others."""
        packet = sink.emit("pull-sample").get_buffer()
        data = packet.extract_dup(0, packet.get_size())
        ssrc = struct.unpack_from("!I", data, 8)[0]
        self.packets[ssrc] = self.packets.get(ssrc, 0) + 1
        self.last = data
        self.server.hand_on(self, data)
        return Gst.FlowReturn.OK

    # ----- to them -----
    def sends(self, sink):
        packet = sink.emit("pull-sample").get_buffer()
        if self.peer is not None:
            try:
                self.sock.sendto(packet.extract_dup(0, packet.get_size()), self.peer)
            except OSError:
                pass
        return Gst.FlowReturn.OK

    def stop(self):
        GLib.source_remove(self.watch)
        self.pipe.set_state(Gst.State.NULL)
        self.pipe = self.wire = self.voices = None
        self.sock.close()


class Server:
    def __init__(self):
        self.home = address()
        self.places = {}
        self.lose = lambda _who, _packet: False
        self.muted = set()              # whose sound is not handed on

    def join(self, who, payload):
        self.leave(who)
        place = self.places[who] = Place(self, who, json.loads(payload))
        return place.answer()

    def leave(self, who):
        place = self.places.pop(who, None)
        if place is not None:
            place.stop()

    def hand_on(self, place, data):
        if place.who not in self.muted:
            for other in list(self.places.values()):
                if other is not place and other.peer is not None:
                    other.voices.emit("push-buffer", Gst.Buffer.new_wrapped(data))

    def stop(self):
        for who in list(self.places):
            self.leave(who)
