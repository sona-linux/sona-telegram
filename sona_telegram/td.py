# Sona Telegram: talking to TDLib, Telegram's own library.
#
# TDLib does all of Telegram's network work (MTProto, encryption, the
# database). This file only hands it JSON requests and takes its JSON
# answers and updates, through its td_json_client interface:
#   td_create_client_id, td_send, td_receive, td_execute
# loaded with ctypes from libtdjson.
#
# The library is there once, for all accounts: each has a client in it,
# with a number. What it says is taken by one thread, as TDLib wants it,
# and given to the client it is for.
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

    def execute(self, query):
        out = self.lib.td_execute(json.dumps(query).encode())
        return json.loads(out) if out else None

    def new_client(self):
        """The number of a new client. It starts with its first request."""
        return self.lib.td_create_client_id()

    def send(self, number, query):
        self.lib.td_send(number, json.dumps(query).encode())

    def receive(self, timeout):
        """The next thing that one of the clients says: (its number, what
        it says), or None when none says anything for so many seconds."""
        out = self.lib.td_receive(timeout)
        if not out:
            return None
        obj = json.loads(out)
        return obj.pop("@client_id", 0), obj

    def let_go(self, number):
        """A client that is not used any more: once it is closed, TDLib
        has forgotten it by itself."""

    def stop(self):
        pass


class Pipe:
    """A stand-in TDLib in a program of its own for each client (for
    tests)."""

    def __init__(self, command):
        self.command = command
        self.procs = {}
        self.lines = queue.Queue()
        self.last = 0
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
        self.last += 1
        number = self.last
        proc = self.procs[number] = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                     text=True, bufsize=1)

        def read():
            with proc.stdout:
                for line in proc.stdout:
                    line = line.strip()
                    if line:
                        self.lines.put((number, line))
        threading.Thread(target=read, daemon=True).start()
        return number

    def send(self, number, query):
        try:
            self.procs[number].stdin.write(json.dumps(query) + "\n")
            self.procs[number].stdin.flush()
        except (OSError, ValueError, KeyError):
            pass

    def receive(self, timeout):
        try:
            number, line = self.lines.get(timeout=timeout)
        except queue.Empty:
            return None
        return number, json.loads(line)

    def let_go(self, number):
        # Only a stand-in that this program started itself.
        proc = self.procs.pop(number, None)
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(3)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(3)

    def stop(self):
        for number in list(self.procs):
            self.let_go(number)


def transport():
    standin = os.environ.get("SONA_TELEGRAM_TD_STANDIN")
    if standin:
        return Pipe([sys.executable, standin] if standin.endswith(".py") else [standin])
    return TdJson()


class Library:
    """TDLib, or the stand-in, with all the clients in it. What it says is
    handed over through dispatch (GLib.idle_add in the window), so on the
    main thread."""

    def __init__(self, td, dispatch=lambda f, *a: f(*a)):
        self.td = td
        self.dispatch = dispatch
        self.clients = {}
        self.running = False
        self.thread = None

    def execute(self, query):
        """What needs no account and no network, at once."""
        return self.td.execute(query)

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

    def connect(self, client):
        """A new client in the library for this one of ours, instead of the
        one it had. Its number."""
        self.let_go(client)
        number = self.td.new_client()
        self.clients[number] = client
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self.loop, daemon=True)
            self.thread.start()
        return number

    def let_go(self, client):
        """What the library still says to it (goodbye) goes nowhere."""
        for number in [n for n, c in self.clients.items() if c is client]:
            del self.clients[number]
            self.td.let_go(number)

    def loop(self):
        while self.running:
            try:
                got = self.td.receive(1.0)
            except Exception as e:  # noqa: BLE001
                print("sona-telegram: TDLib: %s" % e, file=sys.stderr)
                continue
            if got is not None:
                self.dispatch(self.handle, *got)

    def handle(self, number, obj):
        client = self.clients.get(number)
        if client is not None:
            client.handle(obj)
        return False

    def stop(self):
        self.running = False
        self.td.stop()


class Client:
    """One account in the library. request() sends a query, and its answer
    goes to the callback; everything else TDLib says to it goes to
    on_update."""

    def __init__(self, library, on_update):
        self.library = library
        self.on_update = on_update
        self.number = 0
        self.waiting = {}
        self.counter = 0

    def start(self):
        """Starts it, also anew, after TDLib closed it."""
        self.waiting.clear()
        self.number = self.library.connect(self)
        # The first request makes TDLib start (and say its state).
        self.request({"@type": "getOption", "name": "version"})

    def stop(self):
        self.waiting.clear()
        self.library.let_go(self)

    def request(self, query, callback=None):
        self.counter += 1
        extra = "q%d" % self.counter
        if callback:
            self.waiting[extra] = callback
        self.library.td.send(self.number, dict(query, **{"@extra": extra}))
        return extra

    def handle(self, obj):
        extra = obj.pop("@extra", None)
        callback = self.waiting.pop(extra, None)
        if callback:
            callback(obj)
        elif extra is None or obj.get("@type", "").startswith("update"):
            self.on_update(obj)
