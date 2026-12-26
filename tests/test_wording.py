# The words a screen reader reads for chats and messages.

import datetime
import unittest

import helpers
import standin_world as world
from sona_telegram import wording

NOW = datetime.datetime(2026, 12, 22, 15, 30)


def stamp(*args):
    return int(datetime.datetime(*args).timestamp())

assert helpers.HERE  # it puts the program on the path


class Names:
    me = 1

    def user(self, i):
        return {2: "Alice Example", 3: "Bob Example"}.get(i, "Someone")

    def chat(self, i):
        return {-100: "Book Club"}.get(i, "a chat")


N = Names()


def message(content, **extra):
    m = {"id": 5, "chat_id": 2, "date": stamp(2026, 12, 22, 15, 5), "is_outgoing": False,
         "sender_id": {"@type": "messageSenderUser", "user_id": 2}, "content": content}
    m.update(extra)
    return m


def text(s, *entities):
    return {"@type": "messageText", "text": {"@type": "formattedText", "text": s, "entities": list(entities)}}


def entity(offset, length, kind, **more):
    return {"@type": "textEntity", "offset": offset, "length": length, "type": dict({"@type": kind}, **more)}


class Times(unittest.TestCase):
    def test_today_yesterday_and_older(self):
        self.assertEqual(wording.time_words(stamp(2026, 12, 22, 15, 5), NOW), "3:05 PM")
        self.assertEqual(wording.time_words(stamp(2026, 12, 22, 0, 7), NOW), "12:07 AM")
        self.assertEqual(wording.time_words(stamp(2026, 12, 21, 9, 0), NOW), "yesterday 9:00 AM")
        self.assertEqual(wording.time_words(stamp(2026, 3, 4, 12, 0), NOW), "March 4, 12:00 PM")
        self.assertEqual(wording.time_words(stamp(2025, 3, 4, 12, 0), NOW), "March 4, 2025, 12:00 PM")

    def test_the_line_of_a_day(self):
        self.assertEqual(wording.day_words(stamp(2026, 12, 22, 1, 0), NOW), "Today")
        self.assertEqual(wording.day_words(stamp(2026, 12, 21, 23, 59), NOW), "Yesterday")
        self.assertEqual(wording.day_words(stamp(2026, 12, 20, 9, 0), NOW), "Sunday, December 20")
        self.assertEqual(wording.day_words(stamp(2025, 12, 20, 9, 0), NOW), "Saturday, December 20, 2025")

    def test_durations_and_sizes(self):
        self.assertEqual(wording.duration_words(1), "1 second")
        self.assertEqual(wording.duration_words(7), "7 seconds")
        self.assertEqual(wording.duration_words(65), "1 minute 5 seconds")
        self.assertEqual(wording.duration_words(120), "2 minutes")
        self.assertEqual(wording.duration_words(3720), "1 hour 2 minutes")
        self.assertEqual(wording.span_words(604800), "1 week")
        self.assertEqual(wording.span_words(2 * 86400), "2 days")
        self.assertEqual(wording.span_words(3600), "1 hour")
        self.assertEqual(wording.size_words(2100), "2 kilobytes")
        self.assertEqual(wording.size_words(2_100_000), "2.1 megabytes")
        self.assertEqual(wording.size_words(8_000_000), "8 megabytes")
        self.assertEqual(wording.size_words(1_020_000), "1 megabyte")
        self.assertEqual(wording.size_words(1200), "1 kilobyte")
        self.assertEqual(wording.size_words(999_700), "1 megabyte")
        self.assertEqual(wording.size_words(1_250_000_000), "1.2 gigabytes")
        self.assertEqual(wording.size_words(4_000_000_000_000), "4000 gigabytes")
        self.assertEqual(wording.size_words(1), "1 byte")

    def test_what_a_bot_found(self):
        def words(kind, **more):
            return wording.found_words(dict({"@type": "inlineQueryResult" + kind, "id": "1"}, **more))
        self.assertEqual(words("Article", title="Texas", description="A state in the south of the United States."),
                         "Texas. A state in the south of the United States.")
        self.assertEqual(words("Animation", title="", animation=world.animation(1, "a.mp4")), "GIF")
        self.assertEqual(words("Photo", title="A cat", description="", photo=world.photo(1, 5)), "Photo. A cat")
        self.assertEqual(words("Sticker", sticker=world.sticker(1, "\U0001f600")), "Sticker \U0001f600")
        self.assertEqual(words("VoiceNote", title="Hello", voice_note=world.voice(1, 7)),
                         "Voice message, 7 seconds. Hello")
        self.assertEqual(words("Video", title="Waves", description="The sea", video={"duration": 65}),
                         "Video, 1 minute 5 seconds. Waves. The sea")
        self.assertEqual(words("Audio", audio={"performer": "Holst", "title": "Mars", "duration": 60}),
                         "Audio: Holst, Mars, 1 minute")
        self.assertEqual(words("Document", title="Notes", description="", document={
            "file_name": "notes.pdf", "document": world.a_file(1, 2000)}), "File: notes.pdf, 2 kilobytes. Notes")
        self.assertEqual(words("Venue", venue={"title": "Library", "address": "Main Street 1"}),
                         "Place: Library, Main Street 1")
        self.assertEqual(words("Location", title="Here", location={}), "Location. Here")
        self.assertEqual(words("Contact", contact={"first_name": "Ann", "last_name": "", "phone_number": ""}),
                         "Contact: Ann")
        self.assertEqual(words("Game", game={"title": "Chess"}), "Game: Chess")
        self.assertEqual(wording.size_words(0), "")
        self.assertEqual(wording.number(1234567), "1,234,567")

    def test_days_as_people_type_them(self):
        def day(words):
            got = wording.parse_day(words, NOW)
            return got and got.isoformat()
        self.assertEqual(day("12/20/2026"), "2026-12-20")
        self.assertEqual(day("2026-12-20"), "2026-12-20")
        self.assertEqual(day("December 20"), "2026-12-20")
        self.assertEqual(day("20 dec 2025"), "2025-12-20")
        self.assertEqual(day("Dec 24th"), "2025-12-24")         # the last one there was
        self.assertEqual(day("today"), "2026-12-22")
        self.assertEqual(day("Yesterday"), "2026-12-21")
        self.assertEqual(day("24/12/2025"), "2025-12-24")
        self.assertIsNone(day("the day we met"))
        self.assertIsNone(day("13/32"))
        self.assertIsNone(day(""))


class Messages(unittest.TestCase):
    def words(self, m, find=lambda _i: None, **how):
        return wording.message_words(m, N, find, NOW, **how)

    def test_plain_text(self):
        self.assertEqual(self.words(message(text("Hi there!"))), "Alice Example: Hi there! Received 3:05 PM")
        # One that has just come needs no time, and in your own chats with
        # one person the name can be left out.
        self.assertEqual(self.words(message(text("Hi")), when=False), "Alice Example: Hi")
        self.assertEqual(self.words(message(text("Hi")), sender=False), "Hi. Received 3:05 PM")

    def test_own_message(self):
        m = message(text("On my way"), is_outgoing=True)
        self.assertEqual(self.words(m, seen=False), "You, not seen: On my way. Sent 3:05 PM")
        self.assertEqual(self.words(m, seen=True), "You: On my way. Sent 3:05 PM. Seen")
        self.assertEqual(self.words(m), "You: On my way. Sent 3:05 PM")
        pending = message(text("On my way"), is_outgoing=True, sending_state={"@type": "messageSendingStatePending"})
        self.assertEqual(self.words(pending, seen=False), "You: On my way. Sending")
        failed = message(text("On my way"), is_outgoing=True, sending_state={"@type": "messageSendingStateFailed"})
        self.assertEqual(self.words(failed), "You: On my way. Not sent")
        later = message(text("Later"), is_outgoing=True, scheduling_state={
            "@type": "messageSchedulingStateSendAtDate", "send_date": stamp(2026, 12, 24, 8, 15)})
        self.assertEqual(self.words(later), "You: Later. Will be sent December 24, 8:15 AM")

    def test_reply_forward_edit_reactions(self):
        first = message(text("Are we meeting on Friday at the library?"), id=4)
        m = message(text("Yes"), id=5, edit_date=1,
                    reply_to={"@type": "messageReplyToMessage", "chat_id": 2, "message_id": 4},
                    forward_info={"origin": {"@type": "messageOriginUser", "sender_user_id": 3}},
                    interaction_info={"reactions": {"reactions": [
                        {"type": {"@type": "reactionTypeEmoji", "emoji": "\U0001F44D"},
                         "total_count": 2, "is_chosen": True},
                        {"type": {"@type": "reactionTypeEmoji", "emoji": "❤"}, "total_count": 1}]}})
        self.assertEqual(
            self.words(m, {4: first}.get),
            "Alice Example: Replying to Alice Example. Forwarded from Bob Example. Yes. Edited. Received 3:05 PM. "
            "Reactions: \U0001F44D 2, yours; ❤ 1")

    def test_replies_to_what_is_not_there(self):
        m = message(text("Yes"), reply_to={"@type": "messageReplyToMessage", "chat_id": 2, "message_id": 99})
        self.assertEqual(self.words(m), "Alice Example: Replying to an earlier message. Yes. Received 3:05 PM")
        elsewhere = message(text("Yes"), reply_to={
            "@type": "messageReplyToMessage", "chat_id": -100, "message_id": 4,
            "origin": {"@type": "messageOriginUser", "sender_user_id": 3},
            "quote": {"@type": "textQuote", "text": {"@type": "formattedText", "text": "on Friday"},
                      "is_manual": True}})
        self.assertEqual(self.words(elsewhere), "Alice Example: Replying to Bob Example: on Friday. Yes. "
                                                "Received 3:05 PM")

    def test_attachments(self):
        voice = message({"@type": "messageVoiceNote", "voice_note": {"duration": 7}})
        self.assertEqual(self.words(voice), "Alice Example: Voice message, 7 seconds. Received 3:05 PM")
        doc = message({"@type": "messageDocument", "caption": {"text": "For you"},
                       "document": {"file_name": "list.pdf", "document": {"size": 2_100_000}}})
        self.assertEqual(self.words(doc), "Alice Example: File: list.pdf, 2.1 megabytes: For you. Received 3:05 PM")
        photo = message({"@type": "messagePhoto", "photo": {"sizes": []}})
        self.assertEqual(self.words(photo), "Alice Example: Photo. Received 3:05 PM")
        hidden = message({"@type": "messagePhoto", "photo": {"sizes": []}, "has_spoiler": True})
        self.assertEqual(self.words(hidden), "Alice Example: Hidden photo. Received 3:05 PM")
        sticker = message({"@type": "messageSticker", "sticker": {"emoji": "\U0001F600"}})
        self.assertEqual(self.words(sticker), "Alice Example: Sticker \U0001F600. Received 3:05 PM")
        call = message({"@type": "messageCall", "discard_reason": {"@type": "callDiscardReasonMissed"}})
        self.assertEqual(self.words(call), "Alice Example: Missed call. Received 3:05 PM")
        self.assertEqual(wording.notice_words({"title": "Alice Example"}, True, call, N),
                         "Missed call from Alice Example.")
        place = message({"@type": "messageVenue", "venue": {"title": "Library", "address": "Main Street 1"}})
        self.assertEqual(self.words(place), "Alice Example: Place: Library, Main Street 1. Received 3:05 PM")

    def test_calls(self):
        def call(reason, mine=False, **more):
            return message(dict({"@type": "messageCall", "discard_reason": {
                "@type": "callDiscardReason" + reason}}, **more), is_outgoing=mine, chat_id=-100)
        for m, words, missed in (
                (call("Missed"), "missed call", True), (call("Missed", True), "you called: not answered", False),
                (call("Declined"), "call, declined", False), (call("Declined", True), "you called: declined", False),
                (call("HungUp", duration=125), "call, 2 minutes 5 seconds", False),
                (call("Disconnected", True, duration=60), "you called: 1 minute", False),
                (call("HungUp", True), "you called: connected", False),
                (call("Missed", is_video=True), "missed video call", True),
                (call("HungUp", True, is_video=True, duration=3), "video call, 3 seconds", False)):
            self.assertRegex(wording.call_row_words(m, N), "^Book Club, %s, December 22, .*3:05 PM$" % words)
            self.assertEqual(wording.missed_call(m), missed)
        self.assertFalse(wording.missed_call(message({"@type": "messageText", "text": {"text": "Missed call"}})))

    def test_polls_and_checklists(self):
        poll = {"question": {"text": "Pizza?"}, "total_voter_count": 4, "options": [
            {"text": {"text": "Yes"}, "vote_percentage": 75}, {"text": {"text": "No"}, "vote_percentage": 25}]}
        # Before you vote, the results are not told.
        self.assertEqual(wording.poll_words(poll), "Poll: Pizza? Choices: Yes; No. 4 votes")
        poll["options"][0]["is_chosen"] = True
        self.assertEqual(wording.poll_words(poll),
                         "Poll: Pizza? Choices: Yes, 75 percent, your vote; No, 25 percent. 4 votes")
        tasks = {"title": {"text": "Picnic"}, "tasks": [
            {"id": 1, "text": {"text": "Bread"}}, {"id": 2, "text": {"text": "Cheese"}, "completion_date": 5}]}
        self.assertEqual(wording.checklist_words(tasks, N), "Checklist: Picnic. 1 of 2 done. Bread; Cheese, done")

    def test_hidden_words(self):
        m = message(text("The end is a surprise", entity(11, 10, "textEntityTypeSpoiler")))
        self.assertEqual(self.words(m), "Alice Example: The end is (hidden text). Received 3:05 PM")
        self.assertEqual(self.words(m, revealed=True), "Alice Example: The end is a surprise. Received 3:05 PM")

    def test_a_link_with_its_page(self):
        m = message(dict(text("See https://sonalinux.com"), link_preview={"title": "Sona Linux"}))
        self.assertEqual(self.words(m), "Alice Example: See https://sonalinux.com. Link: Sona Linux. Received 3:05 PM")

    def test_what_happened_in_a_group(self):
        m = message({"@type": "messageChatAddMembers", "member_user_ids": [3, 2]}, chat_id=-100)
        self.assertEqual(self.words(m), "Alice Example added Bob Example and Alice Example. 3:05 PM")
        left = message({"@type": "messageChatDeleteMember", "user_id": 2}, chat_id=-100)
        self.assertEqual(self.words(left), "Alice Example left the group. 3:05 PM")
        self.assertTrue(wording.is_service(left))
        self.assertFalse(wording.is_service(message(text("Hi"))))

    def test_unknown_kind_is_named(self):
        m = message({"@type": "messageHologram"})
        self.assertIn("can't show yet (Hologram)", self.words(m))

    def test_channel_post(self):
        m = message(text("News"), sender_id={"@type": "messageSenderChat", "chat_id": -100}, is_channel_post=True,
                    author_signature="Bob", interaction_info={"view_count": 1200, "reply_info": {"reply_count": 2}})
        self.assertEqual(self.words(m), "Book Club: News. By Bob. 3:05 PM. 1,200 views. 2 comments")

    def test_a_bots_buttons_are_counted(self):
        m = message(text("Choose"), reply_markup={"@type": "replyMarkupInlineKeyboard", "rows": [
            [{"text": "Yes"}, {"text": "No"}], [{"text": "Maybe"}]]})
        self.assertEqual(self.words(m), "Alice Example: Choose. Received 3:05 PM. 3 buttons")


class Chats(unittest.TestCase):
    def test_chat_row(self):
        self.assertEqual(wording.chat_words("Alice", 2, 0, True, True, "Hi", when="3:05 PM"),
                         "Alice, pinned, 2 new messages, muted. Hi. 3:05 PM")
        self.assertEqual(wording.chat_words("Bob"), "Bob")
        self.assertEqual(wording.chat_words("Club", 1, 1, kind="group"), "Club, group, 1 new message, 1 mention")
        # A draft, or what somebody is doing now, instead of the last message.
        self.assertEqual(wording.chat_words("Bob", preview="Hi", draft="Dear B"), "Bob. Draft: Dear B")
        self.assertEqual(wording.chat_words("Bob", preview="Hi", now_doing="typing"), "Bob. typing")

    def test_preview(self):
        m = message(text("A long message " * 20))
        p = wording.preview_words(m, N, private=True)
        self.assertTrue(p.startswith("A long message") and p.endswith("...") and len(p) <= 84)
        self.assertEqual(wording.preview_words(message(text("Hi")), N, private=False), "Alice Example: Hi")
        self.assertEqual(wording.preview_words(message(text("Hi"), is_outgoing=True), N, True), "You: Hi")
        # In Saved Messages, everything is yours: no need to say so.
        self.assertEqual(wording.preview_words(message(text("Buy bread"), chat_id=1, is_outgoing=True), N, True),
                         "Buy bread")

    def test_notice(self):
        self.assertEqual(wording.notice_words("Alice Example", True, message(text("Hi")), N),
                         "Message from Alice Example: Hi")
        self.assertEqual(wording.notice_words("Book Club", False, message(text("Hi")), N),
                         "Book Club, from Alice Example: Hi")

    def test_people(self):
        self.assertEqual(wording.status_words({"@type": "userStatusOnline"}), "online")
        self.assertEqual(wording.status_words({"@type": "userStatusOffline", "was_online": stamp(2026, 12, 21, 9, 0)},
                                              NOW), "last seen yesterday 9:00 AM")
        self.assertEqual(wording.status_words({"@type": "userStatusRecently"}), "last seen recently")
        doing = {("messageSenderUser", 2): "chatActionTyping"}
        self.assertEqual(wording.action_words(doing, N, True), "typing")
        self.assertEqual(wording.action_words(doing, N, False), "Alice Example is typing")


class Limits(unittest.TestCase):
    def test_too_many_letters(self):
        self.assertEqual(wording.too_long("A name", "Sona", 4), "")
        self.assertEqual(wording.too_long("A name", " Sonas ", 4), "A name has at most 4 letters, this one has 5.")
        # Telegram counts an emoji as two.
        self.assertEqual(wording.too_long("A name", "\U0001F389" * 2, 3),
                         "A name has at most 3 letters, this one has 4.")
        self.assertEqual(wording.too_long("A name", None, 3), "")

    def test_names_of_groups(self):
        self.assertEqual(wording.name_wrong("  "), "Type a name.")
        self.assertEqual(wording.name_wrong("Book Club", "We read together."), "")
        self.assertIn("A name has at most 128 letters", wording.name_wrong("a" * 129))
        self.assertIn("A description has at most 255 letters", wording.name_wrong("Book Club", "b" * 256))


class Errors(unittest.TestCase):
    def test_plain_errors(self):
        self.assertIn("country code", wording.error_words({"code": 400, "message": "PHONE_NUMBER_INVALID"}))
        self.assertEqual(wording.error_words({"code": 400, "message": "PHONE_CODE_INVALID"}),
                         "That code is not right. Check it, and type it again.")
        self.assertEqual(wording.error_words({"code": 400, "message": "PASSWORD_HASH_INVALID"}),
                         "That password is not right. Try again.")
        self.assertEqual(wording.error_words({"code": 429, "message": "Too Many Requests: retry after 125"}),
                         "Telegram asks you to wait 2 minutes 5 seconds before trying again.")
        self.assertEqual(wording.error_words({"code": 400, "message": "WEIRD_THING"}), "Telegram said: weird thing.")
        self.assertEqual(wording.error_words({"code": 400, "message": "SLOWMODE_WAIT_30"}),
                         "Everybody has to wait between two messages here. You can write again in 30 seconds.")
        self.assertEqual(wording.error_words({"code": 400, "message": "CHAT_SEND_PHOTOS_FORBIDDEN"}),
                         "You can't send that in this chat.")

    def test_phone_numbers_in_groups(self):
        self.assertEqual(wording.phone_words("15555550100"), "+1 555 555 0100")
        self.assertEqual(wording.phone_words("+441632960960"), "+44 163 296 0960")
        self.assertEqual(wording.phone_words(""), "")

        def telegram(query):
            self.assertEqual(query["phone_number_prefix"], "4915123456789")
            return {"@type": "phoneNumberInfo", "country_calling_code": "49",
                    "formatted_phone_number": "1512 3456789"}
        self.assertEqual(wording.phone_words("+49 15123456789", telegram), "+49 1512 3456789")
        self.assertEqual(wording.phone_words("4915123456789", lambda q: {"@type": "ok"}),
                         "+49 151 234 567 89")

    def test_code_places(self):
        sms = {"phone_number": "+15555550100", "type": {"@type": "authenticationCodeTypeSms"}}
        self.assertEqual(wording.code_type_words(sms), "Telegram sent a code by text message to +1 555 555 0100.")
        app = {"type": {"@type": "authenticationCodeTypeTelegramMessage"}}
        self.assertIn("Telegram app", wording.code_type_words(app))


if __name__ == "__main__":
    unittest.main()
