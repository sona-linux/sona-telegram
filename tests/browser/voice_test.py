#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A voice chat with Sona Telegram's sound engine and a program that is not
ours: Chromium, whose WebRTC is the one inside Telegram's own programs too.
Between them is the stand-in for Telegram's sound server.

    python3 tests/browser/voice_test.py CHROMIUM

What the browser tells the server, and what it makes of the answer, is
written from GroupInstanceReferenceImpl.cpp of TelegramMessenger/tgcalls.
"""

import json
import os
import re
import struct
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from call_test import MORE, OURS, RATE, THEIRS, Browser, check, part  # noqa: E402

import standin_sfu  # noqa: E402


def payload(sdp):
    """What it says of itself, from its own description."""
    def get(what):
        return re.search("^a=%s:(.*?)\r?$" % what, sdp, re.M).group(1)
    digest, fingerprint = get("fingerprint").split()
    ssrc = int(get("ssrc").split()[0])
    return json.dumps({"ufrag": get("ice-ufrag"), "pwd": get("ice-pwd"), "ssrc": ssrc - (ssrc >> 31 << 32),
                       "fingerprints": [{"hash": digest, "setup": "passive", "fingerprint": fingerprint}]})


def description(answer, ssrc):
    """The server's answer, as the browser wants it. ssrc: whom it hears."""
    t = json.loads(answer)["transport"]
    f, c = t["fingerprints"][0], t["candidates"][0]
    return "\r\n".join([
        "v=0", "o=- 1 2 IN IP4 127.0.0.1", "s=-", "t=0 0", "a=group:BUNDLE 0", "a=ice-lite",
        "m=audio 9 UDP/TLS/RTP/SAVPF 111", "c=IN IP4 0.0.0.0", "a=rtcp-mux", "a=sendrecv", "a=mid:0",
        "a=rtpmap:111 opus/48000/2", "a=fmtp:111 minptime=10;useinbandfec=1", "a=ptime:120", "a=maxptime:120"]
        + ["a=extmap:%d %s" % one for one in MORE] + [
        "a=ice-ufrag:" + t["ufrag"], "a=ice-pwd:" + t["pwd"], "a=fingerprint:%s %s" % (f["hash"], f["fingerprint"]),
        "a=setup:active", "a=ssrc:%d cname:x" % ssrc, "a=ssrc:%d msid:a b" % ssrc,
        "a=candidate:%s 1 udp %s %s %s typ host" % (c["foundation"], c["priority"], c["ip"], c["port"])]) + "\r\n"


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    os.environ["SONA_TELEGRAM_CALL_SOURCE"] = "audiotestsrc is-live=true freq=%d volume=0.3" % OURS
    os.environ["SONA_TELEGRAM_CALL_SINK"] = (
        "audio/x-raw,format=S16LE,rate=%d,channels=2 ! appsink name=ear emit-signals=true sync=true" % RATE)
    from gi.repository import GLib, Gst
    from sona_telegram import voiceengine
    check(not voiceengine.missing(), "GStreamer has all that a voice chat needs")
    context, told, states, sound, all_of_it = GLib.MainContext.default(), [], [], [b""], []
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

    def ask(what, **more):
        got = []
        threading.Thread(target=lambda: got.append(browser.ask(what, 40, **more)), daemon=True).start()
        while not got:
            context.iteration(True)
        return got[0]

    def hears(sink):
        buffer = sink.emit("pull-sample").get_buffer()
        all_of_it.append(buffer.extract_dup(0, buffer.get_size()))
        sound[0] = (sound[0] + all_of_it[-1])[-RATE // 5 * 4:]
        return Gst.FlowReturn.OK

    def we_hear(tone):
        samples = struct.unpack("<%dh" % (len(sound[0]) // 2), sound[0])[::2]
        return bool(samples) and part(samples, tone) > 1000
    server = standin_sfu.Server()
    browser = Browser(sys.argv[1], lambda m: states.append(m["state"]) if m["what"] == "state" else None)
    # What takes out echo and noise is made for voices, not for tones.
    room = voiceengine.Room(lambda _ssrc, words: room.joined(server.join("us", words)), lambda *what: told.append(what),
                            clean=False)
    try:
        ask("begin", hz=THEIRS)
        print("the other one: " + ask("version"))
        room.start()
        room.pipe.get_by_name("ear").connect("new-sample", hears)
        go_on(lambda: ("state", "connected") in told, "we are connected")
        room.mute(False)
        words = payload(ask("offer", plain=True))
        ask("answered", sdp=description(server.join("them", words), room.ssrc))
        go_on(lambda: "connected" in states, "the browser is connected")
        go_on(lambda: we_hear(THEIRS), "we hear the browser's tone")
        check(not we_hear(OURS), "and not our own")
        wait(1)
        tone = ask("listen")
        check(abs(tone["hz"] - OURS) < 10 and tone["db"] > -40, "the browser hears our tone")
        ssrc = json.loads(words)["ssrc"] & 0xFFFFFFFF
        go_on(lambda: ("speaks", (ssrc, True)) in told, "we know who that is")
        packets = server.places["them"].packets
        before = packets[ssrc]
        all_of_it.clear()
        wait(3)
        check(20 < packets[ssrc] - before < 30, "it sends 120 milliseconds in each packet, as Telegram's programs do")
        heard = b"".join(all_of_it)
        heard = struct.unpack("<%dh" % (len(heard) // 2), heard)[::2]
        some = RATE // 50
        check(len(heard) > 2.5 * RATE and all(part(heard[at:at + some], THEIRS) > 1000 for at in range(
            0, len(heard) - some, some)), "we hear all of that, without a gap")
        for pause in (1, 8):
            ask("sends", on=False)
            go_on(lambda: not we_hear(THEIRS), "the browser's microphone is off, and we hear nothing")
            wait(0.5)
            before = packets[ssrc]
            wait(pause)
            check(packets[ssrc] == before, "nothing came from it in that time")
            check(told[-1] == ("speaks", (ssrc, False)), "we know that")
            ask("sends", on=True)
            began = time.monotonic()
            go_on(lambda: we_hear(THEIRS), "it is on again after %d seconds, and we hear it" % pause)
            check(time.monotonic() - began < 1.5, "that took %.1f seconds" % (time.monotonic() - began))
            wait(1)
            check(we_hear(THEIRS), "and we still do")
        room.mute(True)
        wait(1.5)
        check((ask("listen")["db"] or -999) < -70, "our microphone is off, and the browser hears nothing")
        wait(6)
        room.mute(False)
        wait(1.5)
        check(ask("listen")["db"] > -40, "on again, and the browser hears us")
        stats = {s["type"]: s for s in ask("stats") if s.get("nominated", True)}
        check(stats["transport"]["dtlsRole"] == "server" and stats["transport"].get("srtpCipher"),
              "the sound is encrypted: " + stats["transport"].get("srtpCipher", ""))
        got = stats["inbound-rtp"]
        check(got["packetsLost"] == 0 and got["packetsReceived"] > 50, "%d packets came to it, none is lost" % got[
            "packetsReceived"])
    finally:
        room.stop()
        browser.stop()
        server.stop()
        GLib.source_remove(clock)
    print("PASS")


if __name__ == "__main__":
    main()
