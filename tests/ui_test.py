#!/usr/bin/env python3
"""Goes through Sona Telegram by keyboard, on a hidden display, against
the stand-in TDLib.

    python3 tests/ui_test.py tests/standin_td.py [COMMAND]

COMMAND is sona-telegram (the default) or python3 -m sona_telegram.

Everything runs apart from the person's desktop:
  - its own hidden X display (Xvfb), never :0;
  - its own HOME, XDG_RUNTIME_DIR, XDG_CONFIG_HOME, XDG_DATA_HOME,
    XDG_STATE_HOME and XDG_CACHE_HOME in a new folder under /tmp;
  - its own D-Bus session bus, and NO_AT_BRIDGE=1, so no accessibility bus;
  - stand-ins for spd-say, sona-sounds, canberra-gtk-play, xdg-open and the
    voice message player and recorder, which only write down their job;
  - the stand-in TDLib, so nothing reaches Telegram.
It checks all of that before it starts anything, and stops only the
processes it started. Sona Telegram's flake runs it in the Nix build
sandbox (checks.ui).

What the window says to the screen reader, and where the keyboard lands
(the role and name a screen reader reads), come from
SONA_TELEGRAM_TEST_LOG.
"""

import http.server
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time

FUNCTION_KEYS = [67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 95, 96]     # F1 to F12
TIMEOUT = 20
M = lambda n: n << 20  # noqa: E731
ALICE, BOB, CLUB, NEWS = 2, 3, -100, -1000200


API_ANSWER = {"api_id": 12345, "api_hash": "0123456789abcdef0123456789abcdef"}


class ApiStandin(http.server.BaseHTTPRequestHandler):
    """Stands in for https://sonalinux.com/telegram-api.json, on this
    computer only. mode "down": hangs up with no answer (as when the
    network is down); "good": a made-up API ID."""
    mode = "down"
    asked = 0

    def do_GET(self):
        ApiStandin.asked += 1
        if ApiStandin.mode == "down":
            self.close_connection = True
            return
        body = json.dumps(API_ANSWER).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def fail(msg):
    print("FAIL:", msg, file=sys.stderr)
    raise SystemExit(1)


class Run:
    def __init__(self, standin, command):
        self.standin = os.path.abspath(standin)
        self.command = command
        self.tmp = tempfile.mkdtemp(prefix="tg-ui-", dir="/tmp")
        self.procs = []
        self.log = os.path.join(self.tmp, "said.log")
        self.jobs = os.path.join(self.tmp, "jobs.log")
        self.requests = os.path.join(self.tmp, "requests.log")
        self.inject_file = os.path.join(self.tmp, "inject.json")
        self.seen = 0

    def environment(self):
        env = {}
        for k in ("PATH", "LANG", "LC_ALL", "FONTCONFIG_FILE", "TZ", "GI_TYPELIB_PATH",
                  "XDG_DATA_DIRS", "GDK_PIXBUF_MODULE_FILE", "PYTHONPATH",
                  "SONA_TELEGRAM_TDJSON", "LIBX11"):
            if k in os.environ:
                env[k] = os.environ[k]
        home = os.path.join(self.tmp, "home")
        run = os.path.join(self.tmp, "run")
        for d in (home, run):
            os.makedirs(d, mode=0o700)
        stubs = os.path.join(self.tmp, "stubs")
        os.makedirs(stubs)
        for name in ("spd-say", "sona-sounds", "canberra-gtk-play", "xdg-open", "paplay",
                     "pw-play", "speech-dispatcher", "xdg-user-dir"):
            path = os.path.join(stubs, name)
            with open(path, "w") as f:
                f.write("#!/bin/sh\necho \"%s $*\" >> %s\n" % (name, self.jobs))
            os.chmod(path, 0o755)
        # The voice message player plays for a long time, until stopped;
        # the recorder writes a little file and waits.
        player = os.path.join(stubs, "voice-player")
        with open(player, "w") as f:
            f.write("#!/bin/sh\necho \"voice-player $*\" >> %s\nexec sleep 30\n" % self.jobs)
        recorder = os.path.join(stubs, "voice-recorder")
        with open(recorder, "w") as f:
            f.write("#!/bin/sh\necho \"voice-recorder $*\" >> %s\necho OggS > \"$1\"\nexec sleep 60\n"
                    % self.jobs)
        os.chmod(player, 0o755)
        os.chmod(recorder, 0o755)
        env.update({
            "HOME": home,
            "XDG_RUNTIME_DIR": run,
            "XDG_CONFIG_HOME": os.path.join(home, ".config"),
            "XDG_DATA_HOME": os.path.join(home, ".local", "share"),
            "XDG_STATE_HOME": os.path.join(home, ".local", "state"),
            "XDG_CACHE_HOME": os.path.join(home, ".cache"),
            "NO_AT_BRIDGE": "1",
            "GTK_A11Y": "none",
            "GSETTINGS_BACKEND": "memory",
            "PATH": stubs + ":" + env.get("PATH", ""),
            "SONA_TELEGRAM_TEST_LOG": self.log,
            "SONA_TELEGRAM_TD_STANDIN": self.standin,
            "SONA_TELEGRAM_API": os.path.join(home, "no-such-api.json"),
            "SONA_TELEGRAM_BUILT_IN_API": os.path.join(home, "no-built-in-api.json"),
            # Sona's shared API ID comes from the stand-in, never sonalinux.com.
            "SONA_TELEGRAM_API_URL": "http://127.0.0.1:%d/telegram-api.json" % self.api_port,
            "SONA_TELEGRAM_API_ALLOW_HTTP": "1",
            "SONA_TELEGRAM_PLAY_COMMAND": player,
            "SONA_TELEGRAM_RECORD_COMMAND": recorder,
            "STANDIN_LOG": self.requests,
            "STANDIN_INJECT": self.inject_file,
        })
        # The package's login entry, as in /etc/xdg/autostart.
        xdg = os.path.join(self.tmp, "xdg", "autostart")
        os.makedirs(xdg)
        with open(os.path.join(xdg, "sona-telegram.desktop"), "w") as f:
            f.write("[Desktop Entry]\nType=Application\nName=Sona Telegram\n"
                    "Exec=sona-telegram --background\nX-GNOME-Autostart-enabled=true\n")
        env["XDG_CONFIG_DIRS"] = os.path.dirname(xdg)
        self.env = env
        self.stubs = stubs

    def setup(self):
        self.api_server = http.server.HTTPServer(("127.0.0.1", 0), ApiStandin)
        self.api_port = self.api_server.server_address[1]
        threading.Thread(target=self.api_server.serve_forever, daemon=True).start()
        self.environment()
        if "sonalinux" in self.env["SONA_TELEGRAM_API_URL"]:
            fail("the test would fetch from the real sonalinux.com")
        real = {k: os.environ.get(k) for k in ("HOME", "XDG_RUNTIME_DIR", "DISPLAY")}
        for k, v in real.items():
            if v and self.env.get(k) == v:
                fail("%s would be the real one (%s)" % (k, v))
        for name in ("spd-say", "sona-sounds", "xdg-open"):
            found = shutil.which(name, path=self.env["PATH"])
            if found != os.path.join(self.stubs, name):
                fail("%s is not the stand-in: %s" % (name, found))
        if os.path.exists("/etc/sona/telegram-api.json"):
            fail("this computer has /etc/sona/telegram-api.json; the test needs none")
        self.display = self.hidden_display()
        self.env["DISPLAY"] = self.display
        bus = os.path.join(self.env["XDG_RUNTIME_DIR"], "bus")
        conf = os.path.join(self.tmp, "session.conf")
        with open(conf, "w") as f:
            f.write("""<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:path=%s</listen>
<policy context="default"><allow send_destination="*" eavesdrop="true"/>
<allow eavesdrop="true"/><allow own="*"/></policy></busconfig>""" % bus)
        self.start(["dbus-daemon", "--config-file=" + conf, "--nofork", "--nosyslog"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            if os.path.exists(bus):
                break
            time.sleep(0.1)
        else:
            fail("dbus-daemon did not start")
        self.env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=" + bus
        # A small window manager, so that dialogs get the keyboard as they
        # do on a real desktop.
        self.start(["openbox", "--sm-disable"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            if self.wm_runs():
                break
            time.sleep(0.1)
        else:
            fail("the window manager did not start")
        assert self.env["DISPLAY"] != ":0"
        assert self.env["DBUS_SESSION_BUS_ADDRESS"].startswith("unix:path=" + self.tmp)
        print("ok: private display %s, D-Bus, folders and stand-ins in %s" % (self.display, self.tmp))

    def hidden_display(self):
        """Starts an Xvfb of this test's own. Two tests may look for a free
        number at the same moment: only the one whose Xvfb holds the lock
        has it, the other one takes the next."""
        for n in range(170, 230):
            lock = "/tmp/.X%d-lock" % n
            if os.path.exists("/tmp/.X11-unix/X%d" % n) or os.path.exists(lock):
                continue
            server = self.start(["Xvfb", ":%d" % n, "-screen", "0", "1024x768x24", "-nolisten", "tcp"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(100):
                if server.poll() is not None:
                    break
                try:
                    with open(lock) as f:
                        if int(f.read()) == server.pid and os.path.exists("/tmp/.X11-unix/X%d" % n):
                            return ":%d" % n
                except (OSError, ValueError):
                    pass
                time.sleep(0.1)
        fail("Xvfb did not start")

    def wm_runs(self):
        """Whether a window manager answers on the hidden display."""
        return subprocess.run(["xdotool", "get_num_desktops"], env=self.env, check=False,
                              capture_output=True).returncode == 0

    def start(self, args, **kw):
        p = subprocess.Popen(args, env=self.env, stdin=subprocess.DEVNULL, **kw)
        self.procs.append(p)
        return p

    def stop(self):
        for p in reversed(self.procs):
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ----- driving -----
    def xdo(self, *args):
        return subprocess.run(["xdotool"] + list(args), env=self.env, check=False,
                              capture_output=True, text=True).stdout.strip()

    def focus(self, title="^Sona Telegram$"):
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            ids = self.xdo("search", "--onlyvisible", "--name", title).split()
            if ids:
                self.xdo("windowactivate", "--sync", ids[-1])
                time.sleep(0.3)
                return ids[-1]
            time.sleep(0.2)
        fail("no window named %r" % title)

    def key(self, *keys):
        for k in keys:
            # By number: with some keyboard descriptions (Fedora 44's),
            # xdotool sends Alt+F2 when it is asked for F2.
            k = re.sub(r"\bF(\d+)$", lambda m: str(FUNCTION_KEYS[int(m.group(1)) - 1]), k)
            self.xdo("key", "--clearmodifiers", k)
            time.sleep(0.3)

    def type(self, text):
        self.xdo("type", "--delay", "30", text)
        time.sleep(0.3)

    def lines(self):
        try:
            with open(self.log, encoding="utf-8") as f:
                return f.read().splitlines()
        except OSError:
            return []

    def expect(self, text, what=None, kind=None):
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            new = self.lines()[self.seen:]
            for i, line in enumerate(new):
                if text in line and (kind is None or line.startswith(kind + " ")):
                    self.seen += i + 1
                    print("ok:", what or text)
                    return line
            time.sleep(0.1)
        print("\n".join(self.lines()[-30:]), file=sys.stderr)
        fail("never got %r (%s)" % (text, what or ""))

    def both(self, first, second, what, kind=None):
        """Two lines in either order (a page shows, and the keyboard lands
        in it, in the order GTK does them)."""
        start = self.seen
        self.expect(first, what)
        after = self.seen
        self.seen = start
        self.expect(second, what, kind=kind)
        self.seen = max(after, self.seen)

    def never(self, text, seconds=2.0):
        time.sleep(seconds)
        for line in self.lines()[self.seen:]:
            if text in line:
                fail("did not expect %r: %s" % (text, line))
        print("ok: nothing said of %r" % text)

    def requested(self, kind, check=lambda q: True, what=None):
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            try:
                with open(self.requests, encoding="utf-8") as f:
                    for line in f:
                        q = json.loads(line)
                        if q.get("@type") == kind and check(q):
                            print("ok:", what or kind)
                            return q
            except OSError:
                pass
            time.sleep(0.1)
        fail("Telegram was never asked for %s (%s)" % (kind, what or ""))

    def job(self, text, what):
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            try:
                with open(self.jobs, encoding="utf-8") as f:
                    if text in f.read():
                        print("ok:", what)
                        return
            except OSError:
                pass
            time.sleep(0.1)
        fail("no stand-in was asked for %r (%s)" % (text, what))

    def inject(self, obj):
        with open(self.inject_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj) + "\n")

    def on(self, name, what):
        """The keyboard is on name now, however it got there."""
        deadline = time.time() + TIMEOUT
        last = ""
        while time.time() < deadline:
            last = next((x for x in reversed(self.lines()) if x.startswith("FOCUS ")), "")
            if last.startswith("FOCUS " + name) and self.xdo("getwindowfocus", "getwindowname") == "Sona Telegram":
                print("ok: " + what)
                return
            time.sleep(0.1)
        fail("the keyboard is not on %r but on %r (%s)" % (name, last, what))

    def tab_order(self, names, back=False):
        for name in names:
            self.key("shift+Tab" if back else "Tab")
            self.expect("FOCUS " + name, "Tab reaches " + name)

    def tab_to(self, name, back=False, limit=30):
        """Tab (or Shift+Tab) until the keyboard is on name."""
        for _ in range(limit):
            self.key("shift+Tab" if back else "Tab")
            deadline = time.time() + 5
            while time.time() < deadline:
                new = self.lines()[self.seen:]
                hit = next((i for i, line in enumerate(new) if line.startswith("FOCUS ")), None)
                if hit is not None:
                    self.seen += hit + 1
                    if "FOCUS " + name in new[hit]:
                        print("ok: Tab reaches", name)
                        return
                    break
                time.sleep(0.1)
        fail("Tab never reached %r" % name)


def main():
    if len(sys.argv) < 2:
        fail(__doc__)
    command = sys.argv[2:] or ["sona-telegram"]
    r = Run(sys.argv[1], command)
    try:
        r.setup()
        app = r.start(command)

        # No API ID, and Sona's can't be fetched (the network is down):
        # the window says so, and what to do.
        r.focus()
        r.expect("PAGE missing", "with no API ID, the page that says what is missing")
        r.expect("MISSING fetch failed", "it says the fetch did not work")
        r.expect("FOCUS text|What is missing", "its words take the keyboard")
        if ApiStandin.asked < 1:
            fail("Sona's API ID was never asked for")
        print("ok: Sona's API ID was asked for, from the stand-in")
        cfg = os.path.join(r.env["XDG_CONFIG_HOME"], "sona-telegram")
        own = os.path.join(cfg, "api.json")
        if os.path.exists(own):
            fail("a failed fetch left an api.json")
        # The network is back: Try again fetches it, saves it, uses it.
        ApiStandin.mode = "good"
        r.key("alt+r")

        # Logging in: phone number, code, two-step password; mistakes said.
        r.expect("FOCUS text|Phone number", "Try again: the phone number box")
        with open(own) as f:
            if json.load(f) != API_ANSWER:
                fail("the saved api.json is not the answer")
        if stat.S_IMODE(os.stat(own).st_mode) != 0o600:
            fail("api.json is mode %o, not 600" % stat.S_IMODE(os.stat(own).st_mode))
        if stat.S_IMODE(os.stat(cfg).st_mode) != 0o700:
            fail("its folder is mode %o, not 700" % stat.S_IMODE(os.stat(cfg).st_mode))
        print("ok: the fetched API ID is saved, only yours (600, in a 700 folder)")
        r.requested("setTdlibParameters", lambda q: q.get("api_id") == API_ANSWER["api_id"],
                    "and Telegram is started with it")
        data = os.path.join(r.env["XDG_DATA_HOME"], "sona-telegram")
        mode = stat.S_IMODE(os.stat(data).st_mode)
        if mode != 0o700:
            fail("TDLib's folder is mode %o, not 700" % mode)
        print("ok: TDLib's folder is only yours (700)")
        r.type("12")
        r.key("Return")
        r.expect("SAY Telegram says this phone number is not right", "a wrong number is said plainly")
        r.key("ctrl+a")
        r.type("+1 555 555 0100")
        r.key("Return")
        r.expect("text message to +1 555 555 0100", "the code box says where the code went", kind="INFO")
        r.expect("FOCUS text|Code from Telegram", "the code box")
        r.type("11111")
        r.key("Return")
        r.expect("SAY That code is not right", "a wrong code is said plainly")
        r.type("12345")
        r.key("Return")
        r.expect("FOCUS password text|Two-step password", "the password box")
        r.type("apple")
        r.key("Return")
        r.expect("SAY That password is not right", "a wrong password is said plainly")
        r.type("banana")
        r.key("Return")
        r.expect("PAGE chats", "logged in: the chats")
        r.expect("FOCUS list item|Alice Example, 2 unread", "the first chat takes the keyboard")

        # The chat list: rows, search, Tab order.
        r.key("Down")
        r.expect("FOCUS list item|Book Club, 1 unread, pinned", "Down: the next chat, pinned")
        r.key("Down")
        r.expect("FOCUS list item|Bob Example, muted", "a muted chat says so")
        r.tab_order(["button|Open chat|Shortcut: Enter, in the list of chats.",
                     "button|Shared media|The photos, files, links, music and more of the selected chat. "
                     "Shortcut: Control+M.", "button|Chat info", "text|Search chats"])
        r.key("ctrl+f")
        r.type("book")
        r.expect("SAY 1 chat found.", "searching the chats")
        r.key("Down")
        r.expect("FOCUS list item|Book Club", "Down from the search: the chat found")
        r.key("ctrl+f", "Escape")
        r.expect("SAY Search cleared.", "Escape clears the search")
        r.key("Home")
        r.expect("FOCUS list item|Alice Example", "Home: the first chat")

        # Opening a chat: at the first unread message, which is marked read.
        r.key("Return")
        r.expect("PAGE chat", "Enter opens the chat")
        r.expect("FOCUS list item|Alice Example, ", "the first unread message takes the keyboard")
        r.seen -= 1
        r.expect("Voice message, 7 seconds", "it is the voice message")
        r.requested("viewMessages", lambda q: M(14) in q["message_ids"], "it is marked read")
        r.tab_order(['text|Message',
                     'button|Send',
                     'button|Voice message',
                     'button|Reply|Shortcut: R, in the list of messages.',
                     'button|Edit',
                     'button|Delete',
                     'button|Play',
                     'button|Open attachment|Shortcut: Control+O.',
                     'button|Save attachment',
                     'button|Say again',
                     'button|Older messages',
                     'button|Newest message',
                     'button|Find in this chat',
                     'button|Shared media',
                     'button|Chat info',
                     'button|Back to chats'])
        r.tab_order(['button|Chat info',
                     'button|Shared media',
                     'button|Find in this chat',
                     'button|Newest message',
                     'button|Older messages',
                     'button|Say again',
                     'button|Save attachment',
                     'button|Open attachment',
                     'button|Play',
                     'button|Delete',
                     'button|Edit',
                     'button|Reply',
                     'button|Voice message',
                     'button|Send',
                     'text|Message'], back=True)
        r.key("Escape")
        r.expect("FOCUS list item|Alice Example, ", "Escape in the message box: back to the messages")

        # A voice message: Space plays it, Escape stops it (and stays).
        r.key("space")
        r.job("voice-player", "Space plays the voice message")
        r.expect("SAY Playing. Escape stops.", "playing is said")
        r.key("Escape")
        r.expect("SAY Stopped.", "Escape stops it")
        r.key("F2")
        r.expect("SAY Alice Example, ", "F2 says the message again")
        r.seen -= 1
        r.expect("Voice message, 7 seconds", "F2: the voice message")

        # An attachment: saved in Downloads, and opened.
        r.key("Down")
        r.expect("FOCUS list item|Alice Example, ", "Down: the next message")
        r.seen -= 1
        r.expect("File: reading-list.txt", "a file")
        r.seen -= 1
        r.expect("Forwarded from Bob Example", "forwarded, and from whom")
        r.key("ctrl+s")
        r.expect("SAY Saved in Downloads as reading-list.txt.", "Control+S saves it in Downloads")
        if not os.path.exists(os.path.join(r.env["HOME"], "Downloads", "reading-list.txt")):
            fail("the file is not in Downloads")
        r.key("ctrl+o")
        r.job("xdg-open ", "Control+O opens it with xdg-open")

        # Sending a message.
        r.key("ctrl+n")
        r.expect("FOCUS text|Message", "Control+N: the message box")
        r.type("Hello from the test")
        r.key("Return")
        r.requested("sendMessage", lambda q: q["input_message_content"]["text"]["text"]
                    == "Hello from the test", "Enter sends the message")
        r.expect("SAY Sent.", "sending is said")
        r.key("Escape", "ctrl+End")
        r.expect("FOCUS list item|You, ", "Control+End: the newest, your own")
        r.seen -= 1
        r.expect("Hello from the test", "it is the message just sent")

        # A reply.
        r.key("Up", "Up", "Up", "Up")
        r.expect("FOCUS list item|Alice Example, ", "Up: an older message")
        r.seen -= 1
        r.expect("Great, see you Friday. Edited. Reactions:", "an edited message with a reaction")
        r.key("r")
        r.expect("FOCUS text|Message, replying to Alice Example", "R: the message box, replying")
        r.type("Yes, Friday")
        r.key("Return")
        r.requested("sendMessage", lambda q: (q.get("reply_to") or {}).get("message_id") == M(12),
                    "the reply goes to that message")
        r.expect("SAY Sent.", "the reply is sent")

        # E on someone else's message, then on your own.
        r.key("Escape", "ctrl+End", "Up")
        r.expect("FOCUS list item|You, ", "Up: your first message")
        r.key("Home")
        r.expect("FOCUS list item|Alice Example, ", "Home: the first message")
        r.key("e")
        r.expect("SAY You can only edit your own text messages.", "E on someone else's message")
        r.key("ctrl+End")
        r.expect("FOCUS list item|You, ", "the newest, your reply")
        r.key("e")
        r.expect("FOCUS text|Message, editing your message", "E: editing your message")
        r.type(" at six")
        r.key("Return")
        r.requested("editMessageText", lambda q: q["input_message_content"]["text"]["text"]
                    == "Yes, Friday at six", "Enter saves the edit")
        r.expect("SAY Saved.", "saving is said")

        # Delete, after a question.
        r.key("Escape", "ctrl+End")
        r.expect("FOCUS list item|You, ", "the newest again")
        r.key("Delete")
        time.sleep(0.8)
        r.key("alt+m")
        r.requested("deleteMessages", lambda q: q["revoke"] is False, "Delete for me only")
        r.expect("SAY Message deleted.", "deleting is said")
        r.on("list item|", "the keyboard goes to the message beside it")

        # New messages: the open chat's is read out; another chat's gets a
        # sound and a notice; a muted chat stays quiet.
        r.inject({"@type": "standinNewMessage", "chat_id": ALICE, "id": M(17), "sender": 2,
                  "text": "Are you still there?"})
        r.expect("SAY Alice Example, ", "a new message in the open chat is said")
        r.seen -= 1
        r.expect("Are you still there?", "its words")
        r.requested("viewMessages", lambda q: M(17) in q["message_ids"], "and it is marked read")
        r.inject({"@type": "standinNewMessage", "chat_id": CLUB, "id": M(43), "sender": 3,
                  "text": "Who brings snacks?"})
        r.expect("SOUND message-new-instant", "another chat's message: a sound")
        r.expect("SAY Book Club, from Bob Example: Who brings snacks?", "and a notice")
        r.inject({"@type": "standinNewMessage", "chat_id": BOB, "id": M(32), "sender": 3,
                  "text": "Quiet one"})
        r.never("Quiet one")

        # A voice message: Control+R records, Control+R sends.
        r.key("ctrl+r")
        r.expect("SAY Recording. Control+R sends it", "Control+R: recording is said")
        r.expect("RECORDING started", "the recorder starts")
        r.job("voice-recorder", "the microphone stand-in records")
        time.sleep(1.2)
        r.key("ctrl+r")
        r.requested("sendMessage", lambda q: q["input_message_content"]["@type"]
                    == "inputMessageVoiceNote", "the voice message goes out")
        r.expect("SAY Voice message sent", "sending it is said")
        r.key("ctrl+r")
        r.expect("RECORDING started", "a second recording")
        r.key("Escape")
        r.expect("SAY Voice message thrown away.", "Escape throws a recording away")

        # Every key of a chat has a button too. Alt and the underlined
        # letter presses it, as does Space on it.
        r.key("Home")
        r.expect("FOCUS list item|Alice Example, ", "Home: the first message")
        r.key("alt+g")
        r.expect("SAY Alice Example, ", "Say again (Alt+G) says the selected message")
        r.seen -= 1
        r.expect("Hi Sam! Are you coming", "the first message")
        r.key("alt+l")
        r.expect("SAY This is the first message of the chat.", "Older messages (Alt+L): there are none")
        r.key("alt+e")
        r.expect("SAY You can only edit your own text messages.", "Edit (Alt+E) on someone else's message")
        r.key("alt+r")
        r.expect("FOCUS text|Message, replying to Alice Example", "Reply (Alt+R): the message box, replying")
        r.key("shift+Tab")
        r.expect("FOCUS button|Stop replying", "beside it, a Stop replying button")
        r.key("space")
        r.expect("SAY Reply stopped.", "it stops the reply")
        r.key("Escape")
        r.expect("FOCUS list item|Alice Example, ", "Escape: back to the messages")
        r.key("Down")
        r.expect("FOCUS list item|You, ", "Down: your message")
        r.key("alt+e")
        r.expect("FOCUS text|Message, editing your message", "Edit (Alt+E) on your own message")
        r.key("shift+Tab")
        r.expect("FOCUS button|Stop editing", "beside it, a Stop editing button")
        r.key("space")
        r.expect("SAY Edit stopped.", "it stops the edit")
        r.key("Escape")
        r.expect("FOCUS list item|You, ", "back at your message")
        r.key("alt+d")
        time.sleep(0.8)
        r.key("alt+m")
        r.requested("deleteMessages", lambda q: q["message_ids"] == [M(11)],
                    "Delete (Alt+D) asks first, then deletes")
        r.expect("SAY Message deleted.", "deleting is said")
        r.key("Down", "Down", "Down")
        r.expect("File: reading-list.txt", "the file", kind="FOCUS")
        r.key("alt+a")
        r.expect("SAY Saved in Downloads as reading-list (2).txt.", "Save attachment (Alt+A)")
        r.key("alt+o")
        r.expect("OPEN reading-list.txt", "Open attachment (Alt+O)")
        r.key("Up")
        r.expect("Voice message, 7 seconds", "the voice message", kind="FOCUS")
        r.key("alt+p")
        r.expect("PLAY ", "Play (Alt+P) plays it")
        r.expect("SAY Playing. Escape stops.", "playing is said")
        r.tab_to("button|Stop playing")
        r.key("space")
        r.expect("SAY Stopped.", "the button says Stop playing while it plays, and stops it")
        r.tab_order(["button|Open attachment"])
        r.tab_order(["button|Play"], back=True)
        r.key("alt+w")
        r.expect("FOCUS list item|You, ", "Newest message (Alt+W): the newest, your own")

        # The search, by its buttons.
        r.key("alt+f")
        r.expect("FOCUS text|Search this chat", "Find in this chat (Alt+F): the search box")
        r.type("book")
        r.tab_order(["button|Find|Shortcut: Enter, in the search box."])
        r.key("space")
        r.expect("SAY 2 messages found.", "Find finds")
        r.expect("Bring the book!", "and goes to the newest found", kind="FOCUS")
        r.key("shift+Tab")
        r.expect("FOCUS text|Search this chat", "Shift+Tab: the search box")
        r.tab_order(["button|Find", "button|Next older match"])
        r.key("space")
        r.expect("Hi Sam! Are you coming", "Next older match", kind="FOCUS")
        r.key("shift+Tab")
        r.tab_order(["button|Find", "button|Next older match", "button|Next newer match"])
        r.key("space")
        r.expect("Bring the book!", "Next newer match", kind="FOCUS")
        r.key("shift+Tab", "Tab")
        r.expect("FOCUS button|Find", "the Find button")
        r.key("Escape")
        r.expect("Bring the book!", "Escape on a search button closes the search", kind="FOCUS")
        r.key("alt+f")
        r.expect("FOCUS text|Search this chat", "the search again")
        r.tab_to("button|Close search")
        r.key("space")
        r.expect("Bring the book!", "Close search: back to the messages", kind="FOCUS")

        # Chat info and Shared media of this chat, and throwing a
        # recording away, by their buttons.
        r.key("alt+i")
        r.expect("PAGE info", "Chat info (Alt+I)")
        r.key("Escape")
        r.both("PAGE chat", "Bring the book!", "Escape: back to the chat", kind="FOCUS")
        r.tab_to("button|Shared media")
        r.key("space")
        r.expect("PAGE media", "Shared media, by its button")
        r.key("Escape")
        r.expect("PAGE chat", "Escape: back to the chat")
        r.key("ctrl+r")
        r.expect("SAY Recording.", "recording again")
        r.key("Tab")
        r.expect("FOCUS text|Message", "Tab: the message box")
        r.key("shift+Tab")
        r.expect("FOCUS button|Throw away the voice message", "beside it, Throw away the voice message")
        r.key("space")
        r.expect("SAY Voice message thrown away.", "Throw away the voice message, by its button")

        # Back to chats, and the buttons of the chats.
        r.key("alt+b")
        r.both("PAGE chats", "FOCUS list item|Alice Example", "Back to chats (Alt+B)")
        r.key("alt+m")
        r.expect("PAGE media", "Shared media (Alt+M) of the chat chosen")
        r.key("Escape")
        r.both("PAGE chats", "FOCUS list item|Alice Example", "back")
        r.key("alt+i")
        r.expect("PAGE info", "Chat info (Alt+I) of the chat chosen")
        r.expect("SAY Alice Example A private chat", "it is said")
        r.key("Escape")
        r.both("PAGE chats", "FOCUS list item|Alice Example", "back")
        r.key("Tab")
        r.expect("FOCUS button|Open chat", "Tab: Open chat")
        r.key("space")
        r.expect("PAGE chat", "Open chat opens it")

        # Back to the chats, and help.
        r.key("Escape")
        r.both("PAGE chats", "FOCUS list item|Alice Example", "Escape: back to the chats, at the chat you were in")
        r.key("F1")
        r.expect("FOCUS text|Keys", "F1: the keys")
        r.key("Escape")

        # Shared media of a group, from the chats: the kinds with their
        # counts, the empty ones left out.
        r.key("Down")
        r.expect("FOCUS list item|Book Club", "Down: the group")
        r.key("ctrl+m")
        r.both("PAGE media", "FOCUS list item|Photos", "Control+M: its shared media, the kinds take the keyboard")
        r.requested("getChatMessageCount", lambda q: (q.get("filter") or {}).get("@type") == "searchMessagesFilterVoiceNote",
                    "each kind is counted")
        time.sleep(1)
        r.key("Down")
        r.expect("FOCUS list item|Photos and videos, 1", "Down: no Videos (none), but Photos and videos, 1")
        r.key("Down")
        r.expect("FOCUS list item|Files, 1", "Files, with their count")
        # A button for each kind, one Tab stop, at the kind shown.
        r.key("Tab")
        r.expect("FOCUS toggle button|Files, 1|Shows the files.", "Tab: the buttons of the kinds, at Files")
        r.key("Left")
        r.expect("FOCUS toggle button|Photos and videos, 1", "Left: the kind before")
        r.key("space")
        r.expect("SAY Showing photos and videos.", "Space shows that kind")
        r.requested("searchChatMessages", lambda q: (q.get("filter") or {}).get("@type") == "searchMessagesFilterPhotoAndVideo"
                    and q["chat_id"] == CLUB, "photos and videos are asked for")
        r.tab_order(["text|Search photos and videos", "button|Clear search", "list item|Photo, from Alice Example"])
        r.tab_order(["button|Clear search", "text|Search", "toggle button|Photos and videos, 1"], back=True)
        r.key("Right")
        r.expect("FOCUS toggle button|Files, 1", "Right: the next kind")
        r.key("Return")
        r.expect("SAY Showing files.", "Enter shows it")
        r.key("Tab")
        r.expect("FOCUS text|Search files", "Tab: the Search box")
        r.key("Tab")
        r.expect("FOCUS button|Clear search", "Tab: Clear search")
        r.key("Tab")
        r.expect("FOCUS list item|minutes.pdf, 250 kilobytes, from Alice Example, ",
                 "Tab: the files, name, size, who and when")
        r.requested("searchChatMessages", lambda q: (q.get("filter") or {}).get("@type") == "searchMessagesFilterDocument"
                    and q["chat_id"] == CLUB, "found with searchChatMessages and its filter")
        r.key("ctrl+s")
        r.expect("SAY Saved in Downloads as minutes.pdf.", "Control+S saves it in Downloads")
        if not os.path.exists(os.path.join(r.env["HOME"], "Downloads", "minutes.pdf")):
            fail("minutes.pdf is not in Downloads")
        r.key("ctrl+o")
        r.expect("OPEN minutes.pdf", "Control+O opens it with the usual program")
        r.key("F1")
        r.expect("FOCUS text|Keys", "F1: the keys of Shared media")
        r.key("Escape")
        r.tab_order(["button|Clear search", "text|Search", "toggle button|Files, 1", "list item|Files, 1"],
                    back=True)

        # A link: its title and address; Control+L copies it, Enter opens it.
        r.key("Down", "Return")
        r.expect("FOCUS list item|Sona Book Club, https://sonalinux.com/book-club, from Bob Example",
                 "Links: the title and the address")
        r.key("ctrl+l")
        r.expect("COPIED https://sonalinux.com/book-club", "Control+L copies the link")
        r.expect("SAY Link copied", "copying is said")
        r.key("Return")
        r.expect("OPEN https://sonalinux.com/book-club", "Enter opens the link")
        # The buttons for the selected item.
        r.key("alt+l")
        r.expect("COPIED https://sonalinux.com/book-club", "Copy link (Alt+L)")
        r.key("alt+o")
        r.expect("OPEN https://sonalinux.com/book-club", "Open (Alt+O) opens the link")
        r.key("alt+s")
        r.expect("SAY A link has no file to save. Control+L copies it.", "Save (Alt+S) on a link says why not")
        r.key("alt+p")
        r.expect("SAY Only voice messages and music play here.", "Play (Alt+P) on a link says why not")
        r.key("alt+n")
        r.expect("SAY Sona Book Club, https://sonalinux.com/book-club", "Say again (Alt+N)")

        # Music, by its kind's button; it plays here, and Escape stops it.
        r.tab_order(["button|Clear search", "text|Search", "toggle button|Links, 1"], back=True)
        r.key("Right")
        r.expect("FOCUS toggle button|Music, 1", "Right: Music")
        r.key("space")
        r.expect("SAY Showing music.", "shown")
        r.tab_order(["text|Search music", "button|Clear search",
                     "list item|Reading Music, by The Quiet Band, 3 minutes 5 seconds"])
        r.key("Return")
        r.expect("PLAY ", "Enter plays the music here")
        r.expect("SAY Playing. Escape stops.", "playing is said")
        r.key("Escape")
        r.expect("SAY Stopped.", "Escape stops it")
        r.key("alt+p")
        r.expect("PLAY ", "Play (Alt+P) plays it")
        r.expect("SAY Playing. Escape stops.", "said")
        r.key("alt+p")
        r.expect("SAY Stopped.", "the button, now Stop playing, stops it")
        r.key("alt+s")
        r.expect("SAY Saved in Downloads as reading.mp3.", "Save (Alt+S)")
        r.key("alt+o")
        r.expect("OPEN reading.mp3", "Open (Alt+O)")
        r.key("alt+l")
        r.expect("SAY This has no link.", "Copy link (Alt+L) on music says why not")

        # A voice message: who, when, how long; the end of the list; and
        # Control+G goes to it in the chat.
        r.key("alt+k", "Down", "Return")
        r.expect("FOCUS list item|Voice message from Alice Example, ", "Voice: who sent it, when, its length")
        r.seen -= 1
        r.expect("42 seconds", "and how long it is")
        r.key("F2")
        r.expect("SAY Voice message from Alice Example", "F2 says it again")
        r.key("Down")
        r.expect("SAY That is the end of the list, 1 item.", "the end of the list is said")
        r.key("ctrl+g")
        r.both("PAGE chat", "Voice message, 42 seconds", "Control+G: the chat, at the voice message",
               kind="FOCUS")
        r.key("ctrl+m")
        r.both("PAGE media", "FOCUS list item|Photos", "Control+M in a chat: its kinds")
        r.key("Escape")
        r.both("PAGE chat", "Voice message, 42 seconds", "Escape: back to the chat, at the same message",
               kind="FOCUS")
        r.key("Escape")
        r.both("PAGE chats", "FOCUS list item|Book Club", "and back to the chats")

        # A channel with many files: the empty kinds go, more come as you
        # go down, and the end is said; typing searches.
        r.key("End")
        r.expect("FOCUS list item|Sona News", "End: the channel")
        r.key("ctrl+m")
        r.both("PAGE media", "FOCUS list item|Videos, 1", "with no photos, the first kind is Videos")
        r.key("Down", "Down", "Return")
        r.expect("FOCUS list item|sona-news-25.pdf, 1.5 megabytes, ", "the newest file first")
        r.key("End")
        r.expect("FOCUS list item|sona-news-06.pdf", "End: the last loaded file")
        r.requested("searchChatMessages", lambda q: q["chat_id"] == NEWS and q["from_message_id"] != 0,
                    "near the end, the next page is asked for, from the last one")
        time.sleep(0.5)
        r.key("Down")
        r.expect("FOCUS list item|sona-news-05.pdf", "Down: into the next page")
        r.key("End", "Down")
        r.expect("SAY That is the end of the list, 25 items.", "and the end is said")
        r.key("alt+m")
        r.expect("SAY That is the end of the list, 25 items.", "More (Alt+M) at the end says so too")
        r.key("n")
        r.expect("FOCUS text|Search files", "typing a letter: the Search box")
        r.type("ews-07")
        r.expect("SAY 1 item found.", "what is typed is searched for")
        r.requested("searchChatMessages", lambda q: q["query"] == "news-07", "with searchChatMessages' query")
        r.key("Down")
        r.expect("FOCUS list item|sona-news-07.pdf", "Down: what was found")
        r.key("alt+f")
        r.expect("FOCUS text|Search files", "Alt+F: the Search box")
        r.key("ctrl+f", "Escape")
        r.expect("SAY Search cleared.", "Escape clears the search")
        r.key("alt+c")
        r.expect("SAY The search box is empty.", "Clear search (Alt+C), with nothing to clear")
        r.type("news-05")
        r.expect("SAY 1 item found.", "searching again")
        r.key("alt+c")
        r.expect("SAY Search cleared.", "Clear search (Alt+C) clears it")

        # Search all chats: the same kind, from every chat, and Control+G
        # opens the chat it is in.
        r.key("alt+a")
        r.expect("SAY Searching all your chats.", "Alt+A: Search all chats")
        r.requested("searchMessages", lambda q: (q.get("filter") or {}).get("@type") == "searchMessagesFilterDocument",
                    "found with searchMessages and its filter")
        r.key("alt+k")
        r.expect("FOCUS list item|Files", "Alt+K: the kinds, Files still chosen")
        r.key("Return")
        r.expect("FOCUS list item|reading-list.txt, 2 kilobytes, from Alice Example", "the newest file of all")
        r.key("alt+m")
        r.expect("SAY Loading more.", "More (Alt+M): the next page")
        r.expect("FOCUS list item|sona-news-07.pdf", "the keyboard goes to the first of it")
        r.requested("searchMessages", lambda q: q["offset"] not in ("", None), "from where the first page ended")
        r.key("Home")
        r.expect("FOCUS list item|reading-list.txt", "Home: the newest again")
        r.key("alt+g")
        r.both("PAGE chat", "File: reading-list.txt", "Control+G opens its chat, at that message",
               kind="FOCUS")

        # Chat info of a private chat: about, link and phone; copy the link.
        r.key("ctrl+i")
        r.both("PAGE info", "SAY Alice Example A private chat About: Reads a lot. Loves long novels. "
                 "Link: https://t.me/alice_example Phone: +1 555 555 0102", "Control+I: the chat's info, said")
        r.key("alt+l")
        r.expect("COPIED https://t.me/alice_example", "Alt+L copies the link")
        r.key("Escape")
        r.both("PAGE chat", "File: reading-list.txt", "Escape: back to the chat", kind="FOCUS")
        r.key("Escape")
        r.expect("PAGE chats", "and to the chats")

        # A group's info and members; Enter opens a private chat.
        r.key("Home", "Down")
        r.expect("FOCUS list item|Book Club", "the group again")
        r.key("ctrl+i")
        r.expect("SAY Book Club A group About: We read a book a month. Link: https://t.me/+BookClub123 3 members",
                 "the group's info")
        r.tab_order(["button|Copy the link|Copies the chat's link, to give to someone. Shortcut: Control+L.",
                     "button|Shared media", "list item|Alice Example, owner",
                     "button|Open a chat with this member", "button|More members", "button|Back"])
        r.key("alt+r")
        r.expect("SAY That is the end of the list, 3 members.", "More members (Alt+R), with no more")
        r.tab_order(["button|More members", "button|Open a chat with this member",
                     "list item|Alice Example, owner"], back=True)
        r.key("Down", "Down")
        r.expect("FOCUS list item|You", "the members: you too")
        r.key("Down")
        r.expect("SAY That is the end of the list, 3 members.", "the end of the members")
        r.key("Up")
        r.expect("FOCUS list item|Bob Example, admin", "an admin says so")
        r.key("Return")
        r.requested("createPrivateChat", lambda q: q["user_id"] == BOB, "Enter: the private chat")
        r.expect("PAGE chat", "it opens")
        r.key("Escape")
        r.expect("PAGE chats", "back to the chats")

        # A channel's subscribers, a page at a time.
        r.key("End")
        r.expect("FOCUS list item|Sona News", "the channel")
        r.key("ctrl+i")
        r.expect("SAY Sona News A channel About: News about Sona Linux. Link: https://t.me/sonanews "
                 "61 subscribers", "the channel's info")
        r.key("Tab", "Tab", "Tab")
        r.expect("FOCUS list item|You, owner", "its subscribers")
        r.key("Down")
        r.expect("FOCUS list item|Reader 1, online", "who is online says so")
        r.key("alt+r")
        r.expect("SAY Loading more.", "More members (Alt+R)")
        r.expect("FOCUS list item|Reader 25", "the next page, the keyboard at its first")
        r.requested("getSupergroupMembers", lambda q: q["offset"] == 25, "the next page of members")
        r.key("End")
        r.expect("FOCUS list item|Reader 49", "End: the last loaded")
        r.requested("getSupergroupMembers", lambda q: q["offset"] == 50, "near the end, the last page")
        time.sleep(0.5)
        r.key("End")
        r.expect("FOCUS list item|Reader 60", "the last subscriber")
        r.key("Down")
        r.expect("SAY That is the end of the list, 61 subscribers.", "the end of the list, of subscribers")
        r.key("alt+r")
        r.expect("SAY That is the end of the list, 61 subscribers.", "More members at the end says so")
        r.key("alt+o")
        r.requested("createPrivateChat", lambda q: q["user_id"] == 1060,
                    "Open a chat with this member (Alt+O)")
        r.expect("PAGE chat", "the private chat opens")
        r.expect("FOCUS text|Message", "it has no messages yet: the message box")
        r.key("Escape")
        r.both("PAGE chats", "FOCUS list item|Sona News", "Escape: with no messages, back to the chats")

        # The menu has both.
        r.key("alt+t")
        time.sleep(0.5)
        r.key("m")
        r.expect("PAGE media", "the Telegram menu (F10), Shared media")
        r.key("Escape")
        r.both("PAGE chats", "FOCUS list item|Sona News", "and back")

        # Settings: starting when you log in, off and on again.
        login_entry = os.path.join(r.env["XDG_CONFIG_HOME"], "autostart", "sona-telegram.desktop")
        r.key("alt+t")
        time.sleep(0.5)
        r.key("s")
        r.expect("FOCUS toggle button|Speak new messages: All chats", "Settings, at a box with a name")
        r.tab_order(["check box|Play a sound for new messages",
                     "check box|Start when you log in|Then you hear new messages with the window closed."])
        r.key("space", "Escape")
        r.expect("SAY Sona Telegram does not start when you log in any more.", "switched off, and said")
        with open(login_entry) as f:
            if "Hidden=true" not in f.read():
                fail("the login entry is not switched off")
        r.key("alt+t")
        time.sleep(0.5)
        r.key("s")
        r.expect("FOCUS toggle button|Speak new messages: All chats", "Settings again")
        r.key("alt+l", "Escape")
        r.expect("SAY Sona Telegram starts when you log in.", "switched on again")
        if os.path.exists(login_entry):
            fail("the package's own login entry should count again")

        # Closing the window: it keeps running, and notices still come.
        win = r.focus()
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                     "x11_close.py"), win], env=r.env, check=True)
        r.expect("SPEAK Sona Telegram keeps running", "closing says it keeps running")
        r.inject({"@type": "standinNewMessage", "chat_id": ALICE, "id": M(18), "sender": 2,
                  "text": "Ping while closed"})
        r.expect("SPEAK Message from Alice Example: Ping while closed",
                 "with the window closed, the notice is spoken")
        r.job("spd-say -P message -- Message from Alice Example: Ping while closed",
              "through speech-dispatcher's stand-in, with no screen reader here")
        if app.poll() is not None:
            fail("it stopped when the window closed")

        # Starting it again brings the window back; Control+Q quits.
        again = r.start(command)
        again.wait(TIMEOUT)
        r.focus()
        r.key("ctrl+q")
        app.wait(TIMEOUT)
        r.requested("close", what="Control+Q closes TDLib and quits")

        # The login entry, logged in: it keeps running with no window, and
        # new messages are spoken.
        bg = r.start(command + ["--background"])
        time.sleep(3)
        if bg.poll() is not None:
            fail("--background stopped although you are logged in")
        print("ok: --background keeps running while you are logged in")
        if r.xdo("search", "--onlyvisible", "--name", "^Sona Telegram$"):
            fail("--background opened a window")
        r.inject({"@type": "standinNewMessage", "chat_id": CLUB, "id": M(44), "sender": 2,
                  "text": "Started at login"})
        r.expect("SPEAK Book Club, from Alice Example: Started at login",
                 "started at login, a new message is spoken")
        app = bg

        # Opened from there: the window comes forward. Log out.
        again = r.start(command)
        again.wait(TIMEOUT)
        r.focus()
        r.expect("FOCUS list item|Book Club, 2 unread", "opened from the background: the chats, newest first")
        r.key("alt+t", "l")
        time.sleep(0.8)
        r.key("alt+l")
        r.requested("logOut", what="Log out, after a question")
        r.expect("FOCUS text|Phone number", "after logging out: the phone number again")
        r.key("ctrl+q")
        app.wait(TIMEOUT)
        print("ok: Control+Q quits")

        # The login entry: with no session, it stops at once.
        bg = r.start(command + ["--background"])
        try:
            bg.wait(TIMEOUT)
        except subprocess.TimeoutExpired:
            fail("--background kept running with nobody logged in")
        print("ok: --background stops when nobody is logged in")
        if ApiStandin.asked != 2:
            fail("Sona's API ID was fetched %d times, not 2" % ApiStandin.asked)
        print("ok: once saved, it is never fetched again")
        print("PASS")
    finally:
        r.stop()
        if getattr(r, "api_server", None):
            r.api_server.shutdown()


if __name__ == "__main__":
    main()
