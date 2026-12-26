# SPDX-License-Identifier: GPL-3.0-or-later
"""Reads the messages of a call as strictly as Telegram's own programs do:
what they would throw away is an error here. Written from Signaling.cpp of
TelegramMessenger/tgcalls (commit 4f025c6)."""

import json


def need(ok, words):
    if not ok:
        raise ValueError(words)


def small(value):
    """A number that fits, as a word or as a number."""
    need(isinstance(value, (str, int)) and not isinstance(value, bool), "not a number: %r" % (value,))
    return int(value) & 0xFFFFFFFF


def content(c):
    need(isinstance(c, dict), "a content that is no object")
    need(c.get("type") in ("audio", "video"), "a content of no kind")
    ssrc = small(c.get("ssrc"))
    kinds = []
    for kind in c.get("payloadTypes", []):
        need(type(kind.get("id")) is int and type(kind.get("clockrate")) is int, "a kind without numbers")
        need(isinstance(kind.get("name"), str), "a kind without a name")
        need(type(kind.get("channels", 0)) is int, "channels")
        for f in kind.get("feedbackTypes", []):
            need(isinstance(f.get("type"), str) and isinstance(f.get("subtype"), str), "feedback")
        need(all(isinstance(v, str) for v in kind.get("parameters", {}).values()), "a parameter that is no word")
        kinds.append((kind["id"], kind["name"], kind["clockrate"], kind.get("channels", 0)))
    for e in c.get("rtpExtensions", []):
        need(type(e.get("id")) is int and isinstance(e.get("uri"), str), "an extension")
    return ssrc, kinds


def read(words):
    """(kind, what it says) of a packed message."""
    m = json.loads(words)
    need(isinstance(m, dict) and isinstance(m.get("@type"), str), "no kind")
    kind = m["@type"]
    if kind == "InitialSetup":
        need(isinstance(m.get("ufrag"), str) and isinstance(m.get("pwd"), str), "no name or password")
        need(type(m.get("renomination", False)) is bool, "renomination")
        need(isinstance(m.get("fingerprints"), list) and m["fingerprints"], "no fingerprints")
        for f in m["fingerprints"]:
            need(all(isinstance(f.get(k), str) for k in ("hash", "setup", "fingerprint")), "a fingerprint")
        return kind, (m["ufrag"], m["pwd"], m["fingerprints"])
    if kind == "NegotiateChannels":
        return kind, (small(m.get("exchangeId")), [content(c) for c in m.get("contents", [])])
    if kind == "Candidates":
        need(isinstance(m.get("candidates"), list), "no candidates")
        need(all(isinstance(c.get("sdpString"), str) for c in m["candidates"]), "a candidate without words")
        return kind, [c["sdpString"] for c in m["candidates"]]
    if kind == "MediaState":
        need(type(m.get("muted", False)) is bool and type(m.get("lowBattery", False)) is bool, "muted")
        for k in ("videoState", "screencastState"):
            need(m.get(k, "inactive") in ("inactive", "suspended", "active"), k)
        need(type(m.get("videoRotation", 0)) is int, "videoRotation")
        return kind, m.get("muted", False)
    raise ValueError("a kind that Telegram does not know: " + kind)
