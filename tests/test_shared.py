# A chat's shared media and its info (shared.py), against the stand-in
# TDLib, and their keys (keys.py). No window, no network.

import shutil
import tempfile
import unittest

import helpers
from sona_telegram import model, shared
from sona_telegram.keys import action
from standin_world import ALICE, BOB, CLUB, M, NEWS


class Session(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="sona-telegram-shared-")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.s = helpers.Session(self.folder)
        self.s.log_in()

    def count(self, chat, kind):
        got = self.s.ask(shared.count_query(chat, kind))
        self.assertEqual(got["@type"], "count", got)
        return got["count"]

    def load_all(self, media):
        pages = 0
        while not media.done:
            got = self.s.ask(media.next_query())
            self.assertNotEqual(got["@type"], "error", got)
            media.add(got)
            pages += 1
            self.assertLess(pages, 20)
        return pages


class Counts(Session):
    def test_every_kind_is_counted(self):
        club = {k[0]: self.count(CLUB, k[0]) for k in shared.KINDS}
        self.assertEqual(club, {"photo": 1, "video": 0, "photo_video": 1, "file": 1, "link": 1,
                                "music": 1, "voice": 1, "video_note": 0, "gif": 0, "poll": 0,
                                "mention": 1, "pinned": 1, "chat_photo": 1})
        news = {k[0]: self.count(NEWS, k[0]) for k in shared.KINDS}
        self.assertEqual((news["file"], news["video"], news["gif"], news["video_note"], news["poll"]),
                         (25, 1, 1, 1, 1))
        self.assertEqual(news["photo_video"], 1)
        self.assertEqual(self.count(ALICE, "photo"), 0)
        self.assertEqual(self.count(BOB, "photo"), 3)

    def test_kind_rows(self):
        self.assertEqual(shared.kind_words("file", 25), "Files, 25")
        self.assertEqual(shared.kind_words("voice", 0), "Voice messages, none")
        self.assertEqual(shared.kind_words("music", -1), "Music, counting")
        self.assertEqual(shared.kind_words("gif"), "GIFs")
        # Searching all chats leaves out what TDLib does not search there.
        everywhere = [k[0] for k in shared.kinds(all_chats=True)]
        self.assertNotIn("mention", everywhere)
        self.assertNotIn("pinned", everywhere)
        self.assertIn("poll", everywhere)
        self.assertEqual(len(shared.kinds()), 13)


class Paging(Session):
    def test_pages_by_from_message_id(self):
        media = shared.MediaList(NEWS, "file")
        q = media.next_query()
        self.assertEqual((q["@type"], q["from_message_id"], q["filter"]["@type"]),
                         ("searchChatMessages", 0, "searchMessagesFilterDocument"))
        first = media.add(self.s.ask(q))
        self.assertEqual(len(first), 20)
        self.assertFalse(media.done)
        self.assertEqual(media.total, 25)
        # The next page starts where TDLib said, and nothing comes twice.
        q = media.next_query()
        self.assertEqual(q["from_message_id"], first[-1]["id"])
        second = media.add(self.s.ask(q))
        self.assertEqual(len(second), 5)
        self.assertTrue(media.done)
        names = [m["content"]["document"]["file_name"] for m in media.items]
        self.assertEqual(names[0], "sona-news-25.pdf")
        self.assertEqual(names[-1], "sona-news-01.pdf")
        self.assertEqual(len(set(names)), 25)
        self.assertEqual(media.add({"messages": first}), [])
        self.assertTrue(shared.end_words(media).startswith("That is the end of the list, 25 items"))

    def test_search_words_inside_a_kind(self):
        media = shared.MediaList(NEWS, "file", "news-07")
        self.assertEqual(media.next_query()["query"], "news-07")
        self.load_all(media)
        self.assertEqual([m["content"]["document"]["file_name"] for m in media.items], ["sona-news-07.pdf"])
        none = shared.MediaList(CLUB, "music", "jazz")
        self.load_all(none)
        self.assertEqual(none.items, [])
        self.assertEqual(shared.none_words("music", query="jazz"), "No music with jazz.")
        self.assertEqual(shared.none_words("voice"), "No voice messages in this chat.")

    def test_search_all_chats(self):
        media = shared.MediaList(0, "file")
        q = media.next_query()
        self.assertEqual((q["@type"], q["offset"], q["chat_list"]), ("searchMessages", "", None))
        pages = self.load_all(media)
        self.assertEqual(pages, 2)
        chats = {m["chat_id"] for m in media.items}
        self.assertEqual(chats, {ALICE, CLUB, NEWS})
        self.assertEqual(len(media.items), 27)
        # The stand-in refuses what TDLib refuses there.
        pinned = shared.MediaList(0, "pinned")
        self.assertEqual(self.s.ask(pinned.next_query())["@type"], "error")


    def test_words_in_a_secret_chat(self):
        # Telegram does not have what is in it: TDLib itself looks.
        media = shared.MediaList(-7, "file", "plan", secret=True)
        q = media.next_query()
        self.assertEqual((q["@type"], q["chat_id"], q["query"], q["offset"]), ("searchSecretMessages", -7, "plan", ""))
        media.add({"messages": [{"chat_id": -7, "id": 9}], "next_offset": "9"})
        self.assertEqual((media.next_query()["offset"], media.done), ("9", False))
        media.add({"messages": [], "next_offset": ""})
        self.assertTrue(media.done)
        # Without words, it is as in every chat.
        self.assertEqual(shared.MediaList(-7, "file", secret=True).next_query()["@type"], "searchChatMessages")

    def test_what_is_deleted(self):
        media = shared.MediaList(NEWS, "file")
        self.load_all(media)
        last = media.items[-1]
        self.assertFalse(media.forget(CLUB, [last["id"]]), "that number, in another chat")
        self.assertTrue(media.forget(NEWS, [last["id"]]))
        self.assertIsNone(media.find(NEWS, last["id"]))
        self.assertEqual(len(media.items), 24)


class Words(Session):
    def items(self, chat, kind, all_chats=False):
        media = shared.MediaList(0 if all_chats else chat, kind)
        self.load_all(media)
        return [shared.item_words(kind, m, self.s.model, all_chats) for m in media.items]

    def test_files_music_voice(self):
        (doc,) = self.items(CLUB, "file")
        self.assertRegex(doc, r"^minutes\.pdf, 250 kilobytes, from Alice Example, .+\. "
                              r"Notes from the last meeting$")
        (song,) = self.items(CLUB, "music")
        self.assertRegex(song, r"^Reading Music, by The Quiet Band, 3 minutes 5 seconds, from Bob Example, ")
        (voice,) = self.items(CLUB, "voice")
        self.assertRegex(voice, r"^Voice message from Alice Example, .+, 42 seconds$")
        # In a channel, its own posts do not say "from" it.
        news = self.items(NEWS, "file")
        self.assertRegex(news[0], r"^sona-news-25\.pdf, 1\.5 megabytes, [^,]+")
        self.assertNotIn("from", news[0])
        # In all chats, each says the chat.
        everywhere = self.items(0, "music", all_chats=True)
        self.assertIn("from Bob Example in Book Club", everywhere[0])
        files = self.items(0, "file", all_chats=True)
        self.assertTrue(any("from Sona News" in f for f in files), files[:3])

    def test_links(self):
        (link,) = self.items(CLUB, "link")
        self.assertRegex(link, r"^Sona Book Club, https://sonalinux\.com/book-club, from Bob Example, ")
        media = shared.MediaList(CLUB, "link")
        self.load_all(media)
        m = media.items[0]
        # The address is cut out of the text in UTF-16 units, after an emoji.
        self.assertEqual(shared.links(m), ["https://sonalinux.com/book-club"])
        self.assertEqual(shared.link_url({"content": {"@type": "messageText", "text": {
            "text": "see sona.org", "entities": [{"offset": 4, "length": 8,
                                                 "type": {"@type": "textEntityTypeUrl"}}]}}}),
            "https://sona.org")
        hidden = {"content": {"@type": "messageText", "text": {"text": "here", "entities": [
            {"offset": 0, "length": 4, "type": {"@type": "textEntityTypeTextUrl", "url": "https://x.org/a"}}]}}}
        self.assertEqual(shared.link_url(hidden), "https://x.org/a")
        self.assertEqual(shared.link_url({"content": {"@type": "messageText", "text": {"text": "no"}}}), "")

    def test_the_other_kinds(self):
        (pic,) = self.items(CLUB, "photo")
        self.assertRegex(pic, r"^Photo, from Alice Example, .+\. The cover$")
        (pinned,) = self.items(CLUB, "pinned")
        self.assertTrue(pinned.startswith("Photo, from Alice Example"), pinned)
        (mention,) = self.items(CLUB, "mention")
        self.assertRegex(mention, r"^@sam_tester can you bring chairs\?, from Bob Example, ")
        (chat_photo,) = self.items(CLUB, "chat_photo")
        self.assertRegex(chat_photo, r"^Alice Example changed the group photo, ")
        (video,) = self.items(NEWS, "video")
        self.assertRegex(video, r"^Video, 1 minute 35 seconds, .+\. A tour of Sona$")
        self.assertTrue(self.items(NEWS, "gif")[0].startswith("GIF, "))
        self.assertTrue(self.items(NEWS, "video_note")[0].startswith("Video message, 12 seconds, "))
        self.assertTrue(self.items(NEWS, "poll")[0].startswith("Poll: Which reader do you use?, 2 choices, "))

    def test_what_can_be_played_opened_saved(self):
        media = shared.MediaList(CLUB, "music")
        self.load_all(media)
        self.assertTrue(shared.can_play(media.items[0]))
        photos = shared.MediaList(CLUB, "chat_photo")
        self.load_all(photos)
        f, name = model.attachment(photos.items[0])
        self.assertEqual(name, "chat-photo-%d.jpg" % M(39))
        self.assertEqual(f["@type"], "file")
        self.assertFalse(shared.can_play(photos.items[0]))


class Info(Session):
    def test_kinds_of_chat(self):
        m = self.s.model
        self.assertEqual(shared.chat_type_words(m, ALICE), "A private chat")
        self.assertEqual(shared.chat_type_words(m, CLUB), "A group")
        self.assertEqual(shared.chat_type_words(m, NEWS), "A channel")
        m.chats[1] = {"id": 1, "title": "Sam Tester", "type": {"@type": "chatTypePrivate", "user_id": 1}}
        self.assertEqual(shared.chat_type_words(m, 1), "Saved Messages")

    def test_group_info_and_members(self):
        full = self.s.ask({"@type": "getBasicGroupFullInfo", "basic_group_id": 100})
        words = shared.info_words("Book Club", "A group", full["description"],
                                  full["invite_link"]["invite_link"], len(full["members"]))
        self.assertEqual(words, "Book Club\nA group\nAbout: We read a book a month.\n"
                                "Link: https://t.me/+BookClub123\n3 members")
        rows = [shared.member_words(x, self.s.model) for x in full["members"]]
        self.assertEqual(rows, ["Alice Example, owner", "Bob Example, admin", "You"])

    def test_channel_members_by_pages(self):
        group = self.s.ask({"@type": "getSupergroup", "supergroup_id": 200})
        self.assertEqual(shared.public_link(group["usernames"]), "https://t.me/sonanews")
        full = self.s.ask({"@type": "getSupergroupFullInfo", "supergroup_id": 200})
        self.assertEqual(shared.members_hidden_words("A channel", full), "")
        self.assertIn("61 subscribers",
                      shared.info_words("Sona News", "A channel", members=full["member_count"]))
        seen, offset = [], 0
        while True:
            got = self.s.ask({"@type": "getSupergroupMembers", "supergroup_id": 200,
                              "filter": {"@type": "supergroupMembersFilterRecent"},
                              "offset": offset, "limit": shared.PAGE})
            if not got["members"]:
                break
            seen += [shared.member_words(x, self.s.model) for x in got["members"]]
            offset += len(got["members"])
            if offset >= got["total_count"]:
                break
        self.assertEqual(len(seen), 61)
        self.assertEqual(seen[:2], ["You, owner", "Reader 1, online"])
        self.assertEqual(seen[-1], "Reader 60")

    def test_why_members_are_not_shown(self):
        self.assertEqual(shared.members_hidden_words("A channel", {"can_get_members": False}),
                         "Only the channel's admins can see who follows it.")
        self.assertEqual(shared.members_hidden_words("A group", {"can_get_members": False}),
                         "Telegram does not let you see the members of this group.")
        self.assertEqual(shared.members_hidden_words("A group", {"has_hidden_members": True}),
                         "The admins of this group hid its members.")

    def test_private_chat_and_opening_one(self):
        full = self.s.ask({"@type": "getUserFullInfo", "user_id": ALICE})
        self.assertEqual(full["bio"]["text"], "Reads a lot. Loves long novels.")
        self.assertEqual(shared.public_link(self.s.model.users[ALICE]["usernames"]),
                         "https://t.me/alice_example")
        chat = self.s.ask({"@type": "createPrivateChat", "user_id": ALICE, "force": False})
        self.assertEqual(chat["id"], ALICE)
        # A reader of the channel has no chat yet: one is made.
        self.s.ask({"@type": "getSupergroupMembers", "supergroup_id": 200,
                    "filter": {"@type": "supergroupMembersFilterRecent"}, "offset": 0, "limit": 5})
        chat = self.s.ask({"@type": "createPrivateChat", "user_id": 1002, "force": False})
        self.assertEqual(self.s.model.chat(chat["id"]), "Reader 2")


class Keys(unittest.TestCase):
    def test_screens_from_the_chats_and_a_chat(self):
        for place in ("chats", "messages", "buttons", "chat_search", "right",
                      "media_types", "media_items", "media_search", "media", "info", "members"):
            self.assertEqual(action(place, "m", ctrl=True), "shared_media", place)
            self.assertEqual(action(place, "i", ctrl=True), "chat_info", place)
            self.assertEqual(action(place, "F1"), "help", place)
            self.assertEqual(action(place, "q", ctrl=True), "quit", place)
        self.assertIsNone(action("login", "m", ctrl=True))

    def test_shared_media_keys(self):
        for place in ("media_types", "media_items", "media_search", "media"):
            self.assertEqual(action(place, "o", ctrl=True), "media_open", place)
            self.assertEqual(action(place, "s", ctrl=True), "media_save", place)
            self.assertEqual(action(place, "l", ctrl=True), "media_copy_link", place)
            self.assertEqual(action(place, "g", ctrl=True), "media_go", place)
            self.assertEqual(action(place, "f", ctrl=True), "media_find", place)
        self.assertEqual(action("media_items", "Return"), "media_activate")
        self.assertEqual(action("media_items", "space"), "media_activate")
        self.assertEqual(action("media_items", "F2"), "media_repeat")
        self.assertEqual(action("media_items", "Delete"), "media_delete")
        self.assertIsNone(action("media_search", "Delete"))
        self.assertEqual(action("media_items", "Down"), "media_maybe_more")
        self.assertEqual(action("media_items", "Page_Down"), "media_maybe_more")
        self.assertEqual(action("media_items", "a"), "media_type_letter")
        self.assertEqual(action("media_items", "7"), "media_type_letter")
        self.assertIsNone(action("media_items", "Up"))
        self.assertEqual(action("media_items", "Escape"), "media_back")
        self.assertEqual(action("media_types", "Return"), "to_media_items")
        self.assertIsNone(action("media_types", "a"))       # first letter search of the kinds
        self.assertEqual(action("media_search", "Return"), "to_media_items")
        self.assertEqual(action("media_search", "Down"), "to_media_items")
        self.assertEqual(action("media_search", "Escape"), "clear_media_search")
        self.assertIsNone(action("media_search", "a"))
        self.assertEqual(action("media", "Escape"), "media_back")
        for place in ("media_types", "media_items"):
            self.assertEqual(action(place, "Tab"), "tab_out")
            self.assertEqual(action(place, "ISO_Left_Tab", shift=True), "tab_back")

    def test_chat_info_keys(self):
        self.assertEqual(action("info", "Escape"), "info_back")
        self.assertEqual(action("members", "Escape"), "info_back")
        self.assertEqual(action("info", "l", ctrl=True), "info_copy_link")
        self.assertEqual(action("members", "Return"), "member_open")
        self.assertEqual(action("members", "Down"), "members_maybe_more")
        self.assertEqual(action("members", "Tab"), "tab_out")
        self.assertIsNone(action("members", "a"))

    def test_letters_of_the_buttons_stay_free(self):
        # Alt and a letter presses a button here; the window's own such
        # keys wait. Alt and a number still goes places.
        for place in ("media_types", "media_items", "media", "info", "members"):
            for key in ("k", "f", "a", "o", "p", "s", "l", "g", "n", "m", "d", "t", "e", "c", "r"):
                self.assertIsNone(action(place, key, alt=True), (place, key))
            self.assertEqual(action(place, "1", alt=True), "to_chats", place)

    def test_no_control_alt_keys(self):
        for place in ("media_types", "media_items", "media_search", "media", "info", "members"):
            for key in ("m", "i", "l", "g", "o", "s", "Down", "Return"):
                self.assertIsNone(action(place, key, ctrl=True, alt=True), (place, key))


if __name__ == "__main__":
    unittest.main()
