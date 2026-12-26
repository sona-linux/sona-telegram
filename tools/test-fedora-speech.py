#!/usr/bin/env python3
"""Sona Telegram on Fedora's own desktop, GNOME, as a blind person uses it:
with Orca, by keyboard, and what is heard written down.

    python3 tools/test-fedora-speech.py --rpm sona-telegram-2.0.0-1.noarch.rpm
                                        [--release 45] [--iso FILE] [--keep]
                                        [--parts login,chats,pages,away,accounts,calls,talk,voice,stream]

To listen again and again without starting the machine every time:

    python3 tools/test-fedora-speech.py --rpm FILE --hold /tmp/tgf-held
    python3 tools/test-fedora-speech.py --attach /tmp/tgf-held --rpm FILE
    rm /tmp/tgf-held        (the first one then stops its machine)

Fedora's live disc (downloaded once into ~/.cache/sona-telegram-fedora and
checked) starts in a hidden virtual machine with a sound card of its own.
Nothing appears on this computer's screen, and nothing sounds. Then:

  1. Orca is switched on, the way the Super+Alt+S key does it.
  2. The RPM is installed with dnf.
  3. The program is opened from GNOME's overview, by typing its name. It
     has the real TDLib then, and must ask for the phone number.
  4. The same with the stand-in Telegram (tests/standin_td.py): logging
     in, the chats, reading and writing messages, a new message, menus,
     folders, the search, the settings, closing the window and hearing a
     message after that, a second account, calls, a voice chat and a stream.
     The last three are with real sound, where each side has to hear the
     other; also with a long way to the ear, as with headphones by Bluetooth.

At every step the keys are typed on the machine's own keyboard, its sound
card is recorded (QEMU's wavcapture), and whisper turns the recording into
text. A step fails when the words that matter were not heard. An exit code
of 0 says nothing about speech; this does.

It needs qemu, ssh, sox, bsdtar and whisper-cli. What is missing is taken
from nixpkgs when Nix is there. The speech model is the one of Sona's
dictation, or whisper's small.en, downloaded once.
"""

import argparse
import base64
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

_spec = importlib.util.spec_from_file_location("test_fedora", os.path.join(HERE, "test-fedora.py"))
fedora = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fedora)
say, fail = fedora.say, fedora.fail

ALICE, CLUB = 2, -100       # in the made-up world (tests/standin_world.py)
LIVE = "https://dl.fedoraproject.org/pub/fedora/linux/releases/%s/Workstation/x86_64/iso/"
DOWNLOAD = "https://download.fedoraproject.org/pub/fedora/linux/releases/%s/Workstation/x86_64/iso/"
MODEL = "ggml-small.en-q5_1.bin"
TOOLS = {"qemu-system-x86_64": "qemu", "sox": "sox", "bsdtar": "libarchive", "whisper-cli": "whisper-cpp",
         "ssh": "openssh", "espeak-ng": "espeak-ng"}

# xdotool's names for keys, as QEMU's monitor names them.
KEYS = {"Return": "ret", "Tab": "tab", "Escape": "esc", "space": "spc", "Down": "down", "Up": "up",
        "Left": "left", "Right": "right", "Home": "home", "End": "end", "Page_Up": "pgup",
        "Page_Down": "pgdn", "Delete": "delete", "BackSpace": "backspace", "super": "meta_l", "Super": "meta_l",
        "ctrl": "ctrl", "alt": "alt", "shift": "shift", "Menu": "compose", "comma": "comma"}
LETTERS = {" ": "spc", ".": "dot", ",": "comma", "-": "minus", "/": "slash", "+": "shift-equal",
           "?": "shift-slash", "!": "shift-1", "'": "apostrophe", ";": "semicolon", "=": "equal", "\n": "ret",
           ":": "shift-semicolon", "@": "shift-2", "_": "shift-minus"}


def reexec_with_tools():
    missing = [package for tool, package in TOOLS.items() if shutil.which(tool) is None]
    if not missing or os.environ.get("TG_SPEECH_TOOLS"):
        return
    if shutil.which("nix") is None:
        fail("these are missing: " + ", ".join(missing))
    os.environ["TG_SPEECH_TOOLS"] = "1"
    os.execvp("nix", ["nix", "shell"] + ["nixpkgs#" + p for p in missing]
              + ["-c", sys.executable, os.path.abspath(__file__)] + sys.argv[1:])


def live_disc(release):
    os.makedirs(fedora.CACHE, exist_ok=True)
    known = sorted(f for f in os.listdir(fedora.CACHE)
                   if re.fullmatch(r"Fedora-Workstation-Live-%s-[0-9.]+\.x86_64\.iso" % release, f))
    if known:
        return os.path.join(fedora.CACHE, known[-1])
    with urllib.request.urlopen(LIVE % release, timeout=60) as r:
        listing = r.read().decode()
    name = re.search(r'href="(Fedora-Workstation-Live-%s-[0-9.]+\.x86_64\.iso)"' % release, listing)
    sums = re.search(r'href="(Fedora-Workstation-%s-[0-9.]+-x86_64-CHECKSUM)"' % release, listing)
    if not name or not sums:
        fail("no live disc for Fedora %s" % release)
    with urllib.request.urlopen(LIVE % release + sums.group(1), timeout=60) as r:
        want = re.search(r"SHA256 \(%s\) = ([0-9a-f]{64})" % re.escape(name.group(1)), r.read().decode())
    target = os.path.join(fedora.CACHE, name.group(1))
    say("downloading " + name.group(1))
    digest = hashlib.sha256()
    with urllib.request.urlopen(DOWNLOAD % release + name.group(1), timeout=120) as r, \
            open(target + ".part", "wb") as f:
        for block in iter(lambda: r.read(1 << 20), b""):
            digest.update(block)
            f.write(block)
    if not want or digest.hexdigest() != want.group(1):
        os.remove(target + ".part")
        fail("the disc is not what Fedora's checksum says")
    os.rename(target + ".part", target)
    return target


def speech_model():
    for path in (os.path.expanduser("~/.local/share/sona-dictate/" + MODEL),
                 os.path.join(fedora.CACHE, MODEL)):
        if os.path.exists(path) and os.path.getsize(path) > 1000000:
            return path
    target = os.path.join(fedora.CACHE, MODEL)
    say("downloading whisper's speech model")
    urllib.request.urlretrieve("https://huggingface.co/ggerganov/whisper.cpp/resolve/main/" + MODEL, target)
    return target


class Live(fedora.Machine):
    """Fedora's live disc: GNOME, with nobody's files in it."""

    def __init__(self, release, iso, folder=""):
        super().__init__(release, memory=6144, cores=6, folder=folder)
        self.iso = iso

    def start(self):
        boot = os.path.join(self.dir, "boot")
        os.makedirs(boot)
        subprocess.run(["bsdtar", "-xf", self.iso, "-C", boot, "boot/grub2/grub.cfg", "boot/x86_64/loader"],
                       check=True)
        with open(os.path.join(boot, "boot/grub2/grub.cfg")) as f:
            line = next(ln for ln in f if re.match(r"\s*linux\S*\s", ln) and "root=live" in ln)
        words = line.split()
        loader = os.path.join(boot, "boot/x86_64/loader")
        kernel = os.path.join(loader, "linux")
        key = os.path.join(self.dir, "key")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", key], check=True)
        self.login_key = key
        self.port = fedora.free_port()
        self.mon = os.path.join(self.dir, "mon")
        serial = os.path.join(self.dir, "serial")
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        # A folder of its own, so QEMU can't reach this computer's sound.
        run = os.path.join(self.dir, "run")
        os.makedirs(run, mode=0o700)
        env.update(XDG_RUNTIME_DIR=run, HOME=self.dir)
        self.proc = subprocess.Popen([
            "qemu-system-x86_64", "-enable-kvm", "-machine", "q35", "-cpu", "host", "-m", str(self.memory),
            "-smp", str(self.cores), "-display", "none", "-vga", "virtio",
            "-audiodev", "none,id=a", "-device", "intel-hda", "-device", "hda-output,audiodev=a",
            "-monitor", "unix:%s,server,nowait" % self.mon,
            "-serial", "unix:%s,server,nowait" % serial,
            "-kernel", kernel, "-initrd", os.path.join(loader, "initrd"),
            "-append", " ".join(w for w in words[2:] if w not in ("rhgb", "quiet")) + " console=tty0 console=ttyS0",
            "-cdrom", self.iso, "-device", "virtio-rng-pci",
            "-netdev", "user,id=n,hostfwd=tcp:127.0.0.1:%d-:22" % self.port,
            "-device", "virtio-net-pci,netdev=n",
        ], env=env, stdin=subprocess.DEVNULL)
        say("Fedora %s's desktop starts (process %d)" % (self.release, self.proc.pid))
        self.let_me_in(serial)
        self.run("cat /etc/fedora-release")

    def let_me_in(self, serial):
        """The live disc's administrator has no password, on its own
        console only: there, this test's key is let in."""
        with open(self.login_key + ".pub") as f:
            public = f.read().strip()
        for _ in range(100):
            if os.path.exists(serial):
                break
            time.sleep(0.1)
        s = socket.socket(socket.AF_UNIX)
        s.connect(serial)
        s.settimeout(1)
        seen = ""
        log = open(os.path.join(self.dir, "console.log"), "w")
        sent = False
        deadline = time.time() + 300
        while time.time() < deadline:
            try:
                got = s.recv(65536).decode(errors="replace")
            except socket.timeout:
                got = ""
                if not sent:
                    s.sendall(b"\n")
            log.write(got)
            log.flush()
            seen = (seen + got)[-4000:]
            if not sent and re.search(r"login:\s*$", seen):
                s.sendall(b"root\n")
                time.sleep(2)
                s.sendall(("mkdir -p -m 700 /root/.ssh; echo '%s' > /root/.ssh/authorized_keys; "
                           "restorecon -R /root/.ssh; systemctl start sshd; echo DO''OR open\n" % public).encode())
                sent = True
            if "DOOR open" in seen:
                break
        else:
            fail("the live disc's console never let me in")
        s.close()
        for _ in range(60):
            if self.run("true", quiet=True, check=False, timeout=15) == 0:
                return
            time.sleep(1)
        fail("the live disc's ssh never answered")

    def run(self, command, check=True, quiet=False, timeout=1800):
        args = ["ssh"] + self.ssh_options() + ["-p", str(self.port), "root@127.0.0.1", command]
        out = subprocess.DEVNULL if quiet else None
        try:
            code = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=out, stderr=out, timeout=timeout,
                                  check=False).returncode
        except subprocess.TimeoutExpired:
            code = 124
        if check and code:
            fail("this did not work in the machine (%d): %s" % (code, command))
        return code

    def read(self, command):
        args = ["ssh"] + self.ssh_options() + ["-p", str(self.port), "root@127.0.0.1", command]
        return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600,
                              check=False).stdout.strip()

    def copy_in(self, *paths):
        subprocess.run(["scp", "-q", "-r"] + self.ssh_options() + ["-P", str(self.port)] + list(paths)
                       + ["root@127.0.0.1:/home/liveuser/"], check=True, stdin=subprocess.DEVNULL)

    def copy_out(self, there, here):
        subprocess.run(["scp", "-q"] + self.ssh_options() + ["-P", str(self.port), "root@127.0.0.1:" + there, here],
                       check=True, stdin=subprocess.DEVNULL)

    # ----- the person at the desktop -----
    def person(self, command):
        """A command as the person who is logged in to GNOME."""
        return ("runuser -u liveuser -- env XDG_RUNTIME_DIR=/run/user/1000 "
                "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus WAYLAND_DISPLAY=wayland-0 "
                "XDG_CURRENT_DESKTOP=GNOME XDG_SESSION_TYPE=wayland HOME=/home/liveuser " + command)

    def monitor(self, command):
        s = socket.socket(socket.AF_UNIX)
        s.connect(self.mon)
        s.settimeout(5)
        got = b""
        while b"(qemu)" not in got:
            got += s.recv(4096)
        s.sendall(command.encode() + b"\n")
        got = b""
        try:
            while got.count(b"(qemu)") < 1:
                got += s.recv(4096)
        except socket.timeout:
            pass
        s.close()
        return got.decode(errors="replace")

    def key(self, name):
        parts = [KEYS.get(p, p.lower()) for p in name.split("+")]
        self.monitor("sendkey " + "-".join(parts))
        time.sleep(0.25)

    def type(self, words):
        for ch in words:
            name = LETTERS.get(ch) or ("shift-" + ch.lower() if ch.isupper() else ch)
            self.monitor("sendkey " + name)
            time.sleep(0.05)

    def picture(self, name):
        self.monitor("screendump " + os.path.join(self.dir, name + ".ppm"))


class Ears:
    """Records the machine's sound card, a step at a time."""

    def __init__(self, machine):
        self.m = machine
        self.model = speech_model()
        self.count = 0
        self.heard_all = []

    def start(self):
        self.count += 1
        self.wav = os.path.join(self.m.dir, "step%02d.wav" % self.count)
        self.m.monitor("wavcapture %s a" % self.wav)

    def seconds(self):
        try:
            return max(0, os.path.getsize(self.wav) - 44) / 176400
        except OSError:
            return 0

    def quiet(self, longest=40, silence=2.5):
        """Waits until nothing was said for a moment: QEMU's recording
        grows only while something plays, but a player may stay open, so
        the last of it is listened to as well."""
        deadline = time.time() + longest
        time.sleep(1.5)
        while time.time() < deadline:
            before = self.seconds()
            time.sleep(silence)
            if self.seconds() == before or self.silent_end(silence):
                return

    def silent_end(self, seconds):
        try:
            with open(self.wav, "rb") as f:
                f.seek(0, 2)
                size = int(seconds * 0.8 * 176400) // 4 * 4
                if f.tell() < size + 44:
                    return False
                f.seek(-size, 2)
                block = f.read(size)
        except OSError:
            return False
        samples = memoryview(block[:len(block) // 2 * 2]).cast("h")
        return max(samples) < 200 and min(samples) > -200

    def wait_for_sound(self, longest):
        """Until something is being said (a message may take a moment)."""
        deadline = time.time() + longest
        while time.time() < deadline and self.loudest() < 400:
            time.sleep(0.3)

    def loudest(self):
        try:
            with open(self.wav, "rb") as f:
                f.seek(44)
                block = f.read()
        except OSError:
            return 0
        samples = memoryview(block[:len(block) // 2 * 2]).cast("h")
        return max(samples[::7], default=0)

    def stop(self):
        self.m.monitor("stopcapture 0")
        if self.seconds() < 0.3 or self.loudest() < 400:
            return ""
        return self.words(self.wav)

    def words(self, path):
        """What is said in a recording."""
        small = path[:-4] + "-16k.wav"
        subprocess.run(["sox", path, "-r", "16000", "-c", "1", "-b", "16", small, "pad", "0.3", "0.5"], check=True)
        # Whisper loses its way in long rows of digits and letters (a
        # typed number that is echoed), and then drops all that follows.
        # So it hears the recording in pieces, cut at the pauses.
        said = []
        for number, piece in enumerate(self.pieces(small)):
            out = subprocess.run(["whisper-cli", "-m", self.model, "-np", "-nt", "-t", "6", "-mc", "0", "-f", piece],
                                 capture_output=True, text=True, check=False).stdout
            os.remove(piece)
            said.append(" ".join(re.sub(r"\[[A-Z_ ]+\]|\([a-z ]+\)", " ", out).split()))
        return " ".join(w for w in said if w)

    def pieces(self, path, longest=9.0):
        """The recording cut into pieces of at most about nine seconds, at
        the quietest place near each end."""
        with wave.open(path) as f:
            rate, frames = f.getframerate(), f.readframes(f.getnframes())
        samples = memoryview(frames).cast("h")
        step = rate // 20
        loud = [max(max(samples[i:i + step]), -min(samples[i:i + step])) for i in range(0, len(samples), step)]
        out, begin = [], 0
        while begin < len(loud):
            end = min(len(loud), begin + int(longest * 20))
            if end < len(loud):
                half = begin + (end - begin) // 2
                end = min(range(half, end), key=lambda i: (max(loud[max(0, i - 2):i + 3]), -i)) + 1
            part = samples[begin * step:end * step]
            if part and max(loud[begin:end]) > 300:
                name = "%s-%02d.wav" % (path[:-4], len(out))
                with wave.open(name, "wb") as f:
                    f.setnchannels(1)
                    f.setsampwidth(2)
                    f.setframerate(rate)
                    quiet = b"\0\0" * (rate // 3)
                    f.writeframes(quiet + part.tobytes() + quiet)
                out.append(name)
            begin = end
        return out


def plain(words):
    words = re.sub(r"[^a-z0-9 ]", " ", words.lower())
    numbers = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
               "seven": "7", "eight": "8", "nine": "9", "ten": "10"}
    return " ".join(numbers.get(w, w) for w in words.split())


class Walk:
    def __init__(self, machine):
        self.m = machine
        self.ears = Ears(machine)
        self.problems = []
        self.story = []

    def step(self, what, do, words, longest=40, never=()):
        """Does something, and listens. words: what must be heard, each a
        phrase or a tuple of phrases of which one will do."""
        self.ears.start()
        do()
        if words:
            self.ears.wait_for_sound(12)
        self.ears.quiet(longest)
        heard = self.ears.stop()
        self.m.picture("step%02d" % self.ears.count)
        text = plain(heard)
        missing = [w for w in words if not any(plain(x) in text for x in (w if isinstance(w, tuple) else (w,)))]
        bad = [w for w in never if plain(w) in text]
        mark = "ok" if not missing and not bad else "NOT HEARD" if missing else "SHOULD NOT BE HEARD"
        say("%s: %s\n         heard: %s" % (mark, what, heard or "(nothing)"))
        self.story.append((mark, what, heard))
        if missing or bad:
            self.problems.append((what, missing or bad, heard))
        return heard


def orca_on(m, w, _version):
    w.step("Orca is switched on",
           lambda: m.run(m.person("gsettings set org.gnome.desktop.a11y.applications screen-reader-enabled true")),
           [("screen reader", "orca", "screen read")], longest=30)


def first_start(m, w, _version):
    """From GNOME's overview, with the real TDLib."""
    def overview():
        m.key("super")
        time.sleep(2)
        m.type("sona")
        time.sleep(2)
        m.key("Return")
        time.sleep(6)
    w.step("the program is opened from GNOME's overview, by its name", overview,
           [("phone number",)], longest=60)
    w.step("Control+Q quits it", lambda: m.key("ctrl+q"), [])
    time.sleep(2)
    if m.run("pgrep -u liveuser -f 'sona_telegram|/usr/bin/sona-telegram'", check=False, quiet=True) == 0:
        w.problems.append(("Control+Q quits it", ["it still runs"], ""))


class MadeUp:
    """The program with the made-up Telegram, in folders of its own."""

    def __init__(self, m, version, name, keep=False, real_sound=False, says=""):
        """keep: it runs already, from the part before. real_sound: of
        calls and voice chats, which are made up without that. says: a file
        with what is said in a stream."""
        self.m = m
        self.inbox = "/home/liveuser/%s-inject.json" % name
        self.said = "/home/liveuser/%s-said.log" % name
        self.asked = "/home/liveuser/%s-requests.log" % name
        self.tests = tests = "/home/liveuser/sona-telegram-%s/tests" % version
        self.environment = " ".join("--setenv=" + x for x in (
            "SONA_TELEGRAM_TD_STANDIN=%s/standin_td.py" % tests,
            "SONA_TELEGRAM_CALL_STANDIN=" + ("" if real_sound else tests + "/standin_engine.py"),
            "STANDIN_PEOPLE=" + ("yes" if real_sound else ""), "STANDIN_SAYS=" + says,
            "SONA_TELEGRAM_API=%s/made-up-api.json" % tests,
            "SONA_TELEGRAM_TEST_LOG=" + self.said, "STANDIN_INJECT=" + self.inbox,
            "STANDIN_LOG=" + self.asked,
            "XDG_DATA_HOME=/home/liveuser/%s-data" % name, "XDG_CONFIG_HOME=/home/liveuser/%s-config" % name,
            "XDG_STATE_HOME=/home/liveuser/%s-state" % name, "WAYLAND_DISPLAY=wayland-0"))
        if not keep:
            m.run("pkill -u liveuser -f 'sona_telegram|bin/sona-telegram|standin_td'; sleep 2; rm -rf /home/liveuser/%s-*" % name, check=False)
            # Folders of its own, but the settings of the desktop are the
            # person's, as they are for everybody.
            m.run(m.person("sh -c " + shlex.quote(
                "mkdir -p ~/.config/dconf ~/%s-config && ln -s ~/.config/dconf ~/%s-config/dconf" % (name, name))))

    def launch(self):
        self.m.run(self.m.person("systemd-run --user --quiet --collect %s sona-telegram" % self.environment))
        time.sleep(3)

    def inject(self, **update):
        """Something that arrives from Telegram, written by the person's
        own account: the made-up Telegram runs as that one."""
        line = shlex.quote(json.dumps(update))
        self.m.run(self.m.person("sh -c " + shlex.quote("printf '%%s\\n' %s >> %s" % (line, self.inbox))))

    def log(self):
        self.m.run("tail -60 %s 2>/dev/null" % self.said, check=False)

    def log_in(self, number="+15555550100"):
        """Without listening."""
        for words, pause in ((number, 2), ("12345", 2), ("banana", 3)):
            self.m.type(words)
            self.m.key("Return")
            time.sleep(pause)


def login(m, w, version):
    p = MadeUp(m, version, "login")
    w.step("with the made-up Telegram, it asks for the phone number", p.launch, ["phone number"])
    w.step("a wrong number is said plainly", lambda: (m.type("12"), m.key("Return")),
           [("phone number is not right", "number is not right")])
    w.step("the right number: the code box", lambda: (m.key("ctrl+a"), m.type("+15555550100"), m.key("Return")),
           ["code"], never=["billion"])
    w.step("the code: the password box", lambda: (m.type("12345"), m.key("Return")), ["password"])
    w.step("the password: the chats, at the first one", lambda: (m.type("banana"), m.key("Return")),
           [("book club",)], never=["search chats"])
    w.step("Control+Q quits", lambda: m.key("ctrl+q"), [])
    p.log()


def chats(m, w, version):
    """The chats, one of them, reading and writing."""
    p = MadeUp(m, version, "chats")
    p.launch()
    p.log_in()
    w.step("Down: the next chat", lambda: m.key("Down"), [("alice", "example"), ("2 new", "to new")])
    w.step("Enter opens it, at the first unread message", lambda: m.key("Return"), [("voice message",)])
    w.step("Down: the file", lambda: m.key("Down"), [("reading list", "reading", "file")])
    w.step("a new message in the open chat is read out",
           lambda: p.inject(**{"@type": "standinNewMessage", "chat_id": 2, "id": 17 << 20, "sender": 2,
                               "text": "Are you still there?"}), [("still there",)])
    w.step("Alt+D, the message box", lambda: m.key("alt+d"), ["message"])
    w.step("a message is written and sent", lambda: (m.type("Hello from Fedora"), m.key("Return")),
           [("sent", "send")])
    w.step("Alt+2: the message just sent", lambda: m.key("alt+2"), [("hello from fedora", "hello from")])
    w.step("Up: the one before", lambda: m.key("Up"), [("still there",)])
    w.step("Enter: a reply to it", lambda: m.key("Return"), [("reply",)])
    w.step("Escape stops it", lambda: m.key("Escape"), [("stopped", "stop")])
    w.step("Alt+D again: the messages; the menu key: a menu", lambda: (m.key("alt+d"), time.sleep(2), m.key("Menu")),
           [("react", "menu", "reply")])
    m.key("Escape")
    w.step("Alt+T: which chat this is", lambda: m.key("alt+t"), [("alice", "last seen", "last", "example")])
    w.step("Escape: the chats, at this one", lambda: m.key("Escape"), [("alice",)])
    w.step("F1, the help", lambda: m.key("F1"), [("keys", "telegram")], longest=8)
    m.key("Escape")
    p.log()


def pages(m, w, version):
    """The rest of the window; it goes on from chats()."""
    p = MadeUp(m, version, "chats", keep=True)
    w.step("Tab: the buttons of the chat", lambda: m.key("Tab"), [("open chat", "open")])
    w.step("Alt+4: the folders", lambda: m.key("alt+4"), [("all chats", "all cats", "tab")])
    w.step("Right: the next folder", lambda: m.key("Right"), [("family",)])
    w.step("Control+1: all chats again", lambda: m.key("ctrl+1"), [("chats", "book club", "alice")])
    w.step("Control+E: the Search box", lambda: m.key("ctrl+e"), ["search"])
    w.step("what is found is said", lambda: m.type("bob"), [("found",)])
    m.key("Escape")
    time.sleep(3)
    w.step("Control+N: a new message", lambda: m.key("ctrl+n"), [("new message",)])
    m.key("Escape")
    time.sleep(3)
    w.step("Control+comma: the settings", lambda: m.key("ctrl+comma"), [("profile", "settings")])
    w.step("Down, Down, and Enter: a page of them", lambda: (m.key("Down"), m.key("Down"), time.sleep(2),
                                                              m.key("Return")), [("reading and playing",)])
    w.step("Tab: what is next on it", lambda: m.key("Tab"), [("who sent", "sender", "sent each")])
    w.step("Escape: back in the settings", lambda: m.key("Escape"), [("reading and playing", "reading")])
    m.key("Escape")
    time.sleep(3)
    w.step("Control+I: about the chat", lambda: (m.key("alt+1"), time.sleep(2), m.key("ctrl+i")),
           [("about", "info", "private chat", "group")])
    m.key("Escape")
    time.sleep(2)
    p.log()


def accounts(m, w, version):
    """One more account, and from one to the other."""
    p = MadeUp(m, version, "accounts")
    p.launch()
    p.log_in()
    w.step("F10: the main menu, and its first entry", lambda: m.key("F10"), ["menu", ("profile", "file")])
    w.step("Down: it can add an account", lambda: m.key("Down"), ["account"])
    w.step("Enter: a login page for it", lambda: m.key("Return"), [("phone number",)])
    w.step("Tab, Tab: the way back to the one that you have", lambda: (m.key("Tab"), time.sleep(1), m.key("Tab")),
           [("to sam", "back to")])
    m.key("shift+Tab")
    m.key("shift+Tab")
    time.sleep(2)
    p.log_in("+15555550202")
    time.sleep(3)
    w.step("Control+Shift+1: the first account, by name", lambda: m.key("ctrl+shift+1"),
           [("sam tester", "tester"), ("book club",)])
    w.step("Control+Shift+2: the second", lambda: m.key("ctrl+shift+2"), [("sam work", "work"), ("alice",)])
    w.step("a new message of the first one: whose it is",
           lambda: p.inject(**{"@type": "standinNewMessage", "chat_id": 2, "id": 2000 << 20, "sender": 2,
                               "text": "The train is late"}),
           [("for sam tester", "sam tester", "tester"), ("train is late", "train")])
    w.step("F10: the main menu; Down, Down: the accounts in it",
           lambda: (m.key("F10"), time.sleep(2), m.key("Down"), time.sleep(3), m.key("Down")),
           [("sam tester", "tester"), ("unread", "red chat"), ("sam work", "work")])
    m.key("Escape")
    time.sleep(2)
    w.step("the settings, Accounts", lambda: (m.key("ctrl+comma"), time.sleep(2), m.key("Down"), time.sleep(1),
                                              m.key("Return")), [("accounts",), ("sam tester", "tester")])
    m.key("ctrl+q")
    p.log()


def calls(m, w, version):
    """Somebody calls, and you call. The sound of a call is made up here:
    it is the words around it that count."""
    p = MadeUp(m, version, "calls")
    p.launch()
    p.log_in()

    def they(what, **more):
        p.inject(**dict({"@type": "standinCall", "what": what}, **more))

    def their_sound(words, call):
        p.inject(**{"@type": "updateNewCallSignalingData", "call_id": call,
                    "data": base64.b64encode(words.encode()).decode()})
    w.step("somebody calls, with the chats in front", lambda: they("comes"),
           [("alice", "example"), ("calling", "is calling you"), ("answer",)], longest=15)
    w.step("Alt+Y takes the call", lambda: m.key("alt+y"), [("mute", "call with", "hear you")])
    their_sound("state connected", 1)
    time.sleep(3)
    w.step("F2: how it is", lambda: m.key("F2"), [("alice", "example"), ("microphone is on", "microphone")])
    w.step("Alt+A: the microphone is off", lambda: m.key("alt+a"), [("microphone off", "microphone of", "mic phone of")])
    w.step("Escape: the chats", lambda: m.key("Escape"), [("book club", "chats", "telegram")])
    w.step("Alt+N hangs up", lambda: m.key("alt+n"), [("the call took", "call took")])
    w.step("Alt+Shift+C calls the person of this chat", lambda: (m.key("Down"), time.sleep(3), m.key("alt+shift+c")),
           [("calling", "hang up")])
    they("rings")
    time.sleep(3)
    w.step("nobody answers there", lambda: they("ends", reason="Missed"), [("did not answer", "answer")])
    # GNOME's "do not disturb".
    m.run(m.person("gsettings set org.gnome.desktop.notifications show-banners false"))
    w.step("do not disturb: somebody calls, and nothing is said", lambda: (they("comes"), time.sleep(8)), [],
           never=["alice", "calling you"])
    they("ends", reason="Missed")
    time.sleep(4)
    m.run(m.person("gsettings set org.gnome.desktop.notifications show-banners true"))
    # And while you are in another program.
    m.run(m.person("systemd-run --user --quiet --collect nautilus --new-window"))
    time.sleep(8)
    w.step("somebody calls while you are in another program", lambda: they("comes"),
           [("alice", "example"), ("calling",)], longest=15)
    w.step("Alt+Y there", lambda: m.key("alt+y"), [("mute", "call with", "hear you")])
    p.log()
    m.key("alt+n")
    time.sleep(3)
    m.run("pkill -u liveuser -x nautilus", check=False)
    p.log()


def stays_awake(m, w, wanted, when):
    """Whether GNOME is asked not to sleep (4), and not to switch the
    screen off and lock it (8)."""
    for flag in (4, 8):
        asked = m.run(m.person("gdbus call --session --dest org.gnome.SessionManager --object-path "
                               "/org/gnome/SessionManager --method org.gnome.SessionManager.IsInhibited %d "
                               "| grep -q true" % flag), check=False, quiet=True) == 0
        say("%s: %s, the computer %s stay awake (%d)" % (
            "ok" if asked is wanted else "WRONG", when, "has to" if asked else "need not", flag))
        if asked is not wanted:
            w.problems.append((when, ["awake: %s" % wanted], "awake: %s" % asked))


def two_voices(m, loud="1"):
    """What each side says, over and over, the other one so loud; yours
    goes into a microphone. The machine has none: so it is one that hears
    what is played to "mouth"."""
    for name, words in (("theirs", "This is Alice. Can you hear me?"),
                        ("mine", "The weather in Texas is very nice today.")):
        wav = os.path.join(m.dir, name + ".wav")
        subprocess.run(["espeak-ng", "-v", "en-us", "-s", "140", "-w", wav + ".raw.wav", words], check=True)
        subprocess.run(["sox", "-v", loud if name == "theirs" else "1", wav + ".raw.wav", "-r", "48000", "-c", "1",
                        "-b", "16", wav, "pad", "0", "1.5"], check=True)
        m.copy_in(wav)
    m.run("chown liveuser: /home/liveuser/*.wav")
    m.run(m.person("sh -c " + shlex.quote(
        "pactl list short sinks | grep -q mouth && exit; "
        "speaker=$(pactl get-default-sink); pactl load-module module-null-sink sink_name=mouth; "
        "pactl load-module module-remap-source master=mouth.monitor source_name=desk "
        "source_properties=device.description=Desk; pactl set-default-sink $speaker; "
        "pactl set-default-source desk; pactl info | grep Default")))
    m.run(m.person("systemd-run --user --quiet --collect --unit=mouth sh -c " + shlex.quote(
        "while :; do paplay --device=mouth /home/liveuser/mine.wav; done")))


def far_away(m, milliseconds):
    """So much later than usual does the sound card say that its sound is
    heard: a quarter of a second is what headphones need by Bluetooth."""
    each = ("import json, subprocess, sys; [subprocess.run(['pactl', 'set-port-latency-offset', card['name'], port, "
            "'%d'], check=True) for card in json.load(sys.stdin) for port in card['ports'] if 'output' in port]"
            % (1000 * milliseconds))
    m.run(m.person("sh -c " + shlex.quote(
        "pactl --format=json list cards | python3 -c %s && pactl list cards | grep 'latency offset: %d usec'"
        % (shlex.quote(each), 1000 * milliseconds))))


def the_other_side(m, p, program, more=""):
    """tests/friend.py or tests/people.py, in the same machine."""
    m.run(m.person("systemd-run --user --quiet --collect --unit=friend sh -c " + shlex.quote(
        "exec python3 %s/%s.py %s %s %s --says /home/liveuser/theirs.wav --hears /home/liveuser/heard.wav "
        "> /home/liveuser/friend.log 2>&1" % (p.tests, program, p.asked, p.inbox, more))))


def they_heard(m, w):
    """Ends the other side. What it heard should be what you say."""
    m.run(m.person("systemctl --user stop friend mouth"), check=False)
    m.run("cat /home/liveuser/friend.log; ls -la /home/liveuser/heard.wav")
    heard = os.path.join(m.dir, "heard.wav")
    m.copy_out("/home/liveuser/heard.wav", heard)
    words = w.ears.words(heard)
    say("the other side heard: " + (words or "(nothing)"))
    if "texas" not in plain(words) and "weather" not in plain(words):
        w.problems.append(("the other side hears what you say", ["weather in Texas"], words))


def talk(m, w, version):
    """A call with its real sound: the program's own engine, the desktop's
    sound system, and tests/friend.py at the other side, a program of its
    own in the same machine. You have headphones by Bluetooth."""
    two_voices(m)
    far_away(m, 250)
    p = MadeUp(m, version, "talk", real_sound=True)
    p.launch()
    p.log_in()
    p.inject(**{"@type": "standinCall", "what": "comes"})
    time.sleep(12)
    m.key("alt+y")
    time.sleep(1)
    the_other_side(m, p, "friend", "1 --calls")
    time.sleep(12)
    w.step("you hear what the friend says", lambda: time.sleep(9), [("can you hear me", "you hear me")], longest=3)
    stays_awake(m, w, True, "in a call")
    w.step("Alt+N hangs up", lambda: m.key("alt+n"), [("the call took", "call took")], longest=15)
    stays_awake(m, w, False, "after it")
    far_away(m, 0)
    they_heard(m, w)
    p.log()


def voice(m, w, version):
    """A voice chat with its real sound: tests/people.py is Telegram's
    server, and Alice, who is there already. She speaks from step to step on
    a sign, and quietly, so that Orca can be understood beside her."""
    two_voices(m, "0.25")
    p = MadeUp(m, version, "voice", real_sound=True)
    p.launch()
    p.log_in()
    time.sleep(3)
    m.run("rm -f /home/liveuser/speak")
    p.inject(**{"@type": "standinVoice", "what": "starts", "chat_id": CLUB, "people": [ALICE]})
    the_other_side(m, p, "people", "%d --after /home/liveuser/speak" % CLUB)
    time.sleep(6)
    w.step("the group in the list says that there is a voice chat",
           lambda: (m.key("Down"), time.sleep(3), m.key("Up")), [("voice chat now", "chat now", "chat ow", "voice cat")])
    w.step("Alt+Shift+C: you are in, with the microphone off", lambda: m.key("alt+shift+c"),
           [("you are in",), ("2 people", "two people"), ("microphone is off", "microphone off")], longest=25)
    stays_awake(m, w, True, "in a voice chat")
    w.step("Tab, Tab, Tab: the people", lambda: (m.key("Tab"), time.sleep(1), m.key("Tab"), time.sleep(1), m.key("Tab")),
           [("microphone off", "microphone of", "mic phone of")], longest=15)
    w.step("Down: Alice", lambda: m.key("Down"), [("alice", "example", "sample"), ("microphone off", "microphone of", "mic phone of")])
    w.step("Alice switches her microphone on, and you hear what she says", lambda: (
        m.run("touch /home/liveuser/speak"), time.sleep(12)), [("can you hear me", "you hear me")], longest=3)
    w.step("nothing is said while you are on her, though she starts and stops all the time", lambda: time.sleep(10), [],
           never=["speaks", "microphone"], longest=3)
    w.step("Enter: her menu, and Mute for me", lambda: (m.key("Return"), time.sleep(3), m.key("Return")),
           [("mute for me", "for me", "muted for you"), ("don't hear", "do not hear", "hear alice")], longest=12)
    # She goes on talking, and you don't hear it.
    w.step("Alt+A, and F2: your microphone is on", lambda: (m.key("alt+a"), time.sleep(3), m.key("F2")),
           [("microphone on", "microphone is on")], never=["can you hear me"], longest=12)
    time.sleep(12)
    w.step("Alt+A, and F2: your microphone is off", lambda: (m.key("alt+a"), time.sleep(3), m.key("F2")),
           [("microphone is off", "microphone off")], longest=12)
    w.step("Escape: the chats, and it goes on", lambda: m.key("Escape"), [("book club",)], longest=15)
    w.step("Alt+N leaves", lambda: m.key("alt+n"), [("you left", "left the voice")], longest=15)
    stays_awake(m, w, False, "after it")
    they_heard(m, w)
    p.log()


def stream(m, w, version):
    """What comes as one stream, with its real sound: first a voice chat to
    which many listen, then what somebody sends with another program. For
    the second you take headphones by Bluetooth."""
    two_voices(m, "0.25")
    p = MadeUp(m, version, "stream", real_sound=True, says="/home/liveuser/theirs.wav")
    p.launch()
    p.log_in()
    time.sleep(3)

    def club(what, **more):
        p.inject(**dict({"@type": "standinVoice", "what": what, "chat_id": CLUB}, **more))
        time.sleep(6)
    club("starts", people=[ALICE], mute_new_participants=True, as_stream=0)
    w.step("Alt+Shift+C: you are in, and may only listen", lambda: m.key("alt+shift+c"),
           [("you are in",), ("only listen",), ("raises your hand", "raise your hand")], longest=25)
    w.step("Alice is heard in the stream", lambda: (club("is", who=ALICE, mic="on"), time.sleep(9)),
           [("can you hear me", "you hear me")], longest=3)
    w.step("Alt+N leaves", lambda: m.key("alt+n"), [("you left", "left the voice")], longest=15)
    club("ends")
    far_away(m, 250)
    club("starts", people=[ALICE], is_rtmp_stream=True)
    w.step("another program sends: you are in, and only listen", lambda: m.key("alt+shift+c"),
           [("you are in",), ("only listen",)], never=["raises", "microphone"], longest=25)
    w.step("Alt+A says that nobody can speak", lambda: m.key("alt+a"),
           [("nobody can speak", "can speak here"), ("another program",)])
    w.step("what it sends is heard", lambda: (club("is", who=ALICE, mic="on"), time.sleep(9)),
           [("can you hear me", "you hear me")], longest=3)
    w.step("Alt+N leaves that too", lambda: m.key("alt+n"), [("you left", "left the voice")], longest=15)
    far_away(m, 0)
    m.run(m.person("systemctl --user stop mouth"), check=False)
    p.log()


def away(m, w, version):
    """With the window closed; it goes on from chats()."""
    p = MadeUp(m, version, "chats", keep=True)
    w.step("the window is closed", lambda: m.key("alt+F4"), [("keeps running", "running")], longest=20)
    w.step("with the window closed, a new message is heard",
           lambda: p.inject(**{"@type": "standinNewMessage", "chat_id": 2, "id": 2000 << 20, "sender": 2,
                               "text": "Merry Christmas from Alice"}),       # after what was sent, and read
           [("merry christmas",)], longest=30)
    w.step("started again, its window comes back with the keyboard in it", p.launch,
           [("alice", "message", "telegram", "book club")])
    w.step("Control+Q quits", lambda: m.key("ctrl+q"), [])
    p.log()


PARTS = {"orca": orca_on, "first": first_start, "login": login, "chats": chats, "pages": pages, "away": away,
         "accounts": accounts, "calls": calls, "talk": talk, "voice": voice, "stream": stream}


def prepare(m, rpm):
    """The program installed, and a desktop with nothing in the way."""
    version, tarball = fedora.source(m.dir)
    m.copy_in(tarball, rpm)
    m.run("cd /home/liveuser && rm -rf sona-telegram-%s && tar xzf sona-telegram-%s.tar.gz && chown -R liveuser: ."
          % (version, version))
    say("installing " + os.path.basename(rpm))
    name = os.path.basename(rpm)
    m.run("cd /home/liveuser && if rpm -q sona-telegram >/dev/null; then rpm -U --force --nosignature --quiet ./%s; "
          "else dnf -y -q install ./%s > /dev/null; fi" % (name, name))
    m.run("rpm -q sona-telegram tdlib orca gnome-shell")
    return version


def desktop_ready(m):
    # The disc's own welcome window would have the keyboard.
    for _ in range(60):
        if m.run("test -S /run/user/1000/wayland-0", check=False, quiet=True) == 0:
            break
        time.sleep(1)
    else:
        fail("GNOME did not start")
    time.sleep(8)
    m.key("Escape")
    m.run("pkill -u liveuser -f 'liveinst|anaconda|welcome-screen|gnome-tour' ; true", check=False)
    m.run(m.person("gsettings set org.gnome.desktop.session idle-delay 0"))
    m.key("Escape")
    time.sleep(1)


def main():
    ap = argparse.ArgumentParser(description="Sona Telegram on Fedora's desktop, with Orca, heard.")
    ap.add_argument("--rpm", required=True)
    ap.add_argument("--release", default="45")
    ap.add_argument("--iso", default="")
    ap.add_argument("--keep", action="store_true", help="keep the recordings and pictures")
    ap.add_argument("--parts", default=",".join(PARTS), help="which parts of the walk: " + ", ".join(PARTS))
    ap.add_argument("--hold", metavar="FILE", help="only start the machine, and keep it while FILE is there")
    ap.add_argument("--attach", metavar="FILE", help="walk on the machine another run holds")
    args = ap.parse_args()
    args.rpm = os.path.abspath(args.rpm)
    parts = [PARTS[name] for name in args.parts.split(",") if name]
    reexec_with_tools()
    if args.attach:
        with open(args.attach, encoding="utf-8") as f:
            held = json.load(f)
        m = Live(held["release"], "", held["dir"])
        m.port, m.mon, m.login_key = held["port"], held["mon"], held["key"]
        version = prepare(m, args.rpm)
        return listen(m, version, parts)
    if orca_on not in parts and not args.hold:
        parts.insert(0, orca_on)        # in a new machine nothing speaks yet
    m = Live(args.release, args.iso or live_disc(args.release))
    ok = False
    try:
        m.start()
        version = prepare(m, args.rpm)
        desktop_ready(m)
        if args.hold:
            with open(args.hold, "w", encoding="utf-8") as f:
                json.dump({"release": args.release, "dir": m.dir, "port": m.port, "mon": m.mon,
                           "key": m.login_key}, f)
            say("the machine is ready, while %s is there" % args.hold)
            while os.path.exists(args.hold) and m.proc.poll() is None:
                time.sleep(1)
            ok = True
            return 0
        listen(m, version, parts)
        ok = True
        say("PASS: heard with Orca, on Fedora %s's own desktop" % args.release)
    finally:
        m.stop(keep=args.keep or not ok)
    return 0


def listen(m, version, parts):
    w = Walk(m)
    for part in parts:
        part(m, w, version)
    if w.problems:
        for what, words, heard in w.problems:
            say("PROBLEM: %s: %s; heard: %s" % (what, words, heard))
        fail("%d steps were not heard as they should be" % len(w.problems))
    say("ok: %d steps, all heard as they should be" % len(w.story))
    return 0


if __name__ == "__main__":
    sys.exit(main())
