#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Do new versions arrive on Fedora? In the hidden machine of
tools/test-fedora.py only: it changes the system it runs on.

    python3 tests/fedora_updates.py

It makes an old and a new package from this checkout, with a key made for this
test in the place of Sona's, and a package source like the one on
sonalinux.com, with packaging/fedora/publish.sh. Installing the old package
has to tell Fedora the key. Then each program that updates a Fedora has to
bring the new one, and nobody may be asked about the key:

  - dnf, in a terminal;
  - dnf's own service, the way GNOME's Software program asks it for updates
    that are installed at the next restart;
  - PackageKit, the way of KDE's Discover and others.

And what must not happen: a package is not taken when somebody else signed it,
when it was changed on the way, or when it is not signed; and when the source
can't be reached or is wrong, the updates of Fedora itself go on.

At the end the new version is ready for a restart. tools/test-fedora.py does
that, and looks whether it was installed.
"""

import functools
import getpass
import http.server
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "/etc/yum.repos.d/sona.repo"
KEY = "/etc/pki/rpm-gpg/RPM-GPG-KEY-sona"
OFFLINE = "/usr/lib/sysimage/libdnf5/offline"
OLD, NEW = "1", "99"        # release numbers
PORT = 8099
MARK = "/run/sona-telegram-test-machine"    # only that hidden machine has it
RIGHTS = "/etc/polkit-1/rules.d/49-sona-telegram-test.rules"
# As if the person sat at that computer: then dnf's service needs no password
# for updates from sources that check their packages.
RULE = """polkit.addRule(function (action, subject) {
    if (action.id == "org.rpm.dnf.v0.rpm.execute_trusted_transaction" && subject.user == "%s")
        return polkit.Result.YES;
});
"""
wrong = []


def run(*words, **more):
    r = subprocess.run(words, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       errors="replace", timeout=900, check=False, **more)
    return r.returncode, r.stdout


def need(*words, how=run, **more):
    code, said = how(*words, **more)
    if code:
        sys.exit("did not work (%d): %s\n%s" % (code, " ".join(words), said[-3000:]))
    return said.strip()


def patient(*words):
    """For rpm, where the test only prepares something. It gives up at once
    when another program has the list of packages, and a package that was just
    installed may be telling Fedora the key."""
    for _ in range(50):
        code, said = run(*words)
        if "transaction lock" not in said:
            break
        time.sleep(0.2)
    return code, said


def check(good, what, said=""):
    print("%s: %s" % ("ok" if good else "NOT RIGHT", what), flush=True)
    if not good:
        print(said[-3000:], flush=True)
        wrong.append(what)


def installed():
    return need("rpm", "-q", "--qf", "%{release}", "sona-telegram")


class Key:
    """A key ring as publish.sh wants it."""

    def __init__(self, work, name):
        self.folder = os.path.join(work, "keys-" + name.replace(" ", "-"))
        self.public = os.path.join(self.folder, "public")
        ring = os.path.join(self.folder, "gnupg")
        os.makedirs(ring, mode=0o700)
        env = dict(os.environ, GNUPGHOME=ring)
        # The same kind of key as Sona's.
        need("gpg", "--batch", "--passphrase", "", "--quick-gen-key", "A test of " + name, "ed25519", "sign", "never",
             env=env)
        said = need("gpg", "--batch", "--list-secret-keys", "--with-colons", env=env)
        self.fingerprint = re.search(r"^fpr:+([0-9A-F]{40}):", said, re.M).group(1)
        with open(os.path.join(self.folder, "fingerprint"), "w") as f:
            f.write(self.fingerprint + "\n")
        with open(self.public, "w") as f:
            f.write(need("gpg", "--batch", "--armor", "--export", self.fingerprint, env=env) + "\n")

    def known(self):
        return self.fingerprint.lower() in need("rpmkeys", "--list").lower()

    def forget(self):
        patient("sudo", "rpmkeys", "--delete", self.fingerprint.lower())


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


class Source:
    """A package source like the one on sonalinux.com."""

    def __init__(self, work):
        self.work = work
        self.folder = os.path.join(work, "repo")
        serve = functools.partial(Quiet, directory=self.folder)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), serve)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    def publish(self, rpm, key):
        """Made by publish.sh itself, only not sent anywhere."""
        packaging = os.path.join(self.work, "packaging")
        shutil.rmtree(packaging, ignore_errors=True)
        shutil.copytree(os.path.join(TOP, "packaging", "fedora"), packaging)
        shutil.copy(key.public, os.path.join(packaging, "RPM-GPG-KEY-sona"))
        made = os.path.join(self.work, "made")
        need(os.path.join(packaging, "publish.sh"), "--dry-run", rpm,
             env=dict(os.environ, SONA_FEDORA_KEYS=key.folder, SONA_FEDORA_OUT=made, SONA_FEDORA_HOST="nobody.invalid"))
        shutil.rmtree(self.folder, ignore_errors=True)
        shutil.copytree(made, self.folder)
        self.package = os.path.join(self.folder, "packages", os.path.basename(rpm))

    def swap(self, rpm):
        """Another package under the same name, and the list says it is right:
        what somebody could do who got into the server."""
        shutil.copy(rpm, self.package)
        os.remove(os.path.join(self.folder, "sona-telegram.rpm"))
        need("createrepo_c", "--quiet", "--general-compress-type=gz", self.folder)


class Updating:
    def __init__(self, old, key):
        self.old, self.key = old, key

    def back(self, port=PORT):
        """The old package freshly installed, nothing remembered of the source."""
        self.key.forget()
        need("sudo", "rpm", "-U", "--oldpackage", "--replacepkgs", "--nosignature", self.old, how=patient)
        need("sudo", "sed", "-i", "s|^baseurl=.*|baseurl=http://127.0.0.1:%d/|" % port, REPO)
        run("sudo", "systemctl", "stop", "dnf5daemon-server", "packagekit")
        for cache in ("/var/cache/libdnf5", "/var/cache/dnf5daemon-server", "/var/cache/PackageKit", OFFLINE):
            need("sudo", "find", os.path.dirname(cache), "-path", cache + "/*", "-delete")
        for _ in range(100):
            if self.key.known():
                break
            time.sleep(0.2)
        assert installed() == OLD

    def dnf(self):
        # An answer to a question about a key would be "no".
        code, said = run("sudo", "dnf", "--refresh", "--assumeno", "upgrade", "sona-telegram")
        if "Is this ok" in said.split("Transaction Summary")[0]:
            return False, "asked before the updates were shown:\n" + said
        code, said = run("sudo", "dnf", "-y", "upgrade", "sona-telegram")
        return code == 0 and "OpenPGP key" not in said and installed() == NEW, said

    def service(self):
        """As GNOME's Software: the update is fetched and tested, and
        installed at the next restart."""
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)

        def call(path, what, args):
            face, method = what.rsplit(".", 1)
            return bus.call_sync("org.rpm.dnf.v0", path, "org.rpm.dnf.v0." + face, method, args, None,
                                 Gio.DBusCallFlags.NONE, 100000, None)
        try:
            session = call("/org/rpm/dnf/v0", "SessionManager.open_session", GLib.Variant("(a{sv})", ({},)))[0]
            call(session, "rpm.Rpm.upgrade", GLib.Variant("(asa{sv})", (["sona-telegram"], {})))
            todo, _result = call(session, "Goal.resolve", GLib.Variant("(a{sv})", ({},)))
            call(session, "Goal.do_transaction", GLib.Variant("(a{sv})", ({"offline": GLib.Variant("b", True)},)))
        except GLib.Error as e:
            return False, e.message
        said = str(todo) + run("sudo", "cat", OFFLINE + "/offline-transaction-state.toml")[1]
        return "'release': '%s'" % NEW in said and 'status = "ready"' in said, said

    def packagekit(self):
        code, said = run("sudo", "pkcon", "--plain", "--noninteractive", "refresh", "force")
        code, more = run("sudo", "pkcon", "--plain", "--noninteractive", "update", "sona-telegram")
        return code == 0 and installed() == NEW, said + more

    def fedora_goes_on(self):
        """Fedora's own packages can still be had."""
        code, said = run("sudo", "dnf", "-y", "--refresh", "install", "--downloadonly", "tree")
        return code == 0, said


def packages(work, key):
    """This checkout as an old and a new package, with that key."""
    with open(os.path.join(TOP, "packaging", "fedora", "sona-telegram.spec")) as f:
        spec = f.read()
    name = "sona-telegram-" + re.search(r"^Version:\s*(\S+)", spec, re.M).group(1)
    tree = os.path.join(work, name)
    shutil.copytree(TOP, tree, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    shutil.copy(key.public, os.path.join(tree, "packaging", "fedora", "RPM-GPG-KEY-sona"))
    need("tar", "-C", work, "-czf", os.path.join(work, name + ".tar.gz"), name)
    made = []
    for release in OLD, NEW:
        path = os.path.join(work, "%s.spec" % release)
        with open(path, "w") as f:
            f.write(re.sub(r"^Release:.*$", "Release:        " + release, spec, flags=re.M))
        need("rpmbuild", "--quiet", "-bb", "--nocheck", "--define", "_sourcedir " + work,
             "--define", "_rpmdir " + os.path.join(work, "rpms"), path)
        made.append(os.path.join(work, "rpms", "noarch", "%s-%s.noarch.rpm" % (name, release)))
    return made


def main():
    if not os.path.exists(MARK):
        sys.exit("only for the hidden machine of tools/test-fedora.py: it changes the system")
    need("sudo", "dnf", "-y", "-q", "install", "rpm-build", "rpm-sign", "createrepo_c", "gnupg2", "rsync", "PackageKit",
         "dnf5daemon-server", "polkit")
    subprocess.run(["sudo", "tee", RIGHTS], input=RULE % getpass.getuser(), text=True, stdout=subprocess.DEVNULL,
                   check=True)
    # The source file of the package that was there before.
    patient("sudo", "rpm", "-e", "sona-telegram")
    run("sudo", "find", "/etc/yum.repos.d", "-name", "sona.repo*", "-delete")
    with tempfile.TemporaryDirectory() as work:
        key, other = Key(work, "Sona"), Key(work, "somebody else")
        old, new = packages(work, key)
        source = Source(work)
        source.publish(new, key)
        u = Updating(old, key)
        ways = (("dnf", u.dnf), ("dnf's service, as GNOME's Software uses it", u.service),
                ("PackageKit, as KDE's Discover uses it", u.packagekit))
        u.back()
        said = run("sudo", "journalctl", "-u", "sona-packages-key", "--no-pager")[1]
        check(key.known(), "installing the package tells Fedora the key", said)
        for what, how in ways:
            u.back()
            good, said = how()
            check(good, "a new version comes with " + what, said)
        with open(REPO) as f:
            check("127.0.0.1:%d" % PORT in f.read(), "what a person changed in the source file stays after an update")

        changed = os.path.join(work, "changed.rpm")
        shutil.copy(source.package, changed)
        with open(changed, "r+b") as f:
            f.seek(-1, 2)
            last = f.read(1)
            f.seek(-1, 2)
            f.write(bytes([last[0] ^ 1]))
        source.publish(new, other)
        foreign = os.path.join(work, "foreign.rpm")
        shutil.copy(source.package, foreign)
        for rpm, what in (foreign, "somebody else signed"), (changed, "was changed"), (new, "has no signature"):
            source.publish(new, key)
            source.swap(rpm)
            for way, how in ways:
                u.back()
                good, said = how()
                check(not good and installed() == OLD, "a package that %s is not taken: %s" % (what, way), said)
        good, said = u.fedora_goes_on()
        check(good, "and Fedora's own packages still come", said)
        u.back(port=PORT + 1)
        good, said = u.fedora_goes_on()
        check(good, "a source that can't be reached: Fedora's own packages still come", said)

        source.publish(new, key)
        u.back()
        good, said = u.service()
        check(good and os.path.islink("/system-update"), "a new version is ready for the restart", said)
    if wrong:
        sys.exit("%d things about updates are not right" % len(wrong))
    print("new versions arrive")


if __name__ == "__main__":
    main()
