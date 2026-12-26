"""What Sona Telegram's window tests share: the program on a hidden
display, against the stand-in TDLib, and the keyboard to go through it.

Everything runs apart from the person's desktop:
  - its own hidden X display (Xvfb), never :0;
  - its own HOME, XDG_RUNTIME_DIR, XDG_CONFIG_HOME, XDG_DATA_HOME,
    XDG_STATE_HOME and XDG_CACHE_HOME in a new folder under /tmp;
  - its own D-Bus session bus, and NO_AT_BRIDGE=1, so no accessibility bus;
  - stand-ins for spd-say, sona-sounds, canberra-gtk-play, xdg-open and the
    voice message player and recorder, which only write down their job;
  - the stand-in TDLib, so nothing reaches Telegram.
It checks all of that before it starts anything, and stops only the
processes it started.

What the window says to the screen reader, and where the keyboard lands
(the role and name a screen reader reads), come from
SONA_TELEGRAM_TEST_LOG. finish(), at the end of a test, makes sure that
the program asked Telegram for nothing that does not exist (standin_td.py
checks each request), and that it wrote no error.
"""

import base64
import glob
import http.server
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def clock_at(hour, minute):
    """A time zone where it is that time of the day now."""
    utc = time.gmtime()
    ahead = (hour * 60 + minute - utc.tm_hour * 60 - utc.tm_min + 720) % 1440 - 720
    return "TST%s%d:%02d" % ("-" if ahead >= 0 else "+", abs(ahead) // 60, abs(ahead) % 60)


# The tests say "today" and "tomorrow": for them it is always three in the
# afternoon, so that they go the same way at every hour of the day.
# TEST_CLOCK=23:55 makes it another time.
os.environ["TZ"] = clock_at(*map(int, os.environ.get("TEST_CLOCK", "15:00").split(":")))
time.tzset()

import standin_world as world  # noqa: E402
import x11  # noqa: E402

FUNCTION_KEYS = [67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 95, 96]     # F1 to F12
TIMEOUT = 20
SETTLED = 0.08          # no new line in the log for so long: it has said all it says about a key
STALLS = random.Random(int(os.environ["TEST_STALLS"])) if os.environ.get("TEST_STALLS") else None
API_ANSWER = {"api_id": 12345, "api_hash": "0123456789abcdef0123456789abcdef"}
# What GTK says that is not about this program: no accessibility bus here,
# no icon theme, no settings daemon.
# What GTK itself writes now and then. The last two: its file dialog, when
# a typed name is taken; and a list of choices taller than the screen.
FINE = ("atk-bridge", "dconf", "GSettings", "icon theme", "Theme parsing", "accessibility bus", "canberra",
        "WIDGET_REALIZED_FOR_EVENT", "owner GtkTreeMenu")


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
        self.problems = os.path.join(self.tmp, "problems.log")
        self.errors = os.path.join(self.tmp, "errors.log")
        self.inject_file = os.path.join(self.tmp, "inject.json")
        self.room_file = os.path.join(self.tmp, "room.txt")
        self.seen = 0
        self.app = None
        self.title = "Sona Telegram"    # of the window
        self.whose = 1                  # the account that what comes from Telegram is for

    # ----- a place of its own -----
    def environment(self):
        env = {}
        for k in ("PATH", "LANG", "LC_ALL", "FONTCONFIG_FILE", "TZ", "TZDIR", "GI_TYPELIB_PATH",
                  "XDG_DATA_DIRS", "GDK_PIXBUF_MODULE_FILE", "PYTHONPATH", "GST_PLUGIN_SYSTEM_PATH_1_0",
                  "SONA_TELEGRAM_TDJSON", "SONA_TELEGRAM_TL", "LIBX11"):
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
        # The voice message player plays for a long time, until stopped, or
        # as long as the file "seconds" says ("never": it can't play it);
        # the recorder writes a little file and waits.
        player = os.path.join(stubs, "voice-player")
        self.play_seconds = os.path.join(self.tmp, "seconds")
        with open(player, "w") as f:
            f.write("#!/bin/sh\necho \"voice-player $*\" >> %s\n"
                    "long=$(cat %s 2>/dev/null || echo 30)\n"
                    "[ \"$long\" != never ] || exit 1\n"
                    "exec sleep \"$long\"\n" % (self.jobs, self.play_seconds))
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
            "SONA_TELEGRAM_CALL_STANDIN": os.path.join(HERE, "standin_engine.py"),
            "STANDIN_LOG": self.requests,
            "STANDIN_PROBLEMS": self.problems,
            "STANDIN_INJECT": self.inject_file,
            "STANDIN_ROOM": self.room_file,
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
        self.config = os.path.join(env["XDG_CONFIG_HOME"], "sona-telegram")
        self.data = os.path.join(env["XDG_DATA_HOME"], "sona-telegram")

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
        self.windows = x11.Display(self.display)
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
        # do on a real desktop. Now and then, on a busy computer, it needs
        # a second try.
        manager = None
        for n in range(200):
            if n == 100 or manager is None or manager.poll() is not None:
                manager = self.start(["openbox", "--sm-disable"] + (["--replace"] if n == 100 else []),
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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

    def program(self, *args):
        """Starts Sona Telegram; what it writes as errors is kept."""
        with open(self.errors, "ab") as f:
            return self.start(self.command + list(args), stderr=f)

    def in_background(self, *accounts):
        """The program starts without its window, as when you log in to the
        computer. When this is over, it knows the chats of these accounts."""
        def asked():
            return [len(self.asked("loadActiveStories", lambda q, n=n: q.get("@account", 1) == n))
                    for n in accounts or (1,)]
        before = asked()
        self.app = self.program("--background")
        self.wait_for(lambda: self.app.poll() is not None or all(a > b for a, b in zip(asked(), before)),
                      "it starts in the background")
        time.sleep(0.5)

    def was_logged_in(self, **settings):
        """As if somebody had logged in before, with these settings."""
        base = os.path.join(self.data, "database")
        for d in (self.config, self.data, base):
            os.makedirs(d, mode=0o700, exist_ok=True)
        with open(os.path.join(self.config, "api.json"), "w") as f:
            json.dump(API_ANSWER, f)
        open(os.path.join(base, "standin-logged-in"), "w").close()
        if settings:
            with open(os.path.join(self.config, "settings.json"), "w") as f:
                json.dump(settings, f)

    def another_login(self, number):
        """As if you had logged in to one more account before."""
        base = os.path.join(self.data, "accounts", str(number), "database")
        os.makedirs(base, mode=0o700)
        open(os.path.join(base, "standin-logged-in"), "w").close()

    def open(self, *args, **settings):
        """The program, logged in, at the list of chats."""
        self.setup()
        self.was_logged_in(**settings)
        self.app = self.program(*args)
        self.focus()
        self.expect("PAGE main", "logged in: the chats")
        self.expect("FOCUS list item|", "a chat has the keyboard")
        # The other chats, the archive and the folders come a moment later.
        time.sleep(0.8)

    def finish(self):
        """The end of a test that went well."""
        asked = open(self.problems, encoding="utf-8").read() if os.path.exists(self.problems) else ""
        if asked:
            fail("requests or answers that are not right:\n" + asked)
        wrote = open(self.errors, encoding="utf-8", errors="replace").read() if os.path.exists(self.errors) else ""
        bad = [line for line in wrote.splitlines() if line.strip() and not any(w in line for w in FINE)]
        if bad:
            fail("the program wrote errors:\n" + wrote[-6000:])
        print("PASS")

    def stop(self):
        for p in reversed(self.procs):
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
        if getattr(self, "api_server", None):
            self.api_server.shutdown()
        if os.environ.get("KEEP_LOGS"):
            shutil.copytree(self.tmp, os.path.join(os.environ["KEEP_LOGS"],
                                                   os.path.basename(sys.argv[0]).split(".")[0]), dirs_exist_ok=True,
                            ignore=lambda d, names: [n for n in names if not n.endswith((".log", ".json"))
                                                     or d != self.tmp])
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ----- driving -----
    def xdo(self, *args):
        return subprocess.run(["xdotool"] + list(args), env=self.env, check=False,
                              capture_output=True, text=True).stdout.strip()

    def focus(self, title=""):
        title = title or "^%s$" % self.title
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            ids = self.xdo("search", "--onlyvisible", "--name", title).split()
            if ids:
                self.xdo("windowactivate", "--sync", ids[-1])
                time.sleep(0.3)
                return ids[-1]
            time.sleep(0.2)
        fail("no window named %r" % title)

    def settle(self, most=0.6):
        """Until the program has said all it says about a key."""
        deadline = time.time() + most
        size, since = -1, time.time()
        while time.time() < deadline:
            try:
                now = os.path.getsize(self.log)
            except OSError:
                now = 0
            if now != size:
                size, since = now, time.time()
            elif time.time() - since >= SETTLED:
                return
            time.sleep(0.02)

    def done(self):
        """Until the program has dealt with the keys, and said all it says
        about them. Without this, what it said before a key would count as
        its answer when the computer has much to do."""
        self.windows.done(TIMEOUT)
        self.settle()

    def key(self, *keys):
        for k in keys:
            # By number: with some keyboard descriptions (Fedora 44's),
            # xdotool sends Alt+F2 when it is asked for F2.
            k = re.sub(r"\bF(\d+)$", lambda m: str(FUNCTION_KEYS[int(m.group(1)) - 1]), k)
            self.stall()
            self.xdo("key", "--clearmodifiers", k)
            self.done()

    def quickly(self, *keys):
        """These keys right after each other, as somebody types who does not
        wait for an answer."""
        self.stall()
        self.xdo("key", "--clearmodifiers", *keys)
        self.done()

    def twice(self, key):
        """A key twice, quickly: some do something else then. (A press
        before that is forgotten after a second.)"""
        time.sleep(1.1)
        self.quickly(key, key)

    def type(self, text):
        self.stall()
        self.xdo("type", "--delay", "15", text)
        self.done()

    def stall(self):
        """TEST_STALLS=NUMBER: now and then the program stands still for a
        moment, as on a computer that has far too much to do; the number
        says when. A test must go the same way then."""
        if STALLS and self.app and self.app.poll() is None and STALLS.random() < 0.2:
            self.stand_still(STALLS.uniform(0.2, 1.5))

    def stand_still(self, seconds):
        """The program does nothing for so long."""
        self.app.send_signal(signal.SIGSTOP)
        threading.Timer(seconds, self.app.send_signal, (signal.SIGCONT,)).start()

    def close_window(self):
        """Closes the window that has the keyboard, as Alt+F4 does."""
        self.windows.close(int(self.focus()))
        self.done()

    def lines(self):
        try:
            with open(self.log, encoding="utf-8") as f:
                return f.read().splitlines()
        except OSError:
            return []

    def expect(self, text, what=None, kind=None):
        """A line with these words, now or soon; the lines before it are
        done with."""
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            new = self.lines()[self.seen:]
            for i, line in enumerate(new):
                if text in line and (kind is None or line.startswith(kind + " ")):
                    self.seen += i + 1
                    print("ok:", what or text)
                    return line
            time.sleep(0.05)
        print("\n".join(self.lines()[-30:]), file=sys.stderr)
        fail("never got %r (%s)" % (text, what or ""))

    def says(self, key, text, what):
        """A key that says how something is, pressed again and again until
        it says this: what it tells of can still be on its way."""
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            self.key(key)
            late = time.time() + 1
            while time.time() < late:
                if any(text in line for line in self.lines()[self.seen:]):
                    self.expect(text, what)
                    return
                time.sleep(0.05)
        self.expect(text, what)

    def both(self, first, second, what, kind=None):
        """Two lines in either order (a page shows, and the keyboard lands
        in it, in the order GTK does them)."""
        start = self.seen
        self.expect(first, what)
        after = self.seen
        self.seen = start
        self.expect(second, what, kind=kind)
        self.seen = max(after, self.seen)

    def never(self, text, seconds=1.5):
        time.sleep(seconds)
        for line in self.lines()[self.seen:]:
            if text in line:
                fail("did not expect %r: %s" % (text, line))
        print("ok: nothing said of %r" % text)

    def asked(self, kind, check=lambda q: True):
        """What Telegram was asked of this kind (or of these kinds, a
        tuple), all of it, in order."""
        try:
            with open(self.requests, encoding="utf-8") as f:
                every = [json.loads(line) for line in f]
        except OSError:
            return []
        kinds = kind if isinstance(kind, tuple) else (kind,)
        return [q for q in every if q.get("@type") in kinds and check(q)]

    def requested(self, kind, check=lambda q: True, what=None):
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            found = self.asked(kind, check)
            if found:
                print("ok:", what or kind)
                return found[-1]
            time.sleep(0.05)
        print("\n".join(json.dumps(q) for q in self.asked(kind)[-5:]), file=sys.stderr)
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
            time.sleep(0.05)
        fail("no stand-in was asked for %r (%s)" % (text, what))

    def inject(self, *objects):
        """Something for the stand-in TDLib, or several things at the same
        moment; when this is over, it has them, and the program too."""
        self.stall()
        with open(self.inject_file, "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(dict({"@account": self.whose}, **obj)) + "\n" for obj in objects))
        with open(self.inject_file, encoding="utf-8") as f:
            here = len(f.readlines())       # (friend.py and people.py write there too)
        deadline = time.time() + TIMEOUT
        while time.time() < deadline and not all(n >= here for n in self.taken()):
            time.sleep(0.02)
        self.done()

    def taken(self):
        """How many of these lines each stand-in has that still runs."""
        out = []
        for path in glob.glob(self.inject_file + ".taken-*"):
            try:
                with open("/proc/%s/stat" % path.rsplit("-", 1)[1]) as f:
                    runs = f.read().rsplit(")", 1)[1].split()[0] not in "ZX"
                with open(path) as f:
                    if runs:
                        out.append(int(f.read() or 0))
            except OSError:
                pass            # it ended
        return out

    # ----- Telegram's side -----
    def new(self, chat_id, number, words, sender=world.ALICE, **more):
        """A message that arrives: words, or its content."""
        self.inject(dict({"@type": "standinNewMessage", "chat_id": chat_id, "id": world.M(number), "sender": sender,
                          "more": more}, **({"text": words} if isinstance(words, str) else {"content": words})))

    def gone(self, chat_id, *numbers):
        """Messages that somebody deleted for everyone."""
        self.inject({"@type": "updateDeleteMessages", "chat_id": chat_id, "message_ids": [world.M(n) for n in numbers],
                     "is_permanent": True, "from_cache": False})

    def connection(self, state):
        self.inject({"@type": "updateConnectionState", "state": {"@type": "connectionState" + state}})

    def they(self, what, **more):
        """What the other side of a call does; see standin_calls.py."""
        self.inject(dict({"@type": "standinCall", "what": what}, **more))

    def their_engine(self, words, call=1):
        """The other side's sound; see standin_engine.py."""
        self.inject({"@type": "updateNewCallSignalingData", "call_id": call,
                     "data": base64.b64encode(words.encode()).decode()})

    def voice(self, what, chat_id=world.CLUB, **more):
        """What the others do in a voice chat; see standin_voice.py."""
        self.inject(dict({"@type": "standinVoice", "what": what, "chat_id": chat_id}, **more))

    def room(self, words):
        """What the sound of a voice chat says; see standin_engine.py."""
        with open(self.room_file, "a", encoding="utf-8") as f:
            f.write(words + "\n")

    def fail_next(self, kind, message, code=400):
        """The next request of this kind goes wrong."""
        self.inject({"@type": "standinFail", "kind": kind, "message": message, "code": code})
        time.sleep(0.4)

    def answer_next(self, kind, answer):
        """What the next request of this kind gets."""
        self.inject({"@type": "standinAnswer", "kind": kind, "answer": answer})
        time.sleep(0.4)

    def world_is(self, what, value, key=None):
        """A part of the made-up world is another now, and nobody is told."""
        self.inject(dict({"@type": "standinSet", "what": what, "value": value}, **({} if key is None else {"key": key})))
        time.sleep(0.4)

    def premium(self, on=True):
        """You have Telegram Premium now, or not any more."""
        self.inject({"@type": "updateOption", "name": "is_premium",
                     "value": {"@type": "optionValueBoolean", "value": on}})
        time.sleep(0.4)

    def slow(self, kind, on=True):
        """Telegram takes its time with this kind of request, or goes on."""
        self.inject({"@type": "standinHold", "kind": kind, "on": on})
        time.sleep(0.4)

    def last_focus(self):
        return next((x[6:] for x in reversed(self.lines()) if x.startswith("FOCUS ")), "")

    def on(self, name, what, window=""):
        """The keyboard is on name now, however it got there."""
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            if self.last_focus().startswith(name) and self.xdo("getwindowfocus", "getwindowname") == (
                    window or self.title):
                print("ok: " + what)
                self.seen = len(self.lines())
                return
            time.sleep(0.05)
        fail("the keyboard is not on %r but on %r (%s)" % (name, self.last_focus(), what))

    def tab_order(self, names, back=False):
        for name in names:
            self.key("shift+Tab" if back else "Tab")
            self.expect("FOCUS " + name, "Tab reaches " + name)

    def press_to(self, key, name, limit=60, what=None):
        """Presses a key until the keyboard is on something with name."""
        if name not in self.last_focus():
            self.settle()       # a window that closed may still say its last
        for _ in range(limit):
            if name in self.last_focus():
                print("ok:", what or "%s reaches %s" % (key, name))
                self.seen = len(self.lines())
                return
            before = len(self.lines())
            self.key(key)
            # A busy computer is slow to answer: a second press then would
            # go one too far.
            late = time.time() + 0.5
            while len(self.lines()) == before and time.time() < late:
                time.sleep(0.02)
        print("\n".join(self.lines()[-30:]), file=sys.stderr)
        fail("%s never reached %r, the keyboard is on %r" % (key, name, self.last_focus()))

    def tab_to(self, name, back=False, limit=30):
        """Tab (or Shift+Tab) until the keyboard is on name."""
        self.key("shift+Tab" if back else "Tab")
        self.press_to("shift+Tab" if back else "Tab", name, limit, "Tab reaches " + name)

    def go_round(self):
        """All the Tab stops, from here round to here."""
        first = self.last_focus()
        out = [first]
        for _ in range(40):
            self.key("Tab")
            if self.last_focus() == first:
                break
            out.append(self.last_focus())
        return out

    def press(self, name):
        """The button with this name in the row the keyboard is in, or in
        the one after the list it is in."""
        if not self.last_focus().startswith("button|"):
            self.key("Tab")
        while name not in self.last_focus():
            before = self.last_focus()
            self.key("Left")
            if self.last_focus() == before:
                break
        self.press_to("Right", "button|" + name, 12)
        self.key("space")

    def button(self, name, back=False):
        """Tab to a button of the page, and press it."""
        self.tab_to("button|" + name, back)
        self.key("space")

    def options(self, *names):
        """An entry of More options, the button by the chat's name."""
        self.tab_to("button|More options", back=True)
        self.choose(*names, key="space")

    def sure(self, name):
        """A question: the keyboard is on Cancel; Shift+Tab to the answer."""
        self.expect("FOCUS button|Cancel", "asks first")
        self.tab_to("button|" + name, back=True)
        self.key("Return")

    # ----- going places -----
    def follow(self, address):
        """A link that another program hands over."""
        self.program(address).wait(TIMEOUT)

    def at(self, words, key="Down"):
        self.press_to(key, "list item|" + words, what="at " + words)

    def to_chat(self, name):
        """The keyboard to a chat in the list of chats."""
        self.key("alt+1")
        self.key("Home")
        self.press_to("Down", "list item|" + name, what="at the chat " + name)

    def open_chat(self, name):
        """Opens a chat, or goes to the one that is open."""
        self.to_chat(name)
        start = len(self.lines())
        self.key("Return")
        self.expect("FOCUS list item|", "opened %s, a message has the keyboard" % name)
        wrong = [x for x in self.lines()[start:] if x.startswith("FOCUS list|Messages in ")
                 and x.split(" in ", 1)[1] != name.split(",")[0]]
        if wrong:
            fail("another chat opened, not %s: %s" % (name, wrong))

    def wait_for(self, check, what):
        deadline = time.time() + TIMEOUT
        while not check():
            if time.time() > deadline:
                fail("it never came to this: " + what)
            time.sleep(0.05)
        print("ok:", what)

    def to_box(self):
        """The keyboard to the message box (Alt+D there goes back)."""
        if not self.last_focus().startswith("text|Message"):
            self.key("alt+d")
            self.expect("FOCUS text|Message", "Alt+D: the message box")

    def choose_file(self, path):
        """A file, in GTK's dialog: a slash opens the box for its name."""
        self.expect("|Files", "the files", "FOCUS")
        self.type("/")
        self.expect("FOCUS text|", "a box for the name of the file")
        self.type(path[1:])
        self.key("Return")

    def settings_page(self, name):
        """Opens a page of the settings, from anywhere."""
        self.key("ctrl+comma")
        self.key("Home")
        self.press_to("Down", "list item|" + name, 14)
        self.key("Return")
        self.expect("TITLE " + name, "the settings page " + name)

    def choose(self, *names, key="Menu"):
        """Opens the menu here, and chooses an entry of it, or of a menu
        in it. Without a key, a menu is open already."""
        if key:
            self.key(key)
            self.expect("FOCUS menu item|", "a menu")
        else:
            deadline = time.time() + TIMEOUT
            while not self.last_focus().startswith("menu item|"):
                if time.time() > deadline:
                    fail("no menu is open, the keyboard is on %r" % self.last_focus())
                time.sleep(0.05)
        for n, name in enumerate(names):
            for _ in range(40):
                if self.last_focus().startswith("menu item|" + name):
                    break
                self.key("Down")
            else:
                fail("the menu has no %r, but %s" % (name, " | ".join(dict.fromkeys(
                    x[16:].split("|")[0] for x in self.lines()[-40:] if x.startswith("FOCUS menu item|")))))
            self.key("Right" if n < len(names) - 1 else "Return")
        self.expect("MENU closed", "chose %s in the menu" % ", ".join(names))

    def entries(self, key="Menu"):
        """The words of a menu, which is closed again."""
        if key:
            self.key(key)
        self.expect("FOCUS menu item|", "a menu")
        out = [self.last_focus()[10:]]
        for _ in range(40):
            self.key("Down")
            now = self.last_focus()[10:]
            if now == out[0]:
                break
            out.append(now)
        self.key("Escape")
        self.expect("MENU closed", "closed again")
        return [w.split("|")[0] for w in out]


def through(r, *parts):
    """The parts of a test, one after the other. PARTS=one,two runs just
    those, while you work on them."""
    only = [n for n in os.environ.get("PARTS", "").split(",") if n]
    for part in parts:
        if not only or part.__name__ in only:
            print("--", part.__name__)
            part(r)


def main(run, doc):
    """A test file's main: run(r) goes through the window."""
    if len(sys.argv) < 2:
        fail(doc)
    r = Run(sys.argv[1], sys.argv[2:] or ["sona-telegram"])
    try:
        run(r)
        r.finish()
    finally:
        r.stop()


__all__ = ["ApiStandin", "Run", "fail", "main", "through", "world"]
