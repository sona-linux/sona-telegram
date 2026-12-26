# Sona Telegram: talking to TDLib, Telegram's own library.
#
# TDLib does all of Telegram's network work (MTProto, encryption, the
# database). This file only hands it JSON requests and takes its JSON
# answers and updates, through its td_json_client interface:
#   td_create_client_id, td_send, td_receive, td_execute
# loaded with ctypes from libtdjson.
#
# For tests, a stand-in can take TDLib's place: SONA_TELEGRAM_TD_STANDIN
# names a program that reads the same JSON requests on its standard input
# (one per line) and writes the answers and updates on its standard
# output (tests/standin_td.py). Nothing then reaches Telegram.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import ctypes
import ctypes.util
import json
import os
import queue
import subprocess
import sys
import threading


class TdJson:
    """The real TDLib."""

    def __init__(self, path=None):
        path = path or os.environ.get("SONA_TELEGRAM_TDJSON") or ctypes.util.find_library("tdjson") \
            or "libtdjson.so"
        self.lib = ctypes.CDLL(path)
        self.lib.td_create_client_id.restype = ctypes.c_int
        self.lib.td_create_client_id.argtypes = []
        self.lib.td_send.restype = None
        self.lib.td_send.argtypes = [ctypes.c_int, ctypes.c_char_p]
        self.lib.td_receive.restype = ctypes.c_char_p
        self.lib.td_receive.argtypes = [ctypes.c_double]
        self.lib.td_execute.restype = ctypes.c_char_p
        self.lib.td_execute.argtypes = [ctypes.c_char_p]
        self.client_id = None

    def execute(self, query):
        out = self.lib.td_execute(json.dumps(query).encode())
        return json.loads(out) if out else None

    def new_client(self):
        self.client_id = self.lib.td_create_client_id()
        return self.client_id

    def send(self, query):
        self.lib.td_send(self.client_id, json.dumps(query).encode())

    def receive(self, timeout):
        while True:
            out = self.lib.td_receive(timeout)
            if not out:
                return None
            obj = json.loads(out)
            # Only what belongs to this client (after a log out there is a
            # new one, and the old one may still say goodbye).
            if obj.get("@client_id", self.client_id) == self.client_id:
                return obj

    def stop(self):
        pass


class Pipe:
    """A stand-in TDLib in a program of its own (for tests)."""

    def __init__(self, command):
        self.command = command
        self.proc = None
        self.lines = queue.Queue()
        self.generation = 0
        self.real = None

    def execute(self, query):
        """What needs no account and no network (reading Markdown, telling
        a phone number's country) the real library does, when it is there."""
        if self.real is None:
            try:
                self.real = TdJson()
            except OSError:
                self.real = False
        return self.real.execute(query) if self.real else {"@type": "ok"}

    def new_client(self):
        self.stop()
        self.generation += 1
        self.proc = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     text=True, bufsize=1)
        generation = self.generation
        proc = self.proc

        def read():
            for line in proc.stdout:
                line = line.strip()
                if line:
                    self.lines.put((generation, line))
        threading.Thread(target=read, daemon=True).start()
        return generation

    def send(self, query):
        try:
            self.proc.stdin.write(json.dumps(query) + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError, AttributeError):
            pass

    def receive(self, timeout):
        while True:
            try:
                generation, line = self.lines.get(timeout=timeout)
            except queue.Empty:
                return None
            if generation == self.generation:
                return json.loads(line)

    def stop(self):
        # Only the stand-in this program started itself.
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                self.proc.wait(3)
        if self.proc and self.proc.stdout:
            self.proc.stdout.close()


def transport():
    standin = os.environ.get("SONA_TELEGRAM_TD_STANDIN")
    if standin:
        return Pipe([sys.executable, standin] if standin.endswith(".py") else [standin])
    return TdJson()


class Client:
    """One TDLib client. request() sends a query, and its answer goes to
    the callback; everything else TDLib says goes to on_update. Both are
    called through dispatch (GLib.idle_add in the window), so on the main
    thread."""

    def __init__(self, td, on_update, dispatch=lambda f, *a: f(*a)):
        self.td = td
        self.on_update = on_update
        self.dispatch = dispatch
        self.waiting = {}
        self.counter = 0
        self.lock = threading.Lock()
        self.running = False
        self.thread = None

    def quiet_logs(self, verbose=False):
        """TDLib writes nothing to a log unless SONA_TELEGRAM_DEBUG is set:
        its log can hold message text."""
        try:
            self.td.execute({"@type": "setLogVerbosityLevel",
                             "new_verbosity_level": 3 if verbose else 0})
            if not verbose:
                self.td.execute({"@type": "setLogStream",
                                 "log_stream": {"@type": "logStreamEmpty"}})
        except Exception:  # noqa: BLE001
            pass

    def start(self):
        self.td.new_client()
        self.running = True
        if not self.thread or not self.thread.is_alive():
            self.thread = threading.Thread(target=self.loop, daemon=True)
            self.thread.start()
        # The first request makes TDLib start (and say its state).
        self.request({"@type": "getOption", "name": "version"})

    def restart(self):
        with self.lock:
            self.waiting.clear()
        self.td.new_client()
        self.request({"@type": "getOption", "name": "version"})

    def request(self, query, callback=None):
        with self.lock:
            self.counter += 1
            extra = "q%d" % self.counter
            if callback:
                self.waiting[extra] = callback
        query = dict(query)
        query["@extra"] = extra
        self.td.send(query)
        return extra

    def loop(self):
        while self.running:
            try:
                obj = self.td.receive(1.0)
            except Exception as e:  # noqa: BLE001
                print("sona-telegram: TDLib: %s" % e, file=sys.stderr)
                continue
            if obj is not None:
                self.dispatch(self.handle, obj)

    def handle(self, obj):
        extra = obj.pop("@extra", None) if isinstance(obj, dict) else None
        callback = None
        if extra is not None:
            with self.lock:
                callback = self.waiting.pop(extra, None)
        if callback:
            callback(obj)
        elif extra is None or obj.get("@type", "").startswith("update"):
            self.on_update(obj)
        return False

    def stop(self):
        self.running = False
        self.td.stop()
