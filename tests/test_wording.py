# The words a screen reader reads for chats and messages.

import datetime
import unittest

import helpers
from sona_telegram import wording

NOW = datetime.datetime(2026, 12, 22, 15, 30)


def stamp(*args):
    return int(datetime.datetime(*args).timestamp())

assert helpers.HERE  # it puts the program on the path


class Names:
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


def text(s):
    return {"@type": "messageText", "text": {"@type": "formattedText", "text": s}}


class Times(unittest.TestCase):
    def test_today_yesterday_and_older(self):
        self.assertEqual(wording.time_words(stamp(2026, 12, 22, 15, 5), NOW), "3:05 PM")
        self.assertEqual(wording.time_words(stamp(2026, 12, 22, 0, 7), NOW), "12:07 AM")
        self.assertEqual(wording.time_words(stamp(2026, 12, 21, 9, 0), NOW), "yesterday 9:00 AM")
        self.assertEqual(wording.time_words(stamp(2026, 3, 4, 12, 0), NOW), "March 4, 12:00 PM")
        self.assertEqual(wording.time_words(stamp(2025, 3, 4, 12, 0), NOW), "March 4 2025, 12:00 PM")

    def test_durations_and_sizes(self):
        self.assertEqual(wording.duration_words(1), "1 second")
        self.assertEqual(wording.duration_words(7), "7 seconds")
        self.assertEqual(wording.duration_words(65), "1 minute 5 seconds")
        self.assertEqual(wording.duration_words(120), "2 minutes")
        self.assertEqual(wording.duration_words(3720), "1 hour 2 minutes")
        self.assertEqual(wording.size_words(2100), "2 kilobytes")
        self.assertEqual(wording.size_words(2_100_000), "2.1 megabytes")


class Messages(unittest.TestCase):
    def words(self, m, find=lambda _i: None):
        return wording.message_words(m, N, find, NOW)

    def test_plain_text(self):
        self.assertEqual(self.words(message(text("Hi there!"))), "Alice Example, 3:05 PM: Hi there!")

    def test_own_message_and_sending(self):
        m = message(text("On my way"), is_outgoing=True,
                    sending_state={"@type": "messageSendingStatePending"})
        self.assertEqual(self.words(m), "You, 3:05 PM: On my way. Sending")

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
            "Alice Example, 3:05 PM: Yes. In reply to Alice Example: Are we meeting on Friday at "
            "the library? Forwarded from Bob Example. Edited. Reactions: \U0001F44D 2, yours; ❤ 1")

    def test_reply_to_a_message_not_loaded(self):
        m = message(text("Yes"), reply_to={"@type": "messageReplyToMessage", "chat_id": 2,
                                           "message_id": 99})
        self.assertEqual(self.words(m), "Alice Example, 3:05 PM: Yes. In reply to an earlier message")

    def test_attachments(self):
        voice = message({"@type": "messageVoiceNote", "voice_note": {"duration": 7}})
        self.assertEqual(self.words(voice), "Alice Example, 3:05 PM: Voice message, 7 seconds")
        doc = message({"@type": "messageDocument", "caption": {"text": "For you"},
                       "document": {"file_name": "list.pdf", "document": {"size": 2_100_000}}})
        self.assertEqual(self.words(doc), "Alice Example, 3:05 PM: File: list.pdf, 2.1 megabytes: For you")
        photo = message({"@type": "messagePhoto", "photo": {"sizes": []}})
        self.assertEqual(self.words(photo), "Alice Example, 3:05 PM: Photo")
        sticker = message({"@type": "messageSticker", "sticker": {"emoji": "\U0001F600"}})
        self.assertEqual(self.words(sticker), "Alice Example, 3:05 PM: Sticker \U0001F600")
        call = message({"@type": "messageCall", "discard_reason": {"@type": "callDiscardReasonMissed"}})
        self.assertEqual(self.words(call), "Alice Example, 3:05 PM: Missed call")
        poll = message({"@type": "messagePoll", "poll": {
            "question": {"text": "Pizza?"}, "options": [{"text": {"text": "Yes"}}, {"text": {"text": "No"}}]}})
        self.assertEqual(self.words(poll), "Alice Example, 3:05 PM: Poll: Pizza?. Choices: Yes; No.")

    def test_what_happened_in_a_group(self):
        m = message({"@type": "messageChatAddMembers", "member_user_ids": [3, 2]}, chat_id=-100)
        self.assertEqual(self.words(m), "Alice Example, 3:05 PM: added Bob Example and Alice Example")
        left = message({"@type": "messageChatDeleteMember", "user_id": 2}, chat_id=-100)
        self.assertEqual(self.words(left), "Alice Example, 3:05 PM: left the group")

    def test_unknown_kind_is_named(self):
        m = message({"@type": "messageGiveaway"})
        self.assertIn("can't show yet (Giveaway)", self.words(m))

    def test_channel_post(self):
        m = message(text("News"), sender_id={"@type": "messageSenderChat", "chat_id": -100})
        self.assertTrue(self.words(m).startswith("Book Club, 3:05 PM: News"))


class Chats(unittest.TestCase):
    def test_chat_row(self):
        self.assertEqual(wording.chat_words("Alice", 2, 0, True, True, "Hi"),
                         "Alice, 2 unread, pinned, muted. Hi")
        self.assertEqual(wording.chat_words("Bob"), "Bob")
        self.assertEqual(wording.chat_words("Club", 0, 1), "Club, 1 mention")

    def test_preview(self):
        m = message(text("A long message " * 20))
        p = wording.preview_words(m, N, private=True)
        self.assertTrue(p.startswith("A long message") and p.endswith("...") and len(p) <= 84)
        self.assertEqual(wording.preview_words(message(text("Hi")), N, private=False), "Alice Example: Hi")
        self.assertEqual(wording.preview_words(message(text("Hi"), is_outgoing=True), N, True), "You: Hi")

    def test_notice(self):
        self.assertEqual(wording.notice_words("Alice Example", True, message(text("Hi")), N),
                         "Message from Alice Example: Hi")
        self.assertEqual(wording.notice_words("Book Club", False, message(text("Hi")), N),
                         "Book Club, from Alice Example: Hi")


class Errors(unittest.TestCase):
    def test_plain_errors(self):
        self.assertIn("country code", wording.error_words({"code": 400, "message": "PHONE_NUMBER_INVALID"}))
        self.assertEqual(wording.error_words({"code": 400, "message": "PHONE_CODE_INVALID"}),
                         "That code is not right. Check it, and type it again.")
        self.assertEqual(wording.error_words({"code": 400, "message": "PASSWORD_HASH_INVALID"}),
                         "That password is not right. Try again.")
        self.assertEqual(wording.error_words({"code": 429, "message": "Too Many Requests: retry after 125"}),
                         "Telegram asks you to wait 2 minutes 5 seconds before trying again.")
        self.assertEqual(wording.error_words({"code": 400, "message": "WEIRD"}), "Telegram said: WEIRD.")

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
