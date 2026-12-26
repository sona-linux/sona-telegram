# SPDX-License-Identifier: GPL-3.0-or-later
"""The sounds around a call: the ring, the tone while it rings at the other
side, and short ones for connected, ended and busy. They are made here, so
that they are the same on every computer and stop the moment they should.
"""

import array
import math
import os
import wave

from . import audio, config, notices

RATE = 48000
# (from second, for seconds, hertz..., how loud): each a small bell.
RING = [(at + n * 0.13, 0.5, hz, 0.24) for at in (0.0, 0.75) for n, hz in enumerate((659.3, 784.0, 987.8, 784.0))]
SOUNDS = {
    # name: (how long in all, bells, steady tones)
    "ring": (3.6, RING, []),
    "calling": (5.0, [], [(0.0, 1.6, (440, 480), 0.09)]),
    "connected": (0.35, [(0.0, 0.2, 659.3, 0.16), (0.1, 0.25, 987.8, 0.16)], []),
    "ended": (0.45, [(0.0, 0.25, 659.3, 0.16), (0.13, 0.3, 440.0, 0.16)], []),
    "busy": (2.1, [], [(n * 0.7, 0.35, (480, 620), 0.09) for n in range(3)]),
}
MADE = 1                # goes up when they are made in another way


def samples(name):
    """The sound, as numbers between -1 and 1."""
    long, bells, tones = SOUNDS[name]
    out = [0.0] * int(long * RATE)
    for start, seconds, hz, loud in bells:
        for i in range(int(seconds * RATE)):
            at, t = int(start * RATE) + i, i / RATE
            if at < len(out):
                fade = math.exp(-t * 9) * min(1.0, t * 400) * min(1.0, (seconds - t) * 50)
                out[at] += loud * fade * (math.sin(2 * math.pi * hz * t) + 0.25 * math.sin(4 * math.pi * hz * t))
    for start, seconds, both, loud in tones:
        for i in range(int(seconds * RATE)):
            t = i / RATE
            fade = min(1.0, t * 50, (seconds - t) * 50)
            out[int(start * RATE) + i] += loud * fade * sum(math.sin(2 * math.pi * hz * t) for hz in both)
    return out


def path_of(name):
    """The sound as a file, which is made once."""
    path = os.path.join(config.private_dir(config.cache_dir()), "call-%s-%d.wav" % (name, MADE))
    if not os.path.exists(path):
        numbers = array.array("h", (int(max(-1.0, min(1.0, x)) * 32767) for x in samples(name)))
        with wave.open(path + ".new", "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes(numbers.tobytes())
        os.replace(path + ".new", path)
    return path


class Sounds:
    """Plays one of them at a time."""

    def __init__(self):
        self.stop_it = None

    def play(self, name, again=False, sink=""):
        """again: over and over, until stop(). sink: where to, in
        GStreamer's words; the usual speaker without it."""
        self.stop()
        notices.test_log("CALL SOUND", name)
        try:
            path = path_of(name)
        except OSError:
            return                      # no room for it: a call without its ring
        command = os.environ.get("SONA_TELEGRAM_PLAY_COMMAND")
        if command:
            self.stop_it = audio.Command(command, path, None).stop
            return
        Gst = audio.Gst
        if Gst is None:
            return
        pipe = Gst.parse_launch('filesrc name=file ! wavparse ! audioconvert ! audioresample ! ' + (
            sink or "autoaudiosink"))
        pipe.get_by_name("file").set_property("location", path)
        bus = pipe.get_bus()
        bus.add_signal_watch()

        def heard(_bus, message):
            if message.type == Gst.MessageType.EOS and again:
                pipe.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, 0)
            elif message.type in (Gst.MessageType.EOS, Gst.MessageType.ERROR):
                self.stop()
        number = bus.connect("message", heard)

        def stop():
            pipe.set_state(Gst.State.NULL)
            bus.disconnect(number)
            bus.remove_signal_watch()
        self.stop_it = stop
        pipe.set_state(Gst.State.PLAYING)

    def stop(self):
        stop, self.stop_it = self.stop_it, None
        if stop:
            stop()
