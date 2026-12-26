# SPDX-License-Identifier: GPL-3.0-or-later
"""A stand-in for Telegram's stream server, for voice chats to which many
listen: a second of sound after the other, each in a file (stream_files.py).

    studio = Studio()
    studio.voices[1234] = 440               # this SSRC speaks from now on, as a tone
    studio.request(query, answer)           # as TDLib does it

A part is there when its second is over. With film=True somebody sends with
another program: a picture, and the first tone in studio.voices. STANDIN_SAYS
names a WAV file (48000, mono): that is what they say then, all of them, over
and over.
"""

import base64
import math
import os
import time
import wave
from array import array

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst  # noqa: E402

import tl  # noqa: E402
from stream_files import RATE, film_head, ogg, opus_head, opus_tags, tg_meta  # noqa: E402

Gst.init(None)
SCHEMA = tl.read()
KEPT = 30000            # so many milliseconds a part can be fetched
AAC = 1024              # samples in a packet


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
        self.parts, self.tones, self.asked, self.says = {}, {}, [], array("h")
        if os.environ.get("STANDIN_SAYS"):
            with wave.open(os.environ["STANDIN_SAYS"]) as f:
                self.says.frombytes(f.readframes(f.getnframes()))
        self.problems = []                  # requests that TDLib does not know
        self.wrong = lambda part: ""        # an error in place of a part
        self.away = False                   # no network: only what TDLib knows by itself is answered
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
    def tone(self, hertz, when):
        if self.says:
            begin = when // 1000 * RATE % len(self.says)
            return (self.says[begin:] + self.says * (RATE // len(self.says) + 1))[:RATE]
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
            sound[channel::self.channels] = self.tone(hertz, when)
            owners.append((0, channel, ssrc))
        if self.nobodys:
            sound[self.channels - 1::self.channels] = self.tone(self.nobodys, when)
        comments = dict({"TG_META": tg_meta(self.channels, owners), "ACTIVE_MASK": "0", "ENDPOINTS": ""},
                        **self.more(when))
        return ogg(opus_head(self.channels), opus_tags(**comments), self.waves.second(sound))

    def film_part(self, when):
        sound = array("h", bytes(4 * RATE))
        for hertz in list(self.voices.values())[:1]:
            sound[::2] = sound[1::2] = self.tone(hertz, when)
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
        return film_head() + into.steal_as_bytes().get_data()

    # ----- TDLib's part -----
    def request(self, query, answer):
        self.asked.append(query)
        self.problems += SCHEMA.request_problems(query)
        if not self.away or query["@type"] == "getOption":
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
