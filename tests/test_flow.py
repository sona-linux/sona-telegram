# Logging in, the chats, and the messages of a chat, against the stand-in
# TDLib with its scripted JSON updates. No window, no network.

import os
import shutil
import tempfile
import unittest

import helpers
from sona_telegram import config, model, td, wording

ALICE, BOB, CLUB, NEWS = 2, 3, -100, -1000200
M = lambda n: n << 20  # noqa: E731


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
        self.assertEqual(m.listed(), [ALICE, CLUB, BOB, NEWS])
        alice = m.chat_words(ALICE)
        self.assertTrue(alice.startswith("Alice Example, 2 unread. File: reading-list.txt"), alice)
        self.assertEqual(m.chat_words(BOB), "Bob Example, muted. Muted chat message")
        self.assertTrue(m.chat_words(CLUB).startswith("Book Club, 1 unread, pinned. Bob Example: Chapter"))
        self.assertEqual(m.chat_words(NEWS), "Sona News. Sona News: hello")
        self.assertTrue(m.is_private(ALICE) and not m.is_private(CLUB))
        self.assertEqual(m.kind(NEWS), "channel")
        self.assertTrue(m.is_muted(BOB) and not m.is_muted(ALICE))
        # Muted for every group by Telegram's own setting for groups.
        s.client.on_update({"@type": "updateScopeNotificationSettings",
                            "scope": {"@type": "notificationSettingsScopeGroupChats"},
                            "notification_settings": {"mute_for": 100}})
        self.assertTrue(m.is_muted(CLUB) and not m.is_muted(ALICE))

    def history(self, chat):
        s = self.s
        s.model.open_chat = chat
        s.model.messages = {}
        got = s.ask({"@type": "getChatHistory", "chat_id": chat, "from_message_id": 0,
                     "offset": 0, "limit": 50, "only_local": False})
        s.model.add_history(chat, got["messages"])

    def test_messages_and_read_position(self):
        s = self.s
        s.log_in()
        self.history(ALICE)
        m = s.model
        rows = [m.message_words(x) for x in m.sorted_messages()]
        self.assertEqual(len(rows), 6)
        self.assertRegex(rows[0], r"^Alice Example, .*: Hi Sam! Are you coming to the book club\?$")
        self.assertIn("Edited. Reactions: \U0001F44D 1, yours", rows[2])
        self.assertIn("You, ", rows[3])
        self.assertIn("Bring the book! In reply to Alice Example: Great, see you Friday", rows[3])
        self.assertIn("Voice message, 7 seconds", rows[4])
        self.assertIn("File: reading-list.txt, 2 kilobytes: The list for next month. "
                      "Forwarded from Bob Example", rows[5])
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
        self.assertEqual((f["id"], name), (501, "voice-message-%d.ogg" % M(14)))
        got = s.ask({"@type": "downloadFile", "file_id": 501, "priority": 16, "offset": 0,
                     "limit": 0, "synchronous": True})
        self.assertTrue(os.path.exists(got["local"]["path"]))
        doc, name = model.attachment(s.model.find(M(15)))
        self.assertEqual(name, "reading-list.txt")
        self.assertIsNone(model.attachment(s.model.find(M(10)))[0])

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
        self.assertIn("You, ", words)
        self.assertIn("See you there. In reply to Alice Example: Hi Sam!", words)
        self.assertNotIn("Sending", words)
        # Only your own text messages can be edited.
        self.assertEqual(model.editable_text(s.model.find(sent["id"])), "See you there")
        self.assertIsNone(model.editable_text(s.model.find(M(10))))
        s.ask({"@type": "editMessageText", "chat_id": ALICE, "message_id": sent["id"],
               "input_message_content": {"@type": "inputMessageText",
                                         "text": {"@type": "formattedText", "text": "See you at six"}}})
        words = s.model.message_words(s.model.find(sent["id"]))
        self.assertIn("See you at six", words)
        self.assertIn("Edited", words)
        # An edit of someone else's message is refused by Telegram.
        self.assertEqual(s.ask({"@type": "editMessageText", "chat_id": ALICE, "message_id": M(10),
                                "input_message_content": {}})["@type"], "error")
        s.events = []
        s.ask({"@type": "deleteMessages", "chat_id": ALICE, "message_ids": [M(11)], "revoke": True})
        self.assertIn(("deleted", ALICE, [M(11)]), s.events)
        self.assertIsNone(s.model.find(M(11)))

    def test_new_message_arriving(self):
        s = self.s
        s.log_in()
        self.history(ALICE)
        s.events = []
        s.td.standin.inject({"@type": "standinNewMessage", "chat_id": CLUB, "id": M(43),
                             "sender": 2, "text": "Who brings snacks?"})
        s.td.standin.inject({"@type": "standinNewMessage", "chat_id": BOB, "id": M(32),
                             "sender": 3, "text": "Quiet one"})
        s.td.standin.inject({"@type": "standinNewMessage", "chat_id": ALICE, "id": M(16),
                             "sender": 2, "text": "Here now"})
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
        # The open chat has it; the club's row moved to the top, with its count.
        self.assertIsNotNone(s.model.find(M(16)))
        self.assertIsNone(s.model.find(M(43)))
        self.assertEqual(s.model.listed()[0], ALICE)
        self.assertTrue(s.model.chat_words(CLUB).startswith("Book Club, 2 unread, pinned. Alice Example: Who"))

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
        self.assertTrue(words.endswith("Hi Sam, changed. Edited"), words)
        s.client.on_update({"@type": "updateDeleteMessages", "chat_id": ALICE,
                            "message_ids": [M(12)], "is_permanent": True, "from_cache": False})
        self.assertIsNone(s.model.find(M(12)))
        # The reply to it now says it replied to an earlier message.
        self.assertIn("In reply to an earlier message", s.model.message_words(s.model.find(M(13))))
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
        t.new_client()
        self.addCleanup(t.stop)
        t.send({"@type": "getOption", "name": "version", "@extra": "x"})
        first = t.receive(5)
        self.assertEqual((first["@type"], first["@extra"]), ("optionValueString", "x"))
        state = t.receive(5)
        self.assertEqual(state["authorization_state"]["@type"], "authorizationStateWaitTdlibParameters")


class Config(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="sona-telegram-config-")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.old = dict(os.environ)
        os.environ["XDG_CONFIG_HOME"] = self.folder
        os.environ["SONA_TELEGRAM_BUILT_IN_API"] = os.path.join(self.folder, "none.json")
        os.environ.pop("SONA_TELEGRAM_API", None)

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
            self.assertEqual(f.read(), '{"2": 77}')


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
