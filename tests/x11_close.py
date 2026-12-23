# Asks an X window to close, the way a window manager does when you
# press Alt+F4 (a WM_DELETE_WINDOW message). The hidden test display has
# no window manager, so the test does it itself.
#     python3 tests/x11_close.py WINDOW-ID      (DISPLAY: the hidden one)

import ctypes
import os
import sys


class ClientMessage(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong),
                ("message_type", ctypes.c_ulong), ("format", ctypes.c_int),
                ("data", ctypes.c_long * 5)]


class Event(ctypes.Union):
    _fields_ = [("xclient", ClientMessage), ("pad", ctypes.c_long * 24)]


def close(window):
    x = ctypes.CDLL(os.environ.get("LIBX11") or "libX11.so.6")
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XInternAtom.restype = ctypes.c_ulong
    x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long,
                             ctypes.POINTER(Event)]
    x.XFlush.argtypes = [ctypes.c_void_p]
    x.XCloseDisplay.argtypes = [ctypes.c_void_p]
    display = x.XOpenDisplay(os.environ["DISPLAY"].encode())
    if not display:
        raise SystemExit("no display")
    e = Event()
    e.xclient.type = 33   # ClientMessage
    e.xclient.window = window
    e.xclient.message_type = x.XInternAtom(display, b"WM_PROTOCOLS", 0)
    e.xclient.format = 32
    e.xclient.data[0] = x.XInternAtom(display, b"WM_DELETE_WINDOW", 0)
    e.xclient.data[1] = 0   # CurrentTime
    x.XSendEvent(display, window, 0, 0, ctypes.byref(e))
    x.XFlush(display)
    x.XCloseDisplay(display)


if __name__ == "__main__":
    close(int(sys.argv[1], 0))
