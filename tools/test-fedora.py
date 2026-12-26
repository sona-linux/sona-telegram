#!/usr/bin/env python3
"""Builds, installs and tries Sona Telegram on a real Fedora, in a hidden
virtual machine that is thrown away afterwards.

    python3 tools/test-fedora.py [--release 45] [--keep] [--rpm-out FOLDER]
                                 [--skip-window] [--rpm FILE]

It needs only qemu-system-x86_64, qemu-img, ssh, scp, ssh-keygen, git and
Python. On NixOS:

    env -u DISPLAY -u WAYLAND_DISPLAY nix shell nixpkgs#qemu nixpkgs#openssh \\
        -c python3 tools/test-fedora.py

What it does, in this order:

  1. Fedora's own Cloud image (downloaded once into
     ~/.cache/sona-telegram-fedora and checked against Fedora's list of
     checksums) starts from a copy, with no window and no sound.
  2. The RPM is built there with rpmbuild from this checkout, as it is
     (committed or not). --rpm FILE tries a finished RPM instead.
  3. It is installed with dnf, so everything it needs has to come from
     Fedora's own repositories, TDLib too.
  4. The unit tests run with Fedora's own Python, GTK and GStreamer.
  5. Fedora's real TDLib is loaded by the program, and gets as far as
     asking for a phone number (tests/real_tdlib.py).
  6. The window test (tests/ui_test.py) goes through the window by
     keyboard, on a hidden display, with the stand-in TDLib.
  7. The installed program starts as a person would start it, with the
     real TDLib, and must reach the page that asks for the phone number.
  8. A made-up newer version is put into a package source of the test's
     own, and has to arrive through each program that updates a Fedora
     (tests/fedora_updates.py), at last with a restart, as Fedora's Software
     program does it.

Steps 4 to 7 run at the same time.

It never logs in to Telegram. The machine reaches the internet only for
Fedora's packages, Sona's API ID and Telegram's own greeting.

--rpm-out FOLDER puts the RPM it built there. --keep leaves the machine's
folder, for a look at its console.log.
"""

import argparse
import hashlib
import http.server
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MIRROR = "https://dl.fedoraproject.org/pub/fedora/linux/releases/%s/Cloud/x86_64/images/"
CACHE = os.path.expanduser("~/.cache/sona-telegram-fedora")
KEY = "02C0CA37DAB0A236A024829D5012C26FA4DA0243"    # packaging/fedora/RPM-GPG-KEY-sona


def say(words):
    print(time.strftime("%H:%M:%S ") + words, flush=True)


def fail(words):
    say("FAIL: " + words)
    raise SystemExit(1)


def image(release):
    """Fedora's Cloud image, from the cache or downloaded and checked."""
    os.makedirs(CACHE, exist_ok=True)
    known = sorted(f for f in os.listdir(CACHE)
                   if re.fullmatch(r"Fedora-Cloud-Base-Generic-%s-[0-9.]+\.x86_64\.qcow2" % release, f))
    if known:
        return os.path.join(CACHE, known[-1])
    base = MIRROR % release
    with urllib.request.urlopen(base, timeout=60) as r:
        listing = r.read().decode()
    name = re.search(r'href="(Fedora-Cloud-Base-Generic-%s-[0-9.]+\.x86_64\.qcow2)"' % release, listing)
    sums = re.search(r'href="(Fedora-Cloud-%s-[0-9.]+-x86_64-CHECKSUM)"' % release, listing)
    if not name or not sums:
        fail("no Cloud image for Fedora %s at %s" % (release, base))
    with urllib.request.urlopen(base + sums.group(1), timeout=60) as r:
        want = re.search(r"SHA256 \(%s\) = ([0-9a-f]{64})" % re.escape(name.group(1)), r.read().decode())
    if not want:
        fail("Fedora's list of checksums does not have " + name.group(1))
    target = os.path.join(CACHE, name.group(1))
    say("downloading " + name.group(1))
    digest = hashlib.sha256()
    with urllib.request.urlopen(base + name.group(1), timeout=60) as r, open(target + ".part", "wb") as f:
        while True:
            block = r.read(1 << 20)
            if not block:
                break
            digest.update(block)
            f.write(block)
    if digest.hexdigest() != want.group(1):
        os.remove(target + ".part")
        fail("the image is not what Fedora's checksum says")
    os.rename(target + ".part", target)
    return target


class Seed(http.server.BaseHTTPRequestHandler):
    """Tells the new machine its name and who may log in (cloud-init)."""
    files = {}

    def do_GET(self):
        body = Seed.files.get(self.path)
        self.send_response(200 if body is not None else 404)
        self.end_headers()
        if body is not None:
            self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Machine:
    def __init__(self, release, memory=4096, cores=4, folder=""):
        self.release = release
        self.memory = memory
        self.cores = cores
        self.dir = folder or tempfile.mkdtemp(prefix="tgf-", dir="/tmp")
        self.proc = None

    def start(self):
        base = image(self.release)
        disk = os.path.join(self.dir, "disk.qcow2")
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", base, disk, "30G"],
                       check=True)
        key = os.path.join(self.dir, "key")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", key], check=True)
        with open(key + ".pub") as f:
            public = f.read().strip()
        Seed.files = {
            "/meta-data": "instance-id: %s\nlocal-hostname: fedora-test\n" % os.path.basename(self.dir),
            "/user-data": "#cloud-config\nssh_authorized_keys:\n  - %s\n" % public,
            "/vendor-data": "",
        }
        self.seed = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Seed)
        threading.Thread(target=self.seed.serve_forever, daemon=True).start()
        self.port = free_port()
        self.login_key = key
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        self.proc = subprocess.Popen([
            "qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-m", str(self.memory),
            "-smp", str(self.cores), "-display", "none", "-monitor", "none",
            "-serial", "file:" + os.path.join(self.dir, "console.log"),
            "-drive", "file=%s,if=virtio,cache=unsafe" % disk,
            "-netdev", "user,id=n,hostfwd=tcp:127.0.0.1:%d-:22" % self.port,
            "-device", "virtio-net-pci,netdev=n", "-device", "virtio-rng-pci",
            "-smbios", "type=1,serial=ds=nocloud;s=http://10.0.2.2:%d/" % self.seed.server_address[1],
        ], env=env, stdin=subprocess.DEVNULL)
        say("Fedora %s starts (process %d)" % (self.release, self.proc.pid))
        deadline = time.time() + 240
        while time.time() < deadline:
            if self.proc.poll() is not None:
                fail("the machine stopped while it started")
            if self.run("true", quiet=True, check=False, timeout=15) == 0:
                break
            time.sleep(2)
        else:
            fail("the machine never let me in (see console.log)")
        self.run("cloud-init status --wait >/dev/null 2>&1; cat /etc/fedora-release")

    def ssh_options(self):
        return ["-i", self.login_key, "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=10", "-o", "BatchMode=yes",
                "-o", "ServerAliveInterval=15"]

    def run(self, command, check=True, quiet=False, timeout=1800):
        """A command in the machine; its exit code."""
        args = ["ssh"] + self.ssh_options() + ["-p", str(self.port), "fedora@127.0.0.1", command]
        try:
            r = subprocess.run(args, stdin=subprocess.DEVNULL, timeout=timeout,
                               stdout=subprocess.DEVNULL if quiet else None,
                               stderr=subprocess.DEVNULL if quiet else None)
            code = r.returncode
        except subprocess.TimeoutExpired:
            code = 124
        if check and code != 0:
            fail("this did not work in the machine (%d): %s" % (code, command))
        return code

    def read(self, command, timeout=600):
        args = ["ssh"] + self.ssh_options() + ["-p", str(self.port), "fedora@127.0.0.1", command]
        try:
            return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  timeout=timeout, check=False).stdout.strip()
        except subprocess.TimeoutExpired:
            return ""

    def restart(self):
        """Restarts the machine, and waits until people can log in again. While
        updates are installed nobody can: after them it restarts once more."""
        boot = "cat /proc/sys/kernel/random/boot_id"
        before = self.read(boot)
        self.run("sudo systemctl reboot", check=False, quiet=True, timeout=30)
        deadline = time.time() + 300
        while time.time() < deadline:
            time.sleep(2)
            if self.read(boot, timeout=15) not in ("", before):
                return
        fail("the machine did not come back from its restart (see console.log)")

    def together(self, checks):
        """Runs commands at the same time, {what: command}. Says how each
        ended, and all that a failed one said. The names of the failed."""
        def one(what, command):
            args = ["ssh"] + self.ssh_options() + ["-p", str(self.port), "fedora@127.0.0.1", command]
            r = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, errors="replace", timeout=1200, check=False)
            lines = r.stdout.strip().splitlines()
            if r.returncode == 0:
                say("ok: %s: %s" % (what, lines[-1] if lines else ""))
            else:
                say("NOT RIGHT: %s:\n%s" % (what, "\n".join(lines[-60:])))
                wrong.append(what)
        wrong = []
        threads = [threading.Thread(target=one, args=item) for item in checks.items()]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return wrong

    def build_tools(self, top):
        """What building the RPM needs: for the RPM itself, and for the newer ones of the test of updates."""
        self.run("sudo dnf -y -q install rpm-build rpmlint dnf5-plugins >/dev/null")
        self.run("sudo dnf -y -q builddep %s/packaging/fedora/sona-telegram.spec >/dev/null" % top)

    def copy_in(self, *paths):
        subprocess.run(["scp", "-q", "-r"] + self.ssh_options() + ["-P", str(self.port)] + list(paths)
                       + ["fedora@127.0.0.1:"], check=True, stdin=subprocess.DEVNULL)

    def copy_out(self, pattern, folder):
        os.makedirs(folder, exist_ok=True)
        subprocess.run(["scp", "-q"] + self.ssh_options() + ["-P", str(self.port),
                       "fedora@127.0.0.1:" + pattern, folder], check=True, stdin=subprocess.DEVNULL)

    def stop(self, keep=False):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()       # this machine's own process, nothing else
            try:
                self.proc.wait(20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if getattr(self, "seed", None):
            self.seed.shutdown()
        if keep:
            say("the machine's folder stays: " + self.dir)
        else:
            shutil.rmtree(self.dir, ignore_errors=True)


def source(folder):
    """This checkout as it is, committed or not, for rpmbuild."""
    names = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                           check=True, capture_output=True).stdout.decode().split("\0")
    names = [n for n in names if n and os.path.exists(os.path.join(ROOT, n))]
    with open(os.path.join(ROOT, "sona_telegram", "__init__.py")) as f:
        version = re.search(r'__version__ = "([^"]+)"', f.read()).group(1)
    top = "sona-telegram-" + version
    target = os.path.join(folder, top + ".tar.gz")
    subprocess.run(["tar", "-C", ROOT, "-czf", target, "--transform", "s,^,%s/," % top] + names, check=True)
    return version, target


def main():
    ap = argparse.ArgumentParser(description="Tries Sona Telegram on a real Fedora, in a hidden machine.")
    ap.add_argument("--release", default="45")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--rpm-out", default="")
    ap.add_argument("--rpm", default="", help="try this finished RPM, instead of building one")
    ap.add_argument("--skip-window", action="store_true")
    args = ap.parse_args()
    m = Machine(args.release)
    ok = False
    try:
        m.start()
        version, tarball = source(m.dir)
        m.copy_in(tarball)
        m.run("tar xzf sona-telegram-%s.tar.gz" % version)
        top = "sona-telegram-%s" % version
        if args.rpm:
            say("trying the finished RPM " + os.path.basename(args.rpm))
            m.copy_in(args.rpm)
            rpm = os.path.basename(args.rpm)
        else:
            say("building the RPM")
            m.build_tools(top)
            m.run("rpmbuild --quiet -bb --define '_sourcedir %%{getenv:HOME}' --define '_rpmdir %%{getenv:HOME}/rpms' "
                  "%s/packaging/fedora/sona-telegram.spec" % top)
            m.run("cp rpms/noarch/*.rpm . && rpmlint --ignore-unused-rpmlintrc "
                  "-r %s/packaging/fedora/rpmlintrc sona-telegram-*.noarch.rpm" % top)
            rpm = os.path.basename(m.read("ls sona-telegram-%s-*.noarch.rpm" % version))
            if args.rpm_out:
                m.copy_out(rpm, args.rpm_out)
                say("the RPM is at " + os.path.join(args.rpm_out, rpm))
        say("installing it with dnf")
        m.run("sudo dnf -y -q install ./%s >/dev/null" % shlex.quote(rpm))
        m.run("rpm -q sona-telegram tdlib gtk3 python3-gobject")
        m.run("rpm -V sona-telegram")
        if not m.read("for i in $(seq 30); do rpmkeys --list | grep -i %s && break; sleep 1; done" % KEY):
            fail("Fedora does not know Sona's key after the installation")
        say("ok: Fedora knows Sona's key now")
        said = m.read("sona-telegram --version")
        if said != "sona-telegram " + version:
            fail("it says %r, not version %s" % (said, version))
        say("ok: it starts and says its version, " + version)

        checks = {
            # As in the package's own build: no accessibility bus, no display.
            "the unit tests, with Fedora's own Python, GTK and GStreamer":
                "env NO_AT_BRIDGE=1 python3 -m unittest discover -s tests",
            "Fedora's real TDLib": "python3 -u tests/real_tdlib.py",
        }
        if not args.skip_window:
            m.run("sudo dnf -y -q install xorg-x11-server-Xvfb openbox xdotool xclip dbus-daemon dejavu-sans-fonts "
                  ">/dev/null")
            checks["the window, by keyboard"] = "python3 -u tests/ui_test.py tests/standin_td.py"
            checks["the installed program, with the real TDLib"] = "python3 -u tests/first_start.py"
        wrong = m.together({what: "cd %s && %s" % (top, how) for what, how in checks.items()})
        if wrong:
            fail("; ".join(wrong))
        say("do new versions arrive?")
        if args.rpm:
            m.build_tools(top)      # only now: a finished RPM has to do without them until here
        m.run("sudo touch /run/sona-telegram-test-machine; cd %s && python3 -u tests/fedora_updates.py" % top)
        m.restart()
        if m.read("rpm -q --qf '%{release}' sona-telegram") != "99":
            m.run("sudo journalctl -b -1 --no-pager | grep -i 'dnf\\|offline\\|update' | tail -40", check=False)
            fail("the new version was not installed at the restart")
        say("ok: the new version was installed at the restart")
        ok = True
        say("PASS: Sona Telegram %s on Fedora %s" % (version, args.release))
    finally:
        m.stop(keep=args.keep or not ok and bool(os.environ.get("KEEP_FAILED")))


if __name__ == "__main__":
    sys.exit(main())
