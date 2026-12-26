# Several accounts: their folders, which ones there are, and what the
# program does when one comes or goes. No display, no Telegram.

import ast
import glob
import os
import re
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import helpers

from sona_telegram import config

try:
    from sona_telegram import app
    from sona_telegram.account import Account
    HAVE = True
except (ImportError, ValueError):
    HAVE = False


class Folders(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tg-accounts-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        env = mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.tmp + "/data", "XDG_STATE_HOME": self.tmp + "/state",
                                           "XDG_CONFIG_HOME": self.tmp + "/config"})
        env.start()
        self.addCleanup(env.stop)

    def login(self, number):
        base = os.path.join(config.account_dir(number), "database")
        os.makedirs(base)
        open(os.path.join(base, "td.binlog"), "w").close()

    def test_the_first_is_where_it_always_was(self):
        self.assertEqual(config.account_dir(1), os.path.join(self.tmp, "data", "sona-telegram"))
        self.assertEqual(config.positions_path(1), os.path.join(self.tmp, "state", "sona-telegram", "positions.json"))
        self.assertEqual(config.account_dir(2), os.path.join(self.tmp, "data", "sona-telegram", "accounts", "2"))
        self.assertNotEqual(config.positions_path(1), config.positions_path(2))

    def test_which_are_there(self):
        self.assertEqual(config.accounts_here(), [])
        os.makedirs(os.path.join(config.account_dir(1), "database"))
        self.assertEqual(config.accounts_here(), [], "an empty folder is no login")
        self.login(3)
        self.assertEqual(config.accounts_here(), [3])
        shutil.rmtree(os.path.join(config.account_dir(1), "database"))
        self.login(1)
        self.login(12)
        self.login(2)
        for name in ("0", "1", "02", "x", "123"):       # not ours
            os.makedirs(os.path.join(config.data_dir(), "accounts", name, "database", "x"))
        self.assertEqual(config.accounts_here(), [1, 2, 3, 12])

    def test_a_number_for_one_more(self):
        self.assertEqual(config.free_number([1]), 2)
        self.assertEqual(config.free_number([]), 1)
        self.assertEqual(config.free_number([1, 2, 4]), 3)
        self.login(2)
        self.assertEqual(config.free_number([1]), 3, "there is a login, though nobody knows of it")

    def test_one_that_goes_leaves_nothing(self):
        for number in (1, 2):
            self.login(number)
            config.Positions(config.positions_path(number)).put(5, 6)
        config.remove_account(1)
        self.assertEqual(config.accounts_here(), [2])
        self.assertFalse(os.path.exists(config.positions_path(1)))
        self.assertTrue(os.path.exists(config.positions_path(2)))
        config.remove_account(2)
        self.assertFalse(os.path.exists(config.account_dir(2)))
        self.assertFalse(os.path.exists(config.positions_path(2)))
        self.assertTrue(os.path.isdir(config.data_dir()))
        config.remove_account(2)        # once more is fine


@unittest.skipUnless(HAVE, "GTK is not here")
class Several(Folders):
    """The program with made-up accounts, and a window that only writes
    down what it is told."""

    def program(self, *numbers, window=True):
        a = app.App()
        a.settings = config.Settings()
        a.library = SimpleNamespace(execute=lambda q: None)
        a.said = []
        a.tell = a.said.append
        a.quit = lambda: a.said.append("quit")
        a.check_online = lambda: None
        a.hold = a.release = lambda: None
        a.asked = []
        started = mock.patch.object(Account, "start", lambda self, _library: a.asked.append((self.number, "start")))
        started.start()
        self.addCleanup(started.stop)
        for n in numbers:
            self.login(n)
            a.accounts.append(self.account(a, n))
        a.account = a.accounts[0]
        if window:
            a.window = SimpleNamespace(locked=False, clear=lambda: a.said.append("cleared"), accounts_changed=lambda: None,
                                       other_account=lambda: a.said.append("shows %d" % a.account.number))
        return a

    def account(self, a, n, name="Sam"):
        one = Account(a, n)
        one.client = SimpleNamespace(stop=lambda: a.asked.append((n, "stop")),
                                     request=lambda q, callback=None: a.asked.append((n, q["@type"])))
        one.model.auth = {"@type": "authorizationStateReady"}
        one.model.me = 5
        one.model.users[5] = {"id": 5, "first_name": name, "phone_number": "1555555010%d" % n}
        return one

    def test_how_many(self):
        a = self.program(1, 2)
        self.assertTrue(a.room_for_more())
        a = self.program(4, 5, 6)
        self.assertFalse(a.room_for_more())
        a.accounts[1].model.options["is_premium"] = True
        self.assertTrue(a.room_for_more(), "one more with Premium")
        for one in a.accounts:
            one.model.options["is_premium"] = True
        a.accounts = a.accounts * 2
        self.assertFalse(a.room_for_more(), "never more than six")

    def test_answers_for_the_account_before_do_not_come(self):
        a = self.program(1, 2)
        waiting, got = [], []
        for one in a.accounts:
            one.client.request = lambda q, callback=None: waiting.append(callback)
        a.client.request({"@type": "getMe"}, got.append)
        a.show_account(a.accounts[1])
        a.client.request({"@type": "getMe"}, got.append)
        a.client.request({"@type": "getMe"})
        # (and asking to be online, or not)
        waiting = [w for w in waiting if w]
        waiting[0]("for the first")
        waiting[1]("for the second")
        self.assertEqual(got, ["for the second"])

    def test_going_to_another(self):
        a = self.program(1, 2)
        a.accounts[0].online = True
        a.show_account(a.accounts[1])
        self.assertEqual(a.said, ["cleared", "shows 2"])
        self.assertIn((1, "setOption"), a.asked)
        self.assertEqual(a.settings["account"], 2)
        a.show_account(a.accounts[1])
        self.assertEqual(a.said, ["cleared", "shows 2"], "it is there already")

    def test_adding_and_thinking_better_of_it(self):
        a = self.program(1)
        a.add_account()
        added = a.account
        self.assertEqual((added.number, added.adding, len(a.accounts)), (2, True, 2))
        self.assertEqual(a.settings["account"], 1, "not before you are logged in")
        added.client = SimpleNamespace(request=lambda q, _c=None: a.asked.append((2, q["@type"])), stop=lambda: None)
        a.stop_adding()
        self.assertEqual(a.account.number, 1)
        self.assertIn((2, "destroy"), a.asked)
        a.closed(added)
        self.assertEqual([x.number for x in a.accounts], [1])
        self.assertEqual(a.said, ["cleared", "shows 2", "cleared", "shows 1"], "nothing is told about it")
        self.assertFalse(os.path.exists(config.account_dir(2)))

    def test_logged_in(self):
        a = self.program(1)
        a.add_account()
        a.account.model.auth = {"@type": "authorizationStateReady"}
        a.logged_in(a.account)
        self.assertFalse(a.account.adding)
        self.assertEqual(a.settings["account"], 2)

    def test_one_of_several_is_logged_out(self):
        a = self.program(1, 2, 3)
        a.settings["asked_to_join"] = [[-5, "Club", 1], [-6, "Choir", 1, 2]]
        a.settings["passcode"] = "a hash"
        a.accounts[1].last_name = "Sam"
        a.closed(a.accounts[1])
        self.assertEqual(a.said, ["Telegram logged this computer out of the account Sam. Log in again to use it here."])
        self.assertEqual([x.number for x in a.accounts], [1, 3])
        self.assertEqual(a.settings["asked_to_join"], [[-5, "Club", 1]])
        self.assertEqual(a.settings["passcode"], "a hash", "it is for the others too")
        self.assertEqual(config.accounts_here(), [1, 3])
        # The one that you see, by you.
        a.said.clear()
        a.account.logging_out, a.account.last_name = True, "Alex"
        a.closed(a.account)
        self.assertEqual(a.said, ["Logged out of Alex.", "cleared", "shows 3"])

    def test_all_are_logged_out(self):
        """One after the other, and also while a question is open, when
        none of them can go at once."""
        for open_question in (False, True):
            a = self.program(1, 2)
            a.settings["passcode"] = "a hash"
            a.log_out_all()
            later = []
            with mock.patch.object(app.Gtk, "grab_get_current", lambda x=open_question: x or None), \
                    mock.patch.object(app.GLib, "timeout_add", lambda _t, f: later.append(f)):
                for one in list(a.accounts):
                    a.closed(one)
            self.assertEqual(len(later), 2 if open_question else 0)
            for look in later:
                self.assertFalse(look(), "done")
            self.assertEqual(len(a.accounts), 1)
            self.assertEqual(a.settings["passcode"], "", "nobody is left whose messages it keeps")
            self.assertEqual(a.asked[-1], (a.account.number, "start"), "ready for a new login")
            self.assertFalse(any("Telegram logged" in x for x in a.said))
            for n in (1, 2):
                config.remove_account(n)

    def test_the_only_one_is_logged_out(self):
        a = self.program(1)
        a.settings["passcode"] = "a hash"
        a.closed(a.account)
        self.assertEqual(a.said, ["Telegram logged this computer out. Log in again to use it here.", "cleared"])
        self.assertEqual((a.settings["passcode"], a.asked[-1]), ("", (1, "start")))
        a = self.program(2, window=False)
        a.closed(a.account)
        self.assertEqual(a.said[-1], "quit", "in the background: nothing to listen for")

    def test_a_login_that_was_never_finished(self):
        """The computer went off on the login page of one more account."""
        a = self.program(1, 2)
        a.not_logged_in(a.accounts[1])
        self.assertIn((2, "destroy"), a.asked)
        a.closed(a.accounts[1])
        self.assertEqual([x.number for x in a.accounts], [1])
        self.assertEqual(a.said, [])

    def test_the_one_before_goes_while_you_log_in(self):
        """You add one more, and are logged out of the one that you had."""
        a = self.program(1, 2)
        a.show_account(a.accounts[1])
        a.add_account()
        added = a.account
        self.assertEqual(added.before.number, 2)
        a.closed(a.accounts[1])
        self.assertEqual((a.account, added.adding, added.before.number), (added, True, 1), "back is to the other one")
        a.closed(a.accounts[0])
        self.assertEqual((a.accounts, added.adding), ([added], False), "there is nothing to go back to")
        a.stop_adding()
        self.assertEqual(a.account, added)

    def test_quitting(self):
        a = self.program(1, 2)
        a.recorder = a.player = SimpleNamespace(cancel=lambda: None, stop=lambda: None)
        a.talks = [SimpleNamespace(stop=lambda: False)]
        a.window.leave_chat = lambda: None
        a.accounts[1].adding = True
        with mock.patch.object(app.GLib, "timeout_add_seconds", lambda *_a: 0):
            a.quit_all()
        self.assertEqual(a.asked, [(1, "close"), (2, "destroy")])
        a.closed(a.accounts[0])
        self.assertEqual(a.said, [])
        a.closed(a.accounts[1])
        self.assertEqual(a.said, ["quit"])
        self.assertEqual(config.accounts_here(), [1], "the one that you did not log in to is gone")

    def test_quitting_in_a_voice_chat(self):
        """That you hang up, or leave, has a moment to go out."""
        a, later = self.program(1), []
        a.recorder = a.player = SimpleNamespace(cancel=lambda: None, stop=lambda: None)
        a.talks = [SimpleNamespace(stop=lambda: a.asked.append("calls") or False),
                   SimpleNamespace(stop=lambda: a.asked.append("voice chats") or True)]
        a.window.leave_chat = a.window.hide = lambda: None
        self.assertFalse(a.account.online)
        with mock.patch.object(app.GLib, "timeout_add", lambda _ms, do: later.append(do)), \
                mock.patch.object(app.GLib, "timeout_add_seconds", lambda *_a: 0):
            a.quit_all()
            self.assertEqual(a.asked, ["calls", "voice chats"])
            later[0]()
        self.assertEqual(a.asked[2:], [(1, "close")])

    def test_whose_message_it_is(self):
        a = self.program(1, 2)
        a.accounts[1].model.users[5]["first_name"] = "Work"
        for one in a.accounts:
            one.tell("A message.")
        self.assertEqual(a.said, ["A message.", "For Work. A message."])
        self.assertTrue(a.accounts[1].wanted())
        a.settings["all_accounts"] = False
        self.assertFalse(a.accounts[1].wanted())
        self.assertTrue(a.accounts[0].wanted())

    def test_a_message_of_yours_that_could_not_go_out(self):
        a = self.program(1, 2)
        a.window.events = lambda events: a.said.append("the window says it")
        for one in a.accounts:
            one.model.users[5]["first_name"] = "Work"
            one.model.chat = lambda _c: "Club"
            one.model.apply = lambda _u: [("failed", -5, 1, {}, {"code": 400, "message": "CHAT_WRITE_FORBIDDEN"})]
            one.name = lambda: "Work"
            one.on_update({"@type": "updateMessageSendFailed"})
        self.assertEqual(a.said[0], "the window says it")
        self.assertRegex(a.said[1], "^For Work. Your message in Club was not sent. .+")
        self.assertEqual(len(a.said), 2)

    def test_two_with_one_name(self):
        a = self.program(1, 2)
        with mock.patch("sona_telegram.wording.phone_words", lambda phone, _execute: "+" + phone):
            self.assertEqual(a.accounts[0].name(), "Sam, +15555550101")
            a.accounts[1].model.users[5]["first_name"] = "Work"
            self.assertEqual(a.accounts[0].name(), "Sam")
        a.accounts[1].model.users.clear()
        self.assertEqual(a.accounts[1].name(), "The other account")

    def test_groups_that_let_you_in(self):
        """Which of your accounts asked is remembered."""
        a = self.program(1, 2)
        a.accounts[1].model.users[5]["first_name"] = "Work"
        a.sound = lambda: None
        for one in a.accounts:
            one.asked_to_join(-5, "Club")
            one.model.group_of = lambda _c: {"date": 1 << 40}
            one.model.outside = lambda _c: False
            one.model.chat = lambda _c: "Club"
        a.accounts[1].look_let_in(-5)
        self.assertEqual(a.said, ["For Work. You were let in to Club."])
        self.assertEqual([x[3] for x in a.settings["asked_to_join"]], [1])
        # From before there could be several: it was the first one.
        a.settings["asked_to_join"] = [[-5, "Club", 1]]
        a.accounts[1].look_let_in(-5)
        self.assertEqual(len(a.settings["asked_to_join"]), 1)
        a.accounts[0].look_let_in(-5)
        self.assertEqual(a.settings["asked_to_join"], [])


class Names(unittest.TestCase):
    """What one part of the program asks of another is there: a window test
    may never come by a line that a name was changed in."""

    def names(self, path, name):
        with open(os.path.join(os.path.dirname(config.__file__), path), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        found = next(c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == name)
        return {f.name for f in found.body if isinstance(f, ast.FunctionDef)} | {
            n.attr for n in ast.walk(found) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
            and isinstance(n.value, ast.Name) and n.value.id == "self"}

    def test_what_the_window_asks_of_the_program(self):
        there = {"app": self.names("app.py", "App"), "account": self.names("account.py", "Account")}
        there["app"].update(("inhibit", "uninhibit", "get_dbus_connection"))    # GTK's own, of every Gtk.Application
        looked_at = 0
        for path in glob.glob(os.path.join(os.path.dirname(config.__file__), "*.py")):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for of, pattern in (("app", r"\bself\.app\.([a-z_]+)"), ("account", r"\bapp\.account\.([a-z_]+)")):
                for name in re.findall(pattern, text):
                    looked_at += 1
                    self.assertIn(name, there[of], "%s in %s" % (of, os.path.basename(path)))
        self.assertGreater(looked_at, 150)


assert helpers.HERE

if __name__ == "__main__":
    unittest.main()
