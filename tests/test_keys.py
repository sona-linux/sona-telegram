# Which key does what, where (keys.py), and what the help says of them.

import re
import unittest

import helpers
from sona_telegram import keys
from sona_telegram.keys import action

assert helpers.HERE  # it puts the program on the path

INSIDE = tuple(keys.TABLES) + keys.MEDIA_PLACES + keys.INFO_PLACES


class Keys(unittest.TestCase):
    def test_everywhere(self):
        for place in INSIDE:
            self.assertEqual(action(place, "F1"), "help", place)
            self.assertEqual(action(place, "F10"), "main_menu", place)
            self.assertEqual(action(place, "q", ctrl=True), "quit", place)
            self.assertEqual(action(place, "n", ctrl=True), "new_chat", place)
            self.assertEqual(action(place, "1", alt=True), "to_chats", place)
            self.assertEqual(action(place, "3", ctrl=True), "folder_number", place)
        # Before you are logged in, and while it is locked: only these.
        for place in keys.OUTSIDE:
            self.assertEqual(action(place, "F1"), "help", place)
            self.assertEqual(action(place, "q", ctrl=True), "quit", place)
            for key, mods in (("n", {"ctrl": True}), ("1", {"alt": True}), ("F10", {}),
                              ("2", {"ctrl": True, "shift": True})):
                self.assertIsNone(action(place, key, **mods), (place, key))
            self.assertEqual(action(place, "Escape"), "stop_adding" if place == "login" else None, place)

    def test_your_accounts(self):
        for n in "123456":
            for place in INSIDE:
                self.assertEqual(action(place, n, ctrl=True, shift=True), "account_number", (place, n))
        # Six is the most that Telegram allows.
        self.assertIsNone(action("chats", "7", ctrl=True, shift=True))

    def test_calls(self):
        for place in INSIDE:
            self.assertEqual(action(place, "c", alt=True, shift=True), "call", place)
        # In rows and lists, where no box needs these letters.
        for place in ("chats", "messages"):
            self.assertEqual(action(place, "y", alt=True), "answer_call", place)
            self.assertEqual(action(place, "n", alt=True), "end_call", place)
            self.assertEqual(action(place, "a", alt=True), "mute_call", place)

    def test_chat_list(self):
        self.assertEqual(action("chats", "Return"), "open_chat")
        self.assertEqual(action("chats", "KP_Enter"), "open_chat")
        self.assertEqual(action("chats", "Delete"), "delete_chat")
        self.assertEqual(action("chats", "space", ctrl=True), "select_chat")
        self.assertEqual(action("chats", "f", ctrl=True), "search_chats")
        self.assertEqual(action("search", "Down"), "to_results")
        self.assertEqual(action("search", "Escape"), "escape")
        # The arrows, and letters (the screen reader's search by first
        # letter), stay with the list.
        for key in ("r", "Down", "Up", "Home", "End"):
            self.assertIsNone(action("chats", key), key)

    def test_message_list(self):
        self.assertEqual(action("messages", "Return"), "reply")
        self.assertEqual(action("messages", "space"), "activate")
        self.assertEqual(action("messages", "BackSpace"), "edit")
        self.assertEqual(action("messages", "Delete"), "delete")
        self.assertEqual(action("messages", "Escape"), "escape")
        self.assertEqual(action("messages", "F2"), "repeat")
        self.assertEqual(action("messages", "Left"), "say_replied")
        self.assertEqual(action("messages", "End", ctrl=True), "newest")
        self.assertEqual(action("messages", "Up"), "maybe_older")
        self.assertEqual(action("messages", "KP_Down"), "maybe_newer")
        self.assertEqual(action("messages", "C", ctrl=True), "copy")        # Caps Lock on
        # Letters have no key here: they go into the message box (window.py).
        for key in ("r", "e", "f", "R"):
            self.assertIsNone(action("messages", key), key)
        self.assertIsNone(action("messages", "Delete", shift=True))

    def test_chat_keys_from_anywhere_in_a_chat(self):
        for place in keys.CHAT_PLACES:
            self.assertEqual(action(place, "r", ctrl=True), "record", place)
            self.assertEqual(action(place, "o", ctrl=True), "send_file", place)
            self.assertEqual(action(place, "a", alt=True, shift=True), "attach", place)
            self.assertEqual(action(place, "m", ctrl=True), "shared_media", place)
            self.assertEqual(action(place, "f", ctrl=True), "find", place)
            self.assertEqual(action(place, "F3"), "next_match", place)
            self.assertEqual(action(place, "F3", shift=True), "previous_match", place)
        for place in ("messages", "buttons", "chat_search", "right"):
            self.assertEqual(action(place, "i", ctrl=True), "chat_info", place)

    def test_writing(self):
        self.assertEqual(action("composer", "Return"), "send")
        self.assertEqual(action("composer", "Return", shift=True), "newline")
        self.assertEqual(action("composer", "b", ctrl=True), "bold")
        self.assertEqual(action("composer", "i", ctrl=True), "italic")      # and not the chat's info
        self.assertEqual(action("composer", "greater", ctrl=True, shift=True), "quote")
        self.assertEqual(action("composer", "Up", ctrl=True), "reply_previous")
        self.assertEqual(action("composer", "Tab"), "take_suggestion")
        # Moving, cutting, copying and pasting in the text stay with GTK.
        for key, mods in (("r", {}), ("Delete", {}), ("Left", {}), ("Home", {}), ("Left", {"ctrl": True}),
                          ("a", {"ctrl": True}), ("c", {"ctrl": True}), ("v", {"ctrl": True}), ("x", {"ctrl": True}),
                          ("z", {"ctrl": True}), ("Left", {"shift": True}), ("Home", {"ctrl": True})):
            self.assertIsNone(action("composer", key, **mods), (key, mods))

    def test_tab_leaves_a_list(self):
        for place in keys.LISTS:
            self.assertEqual(action(place, "Tab"), "tab_out", place)
            self.assertEqual(action(place, "ISO_Left_Tab", shift=True), "tab_back", place)
        for place in ("search", "buttons", "info", "login"):
            self.assertIsNone(action(place, "Tab"), place)

    def test_rows_of_buttons_and_tabs(self):
        for place in ("buttons", "left_buttons"):
            self.assertEqual(action(place, "Right"), "button_right")
            self.assertEqual(action(place, "Up"), "button_left")
        self.assertEqual(action("tabs", "Right"), "tab_right")
        self.assertEqual(action("tabs", "Left"), "tab_left")
        self.assertEqual(action("kind_buttons", "Right"), "kind_button_next")
        self.assertEqual(action("kind_buttons", "Up"), "kind_button_previous")

    def test_buttons_keep_enter_and_space(self):
        # On a button, Enter and Space press it: no key of the page takes them.
        for place in ("buttons", "left_buttons", "left", "right", "tabs", "media", "kind_buttons", "info"):
            for key in ("Return", "KP_Enter", "space"):
                self.assertIsNone(action(place, key), (place, key))

    def test_no_keys_of_the_desktop(self):
        # Control+Alt belongs to the Sona desktop and the screen reader.
        for place in INSIDE:
            for key in ("t", "e", "s", "Up", "Down", "Left", "Right", "Delete", "r", "n", "F2", "Return", "1"):
                self.assertIsNone(action(place, key, ctrl=True, alt=True), (place, key))
        for table in (keys.WINDOW, keys.CHATS, keys.SEARCH, keys.MESSAGES, keys.COMPOSER, keys.CHAT):
            for names, _action, _help in table:
                self.assertNotIn("ctrl+alt", names)


class Help(unittest.TestCase):
    def test_keys_as_people_say_them(self):
        self.assertEqual(keys.shortcut("search_chats"), "Control+E or Control+Shift+F")
        self.assertEqual(keys.shortcut("reply"), "Enter")
        self.assertEqual(keys.shortcut("folder_number"), "Control+1 to Control+8")
        self.assertEqual(keys.shortcut("newest"), "Control+End")
        self.assertEqual(keys.shortcut("no such thing"), "")

    def test_every_key_is_in_the_help(self):
        for table in (keys.WINDOW, keys.CHATS, keys.SEARCH, keys.MESSAGES, keys.COMPOSER, keys.CHAT):
            for names, _action, words in table:
                if words:
                    self.assertIn("%s: %s." % (keys.SHORT.get(names) or keys.key_words(names), words), keys.HELP)

    def test_no_key_twice_at_one_place(self):
        for table in (keys.WINDOW, keys.CHATS, keys.SEARCH, keys.MESSAGES, keys.COMPOSER, keys.CHAT):
            every = [one.strip() for names, _action, _help in table for one in names.split(",")]
            self.assertEqual(sorted(set(every)), sorted(every))

    def test_every_action_has_its_code(self):
        """Each action of the tables is a function key_... of the window."""
        import glob
        import os
        root = os.path.dirname(os.path.abspath(keys.__file__))
        code = ""
        for path in glob.glob(os.path.join(root, "*.py")):
            with open(path, encoding="utf-8") as f:
                code += f.read()
        made = set(re.findall(r"def key_(\w+)\(", code))
        for table in (keys.WINDOW, keys.CHATS, keys.SEARCH, keys.MESSAGES, keys.COMPOSER, keys.CHAT):
            for _names, name, _help in table:
                self.assertIn(name, made)


if __name__ == "__main__":
    unittest.main()
