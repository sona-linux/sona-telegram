# SPDX-License-Identifier: GPL-3.0-or-later
"""The way through Telegram's own relays.

When two computers can't reach each other, or one of them does not want to
show its address, a call goes through a relay. Telegram has relays of its
own, called reflectors, which GStreamer does not know. So here is a
go-between: for each place at a relay where the other side may be, it opens
a door on this computer, and webrtcbin is told that the other side lives
there. What webrtcbin sends to the door goes to the relay, and what the relay
has from the other side comes out of the door. The sound stays encrypted all
the way: neither this nor the relay can hear it.

A door has the same address as webrtcbin itself, and only another port:
libnice ties each of its sockets to one network card, so that 127.0.0.1
can't be reached from there. Nobody else gets in, whoever knocks.

A relay knows who is who by a tag of 16 bytes. The first twelve are the same
for both sides of a call (the server's peer_tag), the last four are a number
that each side makes up. A place is written like the name of a computer:
"reflector-SERVER-NUMBER.reflector". What goes to a relay looks like this:

    a hello     our tag, twelve bytes ff, the bytes fe ff ff ff, and a
                number of eight bytes. The relay answers it.
    a packet    the tag of who is to get it, our number (4 bytes), how long
                it is (4 bytes), what is sent, and zeros to a multiple of 4

By TCP, for networks that let nothing else through, each of these has its
length in front, and the first one the bytes ee ee ee ee. The hello is four
zeros after the tag there.
"""

import base64
import binascii
import random
import re
import selectors
import socket
import struct
import threading
import time

PLACE = re.compile(r"reflector-(\d{1,3})-(\d{1,10})\.reflector")
HELLO = b"\xff" * 12 + b"\xfe\xff\xff\xff" + struct.pack(">Q", 123)
# So often the hello is said: until the relay answers, and after that. One
# that did not answer for a long time is asked now and then, too.
SOON, NOW_AND_THEN, PATIENCE = 0.5, 10.0, 60
# One side has a few places. More than this is not meant well.
MOST_DOORS = 32


def place(name):
    """(server, number) of a place at a relay, or None."""
    found = PLACE.fullmatch(name)
    if not found:
        return None
    server, number = int(found.group(1)), int(found.group(2))
    return (server, number) if server < 256 and 0 < number < 1 << 32 else None


def tag_of(kind):
    """The tag of a server, as bytes. (TDLib writes bytes in base64.)"""
    tag = kind.get("peer_tag") or b""
    try:
        return tag if isinstance(tag, bytes) else base64.b64decode(tag, validate=True)
    except (binascii.Error, ValueError):
        return b""


def numeric(host):
    """AF_INET or AF_INET6 for an address, 0 for anything else."""
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            socket.inet_pton(family, host)
            return family
        except (OSError, TypeError, ValueError):
            pass
    return 0


class Relay:
    """Our place at one relay, reached by UDP or TCP."""

    def __init__(self, server, family, host, port, key, number, tcp):
        self.server, self.family, self.where, self.port = server, family, (host, port), port
        self.key, self.number, self.tcp = key, number, tcp
        self.tag = key + struct.pack("<I", number)
        self.sock = None
        self.ready = False      # the relay has answered
        self.next = 0.0         # when to say hello
        self.asked = 0          # how often it was said in vain
        self.doors = {}         # number of the other side: its door
        self.got = b""          # by TCP: the beginning of something
        self.rest = b""         # by TCP: what did not fit into the line

    @property
    def name(self):
        return "reflector-%d-%d.reflector" % (self.server, self.number)

    def open(self):
        """A socket of its own; not tied to a network, so that the call goes
        on when the computer moves from one network to another."""
        self.sock = socket.socket(self.family, socket.SOCK_STREAM if self.tcp else socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        self.got = self.rest = b""
        if self.tcp:
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.sock.connect_ex(self.where)

    def send(self, data):
        try:
            if not self.tcp:
                self.sock.sendto(data, self.where)
                return
            if self.rest:
                self.rest = self.rest[self.sock.send(self.rest):]
            if not self.rest:           # else it is too late for this one
                data = struct.pack("<I", len(data)) + data
                self.rest = data[self.sock.send(data):]
        except OSError:
            pass                        # no network now; there may be one soon

    def hello(self):
        if not self.tcp:
            self.send(self.tag + HELLO)
        elif self.ready:
            self.send(self.tag + bytes(4))
        else:
            try:
                self.sock.getpeername()
                self.rest = b"\xee" * 4
            except OSError:
                return                  # not there yet
            self.ready = True
            self.send(self.tag + bytes(4))

    def packet(self, number, data):
        """To the other side's place with this number."""
        out = self.key + struct.pack("<II", number, self.number) + struct.pack(">I", len(data)) + data
        self.send(out + bytes(-len(out) % 4))

    def read(self):
        """What the relay sent, one after the other; None at the end of a
        connection."""
        if not self.tcp:
            data, where = self.sock.recvfrom(4096)
            return [data] if where[:2] == self.where else []
        data = self.sock.recv(1 << 16)
        if not data:
            return None
        self.got += data
        out = []
        while len(self.got) >= 4:
            size, = struct.unpack("<I", self.got[:4])
            if size > 1 << 16:
                return None
            if len(self.got) < 4 + size:
                break
            out.append(self.got[4:4 + size])
            self.got = self.got[4 + size:]
        return out

    def unpack(self, data):
        """(number of the sender, what it sent), or None: a hello's answer."""
        if len(data) <= 24 or data[16:28] == HELLO[:12]:
            return None
        number, = struct.unpack("<I", data[16:20])
        size, = struct.unpack(">I", data[20:24])
        return (number, data[24:24 + size]) if 0 < size <= len(data) - 24 else None


class Relays:
    """All relays of a call, and the doors to the other side."""

    def __init__(self, servers, ready, number=0):
        """servers: callServer of TDLib. ready(relay) is called, on a thread
        of its own, when a relay has answered: the other side may be told
        about our place there. number: ours, when it is not free to choose."""
        self.ready = ready
        self.home = None        # where webrtcbin listens: (address, port)
        self.stopped = False
        self.lock = threading.Lock()
        self.select = selectors.DefaultSelector()
        self.wake, self.woken = socket.socketpair()
        self.woken.setblocking(False)
        self.select.register(self.woken, selectors.EVENT_READ, None)
        self.thread = None
        self.relays = []
        reflectors = [s for s in servers
                      if (s.get("type") or {}).get("@type") == "callServerTypeTelegramReflector"]
        # Both sides count the servers in this order, and so must we.
        order = sorted({int(s.get("id") or 0) for s in reflectors})
        for s in reflectors:
            self.add(s, order.index(int(s.get("id") or 0)) + 1, number)

    def add(self, s, server, number):
        kind, port = s["type"], s.get("port")
        tag = tag_of(kind)
        if len(tag) != 16 or server > 255 or not isinstance(port, int) or not 0 < port < 65536:
            return
        for host in (s.get("ip_address"), s.get("ipv6_address")):
            family = numeric(host)
            if family:
                self.relays.append(Relay(server, family, host, port, tag[:12],
                                         number or random.randrange(1, 1 << 32), bool(kind.get("is_tcp"))))

    def start(self):
        if self.relays:
            self.thread = threading.Thread(target=self.run, name="relays", daemon=True)
            self.thread.start()

    def stop(self):
        self.stopped = True
        self.poke()
        if self.thread is not None:
            self.thread.join(2)
        for relay in self.relays:
            for s in [relay.sock] + list(relay.doors.values()):
                if s is not None:
                    s.close()
        for s in (self.select, self.wake, self.woken):
            s.close()

    def poke(self):
        try:
            self.wake.send(b"!")
        except OSError:
            pass

    # ----- the doors -----
    def door(self, relay, number):
        """The door to the other side's place with this number."""
        with self.lock:
            door = relay.doors.get(number)
            if door is None and self.home and len(relay.doors) < MOST_DOORS and not self.stopped:
                door = socket.socket(numeric(self.home[0]), socket.SOCK_DGRAM)
                door.setblocking(False)
                door.bind((self.home[0], 0))
                relay.doors[number] = door
                self.select.register(door, selectors.EVENT_READ, (relay, number))
        return door

    def meet(self, name, port):
        """The other side is at this place of a relay. The doors to it, as
        (address, port): one for each of our own places at the same relay."""
        there = place(name)
        doors = [self.door(r, there[1]) for r in self.relays if there and (r.server, r.port) == (there[0], port)]
        self.poke()
        return [d.getsockname()[:2] for d in doors if d is not None]

    # ----- the thread -----
    def run(self):
        while not self.stopped:
            now = time.monotonic()
            for relay in self.relays:
                if relay.next <= now:
                    self.care(relay, now)
            wait = min(r.next for r in self.relays) - time.monotonic()
            for key, _events in self.select.select(max(wait, 0)):
                try:
                    if key.data is None:
                        self.woken.recv(4096)
                    elif isinstance(key.data, Relay):
                        self.from_relay(key.data)
                    else:
                        self.from_door(key.fileobj, *key.data)
                except OSError:
                    pass

    def care(self, relay, now):
        if relay.sock is None:
            try:
                relay.open()
                self.select.register(relay.sock, selectors.EVENT_READ, relay)
            except OSError:
                self.drop(relay)
        if relay.sock is not None:
            was = relay.ready
            relay.hello()
            if relay.ready and not was:
                self.ready(relay)
        relay.asked = 0 if relay.ready else relay.asked + 1
        relay.next = now + (NOW_AND_THEN if relay.ready or relay.asked > PATIENCE else SOON)

    def drop(self, relay):
        """A connection has ended. Another one comes with the next hello."""
        if relay.sock is not None:
            try:
                self.select.unregister(relay.sock)
            except (KeyError, ValueError):
                pass
            relay.sock.close()
        relay.sock, relay.ready = None, False
        relay.next = time.monotonic() + 1

    def from_relay(self, relay):
        try:
            got = relay.read()
        except BlockingIOError:
            return
        except OSError:
            got = None if relay.tcp else []
        if got is None:
            self.drop(relay)
            return
        for data in got:
            if data[:12] != relay.key:
                continue
            if not relay.ready:
                relay.ready, relay.next = True, time.monotonic() + NOW_AND_THEN
                self.ready(relay)
            found = relay.unpack(data)
            if found:
                # One we were not told about yet gets its door as well.
                door = self.door(relay, found[0])
                if door is not None:
                    door.sendto(found[1], self.home)

    def from_door(self, door, relay, number):
        data, where = door.recvfrom(4096)
        if where[:2] == self.home and relay.sock is not None:
            relay.packet(number, data)
