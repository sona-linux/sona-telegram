# SPDX-License-Identifier: GPL-3.0-or-later
"""The files in which Telegram sends a stream, made here for the tests: Ogg
with Opus and TG_META, and what stands before a film."""

import base64
import struct

RATE = 48000


def ogg_sum(data):
    """The checksum of a page."""
    out = 0
    for byte in data:
        out ^= byte << 24
        for _i in range(8):
            out = (out << 1 ^ 0x04C11DB7 if out >> 31 else out << 1) & 0xFFFFFFFF
    return out


def ogg_page(packets, number, granule=0, flags=0):
    sizes = b"".join(b"\xff" * (len(p) // 255) + bytes([len(p) % 255]) for p in packets)
    head = struct.pack("<4sBBqIII", b"OggS", 0, flags, granule, 7, number, 0) + bytes([len(sizes)]) + sizes
    page = head + b"".join(packets)
    return page[:22] + struct.pack("<I", ogg_sum(page)) + page[26:]


def ogg(head, tags, packets, samples=960):
    """An Ogg file with Opus."""
    out, some, done = [ogg_page([head], 0, flags=2), ogg_page([tags], 1)], [], 0
    for i, packet in enumerate(packets):
        some.append(packet)
        done += samples
        if len(some) == 20 or i == len(packets) - 1:
            out.append(ogg_page(some, len(out), done, 4 if i == len(packets) - 1 else 0))
            some = []
    return b"".join(out)


def opus_head(channels):
    return b"OpusHead" + bytes([1, channels]) + struct.pack("<HIh", 312, RATE, 0) + bytes(
        [255, channels, 0]) + bytes(range(channels))


def opus_tags(**named):
    out = b"OpusTags" + struct.pack("<I", 7) + b"standin" + struct.pack("<I", len(named))
    for name, words in named.items():
        words = ("%s=%s" % (name, words)).encode()
        out += struct.pack("<I", len(words)) + words
    return out


def tg_meta(channels, owners):
    """owners: (hundredth of a second, channel, ssrc)"""
    numbers = [channels, len(owners)] + [n - (1 << 32) if n >= 1 << 31 else n for one in owners for n in one]
    return base64.b64encode(struct.pack("<%di" % len(numbers), *numbers)).decode()


def film_head(kind=b"mp4"):
    """What stands before the MP4 file in a part with a picture."""
    return struct.pack("<I", 0xA12E810D) + telegram_words(kind) + struct.pack("<iii", 1, 1, 0) + telegram_words(
        b"unified") + struct.pack("<ii", 0, 0)


def telegram_words(words):
    begin = bytes([len(words)]) if len(words) < 254 else b"\xfe" + len(words).to_bytes(3, "little")
    return begin + words + bytes(-len(begin + words) % 4)
