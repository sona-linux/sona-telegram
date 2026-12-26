# Sona Telegram: playing and recording voice messages, with GStreamer.
#
# Telegram's voice messages are Ogg Opus. Recording takes the default
# microphone (autoaudiosrc), and playing goes to the default output.
# For tests, SONA_TELEGRAM_PLAY_COMMAND and SONA_TELEGRAM_RECORD_COMMAND
# name stand-in programs, given the file as their last word; they are
# stopped with SIGTERM.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import os
import shlex
import signal
import subprocess
import time

from gi.repository import GLib

try:
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
except (ImportError, ValueError):
    Gst = None


class Command:
    """A stand-in player or recorder."""

    def __init__(self, command, path, on_end):
        self.proc = subprocess.Popen(shlex.split(command) + [path], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, start_new_session=True)
        self.on_end = on_end
        GLib.timeout_add(200, self.poll)

    def poll(self):
        if self.proc.poll() is None:
            return True
        if self.on_end:
            self.on_end(self.proc.returncode == 0)
        return False

    def pause(self, on):
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGSTOP if on else signal.SIGCONT)

    def stop(self):
        self.on_end = None
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGCONT)
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.kill()


class Player:
    def __init__(self):
        self.current = None
        self.let_go = None      # closes what plays
        self.paused = False
        self.speed = 1.0
        self.started = 0.0      # for the stand-in, which has no clock of its own
        self.offset = 0.0

    @property
    def playing(self):
        return self.current is not None

    def play(self, path, on_end=None):
        """Plays the sound of a file, and calls on_end(fine) after it: fine
        is False when it can't be played."""
        self.stop()
        self.paused = False
        self.started, self.offset = time.monotonic(), 0.0

        def ended(fine=True):
            self.current = None
            if on_end:
                on_end(fine)
        command = os.environ.get("SONA_TELEGRAM_PLAY_COMMAND")
        if command:
            self.current = Command(command, path, ended)
            return True
        if Gst is None:
            return False
        pipe = Gst.ElementFactory.make("playbin", None)
        if pipe is None:
            return False
        # Only the sound, also of a file that has a picture in it.
        Gst.util_set_object_arg(pipe, "flags", "audio+soft-volume")
        # Faster without a higher voice.
        tempo = Gst.ElementFactory.make("scaletempo", None)
        if tempo is not None:
            pipe.set_property("audio-filter", tempo)
        sink = os.environ.get("SONA_TELEGRAM_PLAY_SINK")
        if sink:
            # For the tests, which play for real, but where nobody hears it.
            pipe.set_property("audio-sink", Gst.parse_bin_from_description(sink, True))
        pipe.set_property("uri", GLib.filename_to_uri(path, None))
        bus = pipe.get_bus()
        bus.add_signal_watch()
        faster = [self.speed != 1.0]

        def message(_bus, msg):
            if self.current is not pipe:
                return
            if msg.type in (Gst.MessageType.EOS, Gst.MessageType.ERROR):
                self.let_go()
                ended(msg.type == Gst.MessageType.EOS)
            elif msg.type == Gst.MessageType.ASYNC_DONE and faster[0]:
                # The speed can only be set once it plays.
                faster[0] = False
                self.jump(0)
        heard = bus.connect("message", message)

        def let_go():
            """Nothing of it stays open."""
            pipe.set_state(Gst.State.NULL)
            bus.disconnect(heard)
            bus.remove_signal_watch()
        self.let_go = let_go
        self.current = pipe
        pipe.set_state(Gst.State.PLAYING)
        return True

    def pause(self, on):
        if self.current is None or on == self.paused:
            return
        if isinstance(self.current, Command):
            self.offset = self.position()
            self.started = time.monotonic()
            self.current.pause(on)
        else:
            self.current.set_state(Gst.State.PAUSED if on else Gst.State.PLAYING)
        self.paused = on

    def position(self):
        """Seconds from the start."""
        if self.current is None:
            return 0.0
        if isinstance(self.current, Command):
            return self.offset + (0 if self.paused else (time.monotonic() - self.started) * self.speed)
        good, at = self.current.query_position(Gst.Format.TIME)
        return at / Gst.SECOND if good else 0.0

    def jump(self, by):
        """Seconds forward, or back; and where it is then."""
        if self.current is None:
            return 0.0
        to = max(0.0, self.position() + by)
        if isinstance(self.current, Command):
            self.offset, self.started = to, time.monotonic()
            return to
        good, length = self.current.query_duration(Gst.Format.TIME)
        if good:
            to = min(to, max(0.0, length / Gst.SECOND - 0.2))
        self.current.seek(self.speed, Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.ACCURATE,
                          Gst.SeekType.SET, int(to * Gst.SECOND), Gst.SeekType.NONE, 0)
        return to

    def set_speed(self, speed):
        self.offset, self.started = self.position(), time.monotonic()
        self.speed = speed
        if self.current is not None and not isinstance(self.current, Command):
            self.jump(0)

    def stop(self):
        current, self.current = self.current, None
        self.paused = False
        if current is None:
            return False
        if isinstance(current, Command):
            current.stop()
        else:
            self.let_go()
        return True


class Recorder:
    def __init__(self):
        self.current = None
        self.path = None
        self.started = 0.0
        self.before = 0.0       # seconds recorded before the last pause
        self.paused = False

    @property
    def recording(self):
        return self.current is not None

    def length(self):
        if self.current is None:
            return 0.0
        return self.before + (0 if self.paused else time.monotonic() - self.started)

    def seconds(self):
        return int(self.length())

    def pause(self, on):
        if self.current is None or on == self.paused:
            return
        self.before = self.length()
        self.started = time.monotonic()
        self.paused = on
        if isinstance(self.current, Command):
            self.current.pause(on)
        else:
            self.current.set_state(Gst.State.PAUSED if on else Gst.State.PLAYING)

    def start(self, path):
        self.cancel()
        self.path = path
        command = os.environ.get("SONA_TELEGRAM_RECORD_COMMAND")
        if command:
            self.current = Command(command, path, None)
        else:
            if Gst is None:
                raise RuntimeError("GStreamer is not installed, so nothing can be recorded.")
            # SONA_TELEGRAM_RECORD_SOURCE is for the tests (audiotestsrc).
            source = os.environ.get("SONA_TELEGRAM_RECORD_SOURCE") or "autoaudiosrc"
            self.current = Gst.parse_launch(
                source + " ! audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=1 ! "
                "opusenc bitrate=32000 ! oggmux ! filesink location=%s" % shlex.quote(path))
            if self.current.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                self.current = None
                raise RuntimeError("The microphone could not be opened.")
        self.started, self.before, self.paused = time.monotonic(), 0.0, False

    def finish(self):
        """Stops, keeping what was recorded: (path, seconds)."""
        if self.current is None:
            return None, 0
        seconds = max(1, int(round(self.length())))
        self.pause(False)       # the end of a paused stream never comes
        current, self.current = self.current, None
        if isinstance(current, Command):
            current.stop()
        else:
            # The end of the stream, so the file is complete.
            current.send_event(Gst.Event.new_eos())
            current.get_bus().timed_pop_filtered(3 * Gst.SECOND,
                                                 Gst.MessageType.EOS | Gst.MessageType.ERROR)
            current.set_state(Gst.State.NULL)
        return self.path, seconds

    def cancel(self):
        path, _ = self.finish()
        if path:
            try:
                os.remove(path)
            except OSError:
                pass
        self.path = None
