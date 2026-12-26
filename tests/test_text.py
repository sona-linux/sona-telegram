# Formatted text (entities.py), files to send (files.py), and the check of
# requests and answers (tl.py).

import unittest
from types import SimpleNamespace
from unittest import mock

import helpers
import tl
from sona_telegram import entities, files

assert helpers.HERE  # it puts the program on the path

BOLD = {"@type": "textEntityTypeBold"}
SPOILER = {"@type": "textEntityTypeSpoiler"}
HEART = "\U0001F496"        # two UTF-16 code units, as Telegram counts


class Entities(unittest.TestCase):
    def test_places_are_counted_as_telegram_does(self):
        made = entities.make("  %s big news " % HEART, [(4, 7, BOLD)])
        self.assertEqual(made["text"], HEART + " big news")
        self.assertEqual([(e["offset"], e["length"]) for e in made["entities"]], [(3, 3)])
        self.assertEqual(entities.pieces(made), [(2, 5, BOLD)])
        self.assertEqual(entities.units(HEART + "a"), 3)

    def test_a_part_keeps_its_formatting(self):
        whole = entities.make("one two three", [(4, 7, BOLD)])
        part = entities.cut(whole, 2, 6)
        self.assertEqual(part["text"], "e tw")
        self.assertEqual([(e["offset"], e["length"]) for e in part["entities"]], [(2, 2)])

    def test_long_text_is_cut_between_words(self):
        parts = entities.split(entities.make("word " * 30, [(0, 4, BOLD)]), 40)
        self.assertTrue(all(entities.units(p["text"]) <= 40 for p in parts))
        self.assertTrue(all(p["text"].endswith("word") for p in parts))
        self.assertEqual(" ".join(p["text"] for p in parts), ("word " * 30).strip())
        self.assertEqual([len(p["entities"]) for p in parts][:2], [1, 0])

    def test_hidden_words(self):
        said = entities.make("It ends well", [(8, 12, SPOILER)])
        self.assertEqual(entities.spoken(said), "It ends (hidden text)")
        self.assertEqual(entities.spoken(said, revealed=True), "It ends well")
        self.assertTrue(entities.has_hidden(said))

    def test_links(self):
        text = "Page, @sona, #news, /help, a@b.org"
        kinds = [(0, 4, {"@type": "textEntityTypeTextUrl", "url": "https://sonalinux.com"}),
                 (6, 11, {"@type": "textEntityTypeMention"}), (13, 18, {"@type": "textEntityTypeHashtag"}),
                 (20, 25, {"@type": "textEntityTypeBotCommand"}), (27, 34, {"@type": "textEntityTypeEmailAddress"})]
        self.assertEqual(entities.links(entities.make(text, kinds)), [
            ("Page", "url", "https://sonalinux.com"), ("@sona", "mention", "sona"), ("#news", "hashtag", "#news"),
            ("/help", "command", "/help"), ("a@b.org", "email", "a@b.org")])
        self.assertEqual(entities.as_url("sonalinux.com/a:b"), "https://sonalinux.com/a:b")
        self.assertEqual(entities.as_url("tg://resolve?domain=sona"), "tg://resolve?domain=sona")


class Files(unittest.TestCase):
    def test_albums(self):
        def of(*kinds):
            return [{"@type": "inputMessage" + k} for k in kinds]

        def sizes(contents):
            return [len(group) for group in files.albums(contents)]
        self.assertEqual(sizes(of("Photo", "Video", "Photo")), [3])
        self.assertEqual(sizes(of("Photo", "Document", "Document")), [1, 2])
        self.assertEqual(sizes(of("Animation", "Animation")), [1, 1])
        self.assertEqual(sizes(of(*["Photo"] * 12)), [10, 2])

    def test_kinds(self):
        """What a file is, also where the desktop has no list of types."""
        names = [("a.jpg", "photo"), ("a.png", "photo"), ("a.gif", "gif"), ("a.mp4", "video"), ("a.mp3", "audio"),
                 ("a.pdf", "file"), ("a.unheardof", "file"), ("a", "file")]
        for name, kind in names:
            self.assertEqual(files.kind_of(name), kind, name)
        # In place of all of Gio: PyGObject 3.58 ends the program at some later
        # call when a function of its own is taken away and thrown out.
        with mock.patch.object(files, "Gio", SimpleNamespace(
                content_type_guess=lambda _path, _data: (files.UNKNOWN, True), content_type_get_mime_type=str)):
            for name, kind in names:
                self.assertEqual(files.kind_of(name), kind, name + ", no list")

    def test_places(self):
        for words in ("40.7128, -74.0060", "geo:40.7128,-74.0060", "https://www.google.com/maps/@40.7128,-74.0060,15z",
                      "https://maps.google.com/?q=40.7128,-74.0060", "https://maps.apple.com/?ll=40.7128,-74.0060",
                      "https://www.openstreetmap.org/?mlat=40.7128&mlon=-74.0060",
                      "https://www.openstreetmap.org/#map=15/40.7128/-74.0060"):
            self.assertEqual(files.place_of(words), (40.7128, -74.006), words)
        self.assertIsNone(files.place_of("the library"))
        self.assertIsNone(files.place_of("140.7, -74.0"))


class Requests(unittest.TestCase):
    """The check that the window tests make of all the program asks."""

    @classmethod
    def setUpClass(cls):
        cls.schema = tl.read()

    def problems(self, **query):
        return self.schema.request_problems({"@" + k if k == "type" else k: v for k, v in query.items()})

    def test_a_right_one(self):
        self.assertEqual(self.problems(type="getChatHistory", chat_id=2, from_message_id=0, offset=0, limit=50,
                                       only_local=False), [])
        self.assertEqual(self.problems(type="setMessageSenderBlockList", block_list=None, sender_id={
            "@type": "messageSenderUser", "user_id": 5}), [])

    def test_wrong_ones(self):
        self.assertIn("there is no request", self.problems(type="getChatStory2")[0])
        self.assertIn("no field user", self.problems(type="getUser", user=5)[0])
        self.assertIn("whole number", self.problems(type="getUser", user_id="5")[0])
        self.assertIn("whole number", self.problems(type="getUser", user_id=True)[0])
        self.assertIn("true or false", self.problems(type="toggleChatIsMarkedAsUnread", chat_id=2,
                                                     is_marked_as_unread=1)[0])
        self.assertIn("should be a MessageSender", self.problems(type="getChatMember", chat_id=2, member_id={
            "@type": "chatListMain"})[0])
        self.assertIn("needs member_id", self.problems(type="getChatMember", chat_id=2)[0])
        self.assertIn("should be a list", self.problems(type="removeContacts", user_ids=5)[0])
        self.assertIn("has to be a string", self.problems(type="getStickerSet", set_id=2 ** 60)[0])

    def test_answers(self):
        self.assertEqual(self.schema.answer_problems({"@type": "count", "count": 5}), [])
        self.assertTrue(self.schema.answer_problems({"@type": "count", "number": 5}))
        self.assertTrue(self.schema.answer_problems({"@type": "countless"}))
        full = self.schema.complete({"@type": "message", "id": 5, "content": {"@type": "messageText", "text": {
            "text": "Hi"}}})
        self.assertEqual((full["chat_id"], full["is_outgoing"], full["author_signature"]), (0, False, ""))
        self.assertEqual(full["content"]["text"]["entities"], [])
        self.assertNotIn("reply_to", full)          # null: the real TDLib leaves it out


if __name__ == "__main__":
    unittest.main()
