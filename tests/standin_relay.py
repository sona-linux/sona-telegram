# SPDX-License-Identifier: GPL-3.0-or-later
"""A stand-in for one of Telegram's relays (reflectors), on this computer
only: UDP and TCP on the same port. It is written from what Telegram's own
programs expect of one (ReflectorPort.cpp and RawTcpSocket.cpp of
TelegramMessenger/tgcalls), and says so when it gets something else.
"""

import os
import selectors
import socket
import struct
import threading

HELLO = b"\xff" * 12


class Relay:
    def __init__(self, host="127.0.0.1", answers=True):
        self.answers = answers          # False: it is there, but says nothing
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.bind((host, 0))
        self.host, self.port = self.udp.getsockname()
        self.tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.tcp.bind((host, self.port))
        self.tcp.listen()
        self.places = {}                # a tag: how to reach who said hello with it
        self.passed = 0                 # how many packets went through
        self.wrong = []                 # what a real one would not understand
        self.lines = {}                 # by TCP: [what came, whether it began]
        self.stopped = False
        self.select = selectors.DefaultSelector()
        self.select.register(self.udp, selectors.EVENT_READ, self.by_udp)
        self.select.register(self.tcp, selectors.EVENT_READ, self.a_new_line)
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def server(self, number, tag, tcp=False):
        """How TDLib tells about it, but for the tag's base64."""
        return {"@type": "callServer", "id": number, "ip_address": self.host, "ipv6_address": "", "port": self.port,
                "type": {"@type": "callServerTypeTelegramReflector", "peer_tag": tag, "is_tcp": tcp}}

    def run(self):
        while not self.stopped:
            for key, _events in self.select.select(0.05):
                try:
                    key.data(key.fileobj)
                except OSError as e:
                    self.wrong.append(str(e))

    def by_udp(self, sock):
        data, who = sock.recvfrom(4096)
        self.take(data, lambda back: sock.sendto(back, who))

    def a_new_line(self, sock):
        line, _who = sock.accept()
        self.lines[line] = [b"", False]
        self.select.register(line, selectors.EVENT_READ, self.by_tcp)

    def hang_up(self, line):
        self.select.unregister(line)
        del self.lines[line]
        line.close()

    def by_tcp(self, line):
        try:
            data = line.recv(65536)
        except OSError:
            data = b""
        if not data:
            self.hang_up(line)
            return
        state = self.lines[line]
        state[0] += data
        if not state[1]:
            if len(state[0]) < 4:
                return
            if state[0][:4] != b"\xee" * 4:
                self.wrong.append("a wrong beginning: %r" % state[0][:4])
            state[:] = [state[0][4:], True]
        while len(state[0]) >= 4:
            size, = struct.unpack("<I", state[0][:4])
            if len(state[0]) < 4 + size:
                return
            data, state[0] = state[0][4:4 + size], state[0][4 + size:]
            self.take(data, lambda back: line.sendall(struct.pack("<I", len(back)) + back))

    def take(self, data, back):
        if not self.answers:
            return
        tag = data[:16]
        if data[16:28] == HELLO or (len(data) == 20 and data[16:] == bytes(4)):
            self.places[tag] = back
            back(tag + HELLO + b"\xff" * 4 + os.urandom(16))
            return
        if len(data) < 28 or len(data) % 4:
            self.wrong.append("a wrong length: %d" % len(data))
            return
        size, = struct.unpack(">I", data[20:24])
        if not 0 < size <= len(data) - 24 or len(data) - 24 - size > 3 or any(data[24 + size:]):
            self.wrong.append("a wrong form")
        elif data[:12] + data[16:20] not in self.places:
            self.wrong.append("from somebody who said no hello")
        elif tag in self.places:
            self.passed += 1
            self.places[tag](data)

    def stop(self):
        self.stopped = True
        self.thread.join(2)
        for line in list(self.lines):
            self.hang_up(line)
        for s in (self.select, self.udp, self.tcp):
            s.close()
