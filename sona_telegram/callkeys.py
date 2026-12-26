# SPDX-License-Identifier: GPL-3.0-or-later
"""The secret messages that set up a call.

Before two programs can talk to each other, they send each other a few short
messages through Telegram: where they can be reached, and which sound they
understand. Telegram passes them on and can't read them: both sides know the
call's key (TDLib gives it, updateCall with callStateReady), and Telegram
does not.

There are two layers here, as Telegram's own programs do it (their versions
8.0.0 and 9.0.0 of a call):

  Secrets   seals a packet, with AES-256 in counter mode. The key for that
            comes from the call's key and from a fingerprint of what is in
            the packet, which goes in front. Who calls and who is called use
            different parts of the call's key.
  Post      what is in a packet: one or more messages, and "I got that one"
            for those that came. What nobody confirmed is sent again.

Python has no AES of its own. These messages are few and short, so a plain
one is quick enough (sound is encrypted by GStreamer, not here).
"""

import hashlib
import hmac
import time


def _tables():
    """AES's table of bytes, and the four tables made of it that do a round."""
    box = [0] * 256
    p = q = 1
    while True:
        p = (p ^ (p << 1) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q
        for turn in (1, 2, 3, 4):
            x ^= ((q << turn) | (q >> (8 - turn))) & 0xFF
        box[p] = x ^ 0x63
        if p == 1:
            break
    box[0] = 0x63
    first = []
    for s in box:
        twice = ((s << 1) ^ (0x1B if s & 0x80 else 0)) & 0xFF
        first.append((twice << 24) | (s << 16) | (s << 8) | (twice ^ s))
    rest = [[((w >> turn) | (w << (32 - turn))) & 0xFFFFFFFF for w in first] for turn in (8, 16, 24)]
    return box, [first] + rest


BOX, ROUND = _tables()


class Aes:
    """AES with a key of 32 bytes, one block at a time, only encrypting:
    counter mode needs no more."""

    def __init__(self, key):
        if len(key) != 32:
            raise ValueError("the key has %d bytes, not 32" % len(key))
        words = [int.from_bytes(key[i:i + 4], "big") for i in range(0, 32, 4)]
        turn = 1
        for i in range(8, 60):
            w = words[-1]
            if i % 8 == 0:
                w = ((w << 8) | (w >> 24)) & 0xFFFFFFFF
            if i % 4 == 0:
                w = (BOX[w >> 24] << 24) | (BOX[w >> 16 & 255] << 16) | (BOX[w >> 8 & 255] << 8) | BOX[w & 255]
            if i % 8 == 0:
                w ^= turn << 24
                turn <<= 1
            words.append(words[i - 8] ^ w)
        self.words = words

    def block(self, number):
        """What a block of 16 bytes becomes, both as a number."""
        k = self.words
        t0, t1, t2, t3 = ROUND
        a = (number >> 96) ^ k[0]
        b = (number >> 64 & 0xFFFFFFFF) ^ k[1]
        c = (number >> 32 & 0xFFFFFFFF) ^ k[2]
        d = (number & 0xFFFFFFFF) ^ k[3]
        for i in range(4, 56, 4):
            a, b, c, d = (
                t0[a >> 24] ^ t1[b >> 16 & 255] ^ t2[c >> 8 & 255] ^ t3[d & 255] ^ k[i],
                t0[b >> 24] ^ t1[c >> 16 & 255] ^ t2[d >> 8 & 255] ^ t3[a & 255] ^ k[i + 1],
                t0[c >> 24] ^ t1[d >> 16 & 255] ^ t2[a >> 8 & 255] ^ t3[b & 255] ^ k[i + 2],
                t0[d >> 24] ^ t1[a >> 16 & 255] ^ t2[b >> 8 & 255] ^ t3[c & 255] ^ k[i + 3])
        out = 0
        for i, (w, x, y, z) in enumerate(((a, b, c, d), (b, c, d, a), (c, d, a, b), (d, a, b, c))):
            word = (BOX[w >> 24] << 24) | (BOX[x >> 16 & 255] << 16) | (BOX[y >> 8 & 255] << 8) | BOX[z & 255]
            out = (out << 32) | (word ^ k[56 + i])
        return out

    def counter(self, start, data):
        """data encrypted or, the same thing, decrypted in counter mode."""
        count = int.from_bytes(start, "big")
        out = bytearray()
        for i in range(0, len(data), 16):
            piece = data[i:i + 16]
            stream = self.block((count + i // 16) % (1 << 128)).to_bytes(16, "big")
            out += bytes(x ^ y for x, y in zip(piece, stream))
        return bytes(out)


# In front of each message is a number that counts up. Its two highest bits
# are apart: "this one is alone in its packet", which we don't need, and
# "please confirm".
CONFIRM = 1 << 30
COUNT = CONFIRM - 1
# After it, what the message is.
MESSAGE, NOTHING, CONFIRMED = 127, 254, 255


class Secrets:
    """One call's packets: sealed for the other side, and opened from it.
    The first four bytes of each are the number that counts up."""

    REMEMBERED = 64     # how far back a number may be that comes late

    def __init__(self, key, outgoing):
        if len(key) != 256:
            raise ValueError("a call's key has 256 bytes, not %d" % len(key))
        self.key = bytes(key)
        self.mine, self.theirs = (128, 136) if outgoing else (136, 128)
        self.seen = set()

    def _cipher(self, fingerprint, x):
        a = hashlib.sha256(fingerprint + self.key[x:x + 36]).digest()
        b = hashlib.sha256(self.key[40 + x:76 + x] + fingerprint).digest()
        return Aes(a[:8] + b[8:24] + a[24:]), b[:4] + a[8:16] + b[24:28]

    def _fingerprint(self, plain, x):
        return hashlib.sha256(self.key[88 + x:120 + x] + plain).digest()[8:24]

    def seal(self, plain):
        fingerprint = self._fingerprint(plain, self.mine)
        cipher, start = self._cipher(fingerprint, self.mine)
        return fingerprint + cipher.counter(start, plain)

    def open(self, packet):
        """What the other side sealed; None for what is not from it, was
        changed on the way, or came before."""
        if not 21 <= len(packet) <= 1 << 17:
            return None
        fingerprint = bytes(packet[:16])
        cipher, start = self._cipher(fingerprint, self.theirs)
        plain = cipher.counter(start, bytes(packet[16:]))
        if not hmac.compare_digest(fingerprint, self._fingerprint(plain, self.theirs)):
            return None
        number = int.from_bytes(plain[:4], "big") & COUNT
        newest = max(self.seen, default=0)
        if number in self.seen or number <= newest - self.REMEMBERED:
            return None
        self.seen.add(number)
        self.seen = {n for n in self.seen if n > max(newest, number) - self.REMEMBERED}
        return plain


class Post:
    """Messages that arrive, each once and in their order, though Telegram
    may lose a packet or turn two around: the other side confirms every
    message, and as long as one is not confirmed, it goes along with every
    new one, and by itself after a while."""

    LONGEST = 16 * 1024 - 16    # what fits into a packet
    AGAIN = 2.0                 # so many seconds to wait for a confirmation

    def __init__(self, key, outgoing, now=time.monotonic):
        self.secrets, self.now = Secrets(key, outgoing), now
        self.count = 0
        self.waiting = []       # ours, not confirmed: [number, bytes]
        self.sent = 0.0         # when they went out last
        self.owed = []          # numbers of theirs that we have to confirm
        self.had = set()        # what came already
        self.new = False        # there was something new in the last packet

    def seal(self, words):
        """One more message for the other side: the packet to send."""
        self.count += 1
        number = self.count | CONFIRM
        piece = b"%s%c%s%s" % (number.to_bytes(4, "big"), MESSAGE, len(words).to_bytes(4, "big"), words)
        self.waiting.append((number, piece))
        if len(self.waiting) > 1:
            return self._packet(self.waiting)
        self.sent = self.now()
        return self.secrets.seal(piece + self._confirmations(len(piece)))

    def _confirmations(self, used):
        fits = (self.LONGEST - used) // 5
        now, self.owed = self.owed[:fits], self.owed[fits:]
        return b"".join(b"%s%c" % (n.to_bytes(4, "big"), CONFIRMED) for n in now)

    def _packet(self, pieces):
        """Confirmations, and these of our messages again."""
        self.count += 1
        plain = b"%s%c" % (self.count.to_bytes(4, "big"), NOTHING)
        plain += self._confirmations(len(plain))
        for _number, piece in pieces:
            if len(plain) + len(piece) > self.LONGEST:
                break
            plain += piece
            self.sent = self.now()
        return self.secrets.seal(plain)

    def open(self, packet):
        """The messages of the other side in it that are new, in order."""
        plain = self.secrets.open(packet)
        out, at, first = [], 0, True
        while plain is not None and len(plain) - at >= 5:
            number, kind = int.from_bytes(plain[at:at + 4], "big"), plain[at + 4]
            at += 5
            if kind == CONFIRMED and not first:
                self.waiting = [w for w in self.waiting if w[0] != number]
            elif kind == MESSAGE:
                start = at + 4
                at = start + int.from_bytes(plain[at:start], "big")
                if start > len(plain) or at > len(plain):
                    break
                if number & CONFIRM and number not in self.owed:
                    self.owed.append(number)
                if number & COUNT not in self.had:
                    self.had.add(number & COUNT)
                    out.append(plain[start:at])
            elif kind != NOTHING or not first:
                break
            first = False
        self.new = bool(out)
        return out

    def confirm(self):
        """After open(): a packet that says at once that something new came;
        None when nothing did."""
        if not self.new or not self.owed:
            return None
        self.new = False
        return self._packet(self._late())

    def _late(self):
        return self.waiting if self.now() - self.sent >= self.AGAIN else []

    def again(self):
        """To be asked every second or so: a packet with what nobody
        confirmed in time, or with confirmations that are still owed. None
        when there is nothing to say."""
        late = self._late()
        return self._packet(late) if late or self.owed else None
