# Sona Telegram: sounds and spoken notices, the way Sona's notifications
# do them (sona-notify): the sound from your Sona sound pack (sona-sounds,
# which plays nothing while Event sounds is off), and the words through
# the screen reader itself (Sona's agent speech socket, which Linda's and
# Orca's Sona add-ons listen on), or Speech Dispatcher when no screen
# reader takes them. Sona's "do not disturb" (sona-notify quiet on) is
# kept: then nothing sounds and nothing is said.
#
# Message text is never written to a log. SONA_TELEGRAM_TEST_LOG, for
# the tests only, writes down what would be said.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import json
import os
import shutil
import socket
import subprocess

from . import config

SOUNDS = [
    ["sona-sounds", "play", "message-new-instant", "message", "bell"],
    ["canberra-gtk-play", "-i", "message-new-instant"],
]


def test_log(kind, text):
    path = os.environ.get("SONA_TELEGRAM_TEST_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (kind, " ".join(str(text).split())))


def start(command):
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def play_sound():
    if config.sona_quiet():
        return
    for command in SOUNDS:
        if shutil.which(command[0]):
            test_log("SOUND", " ".join(command[2:]))
            start(command)
            return


def to_reader(text):
    """Hands the words to the screen reader (as sona-notify does). False
    if no screen reader took them."""
    folder = os.environ.get("XDG_RUNTIME_DIR")
    if not folder:
        return False
    request = json.dumps({"kind": "alert", "text": text, "source": "Sona Telegram",
                          "pids": []}).encode() + b"\n"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(os.path.join(folder, "sona-agent-speech.sock"))
            s.sendall(request)
            return s.recv(16) == b"ok\n"
    except OSError:
        return False


def speak(text):
    """Says the words even with no window of ours in front."""
    if not text or config.sona_quiet():
        return
    test_log("SPEAK", text)
    if to_reader(text):
        return
    # "--": words that start with a dash are words, not an option.
    start(["spd-say", "-P", "message", "--", text])
