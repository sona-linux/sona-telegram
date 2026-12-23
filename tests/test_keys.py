# Which key does what, where (keys.py).

import unittest

import helpers
from sona_telegram.keys import action

assert helpers.HERE  # it puts the program on the path


class Keys(unittest.TestCase):
    def test_everywhere(self):
        for place in ("chats", "filter", "messages", "composer", "chat", "login", "missing"):
            self.assertEqual(action(place, "F1"), "help", place)
            self.assertEqual(action(place, "q", ctrl=True), "quit", place)

    def test_chat_list(self):
        self.assertEqual(action("chats", "Return"), "open_chat")
        self.assertEqual(action("chats", "KP_Enter"), "open_chat")
        self.assertEqual(action("chats", "f", ctrl=True), "find_chat")
        self.assertEqual(action("filter", "Escape"), "clear_filter")
        self.assertEqual(action("filter", "Down"), "to_chats")
        # Letters stay with the list (and Linda's search by first letter).
        self.assertIsNone(action("chats", "r"))
        self.assertIsNone(action("chats", "Down"))

    def test_message_list(self):
        self.assertEqual(action("messages", "r"), "reply")
        self.assertEqual(action("messages", "R"), "reply")   # Caps Lock on
        self.assertEqual(action("messages", "e"), "edit")
        self.assertEqual(action("messages", "Delete"), "delete")
        self.assertEqual(action("messages", "space"), "activate")
        self.assertEqual(action("messages", "Return"), "activate")
        self.assertEqual(action("messages", "Escape"), "back")
        self.assertEqual(action("messages", "End", ctrl=True), "newest")
        self.assertEqual(action("messages", "F2"), "repeat")
        self.assertEqual(action("messages", "Up"), "maybe_older")
        # Shift+R and Shift+Delete are left alone.
        self.assertIsNone(action("messages", "R", shift=True))
        self.assertIsNone(action("messages", "Delete", shift=True))

    def test_chat_keys_from_anywhere_in_a_chat(self):
        for place in ("messages", "composer", "chat", "search"):
            self.assertEqual(action(place, "n", ctrl=True), "compose", place)
            self.assertEqual(action(place, "m", alt=True), "compose", place)
            self.assertEqual(action(place, "r", ctrl=True), "record", place)
            self.assertEqual(action(place, "f", ctrl=True), "search", place)
            self.assertEqual(action(place, "o", ctrl=True), "open_attachment", place)
            self.assertEqual(action(place, "s", ctrl=True), "save_attachment", place)
            self.assertEqual(action(place, "F3"), "next_match", place)
            self.assertEqual(action(place, "F3", shift=True), "previous_match", place)

    def test_tab_leaves_the_lists(self):
        for place in ("chats", "messages"):
            self.assertEqual(action(place, "Tab"), "tab_out")
            self.assertEqual(action(place, "ISO_Left_Tab", shift=True), "tab_back")
        self.assertIsNone(action("composer", "Tab"))

    def test_message_box(self):
        self.assertEqual(action("composer", "Return"), "send")
        self.assertEqual(action("composer", "Return", shift=True), "newline")
        self.assertEqual(action("composer", "Escape"), "leave_composer")
        # Letters, and Control+End, are for typing and moving in the text.
        self.assertIsNone(action("composer", "r"))
        self.assertIsNone(action("composer", "e"))
        self.assertIsNone(action("composer", "Delete"))
        self.assertIsNone(action("composer", "End", ctrl=True))

    def test_search_box(self):
        self.assertEqual(action("search", "Return"), "find_in_chat")
        self.assertEqual(action("search", "Escape"), "close_search")

    def test_buttons_keep_enter_and_space(self):
        # On a button, Enter and Space press it: no key of the page takes them.
        for place in ("chats_page", "search_buttons", "chat", "media", "kind_buttons", "info"):
            for key in ("Return", "KP_Enter", "space"):
                self.assertIsNone(action(place, key), (place, key))
        # Their pages' keys still work there.
        self.assertEqual(action("chats_page", "m", ctrl=True), "shared_media")
        self.assertEqual(action("chats_page", "f", ctrl=True), "find_chat")
        self.assertEqual(action("search_buttons", "Escape"), "close_search")
        self.assertEqual(action("search_buttons", "F3"), "next_match")
        self.assertEqual(action("search_buttons", "o", ctrl=True), "open_attachment")
        self.assertEqual(action("chat", "Escape"), "back")

    def test_kind_buttons(self):
        # One Tab stop; the arrows go through them.
        self.assertEqual(action("kind_buttons", "Tab"), "tab_out")
        self.assertEqual(action("kind_buttons", "ISO_Left_Tab", shift=True), "tab_back")
        self.assertEqual(action("kind_buttons", "Right"), "kind_button_next")
        self.assertEqual(action("kind_buttons", "Down"), "kind_button_next")
        self.assertEqual(action("kind_buttons", "Left"), "kind_button_previous")
        self.assertEqual(action("kind_buttons", "Up"), "kind_button_previous")
        self.assertEqual(action("kind_buttons", "Escape"), "media_back")
        self.assertEqual(action("kind_buttons", "f", ctrl=True), "media_find")
        self.assertEqual(action("kind_buttons", "i", ctrl=True), "chat_info")

    def test_no_control_alt_keys(self):
        # Control+Alt belongs to the Sona desktop and the screen reader.
        for place in ("chats", "messages", "composer", "chat"):
            for key in ("t", "e", "s", "Up", "Down", "Left", "Right", "Delete", "r", "n"):
                self.assertIsNone(action(place, key, ctrl=True, alt=True), (place, key))


if __name__ == "__main__":
    unittest.main()
