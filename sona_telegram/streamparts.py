# SPDX-License-Identifier: GPL-3.0-or-later
"""What is in the parts of a live stream.

When many people listen, Telegram's server does not send each voice by itself
any more. It puts a second of sound into a file, and everybody fetches these
files, one after the other (voicestream.py). There are two kinds:

  - Sound: an Ogg file with Opus. Each voice has a channel of its own in it,
    and there are eight at most. A comment in the file, TG_META, says to whom
    (to which SSRC) a channel belongs, and from when on.
  - What somebody sends with another program, like OBS: some words, and then
    an MP4 file with a picture and one sound.

This is what Telegram's own library reads (AudioStreamingPartInternal.cpp and
VideoStreamingPart.cpp).
"""

import base64
import binascii
import struct

RATE = 48000                # samples in a second; Opus always has so many
TURN = RATE // 100          # samples in a hundredth of a second: so exactly it is said who begins when
CHANNELS = 8                # there are never more
PICTURE = 0xA12E810D        # how the words before a picture begin


class BadPart(ValueError):
    """It is not what we know."""


def packets(data):
    """The packets in an Ogg file. What was cut off at its end is left out."""
    out, open_one, stream, at = [], b"", None, data.find(b"OggS")
    while 0 <= at <= len(data) - 27:
        whose, count = data[at + 14:at + 18], data[at + 26]
        sizes = data[at + 27:at + 27 + count]
        at += 27 + count
        if at + sum(sizes) > len(data):
            break
        stream = whose if stream is None else stream
        for size in sizes:
            if whose == stream:
                open_one += data[at:at + size]
                if size < 255:
                    out.append(open_one)
                    open_one = b""
            at += size
        at = data.find(b"OggS", at)
    return out


def comments(packet):
    """The comments in the second packet of an Opus file: {name: words}."""
    if packet[:8] != b"OpusTags":
        raise BadPart("no comments")
    out, at = {}, 8
    try:
        at += 4 + struct.unpack_from("<I", packet, at)[0]       # the program that made it
        count = struct.unpack_from("<I", packet, at)[0]
        at += 4
        for _i in range(min(count, 100)):
            size = struct.unpack_from("<I", packet, at)[0]
            name, _, words = packet[at + 4:at + 4 + size].decode(errors="replace").partition("=")
            out.setdefault(name.upper(), words)
            at += 4 + size
    except struct.error:
        pass                    # those that are there count
    return out


def owners(words, channels):
    """Whose the channels are, as TG_META says it: (turn, channel, ssrc), in
    their order. ssrc 0: nobody's."""
    words = "".join(words.split()).rstrip("=")
    try:
        data = base64.b64decode(words + "=" * (-len(words) % 4))
    except (binascii.Error, ValueError):
        return []
    numbers = struct.unpack("<%di" % (len(data) // 4), data[:len(data) // 4 * 4])
    if len(numbers) < 2 or numbers[1] < 0 or len(numbers) < 2 + 3 * numbers[1]:
        return []
    told = numbers[2:2 + 3 * numbers[1]]
    return [(turn, channel, ssrc & 0xFFFFFFFF) for turn, channel, ssrc in zip(told[::3], told[1::3], told[2::3])
            if turn >= 0 and 0 <= channel < channels]


class Voices:
    """A second of sound, with a channel for each voice."""

    def __init__(self, data):
        got = packets(data)
        if len(got) < 2 or got[0][:8] != b"OpusHead" or len(got[0]) < 19:
            raise BadPart("no Opus")
        head = got[0]
        self.channels, self.family = head[9], head[18]
        if not 1 <= self.channels <= CHANNELS or not self.family and self.channels > 2:
            raise BadPart("%d channels" % self.channels)
        self.streams, self.coupled, self.mapping = 1, self.channels - 1, tuple(range(self.channels))
        if self.family:
            if len(head) < 21 + self.channels:
                raise BadPart("half an Opus header")
            self.streams, self.coupled = head[19], head[20]
            self.mapping = tuple(head[21:21 + self.channels])
        self.packets = got[2:]
        self.owners = owners(comments(got[1]).get("TG_META", ""), self.channels)

    def kind(self):
        """What a decoder has to know. As long as it stays the same, the
        parts are one sound that goes on."""
        return self.channels, self.family, self.streams, self.coupled, self.mapping

    def turns(self, count):
        """Who is heard when, in a sound of so many turns: {ssrc: [(first
        turn, the one after the last, channel)]}. Each part says anew to whom
        the channels belong; one that is nobody's is not heard."""
        told = {}
        for turn, channel, ssrc in self.owners:
            told.setdefault(turn, []).append((channel, ssrc))
        begins = sorted(turn for turn in told if turn < count)
        now, out = {}, {}
        for begin, end in zip(begins, begins[1:] + [count]):
            for channel, ssrc in told[begin]:
                now = {who: which for who, which in now.items() if who != ssrc and which != channel}
                if ssrc:
                    now[ssrc] = channel
            for ssrc, channel in now.items():
                out.setdefault(ssrc, []).append((begin, end, channel))
        return out


def film(data):
    """The MP4 file in a part of a stream with a picture."""
    try:
        if struct.unpack_from("<I", data)[0] != PICTURE:
            raise BadPart("no picture")
        kind, at = _words(data, 4)
        at += 8                 # which pictures there are, and how many
        _name, at = _words(data, at + 4)
        at += 8                 # how it is turned
    except (struct.error, IndexError):
        raise BadPart("half a header") from None
    if kind != b"mp4" or at >= len(data):
        raise BadPart("a file of the kind %r" % kind[:20])
    return data[at:]


def _words(data, at):
    """Words as Telegram packs them, and where they end."""
    size, begin = data[at], 1
    if size == 254:
        size, begin = int.from_bytes(data[at + 1:at + 4], "little"), 4
    end = at + begin + size
    if end > len(data):
        raise BadPart("words without an end")
    return data[at + begin:end], end + -(begin + size) % 4
