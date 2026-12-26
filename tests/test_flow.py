# Logging in, the chats, and the messages of a chat, against the stand-in
# TDLib with its scripted JSON updates. No window, no network.

import http.server
import json
import os
import shutil
import stat
import tempfile
import threading
import unittest

import helpers
from sona_telegram import config, model, td, wording
from standin_world import ALICE, BOB, BOT, CLUB, DAVE, M, NEWS, TALK, USERS


class Flow(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="sona-telegram-test-")
        self.s = helpers.Session(self.folder)

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def auth(self):
        return self.s.model.auth.get("@type")

    def test_login_steps_and_errors(self):
        s = self.s
        s.start()
        self.assertEqual(self.auth(), "authorizationStateWaitPhoneNumber")
        bad = s.ask({"@type": "setAuthenticationPhoneNumber", "phone_number": "12"})
        self.assertEqual(bad["@type"], "error")
        self.assertIn("country code", wording.error_words(bad))
        s.ask({"@type": "setAuthenticationPhoneNumber", "phone_number": "+1 555 555 0100"})
        self.assertEqual(self.auth(), "authorizationStateWaitCode")
        self.assertEqual(s.ask({"@type": "checkAuthenticationCode", "code": "1"})["message"],
                         "PHONE_CODE_INVALID")
        s.ask({"@type": "checkAuthenticationCode", "code": "12345"})
        self.assertEqual(self.auth(), "authorizationStateWaitPassword")
        self.assertEqual(s.model.auth.get("password_hint"), "a fruit")
        self.assertEqual(s.ask({"@type": "checkAuthenticationPassword", "password": "apple"})["message"],
                         "PASSWORD_HASH_INVALID")
        s.ask({"@type": "checkAuthenticationPassword", "password": "banana"})
        self.assertEqual(self.auth(), "authorizationStateReady")
        self.assertEqual(s.model.me, 1)
        # Logging out ends in Closed, and nothing of the account stays.
        s.ask({"@type": "loadChats", "chat_list": {"@type": "chatListMain"}, "limit": 100})
        self.assertTrue(s.model.chats)
        s.ask({"@type": "logOut"})
        self.assertEqual(self.auth(), "authorizationStateClosed")
        self.assertEqual(s.model.chats, {})
        self.assertEqual(s.model.users, {})

    def test_chat_list(self):
        s = self.s
        s.log_in()
        m = s.model
        # The pinned one first, then by the time of the last message.
        self.assertEqual(m.listed(), [CLUB, ALICE, USERS, BOT, TALK, BOB, NEWS])
        s.ask({"@type": "loadChats", "chat_list": {"@type": "chatListArchive"}, "limit": 100})
        self.assertEqual(m.listed("archive"), [DAVE])
        self.assertRegex(m.chat_words(ALICE), r"^Alice Example, 2 new messages\. File: reading-list\.txt, "
                                              r"2 kilobytes: The list for next month\. ")
        self.assertRegex(m.chat_words(BOB), r"^Bob Example, muted\. Muted chat message\. ")
        self.assertRegex(m.chat_words(CLUB), r"^Book Club, group, pinned, 1 new message, 1 mention\. Bob Example: Ch")
        self.assertRegex(m.chat_words(NEWS), r"^Sona News, channel\. Sona News: hello\. ")
        self.assertRegex(m.chat_words(BOT), r"^Quiz Bot, bot\. ")
        self.assertTrue(m.is_private(ALICE) and not m.is_private(CLUB))
        self.assertEqual((m.kind(NEWS), m.kind(CLUB), m.kind(TALK)), ("channel", "group", "group"))
        self.assertTrue(m.is_forum(USERS) and not m.is_forum(CLUB))
        self.assertTrue(m.is_bot(BOT) and not m.is_bot(ALICE))
        self.assertTrue(m.is_muted(BOB) and not m.is_muted(ALICE))
        # Muted for every group by Telegram's own setting for groups.
        s.client.on_update({"@type": "updateScopeNotificationSettings",
                            "scope": {"@type": "notificationSettingsScopeGroupChats"},
                            "notification_settings": {"mute_for": 100}})
        self.assertTrue(m.is_muted(CLUB) and not m.is_muted(ALICE))

    def test_who_may_write_where(self):
        s = self.s
        s.log_in()
        m = s.model
        self.assertFalse(m.can_write(ALICE))        # nothing stands against it
        self.assertFalse(m.can_write(CLUB))
        self.assertFalse(m.can_write(NEWS))         # your own channel
        self.assertTrue(m.may(NEWS, "can_change_info"))
        self.assertFalse(m.may(ALICE, "can_change_info"))

    def test_what_somebody_is_doing(self):
        s = self.s
        s.log_in()
        typing = {"@type": "updateChatAction", "chat_id": CLUB, "sender_id": {
            "@type": "messageSenderUser", "user_id": ALICE}, "action": {"@type": "chatActionTyping"}}
        s.client.on_update(typing)
        self.assertIn("Alice Example is typing", s.model.chat_words(CLUB))
        s.client.on_update(dict(typing, action={"@type": "chatActionCancel"}))
        self.assertNotIn("typing", s.model.chat_words(CLUB))

    def history(self, chat):
        s = self.s
        s.model.open_chat = chat
        s.model.messages = {}
        while True:
            # As the real TDLib: a few at a time, the first time just one.
            got = s.ask({"@type": "getChatHistory", "chat_id": chat,
                         "from_message_id": min(s.model.messages, default=0),
                         "offset": 0, "limit": 50, "only_local": False})
            if not got["messages"]:
                return
            s.model.add_history(chat, got["messages"])

    def test_messages_and_read_position(self):
        s = self.s
        s.log_in()
        self.history(ALICE)
        m = s.model
        rows = [m.message_words(x) for x in m.sorted_messages()]
        self.assertEqual(len(rows), 6)
        self.assertRegex(rows[0], r"^Alice Example: Hi Sam! Are you coming to the book club\? Received ")
        self.assertRegex(rows[2], r"Edited\. Received .*\. Reactions: \U0001F44D 1, yours$")
        self.assertRegex(rows[3], r"^You, not seen: Replying to Alice Example\. Bring the book! Sent ")
        self.assertIn("Voice message, 7 seconds", rows[4])
        self.assertIn("Forwarded from Bob Example. File: reading-list.txt, 2 kilobytes: The list for next month. ",
                      rows[5])
        # The first unread one is where the chat opens.
        self.assertEqual(m.first_unread(ALICE)["id"], M(14))
        self.assertEqual(m.unread_up_to(ALICE, M(15)), [M(14), M(15)])
        # Reading them marks them read.
        s.ask({"@type": "viewMessages", "chat_id": ALICE, "message_ids": [M(14), M(15)],
               "source": {"@type": "messageSourceChatHistory"}, "force_read": True})
        self.assertEqual(m.chats[ALICE]["unread_count"], 0)
        self.assertIsNone(m.first_unread(ALICE))
        self.assertTrue(m.chat_words(ALICE).startswith("Alice Example. File"))

    def test_voice_note_and_attachment(self):
        s = self.s
        s.log_in()
        self.history(ALICE)
        voice = s.model.find(M(14))
        self.assertTrue(model.is_voice(voice))
        f, name = model.attachment(voice)
        self.assertEqual(name, "voice-message-%d.ogg" % M(14))
        got = s.ask({"@type": "downloadFile", "file_id": f["id"], "priority": 16, "offset": 0,
                     "limit": 0, "synchronous": True})
        self.assertTrue(os.path.exists(got["local"]["path"]))
        doc, name = model.attachment(s.model.find(M(15)))
        self.assertEqual(name, "reading-list.txt")
        self.assertIsNone(model.attachment(s.model.find(M(10)))[0])

    def test_what_can_be_edited(self):
        s = self.s
        s.log_in()
        self.history(ALICE)
        what, text = model.editable(s.model.find(M(13)))        # your own words
        self.assertEqual((what, text["text"]), ("text", "Bring the book!"))
        self.assertEqual(model.editable(s.model.find(M(10))), ("", None))       # Alice's
        photo = {"is_outgoing": True, "content": {"@type": "messagePhoto"}}
        self.assertEqual(model.editable(photo)[0], "caption")
        sticker = {"is_outgoing": True, "content": {"@type": "messageSticker"}}
        self.assertEqual(model.editable(sticker), ("", None))

    def test_send_reply_edit_delete(self):
        s = self.s
        s.log_in()
        self.history(ALICE)
        s.events = []
        s.ask({"@type": "sendMessage", "chat_id": ALICE,
               "reply_to": {"@type": "inputMessageReplyToMessage", "message_id": M(10)},
               "input_message_content": {"@type": "inputMessageText",
                                         "text": {"@type": "formattedText", "text": "See you there"}}})
        kinds = [e[0] for e in s.events]
        self.assertIn("new", kinds)
        self.assertIn("sent", kinds)
        sent = [e for e in s.events if e[0] == "sent"][0][3]
        words = s.model.message_words(s.model.find(sent["id"]))
        self.assertIn("Replying to Alice Example. See you there. Sent ", words)
        s.ask({"@type": "editMessageText", "chat_id": ALICE, "message_id": sent["id"],
               "input_message_content": {"@type": "inputMessageText",
                                         "text": {"@type": "formattedText", "text": "See you at five"}}})
        words = s.model.message_words(s.model.find(sent["id"]))
        self.assertIn("See you at five. Edited", words)
        # An edit of someone else's message is refused by Telegram.
        self.assertEqual(s.ask({"@type": "editMessageText", "chat_id": ALICE, "message_id": M(10),
                                "input_message_content": {"@type": "inputMessageText", "text": {
                                    "@type": "formattedText", "text": "No"}}})["@type"], "error")
        s.events = []
        s.ask({"@type": "deleteMessages", "chat_id": ALICE, "message_ids": [M(11)], "revoke": True})
        self.assertIn(("deleted", ALICE, [M(11)]), s.events)
        self.assertIsNone(s.model.find(M(11)))

    def test_new_message_arriving(self):
        s = self.s
        s.log_in()
        self.history(ALICE)
        s.events = []
        s.td.standin.inject({"@type": "standinNewMessage", "chat_id": CLUB, "id": M(143),
                             "sender": ALICE, "text": "Who brings snacks?"})
        s.td.standin.inject({"@type": "standinNewMessage", "chat_id": BOB, "id": M(1132),
                             "sender": BOB, "text": "Quiet one"})
        s.td.standin.inject({"@type": "standinNewMessage", "chat_id": ALICE, "id": M(1133),
                             "sender": ALICE, "text": "Here now"})
        s.pump()
        new = [e[1] for e in s.events if e[0] == "new"]
        self.assertEqual([x["chat_id"] for x in new], [CLUB, BOB, ALICE])
        club, bob, alice = new
        # Notices: a group, a muted chat, the open chat.
        self.assertEqual(s.model.notice(club, "all"), (True, True))
        self.assertEqual(s.model.notice(club, "private"), (True, False))
        self.assertEqual(s.model.notice(club, "off"), (True, False))
        self.assertEqual(s.model.notice(bob, "all"), (False, False))
        self.assertEqual(s.model.notice(alice, "private"), (True, True))
        self.assertEqual(s.model.notice_words(club), "Book Club, from Alice Example: Who brings snacks?")
        self.assertEqual(s.model.notice_words(alice), "Message from Alice Example: Here now")
        # The open chat has it; its row is the first under the pinned one.
        self.assertIsNotNone(s.model.find(M(1133)))
        self.assertIsNone(s.model.find(M(143)))
        self.assertEqual(s.model.listed()[:2], [CLUB, ALICE])
        self.assertTrue(s.model.chat_words(CLUB).startswith(
            "Book Club, group, pinned, 2 new messages, 1 mention. Alice Example: Who"))

    def test_edit_and_delete_from_elsewhere(self):
        s = self.s
        s.log_in()
        self.history(ALICE)
        s.events = []
        s.client.on_update({"@type": "updateMessageContent", "chat_id": ALICE, "message_id": M(10),
                            "new_content": {"@type": "messageText",
                                            "text": {"@type": "formattedText", "text": "Hi Sam, changed"}}})
        s.client.on_update({"@type": "updateMessageEdited", "chat_id": ALICE, "message_id": M(10),
                            "edit_date": 5})
        self.assertIn(("changed", ALICE, M(10)), s.events)
        words = s.model.message_words(s.model.find(M(10)))
        self.assertIn("Hi Sam, changed. Edited. Received ", words)
        s.client.on_update({"@type": "updateDeleteMessages", "chat_id": ALICE,
                            "message_ids": [M(12)], "is_permanent": True, "from_cache": False})
        self.assertIsNone(s.model.find(M(12)))
        # The reply to it now says it replied to an earlier message.
        self.assertIn("Replying to an earlier message", s.model.message_words(s.model.find(M(13))))
        # Messages only dropped from TDLib's cache are not gone.
        s.client.on_update({"@type": "updateDeleteMessages", "chat_id": ALICE,
                            "message_ids": [M(10)], "is_permanent": False, "from_cache": True})
        self.assertIsNotNone(s.model.find(M(10)))


class Pipe(unittest.TestCase):
    """The stand-in in a program of its own, the way the window test uses it."""

    def test_pipe(self):
        folder = tempfile.mkdtemp(prefix="sona-telegram-pipe-")
        self.addCleanup(shutil.rmtree, folder, True)
        os.environ["SONA_TELEGRAM_TD_STANDIN"] = os.path.join(helpers.HERE, "standin_td.py")
        self.addCleanup(os.environ.pop, "SONA_TELEGRAM_TD_STANDIN")
        t = td.transport()
        self.assertIsInstance(t, td.Pipe)
        number = t.new_client()
        self.addCleanup(t.stop)
        t.send(number, {"@type": "getOption", "name": "version", "@extra": "x"})
        whose, first = t.receive(5)
        self.assertEqual((whose, first["@type"], first["@extra"]), (number, "optionValueString", "x"))
        whose, state = t.receive(5)
        self.assertEqual((whose, state["authorization_state"]["@type"]),
                         (number, "authorizationStateWaitTdlibParameters"))

    def test_two_accounts(self):
        """Each client gets the answers to its own requests, also when both
        ask at once; and one that is let go hears nothing any more."""
        os.environ["SONA_TELEGRAM_TD_STANDIN"] = os.path.join(helpers.HERE, "standin_td.py")
        self.addCleanup(os.environ.pop, "SONA_TELEGRAM_TD_STANDIN")
        library = td.Library(td.transport())
        self.addCleanup(library.stop)
        library.running = True          # no thread: this test takes what comes
        heard = {"one": [], "two": []}
        clients = {name: td.Client(library, heard[name].append) for name in heard}
        answers = {"one": [], "two": []}
        for name, client in clients.items():
            client.start()
            client.request({"@type": "getOption", "name": name}, answers[name].append)
        self.assertNotEqual(clients["one"].number, clients["two"].number)

        def take(until):
            for _ in range(50):
                if until():
                    return
                got = library.td.receive(1)
                if got:
                    library.handle(*got)
            self.fail("nothing came")
        take(lambda: all(answers.values()) and all(heard.values()))
        self.assertEqual([len(a) for a in answers.values()], [1, 1])
        clients["one"].stop()
        clients["two"].request({"@type": "getOption", "name": "again"}, answers["two"].append)
        take(lambda: len(answers["two"]) == 2)
        self.assertEqual(len(answers["one"]), 1)
        old = clients["two"].number
        clients["two"].start()          # anew, as after logging out
        self.assertNotEqual(clients["two"].number, old)
        library.handle(old, {"@type": "ok", "@extra": "q1"})        # goodbye from the old one: for nobody
        self.assertEqual(len(answers["two"]), 2)


class Config(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="sona-telegram-config-")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.old = dict(os.environ)
        os.environ["XDG_CONFIG_HOME"] = self.folder
        os.environ["SONA_TELEGRAM_BUILT_IN_API"] = os.path.join(self.folder, "none.json")
        os.environ.pop("SONA_TELEGRAM_API", None)
        # Never sonalinux.com: a port nothing listens on.
        os.environ["SONA_TELEGRAM_API_URL"] = "http://127.0.0.1:9/telegram-api.json"
        os.environ["SONA_TELEGRAM_API_ALLOW_HTTP"] = "1"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.old)

    def write(self, text):
        os.makedirs(config.config_dir(), exist_ok=True)
        with open(os.path.join(config.config_dir(), "api.json"), "w") as f:
            f.write(text)

    def test_missing_api_says_what_to_do(self):
        if os.path.exists(config.SYSTEM_API):
            self.skipTest("this computer has " + config.SYSTEM_API)
        api, problem = config.find_api()
        self.assertIsNone(api)
        words = config.missing_api_words(problem)
        self.assertIn("https://my.telegram.org", words)
        self.assertIn(os.path.join(self.folder, "sona-telegram"), words)

    def test_good_and_bad_api_files(self):
        if os.path.exists(config.SYSTEM_API):
            self.skipTest("this computer has " + config.SYSTEM_API)
        self.write('{"api_id": "12", "api_hash": "nothex"}')
        api, problem = config.find_api()
        self.assertIsNone(api)
        self.assertIn("32 letters and digits", problem)
        self.write('{"api_id": 12345, "api_hash": "0123456789abcdef0123456789ABCDEF"}')
        api, problem = config.find_api()
        self.assertEqual(api["api_id"], 12345)

    def test_private_folders(self):
        path = config.private_dir(os.path.join(self.folder, "data"))
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o700)

    def test_settings_and_positions(self):
        st = config.Settings()
        self.assertEqual((st["speak"], st["sound"]), ("all", True))
        st["speak"] = "private"
        self.assertEqual(config.Settings()["speak"], "private")
        with open(st.path, "w") as f:
            f.write('{"speak": "loud"}')
        self.assertEqual(config.Settings()["speak"], "all")
        p = config.Positions(os.path.join(self.folder, "positions.json"))
        p.put(2, 77)
        self.assertEqual(config.Positions(p.path).get(2), 77)
        with open(p.path) as f:
            self.assertEqual(json.load(f), {"2": 77})


GOOD = {"api_id": 4242, "api_hash": "abcdef0123456789abcdef0123456789"}


class Answer(http.server.BaseHTTPRequestHandler):
    """A stand-in for sonalinux.com/telegram-api.json, on 127.0.0.1."""
    body = b""
    status = 200
    asked = 0

    def do_GET(self):
        Answer.asked += 1
        self.send_response(Answer.status)
        self.send_header("Content-Length", str(len(Answer.body)))
        self.end_headers()
        self.wfile.write(Answer.body)

    def log_message(self, *args):
        pass


class Fetch(unittest.TestCase):
    """Sona's shared API ID, fetched from a stand-in server."""

    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d/telegram-api.json" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        if os.path.exists(config.SYSTEM_API):
            self.skipTest("this computer has " + config.SYSTEM_API)
        self.folder = tempfile.mkdtemp(prefix="sona-telegram-fetch-")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(self.old)))
        os.environ["XDG_CONFIG_HOME"] = self.folder
        os.environ["SONA_TELEGRAM_BUILT_IN_API"] = os.path.join(self.folder, "none.json")
        os.environ.pop("SONA_TELEGRAM_API", None)
        os.environ["SONA_TELEGRAM_API_URL"] = self.url
        os.environ["SONA_TELEGRAM_API_ALLOW_HTTP"] = "1"
        Answer.body, Answer.status, Answer.asked = json.dumps(GOOD).encode(), 200, 0
        self.own = os.path.join(self.folder, "sona-telegram", "api.json")

    def test_good_answer_is_saved_private_and_used(self):
        api, problem, failed = config.get_api()
        self.assertIsNone(problem)
        self.assertFalse(failed)
        self.assertEqual((api["api_id"], api["api_hash"]), (GOOD["api_id"], GOOD["api_hash"]))
        self.assertEqual(api["from"], self.own)
        self.assertEqual(stat.S_IMODE(os.stat(self.own).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.own)).st_mode), 0o700)
        with open(self.own) as f:
            self.assertEqual(json.load(f), GOOD)
        self.assertEqual(os.listdir(os.path.dirname(self.own)), ["api.json"])
        # Next time it is your file: no second fetch.
        api, problem, failed = config.get_api()
        self.assertEqual(api["from"], self.own)
        self.assertEqual(Answer.asked, 1)

    def test_bad_answers_are_refused(self):
        bad = [
            b"not json",
            b"[1, 2]",
            json.dumps({"api_id": "4242", "api_hash": GOOD["api_hash"]}).encode(),
            json.dumps({"api_id": -5, "api_hash": GOOD["api_hash"]}).encode(),
            json.dumps({"api_id": 0, "api_hash": GOOD["api_hash"]}).encode(),
            json.dumps({"api_id": True, "api_hash": GOOD["api_hash"]}).encode(),
            json.dumps({"api_id": 4242, "api_hash": "abc"}).encode(),
            json.dumps({"api_id": 4242, "api_hash": "z" * 32}).encode(),
            json.dumps({"api_id": 4242}).encode(),
            b"{" + b" " * 5000 + b"}",
        ]
        for body in bad:
            with self.subTest(body=body[:40]):
                Answer.body = body
                api, problem, failed = config.get_api()
                self.assertIsNone(api)
                self.assertTrue(failed)
                self.assertIn("wrong answer", problem)
                self.assertNotIn(GOOD["api_hash"], problem)
                self.assertFalse(os.path.exists(self.own))
        Answer.status, Answer.body = 503, b"busy"
        api, problem, failed = config.get_api()
        self.assertIsNone(api)
        self.assertIn("error 503", problem)
        self.assertFalse(os.path.exists(self.own))

    def test_your_own_file_wins(self):
        os.makedirs(os.path.dirname(self.own))
        mine = '{"api_id": 777, "api_hash": "0123456789abcdef0123456789abcdef"}'
        with open(self.own, "w") as f:
            f.write(mine)
        api, problem, failed = config.get_api()
        self.assertEqual(api["api_id"], 777)
        # Even a broken one of your own is never overwritten nor fetched over.
        with open(self.own, "w") as f:
            f.write("broken")
        api, problem, failed = config.get_api()
        self.assertIsNone(api)
        self.assertFalse(failed)
        self.assertEqual(Answer.asked, 0)
        with open(self.own) as f:
            self.assertEqual(f.read(), "broken")
        # And saving never replaces a file that is there.
        self.assertFalse(config.save_own_api(GOOD))
        with open(self.own) as f:
            self.assertEqual(f.read(), "broken")

    def test_network_failure_says_try_again(self):
        os.environ["SONA_TELEGRAM_API_URL"] = "http://127.0.0.1:9/telegram-api.json"
        api, problem, failed = config.get_api()
        self.assertIsNone(api)
        self.assertTrue(failed)
        self.assertIn("could not be reached", problem)
        words = config.missing_api_words(problem, failed)
        self.assertTrue(words.startswith("Sona Telegram could not get Sona's Telegram API ID"))
        self.assertIn("Try again", words)
        self.assertIn("https://my.telegram.org", words)
        self.assertFalse(os.path.exists(self.own))

    def test_plain_http_only_when_allowed(self):
        os.environ.pop("SONA_TELEGRAM_API_ALLOW_HTTP")
        api, problem, failed = config.get_api()
        self.assertIsNone(api)
        self.assertIn("only fetches its API ID over HTTPS", problem)
        self.assertEqual(Answer.asked, 0)

    def test_https_checks_the_certificate(self):
        # An HTTPS stand-in with a certificate nobody vouches for
        # (tests/selfsigned.pem, made for these tests only): refused.
        import ssl
        server = http.server.HTTPServer(("127.0.0.1", 0), Answer)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(os.path.join(helpers.HERE, "selfsigned.pem"))
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        os.environ.pop("SONA_TELEGRAM_API_ALLOW_HTTP")
        os.environ["SONA_TELEGRAM_API_URL"] = "https://127.0.0.1:%d/telegram-api.json" % \
            server.server_address[1]
        api, problem, failed = config.get_api()
        self.assertIsNone(api)
        self.assertIn("could not be reached", problem)
        self.assertIn("CERTIFICATE_VERIFY_FAILED", problem)
        self.assertEqual(Answer.asked, 0)
        self.assertFalse(os.path.exists(self.own))

    def test_the_real_address(self):
        os.environ.pop("SONA_TELEGRAM_API_URL")
        self.assertEqual(config.api_url(), "https://sonalinux.com/telegram-api.json")


class RealTdLib(unittest.TestCase):
    """The real libtdjson loads and answers, with no network: td_execute
    of a request TDLib does by itself."""

    def test_real_library(self):
        path = os.environ.get("SONA_TELEGRAM_TDJSON")
        if not path:
            self.skipTest("SONA_TELEGRAM_TDJSON is not set")
        lib = td.TdJson(path)
        out = lib.execute({"@type": "getTextEntities", "text": "@sona see https://example.org"})
        self.assertEqual(out["@type"], "textEntities")
        self.assertEqual(len(out["entities"]), 2)
        out = lib.execute({"@type": "setLogVerbosityLevel", "new_verbosity_level": 0})
        self.assertEqual(out["@type"], "ok")


if __name__ == "__main__":
    unittest.main()
