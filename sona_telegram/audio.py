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
            self.on_end()
        return False

    def stop(self):
        self.on_end = None
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.kill()


class Player:
    def __init__(self):
        self.current = None

    @property
    def playing(self):
        return self.current is not None

    def play(self, path, on_end=None):
        self.stop()

        def ended():
            self.current = None
            if on_end:
                on_end()
        command = os.environ.get("SONA_TELEGRAM_PLAY_COMMAND")
        if command:
            self.current = Command(command, path, ended)
            return True
        if Gst is None:
            return False
        pipe = Gst.ElementFactory.make("playbin", None)
        if pipe is None:
            return False
        pipe.set_property("uri", GLib.filename_to_uri(path, None))
        bus = pipe.get_bus()
        bus.add_signal_watch()

        def message(_bus, msg):
            if msg.type in (Gst.MessageType.EOS, Gst.MessageType.ERROR) and self.current is pipe:
                pipe.set_state(Gst.State.NULL)
                bus.remove_signal_watch()
                ended()
        bus.connect("message", message)
        pipe.set_state(Gst.State.PLAYING)
        self.current = pipe
        return True

    def stop(self):
        current, self.current = self.current, None
        if current is None:
            return False
        if isinstance(current, Command):
            current.stop()
        else:
            current.set_state(Gst.State.NULL)
        return True


class Recorder:
    def __init__(self):
        self.current = None
        self.path = None
        self.started = 0.0

    @property
    def recording(self):
        return self.current is not None

    def seconds(self):
        return int(time.monotonic() - self.started) if self.current else 0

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
        self.started = time.monotonic()

    def finish(self):
        """Stops, keeping what was recorded: (path, seconds)."""
        current, self.current = self.current, None
        if current is None:
            return None, 0
        seconds = max(1, int(round(time.monotonic() - self.started)))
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
