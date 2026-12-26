# SPDX-License-Identifier: GPL-3.0-or-later
"""A live stream: the sound of a voice chat to which many listen.

Telegram's server does not hand on each voice by itself then, but files with
a second of sound (streamparts.py). They are fetched through Telegram, one
after the other, and heard about three seconds after it was said. You can
only listen here: there is no microphone.

    stream = Stream(request, number, changed)
    stream.start()

request(query, answer) asks Telegram for something, number is the one of the
group call. film: somebody sends with another program, like OBS, mostly with
a picture; only its sound is played. The rest is as with a Room
(voiceengine.py). changed() can say one thing more:
    "sends", True or False: whether there is anything to hear in a film

This is what Telegram's own library does (StreamingMediaContext.cpp).
"""

import base64
import time
from array import array

from gi.repository import Gio, GLib

from . import streamparts
from .callaudio import SOUND, Gst, log
from .voiceengine import Voice, Voices

PART = 1000             # milliseconds, as Telegram counts the time
BEHIND = 2000           # so much before the present it begins ...
AHEAD = 2000            # ... and when no more than this is there or asked for, the next part is
HOLD = 3                # so many parts are there before anything is heard, and again when it ran dry
SOON, OFF = 200, 200    # so soon after that the first is heard; and so much too early or late can a part be
EARLY, BUSY = 0.1, 1.0  # seconds until a part is asked for again: it is not there yet; Telegram has too much to do
STUCK = 5.0             # so many seconds without a new part, and it begins anew from the present
SILENT, PATIENCE = 8, 30        # so many without any answer: something is wrong; and so many, and it is lost
NO_USE = 5              # so many parts one after the other that can't be played, and that is said
IDLE = 10               # so many parts without a word from somebody, and they are taken apart
PIECE = 10 * streamparts.TURN   # so many samples go to the speaker at once
TICK = 100              # milliseconds between two looks at all of that
# Where sound that we have goes into the pipeline. (It must not be a "live"
# one: that says it has nothing in store, and then the mixer waits for ever for
# somebody who says nothing, and nobody is heard any more.)
SOURCE = "appsrc name=source format=time max-bytes=0"
# Telegram does not know us there (any more).
OUT = ("GROUPCALL_JOIN_MISSING", "GROUPCALL_FORBIDDEN", "GROUPCALL_INVALID")


def next_of(pipe, seconds):
    """What comes out of a pipeline next. None: it was the end, there is
    something wrong, or it took too long."""
    out, bus, end = pipe.get_by_name("out"), pipe.get_bus(), time.monotonic() + seconds
    while not out.get_property("eos") and time.monotonic() < end:
        got = out.emit("try-pull-sample", 20 * Gst.MSECOND)
        if got is not None:
            return got
        if bus.pop_filtered(Gst.MessageType.ERROR) is not None:
            break
    return None


class Decoder:
    """Opus goes in, and the sound comes out at once. There is one for all
    parts, as long as they are of one kind: each packet builds on the one
    before."""

    WAIT = 0.5              # seconds, when it does not work

    def __init__(self, kind):
        self.kind = kind
        channels, family, streams, coupled, mapping = kind
        caps = "audio/x-opus,rate=48000,channels=%d,channel-mapping-family=%d" % (channels, family)
        if family:
            caps += ",stream-count=%d,coupled-count=%d,channel-mapping=(int)<%s>" % (
                streams, coupled, ",".join(map(str, mapping)))
        self.pipe = Gst.parse_launch('appsrc name=in format=time caps="%s" ! opusdec max-errors=0 ! '
                                     'audio/x-raw,format=S16LE,layout=interleaved,rate=48000,channels=%d ! '
                                     'appsink name=out sync=false' % (caps, channels))
        self.pipe.set_state(Gst.State.PLAYING)

    def decode(self, packets):
        into, sound = self.pipe.get_by_name("in"), array("h")
        for packet in packets:
            into.emit("push-buffer", Gst.Buffer.new_wrapped(packet))
        for _packet in packets:
            got = next_of(self.pipe, self.WAIT)
            if got is None:
                raise streamparts.BadPart("a packet that can't be decoded")
            sound.frombytes(got.get_buffer().extract_dup(0, got.get_buffer().get_size()))
        return sound

    def stop(self):
        self.pipe.set_state(Gst.State.NULL)


def frames(film, wait=1.0):
    """The sound of an MP4 file as it is packed in there: its kind (caps),
    and [(bytes, nanoseconds)]."""
    pipe = Gst.parse_launch("giostreamsrc name=in ! qtdemux name=film film.audio_0 ! appsink name=out sync=false")
    pipe.get_by_name("in").set_property("stream", Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(film)))
    pipe.set_state(Gst.State.PLAYING)
    kind, found, got = None, [], next_of(pipe, wait)
    while got is not None:
        kind, one = got.get_caps(), got.get_buffer()
        found.append((one.extract_dup(0, one.get_size()), one.duration))
        got = next_of(pipe, wait)
    pipe.set_state(Gst.State.NULL)
    if not found:
        raise streamparts.BadPart("a film without a sound")
    return kind, found


def decoder(kind):
    """What decodes such a sound, in GStreamer's words, or ""."""
    all_of_them = Gst.ElementFactory.list_get_elements(
        Gst.ELEMENT_FACTORY_TYPE_DECODER | Gst.ELEMENT_FACTORY_TYPE_MEDIA_AUDIO, Gst.Rank.MARGINAL)
    good = Gst.ElementFactory.list_filter(all_of_them, kind, Gst.PadDirection.SINK, False)
    return good[0].get_name() if good else ""


class Heard(Voice):
    """One whose sound we hand on ourselves."""

    until = 0               # the pipeline's time at which what we have of it ends
    idle = 0                # so many parts there was nothing of it

    def push(self, data, begin, length):
        piece = Gst.Buffer.new_wrapped(data)
        piece.pts, piece.duration = begin, length
        if abs(begin - self.until) > Gst.MSECOND:
            piece.set_flags(Gst.BufferFlags.DISCONT)        # the mixer has to know that something is missing
        self.source.emit("push-buffer", piece)
        self.until = begin + length


class Stream(Voices):
    # Nobody waits for an answer here: better too much in store than too little.
    STORE, AHEAD = 200, 300

    def __init__(self, request, number, changed, speaker="", film=False):
        super().__init__(changed, speaker)
        self.request, self.number, self.film = request, number, film
        self.round = 0                  # what was asked for in an earlier one does not count any more
        self.next = None                # the time of the part to ask for next, or that is not known
        self.time_at = 0.0              # then it is asked for
        self.parts = {}                 # time of a part that is not heard yet: its bytes, or None
        self.again = {}                 # ... that was not there: when to ask for it again
        self.holds = True               # it waits until there are some parts
        self.end = 0                    # the pipeline's time at which there is no more sound
        self.first = 0, 0               # one of its times, and which one that is for Telegram
        self.reached = self.got = 0.0   # when Telegram answered last, and when there was a part
        self.tries = 0                  # so many times it began anew since then
        self.bad = 0                    # so many parts one after the other could not be played
        self.sends = None if film else True     # whether there is anything to hear; that is not known yet
        self.decoder = None
        self.sound = None               # the Heard of a film
        self.given = self.AHEAD
        self.cant = False               # it can't be decoded here, and that was said

    def start(self):
        self.set_up()
        self.clock = GLib.timeout_add(TICK, self.tick)
        self.pipe.set_state(Gst.State.PLAYING)
        self.reached = self.got = time.monotonic()
        self.now("connected")
        self.tick()

    def stop(self):
        super().stop()
        self.close_decoder()
        self.sound, self.parts = None, {}

    def close_decoder(self):
        if self.decoder is not None:
            self.decoder.stop()
            self.decoder = None

    def mute(self, _on):
        """There is no microphone here."""

    def forget(self, ssrc):
        """What they said last is still to be heard. Their part goes by
        itself, when nothing comes any more."""

    # ----- fetching -----
    def tick(self):
        super().tick()
        now = time.monotonic()
        if now - self.reached > PATIENCE:
            self.now("lost")
        elif now - self.reached > SILENT and not self.ahead():
            self.now("trouble")
        elif now - self.got > STUCK and self.next is not None:
            self.begin()
        if not self.stopped:
            self.fetch()
            self.feed()
        return True

    def ahead(self):
        """So many milliseconds of sound are there."""
        return max(0, self.end - self.pipe.get_current_running_time()) // Gst.MSECOND if self.end else 0

    def begin(self):
        """Anew, from the present on; when that does not help, later and
        later."""
        self.round += 1
        self.tries += 1
        self.next, self.parts, self.again, self.holds = None, {}, {}, True
        self.got = time.monotonic()
        self.time_at = self.got + min(BUSY * self.tries, STUCK)

    def ask(self, query, then):
        now_is = self.round

        def answer(told):
            if self.stopped or now_is != self.round:
                return
            error = told.get("message") or "error" if told.get("@type") == "error" else ""
            if any(words in error for words in OUT):
                self.now("lost")
                return
            # (The time is what TDLib knows by itself, also without a network.)
            if query["@type"] != "getOption" and (not error or "TIME_" in error):
                self.reached = time.monotonic()
                self.now("connected")
            then(told, error)
        self.request(query, answer)

    def fetch(self):
        """Asks for what will be missing."""
        now = time.monotonic()
        if self.next is None and now >= self.time_at:
            self.time_at = now + STUCK
            self.ask({"@type": "getGroupCallStreams", "group_call_id": self.number} if self.film else
                     {"@type": "getOption", "name": "unix_time"}, self.told_time)
        for part in [part for part, at in self.again.items() if now >= at]:
            del self.again[part]
            self.ask_for(part)
        while self.next is not None and PART * len(self.parts) + (0 if self.holds else self.ahead()) <= AHEAD:
            part, self.next = self.next, self.next + PART
            self.parts[part] = None
            self.ask_for(part)

    def told_time(self, told, error):
        """Where the stream is at this moment."""
        if self.next is not None:
            return                      # it took so long that we asked twice
        if self.film:
            present = ((told.get("streams") or [{}])[0]).get("time_offset") or 0
        else:
            present = int(told.get("value") or 0) * 1000
        if present > 0:
            self.next = present // PART * PART - BEHIND
            self.got = time.monotonic()
        else:
            self.time_at = time.monotonic() + BUSY
        if not error and self.sends != (present > 0):
            self.sends = present > 0
            self.changed("sends", self.sends)

    def ask_for(self, part):
        which = {"channel_id": 1, "video_quality": {"@type": "groupCallVideoQualityFull"}} if self.film else {
            "channel_id": 0}
        self.ask(dict({"@type": "getGroupCallStreamSegment", "group_call_id": self.number, "time_offset": part,
                       "scale": 0}, **which), lambda told, error: self.came(part, told, error))

    def came(self, part, told, error):
        now = time.monotonic()
        if not error:
            self.got, self.tries = now, 0
            self.parts[part] = base64.b64decode(told.get("data") or "")
        elif "TIME_TOO_BIG" in error or told.get("code") in (420, 429):
            self.again[part] = now + (EARLY if "TIME_TOO_BIG" in error else BUSY)
        else:
            log("a part of the stream:", error)
            self.begin()

    # ----- to the speaker -----
    def feed(self):
        """The parts that are there, in their order."""
        now = self.pipe.get_current_running_time()
        if now == Gst.CLOCK_TIME_NONE:
            return                      # the speaker is not open yet
        if not self.holds and self.end <= now:
            self.holds = True           # it ran dry
        if self.holds:
            first = list(self.parts.items())[:HOLD]
            if len(first) < HOLD or any(data is None for _part, data in first):
                return
            self.holds = False
            self.end = max(self.end, now + SOON * Gst.MSECOND)
            self.first = self.end, first[0][0]
        while self.parts and next(iter(self.parts.values())) is not None and not self.stopped:
            part = next(iter(self.parts))
            self.hear(part, self.parts.pop(part))

    def hear(self, part, data):
        """One of them follows what is there already. When the parts were
        longer or shorter than a second, that adds up; then it is set right."""
        begin = self.first[0] + (part - self.first[1]) * Gst.MSECOND
        if abs(begin - self.end) <= OFF * Gst.MSECOND:
            begin = self.end
        try:
            end = (self.hear_film if self.film else self.hear_voices)(data, begin)
            self.bad = 0
        except streamparts.BadPart as e:
            log("a part of the stream:", e)
            self.close_decoder()
            end = begin + PART * Gst.MSECOND
            self.bad += 1
            if self.bad == NO_USE:
                self.changed("sound", "There is no sound in this stream that this computer can play.")
        self.end = max(self.end, end)

    def hear_voices(self, data, begin):
        """Everybody who is in there gets their own way to the speaker."""
        part = streamparts.Voices(data)
        if self.decoder is None or self.decoder.kind != part.kind():
            self.close_decoder()
            self.decoder = Decoder(part.kind())
        sound, channels = self.decoder.decode(part.packets), part.channels
        count = len(sound) // channels
        turns = part.turns(-(-count // streamparts.TURN))
        for ssrc in turns:
            if ssrc in self.gone:
                self.voices[ssrc] = self.gone.pop(ssrc)
            elif ssrc not in self.voices:
                self.welcome(ssrc)
        for ssrc, voice in list(self.voices.items()):
            mine = array("h", bytes(2 * count))
            for first, last, channel in turns.get(ssrc, ()):
                a, b = first * streamparts.TURN, min(last * streamparts.TURN, count)
                mine[a:b] = sound[a * channels + channel:b * channels:channels]
            for at in range(0, count, PIECE):
                piece, when = mine[at:at + PIECE], begin + at * Gst.SECOND // streamparts.RATE
                if when >= self.end:
                    voice.push(piece.tobytes(), when, len(piece) * Gst.SECOND // streamparts.RATE)
            voice.idle = 0 if ssrc in turns else voice.idle + 1
            if voice.idle > IDLE:
                self.gone[ssrc] = self.voices.pop(ssrc)
        return begin + count * Gst.SECOND // streamparts.RATE

    def welcome(self, ssrc):
        chain = self.play(SOURCE + ' caps="%s"' % (SOUND % 1), "audioconvert",
                          'capsfilter caps="%s"' % (SOUND % self.CHANNELS), *self.loudness(ssrc))
        chain.sync_state_with_parent()
        self.comes(ssrc, Heard(chain.get_by_name("source"), chain))

    def hear_film(self, data, begin):
        kind, found = frames(streamparts.film(data))
        if self.sound is None:
            name = decoder(kind)
            if not name:
                if not self.cant:
                    self.cant = True
                    self.changed("sound", "Nothing on this computer can play the sound of this stream. It needs one more "
                                          "part of GStreamer, the one that is called libav.")
                return begin + PART * Gst.MSECOND
            chain = self.play(SOURCE, name, "audioconvert", "audioresample",
                              'capsfilter caps="%s"' % (SOUND % self.CHANNELS))
            self.sound = Heard(chain.get_by_name("source"), chain)
        source = self.sound.source
        if source.get_property("caps") is None or not kind.is_equal(source.get_property("caps")):
            source.set_property("caps", kind)
        self.sound.chain.sync_state_with_parent()
        for one, length in found:
            if begin >= self.end:
                self.sound.push(one, begin, length)
            begin += length
        return begin

    def not_right(self, part, bad):
        """A sound of a film that can't be decoded is not the speaker's
        fault. The next part gets a new decoder."""
        if self.sound is None or not part.has_as_ancestor(self.sound.chain):
            super().not_right(part, bad)
        elif bad:
            broken, self.sound = self.sound, None
            self.no_more(broken.chain)
