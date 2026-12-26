"""The hidden X display of a test: the program's windows, closing one of
them as a window manager does, and whether the program is done with what it
got until now.

For that it gets a "ping" (_NET_WM_PING), with which window managers find
out whether a program hangs. GTK takes one thing after the other from the
display, so the answer comes when the keys before it are dealt with."""

import ctypes
import os
import select
import time

CLIENT_MESSAGE = 33
SUBSTRUCTURE_NOTIFY = 1 << 19
A_WINDOW = 33


class ClientMessage(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong),
                ("message_type", ctypes.c_ulong), ("format", ctypes.c_int),
                ("data", ctypes.c_long * 5)]


class Event(ctypes.Union):
    _fields_ = [("xclient", ClientMessage), ("pad", ctypes.c_long * 24)]


@ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
def window_gone(display, error):
    """A window that closed in the meantime: the X library would end this
    program for that."""
    return 0


class Display:
    def __init__(self, name):
        x = self.x = ctypes.CDLL(os.environ.get("LIBX11") or "libX11.so.6")
        a_display, number, words = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_char_p
        whole, long = ctypes.c_int, ctypes.c_long
        an_event = ctypes.POINTER(Event)
        for function, gives, takes in (
                (x.XOpenDisplay, a_display, [words]),
                (x.XDefaultRootWindow, number, [a_display]),
                (x.XConnectionNumber, whole, [a_display]),
                (x.XInternAtom, number, [a_display, words, whole]),
                (x.XSelectInput, whole, [a_display, number, long]),
                (x.XSendEvent, whole, [a_display, number, whole, long, an_event]),
                (x.XPending, whole, [a_display]),
                (x.XNextEvent, whole, [a_display, an_event]),
                (x.XFlush, whole, [a_display]),
                (x.XFree, whole, [ctypes.c_void_p]),
                (x.XGetWindowProperty, whole,
                 [a_display, number, number, long, long, whole, number] + [ctypes.c_void_p] * 5)):
            function.restype, function.argtypes = gives, takes
        x.XSetErrorHandler(window_gone)
        self.display = x.XOpenDisplay(name.encode())
        if not self.display:
            raise OSError("no display " + name)
        self.root = x.XDefaultRootWindow(self.display)
        x.XSelectInput(self.display, self.root, SUBSTRUCTURE_NOTIFY)
        self.protocols, self.ping, self.delete, self.clients = (
            x.XInternAtom(self.display, a, 0)
            for a in (b"WM_PROTOCOLS", b"_NET_WM_PING", b"WM_DELETE_WINDOW", b"_NET_CLIENT_LIST"))
        self.number = 0

    def windows(self):
        """The windows that the window manager knows, the oldest first."""
        kind, count, left = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_ulong()
        size, data = ctypes.c_int(), ctypes.POINTER(ctypes.c_ulong)()
        self.x.XGetWindowProperty(self.display, self.root, self.clients, 0, 1024, 0, A_WINDOW,
                                  *(ctypes.byref(v) for v in (kind, size, count, left, data)))
        if not data:
            return []
        found = data[:count.value]
        self.x.XFree(data)
        return found

    def send(self, window, what, *more):
        e = Event()
        e.xclient.type = CLIENT_MESSAGE
        e.xclient.window = window
        e.xclient.message_type = self.protocols
        e.xclient.format = 32
        for n, value in enumerate((what,) + more):
            e.xclient.data[n] = value
        self.x.XSendEvent(self.display, window, 0, 0, ctypes.byref(e))
        self.x.XFlush(self.display)

    def close(self, window):
        """Asks a window to close, as Alt+F4 does."""
        self.send(window, self.delete)

    def answered(self):
        """Whether the answer to the newest ping is there."""
        e, there = Event(), False
        while self.x.XPending(self.display):
            self.x.XNextEvent(self.display, ctypes.byref(e))
            m = e.xclient
            there = there or (m.type == CLIENT_MESSAGE and m.message_type == self.protocols
                              and m.data[0] == self.ping and m.data[1] == self.number)
        return there

    def done(self, most):
        """Waits until the program is done with all that it got. False: it
        has no window, or it does not answer."""
        deadline, asked = time.time() + most, None
        while time.time() < deadline:
            windows = self.windows()
            if not windows:
                return False
            if asked not in windows:        # the first time, or that one closed
                asked = windows[0]
                self.number += 1
                self.send(asked, self.ping, self.number, asked)
            select.select([self.x.XConnectionNumber(self.display)], [], [], 0.02)
            if self.answered():
                return True
        return False
