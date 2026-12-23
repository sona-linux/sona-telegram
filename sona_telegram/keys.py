# Sona Telegram: which key does what, where.
#
# Kept apart from the window so it can be tested without one. A key is
# given by its GDK name ("r", "Return", "F2") and its modifiers; the place
# is where the keyboard is:
#   "chats"     the list of chats
#   "filter"    the Search chats box
#   "messages"  the list of messages in a chat
#   "composer"  the message box
#   "search"    the Search this chat box
#   "chat"      anywhere else in a chat (its buttons)
# Every key here was checked against Linda's, Orca's and the Sona
# desktop's own keys: none of them uses these inside a window. The
# letter keys of the message list (R, E) are kept from Linda's first
# letter search by giving that list the plain role "list" (ui.py).
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

# What each action is, for the help (F1) and README.
HELP_CHATS = """Sona Telegram, the list of chats.
Up and Down arrows: go through your chats. Each one says its name, how many messages are unread, whether it is pinned or muted, and its last message.
Enter: open the chat.
Control+F: search your chats by name. Escape in the search box clears it.
F1: this help. Control+Q: quit. F10: the menu, with Settings and Log out.
When you close the window, Sona Telegram keeps running, so you still hear new messages. Control+Q quits it."""

HELP_CHAT = """Sona Telegram, a chat.
The messages are in a list, the newest at the bottom. Each one says who sent it, when, and what it says, then what it replies to, where it was forwarded from, whether it was edited, its reactions and its attachments.
Up and Down arrows: read the messages. Up on the first message loads older ones.
Control+End: go to the newest message.
F2: say the selected message again.
R: reply to the selected message. E: edit your own message. Delete: delete the selected message, after a question.
Space or Enter on a voice message: play it. Escape stops it.
Control+O: open the attachment. Control+S: save the attachment in your Downloads folder.
Control+R: record a voice message. Control+R again sends it, Escape throws it away.
Control+N or Alt+M: go to the message box. Enter sends. Shift+Enter starts a new line. Escape leaves the box, or stops a reply or an edit.
Control+F: search this chat. Enter finds, F3 goes to the next older match, Shift+F3 to the next newer one.
Escape: back to the list of chats.
F1: this help. Control+Q: quit."""

HELP_LOGIN = """Sona Telegram, logging in.
Type your phone number with its country code, like +1 555 123 4567, and press Enter.
Telegram then sends you a code, in the Telegram app on another device, by text message or by a call. Type the code, and press Enter.
If your account has a two-step verification password, type it next, and press Enter.
Use another number goes back to the phone number. Send the code again asks for a new code.
F1: this help. Control+Q: quit."""

ENTER = ("Return", "KP_Enter", "ISO_Enter")


def action(place, key, ctrl=False, shift=False, alt=False):
    """The action for a key at a place, or None to leave it to GTK."""
    lower = key.lower() if len(key) == 1 else key
    # Everywhere.
    if key == "F1" and not (ctrl or alt):
        return "help"
    if ctrl and not alt and lower == "q":
        return "quit"
    # Tab leaves a list, instead of going through its rows one by one.
    if place in ("chats", "messages") and key in ("Tab", "ISO_Left_Tab", "KP_Tab") and not (ctrl or alt):
        return "tab_back" if shift or key == "ISO_Left_Tab" else "tab_out"
    if place in ("chats", "filter"):
        if ctrl and not alt and lower == "f":
            return "find_chat"
        if place == "filter" and key == "Escape":
            return "clear_filter"
        if place == "filter" and key in ("Down",) and not ctrl:
            return "to_chats"
        if place == "chats" and key in ENTER and not (ctrl or alt or shift):
            return "open_chat"
        return None
    if place not in ("messages", "composer", "search", "chat"):
        return None
    # Anywhere in a chat.
    if ctrl and not alt:
        if lower == "n":
            return "compose"
        if lower == "r" and not shift:
            return "record"
        if lower == "f":
            return "search"
        if lower == "o":
            return "open_attachment"
        if lower == "s" and not shift:
            return "save_attachment"
        if key in ("End", "KP_End") and place != "composer":
            return "newest"
    if alt and not ctrl and lower == "m":
        return "compose"
    if key == "F2" and not (ctrl or alt):
        return "repeat"
    if key == "F3" and not (ctrl or alt):
        return "previous_match" if shift else "next_match"
    if key == "Escape":
        # The escape that is first: stop a recording, then a voice message
        # playing, then the place's own; ui.py decides with this order.
        return {"composer": "leave_composer", "search": "close_search"}.get(place, "back")
    if place == "composer":
        if key in ENTER and not (ctrl or alt):
            return "newline" if shift else "send"
        return None
    if place == "messages" and not (ctrl or alt):
        if lower == "r" and not shift:
            return "reply"
        if lower == "e" and not shift:
            return "edit"
        if key in ("Delete", "KP_Delete") and not shift:
            return "delete"
        if key in ENTER or key == "space":
            return "activate"
        if key in ("Up", "Home", "Page_Up", "KP_Up"):
            return "maybe_older"
    if place == "search" and key in ENTER and not (ctrl or alt):
        return "find_in_chat"
    return None
