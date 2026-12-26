# SPDX-License-Identifier: GPL-3.0-or-later
"""How the program and Telegram's sound server agree on a voice chat.

We say in JSON where our end of the encryption is and which number our sound
has (joinVideoChat takes these words along), and the server answers in the
same way: where it is, and with which certificate. GStreamer's webrtcbin
wants to know that as a session description, which callsetup.py makes.

This is what Telegram's own library does for groups (GroupInstance*Impl.cpp).
"""

import json

from . import callsetup

# Beside the sound, each packet says how loud it is; and the number that has.
AUDIO_LEVEL, AUDIO_LEVEL_ID = "urn:ietf:params:rtp-hdrext:ssrc-audio-level", 1


def signed(ssrc):
    """The number of a sound, as Telegram writes it: with a sign."""
    return ssrc - (1 << 32) if ssrc >> 31 else ssrc


def unsigned(ssrc):
    """And as GStreamer has it."""
    return ssrc & 0xFFFFFFFF


def payload(parts, ssrc):
    """What we say of ourselves."""
    return json.dumps({
        "ufrag": parts.ufrag, "pwd": parts.pwd, "ssrc": signed(ssrc),
        "fingerprints": [{"hash": parts.digest, "setup": "passive", "fingerprint": parts.fingerprint}]},
        separators=(",", ":"))


class Answer:
    """What the server says. stream: it sends no single voices, but one
    stream with all of them, in parts of a second (for very many listeners,
    or when a program like OBS sends)."""

    def __init__(self, words):
        told = callsetup.unpack(words.encode(), named=False) or {}
        way = told.get("transport")
        way = way if isinstance(way, dict) else {}
        self.stream, self.rtmp = told.get("stream") is True, told.get("rtmp") is True
        self.parts = callsetup.Parts.told(way)
        self.candidates = [line for line in map(self.line, callsetup.listed(way, "candidates")[:50])
                           if callsetup.Candidate(line).good]

    @property
    def good(self):
        return self.stream or bool(self.parts.good and self.candidates)

    @staticmethod
    def line(c):
        """An address of the server's, as it stands in a description."""
        words = ["candidate:" + str(c.get("foundation")), str(c.get("component")), str(c.get("protocol")).lower(),
                 str(c.get("priority")), str(c.get("ip")), str(c.get("port")), "typ", str(c.get("type"))]
        if c.get("rel-addr") and c.get("rel-port"):
            words += ["raddr", str(c["rel-addr"]), "rport", str(c["rel-port"])]
        if c.get("tcptype"):
            words += ["tcptype", str(c["tcptype"])]
        return " ".join(words) if not any(" " in w for w in words) else ""
