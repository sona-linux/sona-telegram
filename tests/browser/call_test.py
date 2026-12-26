#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A call between Sona Telegram's sound engine and a program that is not
ours: Chromium, whose WebRTC is the one inside Telegram's own programs too.

    python3 tests/browser/call_test.py CHROMIUM [caller|called]

The word says what our side is; without it, both are tried. The browser has no
window, no sound device and no way to a network but this computer's own
address. What Telegram's program would say and when (Telegram, below) is
written from InstanceV2Impl.cpp of TelegramMessenger/tgcalls (4f025c6), with
the reader of tests/telegram_reader.py, which takes nothing that theirs would
not take.
"""

import http.server
import itertools
import json
import math
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

import telegram_reader  # noqa: E402

OURS, THEIRS = 440, 660         # the tones, in hertz
RATE = 48000
KIND = {"id": 111, "name": "opus", "clockrate": RATE, "channels": 2,
        "parameters": {"minptime": "10", "useinbandfec": "1"}}
VP8 = {"id": 96, "name": "VP8", "clockrate": 90000}
MORE = [(1, "urn:ietf:params:rtp-hdrext:ssrc-audio-level"),
        (2, "http://www.webrtc.org/experiments/rtp-hdrext/abs-send-time"),
        (3, "http://www.ietf.org/id/draft-holmer-rmcat-transport-wide-cc-extensions-01")]


def check(ok, words):
    if not ok:
        raise SystemExit("FAIL: " + words)
    print("ok: " + words, flush=True)


class Browser:
    """The browser, which does what the test says (page.html)."""

    def __init__(self, program, heed):
        """heed(message): what the page says by itself, on a thread."""
        self.dir = tempfile.mkdtemp(prefix="cb-", dir="/tmp")
        self.todo, self.answers, self.ids, self.heed = queue.Queue(), {}, itertools.count(1), heed
        me = self
        with open(os.path.join(HERE, "page.html"), "rb") as f:
            page = f.read()

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def reply(self, body, kind="application/json"):
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == "/next":
                    try:
                        what = me.todo.get(timeout=5)
                    except queue.Empty:
                        what = {}
                    self.reply(json.dumps(what).encode())
                elif self.path == "/":
                    self.reply(page, "text/html")
                else:
                    self.send_error(404)

            def do_POST(self):
                m = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.reply(b"{}")
                if m["what"] in ("done", "failed"):
                    me.answers[m["id"]].put(m)
                else:
                    me.heed(m)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        env = {"PATH": os.environ.get("PATH", ""), "DBUS_SESSION_BUS_ADDRESS": "disabled:", "NO_AT_BRIDGE": "1",
               "PULSE_SERVER": "none", "PIPEWIRE_REMOTE": "none"}
        env.update({name: self.dir for name in ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")})
        for name in ("FONTCONFIG_FILE",):
            if name in os.environ:
                env[name] = os.environ[name]
        self.log = open(os.path.join(self.dir, "log"), "w", encoding="utf-8")
        self.process = subprocess.Popen(
            [program, "--headless=new", "--user-data-dir=" + os.path.join(self.dir, "profile"), "--no-first-run",
             "--no-default-browser-check", "--disable-background-networking", "--disable-component-update",
             "--disable-sync", "--disable-gpu", "--mute-audio", "--autoplay-policy=no-user-gesture-required",
             "--disable-features=WebRtcHideLocalIpsWithMdns,MediaRouter",
             "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"]
            + os.environ.get("CHROMIUM_FLAGS", "").split()
            + ["http://127.0.0.1:%d/" % self.server.server_address[1]],
            env=env, stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log)

    def tell(self, what, **more):
        number = next(self.ids)
        self.answers[number] = queue.Queue()
        self.todo.put(dict(more, do=what, id=number))
        return number

    def ask(self, what, seconds=20, **more):
        try:
            m = self.answers[self.tell(what, **more)].get(timeout=seconds)
        except queue.Empty:
            with open(self.log.name, encoding="utf-8", errors="replace") as f:
                raise SystemExit("FAIL: the browser did not answer to %s. It wrote:\n%s" % (what, f.read()[-3000:]))
        if m["what"] == "failed":
            raise SystemExit("FAIL: the browser at %s: %s" % (what, m["value"]))
        return m["value"]

    def stop(self):
        self.process.terminate()        # only the one that was started here
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
        self.server.shutdown()
        self.log.close()
        shutil.rmtree(self.dir, ignore_errors=True)


class Telegram:
    """The other side: what Telegram's own program says, and when."""

    def __init__(self, chromium, key, outgoing, send):
        from sona_telegram import callkeys
        self.post, self.outgoing, self.send = callkeys.Post(key, outgoing), outgoing, send
        self.lock = threading.RLock()
        self.setup = self.theirs = self.own = self.channel = None
        self.joined = self.agreed = False
        self.exchange = 0
        self.pending, self.lines, self.said, self.states = [], [], [], []
        self.browser = Browser(chromium, self.heed)
        self.browser.ask("begin", 40, hz=THEIRS, picture=True)

    def tell(self, m):
        with self.lock:
            self.send(self.post.seal(json.dumps(m).encode()))

    def heed(self, m):
        """From the browser."""
        if m["what"] == "candidate" and m["line"]:
            if self.own is None:
                self.lines.append(m["line"])
            else:
                self.address(m["line"])
        elif m["what"] == "state":
            self.states.append(m["state"])
        elif m["what"] == "channel":
            self.channel = m
            self.browser.tell("send", words=json.dumps({
                "@type": "MediaState", "muted": False, "lowBattery": False, "videoState": "inactive",
                "videoRotation": 0, "screencastState": "inactive"}))
        elif m["what"] == "channel says":
            self.said.append(telegram_reader.read(m["words"].encode()))

    def address(self, line):
        self.tell({"@type": "Candidates", "candidates": [{"sdpString": line}]})

    def introduce(self, sdp):
        """sendInitialSetup, and the addresses found until now."""
        def get(what):
            return re.search("^a=%s:(.*?)\r?$" % what, sdp, re.M).group(1)
        self.ssrc = int(get("ssrc").split()[0])
        self.group = re.search("^m=video.*?^a=ssrc(?:-group:FID |:)([0-9 ]+)", sdp, re.M | re.S).group(1).split()
        digest, fingerprint = get("fingerprint").split()
        self.tell({"@type": "InitialSetup", "ufrag": get("ice-ufrag"), "pwd": get("ice-pwd"), "renomination": True,
                   "fingerprints": [{"hash": digest, "setup": "actpass" if self.outgoing else "passive",
                                     "fingerprint": fingerprint}]})
        self.own = sdp
        for line in self.lines:
            self.address(line)

    @staticmethod
    def content(ssrc, kinds):
        return {"type": "audio", "ssrc": str(ssrc), "payloadTypes": [kinds], "rtpExtensions": [
            {"id": number, "uri": uri} for number, uri in MORE]}

    def offer(self):
        """sendOfferIfNeeded"""
        if not self.exchange and not self.agreed:
            self.exchange = 77001
            self.tell({"@type": "NegotiateChannels", "exchangeId": str(self.exchange), "contents": [
                self.content(self.ssrc, dict(KIND, feedbackTypes=[{"type": "transport-cc", "subtype": ""}])),
                {"type": "video", "ssrc": self.group[0], "ssrcGroups": [{"semantics": "FID", "ssrcs": self.group}],
                 "payloadTypes": [{"id": 98, "name": "H264", "clockrate": 90000}, VP8,
                                  {"id": 97, "name": "rtx", "clockrate": 90000, "parameters": {"apt": "96"}}],
                 "rtpExtensions": [{"id": 13, "uri": "urn:3gpp:video-orientation"}]}]})

    def begin(self):
        if self.outgoing:
            self.introduce(self.browser.ask("offer"))
            self.offer()

    def take(self, packet):
        with self.lock:
            for words in self.post.open(packet):
                self.message(*telegram_reader.read(words))
            confirm = self.post.confirm()
            if confirm:
                self.send(confirm)

    def message(self, kind, what):
        if kind == "InitialSetup":
            self.setup = what
            self.join()
        elif kind == "Candidates":
            self.pending += what
            self.commit()
        elif kind == "NegotiateChannels":
            exchange, contents = what
            if exchange == self.exchange:
                check([(ssrc, kinds[0][:2]) for ssrc, kinds in contents] == [
                    (self.ssrc, (111, "opus")), (int(self.group[0]), (96, "VP8"))],
                    "our side takes the sound and the picture that they offer")
                self.exchange, self.agreed = 0, True
            elif not (self.exchange and self.outgoing):     # the one who calls goes first
                self.exchange = 0
                self.theirs = what
                self.join()

    def join(self):
        if self.outgoing:
            if self.setup and not self.joined:
                self.browser.ask("answered", sdp=self.sdp(self.setup[2][0]["setup"]))
                self.joined = True
            if self.theirs:
                self.answer()
        elif self.setup and self.theirs and not self.joined:
            sdp = self.browser.ask("answer", sdp=self.sdp("actpass"), passive=True)
            self.joined = True
            self.introduce(sdp)
            self.answer()
        elif self.theirs and self.joined:       # a camera went on or off
            self.answer()
        self.commit()

    def answer(self):
        exchange, contents = self.theirs
        self.theirs = None
        self.tell({"@type": "NegotiateChannels", "exchangeId": str(exchange), "contents": [
            self.content(ssrc, KIND) if kinds[0][1] == "opus" else {
                "type": "video", "ssrc": str(ssrc), "payloadTypes": [VP8]} for ssrc, kinds in contents]})
        self.offer()

    def commit(self):
        if self.joined:
            for line in self.pending:
                self.browser.tell("candidate", line=line)
            self.pending = []

    def sdp(self, setup):
        """What our side said, as the browser wants to know it."""
        ufrag, pwd, prints = self.setup
        ends = ["a=ice-ufrag:" + ufrag, "a=ice-pwd:" + pwd, "a=ice-options:trickle",
                "a=fingerprint:%s %s" % (prints[0]["hash"], prints[0]["fingerprint"]), "a=setup:" + setup]
        out = ["v=0", "o=- 1 2 IN IP4 127.0.0.1", "s=-", "t=0 0", "a=group:BUNDLE 0 1 2",
               "m=audio 9 UDP/TLS/RTP/SAVPF 111", "c=IN IP4 0.0.0.0", "a=rtcp-mux", "a=rtcp-rsize", "a=sendrecv",
               "a=mid:0", "a=rtpmap:111 opus/48000/2", "a=fmtp:111 minptime=10;useinbandfec=1"] + ends
        if self.theirs:
            ssrc = self.theirs[1][0][0]
            out += ["a=ssrc:%d cname:x" % ssrc, "a=ssrc:%d msid:a b" % ssrc]
        out += ["m=video 9 UDP/TLS/RTP/SAVPF 96", "c=IN IP4 0.0.0.0", "a=rtcp-mux", "a=rtcp-rsize", "a=sendrecv",
                "a=mid:1", "a=rtpmap:96 VP8/90000", "a=rtcp-fb:96 nack pli", "a=rtcp-fb:96 ccm fir"] + ends
        out += ["m=application 9 UDP/DTLS/SCTP webrtc-datachannel", "c=IN IP4 0.0.0.0", "a=mid:2", "a=sctp-port:5000",
                "a=max-message-size:262144"] + ends
        return "\r\n".join(out) + "\r\n"


def part(samples, hz):
    """How much of a tone is in the sound."""
    turn = 2 * math.pi * hz / RATE
    return 2 * math.hypot(sum(x * math.cos(turn * i) for i, x in enumerate(samples)),
                          sum(x * math.sin(turn * i) for i, x in enumerate(samples))) / len(samples)


def run(chromium, role):
    folder = tempfile.mkdtemp(prefix="ct-", dir="/tmp")
    heard = os.path.join(folder, "heard.raw")
    os.environ["SONA_TELEGRAM_CALL_SOURCE"] = "audiotestsrc is-live=true freq=%d volume=0.3" % OURS
    os.environ["SONA_TELEGRAM_CALL_SINK"] = (
        "capsfilter caps=audio/x-raw,format=S16LE,rate=%d,channels=1 ! filesink sync=true location=%s" % (RATE, heard))
    os.environ["SONA_TELEGRAM_CALL_CAMERA"] = "videotestsrc is-live=true pattern=red ! video/x-raw,width=640,height=480"
    from gi.repository import GLib
    from sona_telegram import callengine
    check(not callengine.missing(), "GStreamer has all that a call needs")
    key, changes, sides = os.urandom(256), [], {}
    context = GLib.MainContext.default()
    clock = GLib.timeout_add(20, lambda: True)

    def go_on(until, what, seconds=15):
        end = time.monotonic() + seconds
        while not until() and time.monotonic() < end:
            context.iteration(True)
        check(until(), what)

    def wait(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            context.iteration(True)

    def ask(what):
        got = []
        threading.Thread(target=lambda: got.append(sides["them"].browser.ask(what)), daemon=True).start()
        while not got:
            context.iteration(True)
        return got[0]
    them = sides["them"] = Telegram(chromium, key, role == "called", lambda data: GLib.timeout_add(
        20, lambda: sides["us"].take(data) and False))
    us = None
    try:
        print("the other side: " + them.browser.ask("version"))
        us = sides["us"] = callengine.Engine(key, role == "caller", lambda data: threading.Timer(
            0.02, lambda: them.take(data)).start(), lambda *what: changes.append(what))
        us.start()
        threading.Thread(target=them.begin, daemon=True).start()
        go_on(lambda: ("state", "connected") in changes and "connected" in them.states, "they are connected")
        go_on(lambda: them.channel and them.said, "the data channel is open")
        check((them.channel["label"], them.channel["id"]) == ("data", 0), "it is the one that Telegram opens")
        check(them.said[0] == ("MediaState", False), "our microphone is on, it says")
        go_on(lambda: ("muted", False) in changes, "theirs is on, too")
        wait(1.5)
        tone = ask("listen")
        check(abs(tone["hz"] - OURS) < 10 and tone["db"] > -40, "they hear our tone")
        us.mute(True)
        go_on(lambda: them.said[-1] == ("MediaState", True), "our microphone is off, it says")
        wait(1)
        check((ask("listen")["db"] or -999) < -70, "they hear nothing")
        us.mute(False)
        wait(1)
        check(ask("listen")["db"] > -40, "they hear us again")
        pictures = [value for what, value in changes if what == "picture"]
        check(len(pictures) > 20, "%d pictures of theirs have come" % len(pictures))
        width, _height, row, data = pictures[-1]
        blue, green, red = data[row * 100 + 4 * (width // 2):][:3]
        check(green > 150 and max(red, blue) < 60, "they are green")
        check(ask("look") is None, "they don't see us")
        us.show(True)
        wait(2.5)
        seen = ask("look") or {}
        check(seen.get("width") == 640 and seen["pixel"][0] > 200 and max(seen["pixel"][1:3]) < 60,
              "the camera is on: they see red")
        us.show(False)
        stats = {s["type"]: s for s in ask("stats") if s.get("nominated", True)
                 and s.get("kind") != "video"}
        check(stats["transport"]["dtlsState"] == "connected" and stats["transport"].get("srtpCipher"),
              "the sound is encrypted: " + stats["transport"].get("srtpCipher", ""))
        check(stats["transport"]["dtlsRole"] == ("server" if role == "caller" else "client"),
              "who is called waits for the encryption to begin, as in Telegram")
        got = stats["inbound-rtp"]
        check(got["packetsLost"] == 0 and got["packetsReceived"] > 50, "%d packets came, none is lost" % got[
            "packetsReceived"])
    finally:
        if us is not None:
            us.stop()
        them.browser.stop()
        GLib.source_remove(clock)
        try:
            with open(heard, "rb") as f:
                data = f.read()
        except OSError:
            data = b""
        shutil.rmtree(folder, ignore_errors=True)
    some = RATE // 5            # the last whole second, a fifth of it
    samples = struct.unpack("<%dh" % some, data[-2 * RATE:][:2 * some])
    check(part(samples, THEIRS) > 1000 and part(samples, OURS) < 100, "we hear their tone, and not our own")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    if len(sys.argv) > 2:
        run(sys.argv[1], sys.argv[2])
        print("PASS")
        return
    # Each in a program of its own, side by side.
    jobs = [(role, subprocess.Popen([sys.executable, os.path.abspath(__file__), sys.argv[1], role],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
            for role in ("caller", "called")]
    failed = False
    for role, job in jobs:
        out = job.communicate(timeout=120)[0]
        print("-- our side is the %s\n%s" % (role, out), flush=True)
        failed = failed or job.returncode != 0
    if failed:
        raise SystemExit("FAIL")
    print("PASS")


if __name__ == "__main__":
    main()
