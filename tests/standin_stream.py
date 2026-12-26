# SPDX-License-Identifier: GPL-3.0-or-later
"""A stand-in for Telegram's stream server, for voice chats to which many
listen: a second of sound after the other, each in a file (streamparts.py).

    studio = Studio()
    studio.voices[1234] = 440               # this SSRC speaks from now on, as a tone
    studio.request(query, answer)           # as TDLib does it

A part is there when its second is over. With film=True somebody sends with
another program: a picture, and the first tone in studio.voices.
"""

import base64
import math
import struct
import time
from array import array

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst  # noqa: E402

RATE = 48000
KEPT = 30000            # so many milliseconds a part can be fetched
AAC = 1024              # samples in a packet


def ogg_sum(data):
    """The checksum of a page."""
    out = 0
    for byte in data:
        out ^= byte << 24
        for _i in range(8):
            out = (out << 1 ^ 0x04C11DB7 if out >> 31 else out << 1) & 0xFFFFFFFF
    return out


def ogg_page(packets, number, granule=0, flags=0):
    sizes = b"".join(b"\xff" * (len(p) // 255) + bytes([len(p) % 255]) for p in packets)
    head = struct.pack("<4sBBqIII", b"OggS", 0, flags, granule, 7, number, 0) + bytes([len(sizes)]) + sizes
    page = head + b"".join(packets)
    return page[:22] + struct.pack("<I", ogg_sum(page)) + page[26:]


def ogg(head, tags, packets, samples=960):
    """An Ogg file with Opus."""
    out, some, done = [ogg_page([head], 0, flags=2), ogg_page([tags], 1)], [], 0
    for i, packet in enumerate(packets):
        some.append(packet)
        done += samples
        if len(some) == 20 or i == len(packets) - 1:
            out.append(ogg_page(some, len(out), done, 4 if i == len(packets) - 1 else 0))
            some = []
    return b"".join(out)


def opus_head(channels):
    return b"OpusHead" + bytes([1, channels]) + struct.pack("<HIh", 312, RATE, 0) + bytes(
        [255, channels, 0]) + bytes(range(channels))


def opus_tags(**named):
    out = b"OpusTags" + struct.pack("<I", 7) + b"standin" + struct.pack("<I", len(named))
    for name, words in named.items():
        words = ("%s=%s" % (name, words)).encode()
        out += struct.pack("<I", len(words)) + words
    return out


def tg_meta(channels, owners):
    """owners: (hundredth of a second, channel, ssrc)"""
    numbers = [channels, len(owners)] + [n - (1 << 32) if n >> 31 else n for one in owners for n in one]
    return base64.b64encode(struct.pack("<%di" % len(numbers), *numbers)).decode()


def telegram_words(words):
    begin = bytes([len(words)]) if len(words) < 254 else b"\xfe" + len(words).to_bytes(3, "little")
    return begin + words + bytes(-len(begin + words) % 4)


def tone(hertz, volume=0.2):
    """A second of it. As it has whole waves, one follows the other without
    a click."""
    step = 2 * math.pi * hertz / RATE
    return array("h", [round(32767 * volume * math.sin(step * i)) for i in range(RATE)])


class Line:
    """Sound goes in, packets come out; one encoder for all parts."""

    def __init__(self, sound, encoder):
        self.pipe = Gst.parse_launch('appsrc name=in format=time caps="%s" ! %s ! appsink name=out sync=false' % (
            sound, encoder))
        self.pipe.set_state(Gst.State.PLAYING)
        self.seconds, self.caps = 0, None

    def second(self, sound):
        buffer = Gst.Buffer.new_wrapped(sound.tobytes())
        buffer.pts, buffer.duration = self.seconds * Gst.SECOND, Gst.SECOND
        self.seconds += 1
        self.pipe.get_by_name("in").emit("push-buffer", buffer)
        out = []
        while True:
            got = self.pipe.get_by_name("out").emit("try-pull-sample", (200 if not out else 60) * Gst.MSECOND)
            if got is None:
                return out
            self.caps = got.get_caps()
            out.append(got.get_buffer().extract_dup(0, got.get_buffer().get_size()))

    def stop(self):
        self.pipe.set_state(Gst.State.NULL)


class Studio:
    def __init__(self, film=False, channels=8):
        self.film, self.channels = film, channels
        self.voices = {}                    # SSRC: tone, from the next part on
        self.more = lambda part: {}         # what else is in the comments of a part, or the whole TG_META
        self.turns = False                  # everybody gets another channel each second
        self.nobodys = 0                    # a tone on a channel that is nobody's
        self.parts, self.tones, self.asked = {}, {}, []
        self.wrong = lambda part: ""        # an error in place of a part
        self.away = False                   # no answer at all
        self.sends = True
        self.delay = 15
        self.waves = Line(
            "audio/x-raw,format=S16LE,layout=interleaved,rate=48000,channels=%d%s" % (
                2 if film else channels, ",channel-mask=(bitmask)%s" % (
                    "0x3" if film else "0x0") if film or channels > 2 else ""),
            "fdkaacenc bitrate=96000 ! audio/mpeg,stream-format=raw" if film else
            "opusenc frame-size=20 bitrate=%d" % (48000 * channels))

    def stop(self):
        self.waves.stop()

    @staticmethod
    def now():
        return int(time.time() * 1000)

    # ----- the parts -----
    def tone(self, hertz):
        if hertz not in self.tones:
            self.tones[hertz] = tone(hertz)
        return self.tones[hertz]

    def part(self, when):
        if when not in self.parts:
            self.parts[when] = (self.film_part if self.film else self.voices_part)(when)
        return self.parts[when]

    def voices_part(self, when):
        sound, owners = array("h", bytes(2 * RATE * self.channels)), []
        for i, (ssrc, hertz) in enumerate(self.voices.items()):
            channel = (i + (when // 1000 if self.turns else 0)) % self.channels
            sound[channel::self.channels] = self.tone(hertz)
            owners.append((0, channel, ssrc))
        if self.nobodys:
            sound[self.channels - 1::self.channels] = self.tone(self.nobodys)
        comments = dict({"TG_META": tg_meta(self.channels, owners), "ACTIVE_MASK": "0", "ENDPOINTS": ""},
                        **self.more(when))
        return ogg(opus_head(self.channels), opus_tags(**comments), self.waves.second(sound))

    def film_part(self, _when):
        sound = array("h", bytes(4 * RATE))
        for hertz in list(self.voices.values())[:1]:
            sound[::2] = sound[1::2] = self.tone(hertz)
        packets, into = self.waves.second(sound), Gio.MemoryOutputStream.new_resizable()
        pipe = Gst.parse_launch(
            "qtmux name=film ! giostreamsink name=out  appsrc name=in format=time ! queue ! film. "
            "videotestsrc num-buffers=10 ! video/x-raw,width=64,height=48,framerate=10/1 ! jpegenc ! queue ! film.")
        pipe.get_by_name("out").set_property("stream", into)
        source = pipe.get_by_name("in")
        source.set_property("caps", self.waves.caps)
        pipe.set_state(Gst.State.PLAYING)
        for i, packet in enumerate(packets):
            buffer = Gst.Buffer.new_wrapped(packet)
            buffer.pts = i * AAC * Gst.SECOND // RATE
            buffer.duration = (i + 1) * AAC * Gst.SECOND // RATE - buffer.pts
            source.emit("push-buffer", buffer)
        source.emit("end-of-stream")
        end = pipe.get_bus().timed_pop_filtered(5 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        assert end is not None and end.type == Gst.MessageType.EOS, end and end.parse_error()
        pipe.set_state(Gst.State.NULL)
        if not into.is_closed():
            into.close()
        return struct.pack("<I", 0xA12E810D) + telegram_words(b"mp4") + struct.pack("<iii", 1, 1, 0) + telegram_words(
            b"unified") + struct.pack("<ii", 0, 0) + into.steal_as_bytes().get_data()

    # ----- TDLib's part -----
    def request(self, query, answer):
        self.asked.append(query)
        if not self.away:
            GLib.timeout_add(self.delay, lambda: answer(self.reply(query)) and False)

    def reply(self, query):
        kind, now = query["@type"], self.now()
        if kind == "getOption":
            return {"@type": "optionValueInteger", "value": str(now // 1000)}
        if kind == "getGroupCallStreams":
            return {"@type": "groupCallStreams", "streams": [
                {"@type": "groupCallStream", "channel_id": 1, "scale": 0, "time_offset": now}] if self.sends else []}
        when = query["time_offset"]
        words = self.wrong(when) or ("TIME_TOO_BIG" if when + 1000 > now else "TIME_TOO_SMALL" if when < now - KEPT
                                     else "TIME_INVALID" if when % 1000 or query["scale"] else "")
        if words:
            return {"@type": "error", "code": 400, "message": words}
        return {"@type": "data", "data": base64.b64encode(self.part(when)).decode()}
