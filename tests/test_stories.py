# Stories: what is said of them, whose there are, which are news, and the
# photo of a new one.

import datetime
import os
import shutil
import tempfile
import time
import unittest

import helpers  # noqa: F401  (finds the program)
from sona_telegram import model, wording

try:
    from sona_telegram import files
except (ImportError, ValueError):
    files = None

ME, ALICE, BOB, NEWS = 1, 2, 3, -100
NOW = datetime.datetime(2026, 12, 25, 15, 30)


def at(hour, minute=0, day=25):
    return int(datetime.datetime(2026, 12, day, hour, minute).timestamp())


class Names:
    me = ME

    def user(self, i):
        return {ALICE: "Alice", BOB: "Bob"}.get(i, "Someone")

    def chat(self, i):
        return {NEWS: "Sona News"}.get(i) or self.user(i)


N = Names()


def story(content, words="", **more):
    return dict({"@type": "story", "id": 4, "poster_chat_id": ALICE, "date": at(14, 5), "content": content,
                 "caption": {"@type": "formattedText", "text": words, "entities": []}}, **more)


PHOTO = {"@type": "storyContentPhoto"}


class Words(unittest.TestCase):
    def said(self, *args, **more):
        return wording.story_words(story(*args, **more), N, NOW)

    def test_what_it_is(self):
        self.assertEqual(self.said(PHOTO, "At the lake"), "Photo: At the lake. 2:05 PM")
        self.assertEqual(self.said({"@type": "storyContentVideo", "video": {"duration": 14.6}}),
                         "Video, 15 seconds. 2:05 PM")
        self.assertEqual(self.said({"@type": "storyContentVideo", "video": {"duration": 3, "is_animation": True}}),
                         "Video, 3 seconds, without sound. 2:05 PM")
        self.assertIn("can't show", self.said({"@type": "storyContentUnsupported"}))

    def test_what_lies_on_it(self):
        def on(**kind):
            return wording.area_words({"type": dict(kind)}, N)
        self.assertEqual(on(**{"@type": "storyAreaTypeLink", "url": "https://a.example"}),
                         "Link: https://a.example")
        self.assertEqual(on(**{"@type": "storyAreaTypeVenue", "venue": {"title": "Library", "address": "1 Main Street"}}),
                         "Place: Library, 1 Main Street")
        self.assertEqual(on(**{"@type": "storyAreaTypeLocation", "address": None}), "Place: on a map")
        self.assertEqual(on(**{"@type": "storyAreaTypeMessage", "chat_id": NEWS}), "Shows a message of Sona News")
        self.assertIn("20 degrees Celsius, 68 Fahrenheit", on(**{
            "@type": "storyAreaTypeWeather", "temperature": 20, "emoji": "\u2600"}))
        self.assertEqual(on(**{"@type": "storyAreaTypeSomethingNew"}), "")

    def test_who_sees_it(self):
        def for_whom(kind, mine=True, **more):
            return wording.who_sees_words(dict({"@type": "storyPrivacySettings" + kind}, **more), mine)
        self.assertEqual(for_whom("Everyone", except_user_ids=[]), "Everybody can see it")
        self.assertEqual(for_whom("Contacts", except_user_ids=[ALICE]), "Your contacts can see it, but not 1 person")
        self.assertEqual(for_whom("SelectedUsers", user_ids=[ALICE, BOB]), "2 people can see it")
        # Of somebody else's you hear only that it is not for everybody.
        self.assertEqual(for_whom("Everyone", mine=False), "")
        self.assertEqual(for_whom("CloseFriends", mine=False), "For close friends")
        self.assertEqual(wording.who_sees_words(None, True), "")

    def test_your_own(self):
        said = self.said(PHOTO, "My desk", can_be_edited=True, is_posted_to_chat_page=True, privacy_settings={
            "@type": "storyPrivacySettingsEveryone"}, interaction_info={"view_count": 3, "reaction_count": 1})
        self.assertEqual(said, "Photo: My desk. Everybody can see it. Kept on the profile. 2:05 PM. "
                         "3 views, 1 reaction")
        self.assertIn("Being posted", self.said(PHOTO, can_be_edited=True, is_being_posted=True))

    def test_the_lists(self):
        there = {"stories": [{"story_id": 1, "date": at(12)}, {"story_id": 2, "date": at(14)}]}
        self.assertEqual(wording.story_chat_words(ALICE, there, N, 0, NOW), "Alice, 2 stories, 2:00 PM")
        self.assertEqual(wording.story_chat_words(ALICE, there, N, 1, NOW), "Alice, 2 stories, 1 new, 2:00 PM")
        self.assertEqual(wording.story_chat_words(ALICE, there, N, 2, NOW), "Alice, 2 new stories, 2:00 PM")
        self.assertEqual(wording.story_chat_words(ME, there, N, 0, NOW), "Mine, 2 stories, 2:00 PM")
        self.assertEqual(wording.stories_words(0, 0), "")
        self.assertEqual(wording.stories_words(3, 1), "Stories, 3 chats, 1 with new ones")
        self.assertEqual(wording.stories_words(1, 0, mine=True), "Stories, only yours")
        self.assertEqual(wording.stories_words(1, 0, hidden=True), "Hidden stories, 1 chat")

    def test_a_message_about_one(self):
        def about(chat_id, **more):
            return wording.story_message_words(dict({"story_poster_chat_id": chat_id}, **more), N)
        self.assertEqual(about(ALICE), "Story from Alice")
        self.assertEqual(about(ME), "Your story")
        self.assertEqual(about(ALICE, via_mention=True), "Mentioned you in a story")
        self.assertEqual(about(ME, via_mention=True), "Mentioned in your story")

    def test_why_not_now(self):
        def why(kind, **more):
            return wording.cant_post_words(dict({"@type": "canPostStoryResult" + kind}, **more))
        self.assertEqual(why("Ok", story_count=3), "")
        self.assertIn("Premium members", why("PremiumNeeded"))
        self.assertEqual(why("MonthlyLimitExceeded", retry_after=3600), "You have posted as many stories as Telegram "
                         "allows this month. You can post the next one in 1 hour.")
        self.assertEqual(why("SomethingNew"), "Telegram lets you post no story now.")


class Whose(unittest.TestCase):
    def setUp(self):
        self.m = model.Model()
        self.m.me = ME

    def active(self, chat_id, numbers, read=0, hidden=False, order=0, date=None):
        return self.m.apply({"@type": "updateChatActiveStories", "active_stories": {
            "@type": "chatActiveStories", "chat_id": chat_id, "order": order, "max_read_story_id": read,
            "list": {"@type": "storyListArchive" if hidden else "storyListMain"},
            "stories": [{"story_id": n, "date": date or int(time.time())} for n in numbers]}})

    def test_yours_first_then_the_newest(self):
        self.active(ALICE, [1], order=5)
        self.active(BOB, [1], order=9)
        self.active(ME, [1], order=1)
        self.active(NEWS, [1], hidden=True, order=20)
        self.assertEqual(self.m.with_stories(), [ME, BOB, ALICE])
        self.assertEqual(self.m.with_stories(hidden=True), [NEWS])
        self.active(BOB, [])
        self.assertEqual(self.m.with_stories(), [ME, ALICE], "they are over")

    def test_new_ones(self):
        self.active(ALICE, [1, 2, 3], read=1)
        self.assertEqual(self.m.new_stories(ALICE), [2, 3])
        self.active(ME, [1, 2])
        self.assertEqual(self.m.new_stories(ME), [], "you know your own")
        self.assertEqual(self.m.new_stories(BOB), [])

    def test_what_is_news(self):
        def news(events):
            return ("story_new", ALICE) in events
        self.assertTrue(news(self.active(ALICE, [5])))
        self.assertFalse(news(self.active(ALICE, [5])), "known already")
        self.assertTrue(news(self.active(ALICE, [5, 6])))
        self.assertFalse(news(self.active(ALICE, [5, 6, 7], read=7)), "seen on your phone")
        self.assertFalse(news(self.active(ALICE, [5, 6, 7, 8], date=int(time.time()) - 3600)), "an hour old")


@unittest.skipUnless(files, "GTK is not here")
class Pictures(unittest.TestCase):
    def test_as_telegram_wants_it(self):
        """Upright, 1080 by 1920; all of the photo is there."""
        folder = tempfile.mkdtemp(prefix="sona-telegram-test-")
        self.addCleanup(shutil.rmtree, folder, True)
        for name, width, height in (("wide", 400, 200), ("tall", 100, 900), ("tiny", 1, 1)):
            path = os.path.join(folder, name + ".png")
            red = files.GdkPixbuf.Pixbuf.new(files.GdkPixbuf.Colorspace.RGB, False, 8, width, height)
            red.fill(0xFF0000FF)
            red.savev(path, "png", [], [])
            made = files.GdkPixbuf.Pixbuf.new_from_file(files.story_photo(path, folder))
            self.assertEqual((made.get_width(), made.get_height()), (1080, 1920), name)
            self.assertLess(os.path.getsize(files.story_photo(path, folder)), 10 * 1024 * 1024)
            line, pixels = made.get_rowstride(), made.get_pixels()
            middle = pixels[960 * line + 540 * 3:960 * line + 540 * 3 + 3]
            self.assertGreater(middle[0], 200, name + ": the photo is in the middle")
            corner = pixels[0:3]
            if name != "tall":
                self.assertLess(corner[0], 60, name + ": black above it")


if __name__ == "__main__":
    unittest.main()
