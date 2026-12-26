# SPDX-License-Identifier: GPL-3.0-or-later
"""How two programs agree on a call, before any sound goes between them.

Telegram's programs send each other short JSON messages through Telegram,
each sealed with the call's key (callkeys.py):

  InitialSetup       where the encryption begins: name and password for
                     finding each other, and the fingerprint of the
                     certificate that the sound is encrypted with
  NegotiateChannels  "this is the sound I send": its number (SSRC) and how
                     it is packed. The other side answers with the same
                     exchangeId, and says its own in the same way.
  Candidates         addresses where the sender can be reached
  MediaState         muted, battery low; it comes over the data channel

This is what the versions 8.0.0 and 9.0.0 of Telegram's own call library do.
GStreamer's webrtcbin wants to know the same things as a session description
(SDP). Here is the way from one to the other, without any sound: that is in
callengine.py.
"""

import gzip
import hashlib
import json
import random
import ssl
import zlib

# The versions of Telegram's call library that talk like this.
VERSIONS = ["8.0.0", "9.0.0"]
# The number Opus has in every program of Telegram.
OPUS = 111
# A message is never this long; so many bytes are not unpacked.
LONGEST = 1 << 20

# The fingerprints that can't be made to fit another certificate.
DIGESTS = {"sha-256": hashlib.sha256, "sha-384": hashlib.sha384, "sha-512": hashlib.sha512}


def pack(message):
    return json.dumps(message, separators=(",", ":")).encode()


def unpack(data, named=True):
    """The message in it, or None. named: it has to say what it is."""
    try:
        if data[:2] == b"\x1f\x8b":
            unzip = zlib.decompressobj(16 + zlib.MAX_WBITS)
            data = unzip.decompress(data, LONGEST)
        if len(data) >= LONGEST:
            return None
        message = json.loads(data)
    except (ValueError, zlib.error, EOFError, gzip.BadGzipFile, RecursionError):
        return None
    return message if isinstance(message, dict) and (not named or isinstance(message.get("@type"), str)) else None


def number(value, most=0xFFFFFFFF):
    """A number that may be written as a word; 0 for what is none."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        return 0
    return value if 0 < value <= most else 0


def listed(message, name):
    """The objects in a list of a message; none, when it is no list."""
    some = message.get(name)
    return [x for x in some if isinstance(x, dict)] if isinstance(some, list) else []


def opus_of(content):
    """How Opus is numbered in one thing that is sent; None without it."""
    for kind in listed(content, "payloadTypes"):
        if str(kind.get("name")).lower() == "opus":
            return number(kind.get("id"), 127) or None
    return None


def safe(words, letters):
    """Words that go into a session description: one line, and nothing in
    it that could begin another."""
    words = str(words or "")
    return words if words and len(words) <= 256 and all(c.isalnum() or c in letters for c in words) else ""


class Parts:
    """What one side says about itself in InitialSetup."""

    def __init__(self, ufrag, pwd, digest, fingerprint, setup):
        self.ufrag, self.pwd = safe(ufrag, "+/"), safe(pwd, "+/")
        self.digest, self.fingerprint = safe(digest, "-").lower(), safe(fingerprint, ":").upper()
        self.setup = setup if setup in ("active", "passive", "actpass") else "actpass"

    @property
    def good(self):
        return bool(self.ufrag and self.pwd and self.digest and self.fingerprint)

    def fits(self, certificate):
        """Whether this certificate, as text, is the one they told of."""
        try:
            made = DIGESTS[self.digest](ssl.PEM_cert_to_DER_cert(certificate or "")).hexdigest()
        except (KeyError, ValueError):
            return False
        return made.upper() == self.fingerprint.replace(":", "")

    @classmethod
    def told(cls, message):
        """From the other side's InitialSetup."""
        prints = listed(message, "fingerprints")
        f = next((f for f in prints if str(f.get("hash")).lower() == "sha-256"), prints[0] if prints else {})
        return cls(message.get("ufrag"), message.get("pwd"), f.get("hash"), f.get("fingerprint"), f.get("setup"))

    @classmethod
    def ours(cls, sdp, setup):
        """From the description that webrtcbin made of our side."""
        found = {}
        for line in sdp.splitlines():
            if line.startswith("a="):
                name, _, value = line[2:].partition(":")
                found.setdefault(name, value.strip())
        digest, _, fingerprint = found.get("fingerprint", "").partition(" ")
        return cls(found.get("ice-ufrag"), found.get("ice-pwd"), digest, fingerprint, setup)

    def message(self):
        return {"@type": "InitialSetup", "ufrag": self.ufrag, "pwd": self.pwd, "renomination": False,
                "fingerprints": [{"hash": self.digest, "setup": self.setup, "fingerprint": self.fingerprint}]}


def sections(sdp):
    """The parts of a session description, as (kind, mid), in their order."""
    out = []
    for line in sdp.splitlines():
        if line.startswith("m="):
            out.append([line[2:].split(" ", 1)[0], ""])
        elif line.startswith("a=mid:") and out:
            out[-1][1] = line[6:].strip()
    return [tuple(s) for s in out]


def description(parts, places, ssrc=0, opus=OPUS, setup=None, turn=1, lite=False):
    """The other side, as a session description for webrtcbin. places: the
    parts of ours, (kind, mid). lite: it is a server, which waits to be
    found."""
    head = ["v=0", "o=- 1 %d IN IP4 127.0.0.1" % turn, "s=-", "t=0 0",
            "a=group:BUNDLE " + " ".join(mid for _kind, mid in places)] + ["a=ice-lite"] * lite
    for kind, mid in places:
        if kind == "audio":
            head += ["m=audio 9 UDP/TLS/RTP/SAVPF %d" % opus, "c=IN IP4 0.0.0.0", "a=rtcp-mux", "a=rtcp-rsize",
                     "a=sendrecv", "a=rtpmap:%d OPUS/48000/2" % opus, "a=fmtp:%d minptime=10;useinbandfec=1" % opus]
            if ssrc:
                head += ["a=ssrc:%d cname:telegram" % ssrc, "a=ssrc:%d msid:telegram sound" % ssrc]
        else:
            head += ["m=application 9 UDP/DTLS/SCTP webrtc-datachannel", "c=IN IP4 0.0.0.0", "a=sctp-port:5000",
                     "a=max-message-size:262144"]
        head += ["a=mid:" + mid, "a=ice-ufrag:" + parts.ufrag, "a=ice-pwd:" + parts.pwd, "a=ice-options:trickle",
                 "a=fingerprint:%s %s" % (parts.digest, parts.fingerprint), "a=setup:" + (setup or parts.setup)]
    return "\r\n".join(head) + "\r\n"


class Agreement:
    """Which sound goes each way. Each side says what it sends, and the
    other one answers. When both say it at the same moment, the one who
    calls goes first, as in Telegram's own programs."""

    def __init__(self, outgoing, send, ssrc=0):
        self.outgoing, self.send = outgoing, send
        self.ssrc = ssrc or random.randrange(1 << 16, 1 << 31)
        self.asked = 0          # the exchange of ours that waits for its answer
        self.agreed = False     # the other side knows what we send
        self.theirs = 0         # the number of the sound that they send
        self.their_opus = OPUS
        self.our_opus = OPUS

    def content(self, ssrc, opus, extensions=()):
        return {"type": "audio", "ssrc": str(ssrc),
                "payloadTypes": [{"id": opus, "name": "opus", "clockrate": 48000, "channels": 2,
                                  "parameters": {"minptime": "10", "useinbandfec": "1"}}],
                "rtpExtensions": list(extensions)}

    def ask(self):
        """Says what we send, unless that is said or agreed already."""
        if self.agreed or self.asked:
            return
        self.asked = random.randrange(1, 1 << 32)
        self.send({"@type": "NegotiateChannels", "exchangeId": str(self.asked),
                   "contents": [self.content(self.ssrc, OPUS)]})

    def take(self, message):
        """Their NegotiateChannels. True when their sound is new to us."""
        exchange = number(message.get("exchangeId"))
        contents = listed(message, "contents")
        if exchange and exchange == self.asked:
            self.asked = 0
            for c in contents:
                if number(c.get("ssrc")) == self.ssrc:
                    self.agreed = True
                    self.our_opus = opus_of(c) or OPUS
            return False
        if self.asked:
            if self.outgoing:
                return False        # ours goes first; theirs comes again
            self.asked = 0
        new, answer = False, []
        for c in contents:
            ssrc, opus = number(c.get("ssrc")), opus_of(c)
            if c.get("type") != "audio" or not ssrc or not opus:
                continue            # no video here
            new = new or (ssrc, opus) != (self.theirs, self.their_opus)
            self.theirs, self.their_opus = ssrc, opus
            answer.append(self.content(ssrc, opus))
            break
        self.send({"@type": "NegotiateChannels", "exchangeId": str(message.get("exchangeId")), "contents": answer})
        self.ask()
        return new


def candidates(lines):
    return {"@type": "Candidates",
            "candidates": [{"sdpString": line, "sdpMid": "0", "sdpMLineIndex": 0} for line in lines]}


class Candidate:
    """One address, as it stands in a line."""

    def __init__(self, line):
        self.line = str(line or "").strip()
        if self.line.startswith("a="):
            self.line = self.line[2:]
        words = self.line.split()
        self.good = (len(words) >= 8 and words[0].startswith("candidate:") and words[6] == "typ"
                     and len(self.line) < 1000 and self.line.isprintable())
        self.protocol = words[2].lower() if self.good else ""
        self.priority = number(words[3], (1 << 31) - 1) if self.good else 0
        self.host = words[4] if self.good else ""
        self.port = number(words[5], 65535) if self.good else 0
        self.kind = words[7] if self.good else ""

    def at(self, host, port):
        """The same, as if it were here."""
        return "candidate:%d 1 udp %d %s %d typ %s raddr 0.0.0.0 rport 0" % (
            port, self.priority or 1, host, port, self.kind)

    @staticmethod
    def relay(host, port, tcp):
        """A line for a place at a relay. It comes last of all ways, and by
        TCP after those by UDP."""
        priority = ((1 if tcp else 2) << 24) + (random.randrange(1 << 15) << 8) + 255
        return "candidate:%d 1 udp %d %s %d typ relay raddr 0.0.0.0 rport 0" % (
            random.randrange(1 << 31), priority, host, port)


def told_candidates(message):
    """The addresses in their message, each once, the good ones."""
    out = []
    for c in listed(message, "candidates")[:100]:
        c = Candidate(c.get("sdpString"))
        if c.good and c.port and c.line not in [o.line for o in out]:
            out.append(c)
    return out


def expected(packet, own):
    """Whether a packet, of which these are the first bytes, is one that we
    agreed on: sound in Opus, but not our own that comes back. Whatever is
    no sound or picture at all is judged elsewhere."""
    if len(packet) < 12 or not 128 <= packet[0] < 192 or 192 <= packet[1] < 224:
        return True             # (RFC 7983, and 5761 for the second byte)
    return packet[1] & 0x7F == OPUS and int.from_bytes(packet[8:12], "big") != own


def media_state(muted):
    return {"@type": "MediaState", "muted": bool(muted), "lowBattery": False, "videoState": "inactive",
            "videoRotation": 0, "screencastState": "inactive"}
