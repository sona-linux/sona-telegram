# Sona Telegram: which key does what, where.
#
# Kept apart from the window so it can be tested without one. A key is
# given by its GDK name ("r", "Return", "F2") and its modifiers; the place
# is where the keyboard is:
#   "chats"     the list of chats
#   "filter"    the Search chats box
#   "chats_page"    anywhere else on the chats page (its buttons)
#   "messages"  the list of messages in a chat
#   "composer"  the message box
#   "search"    the Search this chat box
#   "search_buttons"    the buttons beside it (Find, Close search, ...)
#   "chat"      anywhere else in a chat (its buttons)
#   "media_types"   Shared media: the list of kinds (Photos, Files, ...)
#   "kind_buttons"  Shared media: the buttons of the kinds, one Tab stop,
#                   the arrow keys go through them
#   "media_items"   Shared media: the list of what was shared
#   "media_search"  Shared media: the Search box
#   "media"         Shared media: anywhere else (its buttons)
#   "members"   Chat info: the list of members
#   "info"      Chat info: anywhere else
# Every key here was checked against Linda's, Orca's and the Sona
# desktop's own keys: none of them uses these inside a window. The
# letter keys of the message list (R, E) are kept from Linda's first
# letter search by giving that list the plain role "list" (ui.py); the
# list of shared media too, where typing a letter starts a search.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

# What each action is, for the help (F1) and README.
HELP_CHATS = """Sona Telegram, the list of chats.
Up and Down arrows: go through your chats. Each one says its name, how many messages are unread, whether it is pinned or muted, and its last message.
Enter: open the chat.
Control+F: search your chats by name. Escape in the search box clears it.
Control+M: the shared media of the selected chat: its photos, videos, files, links, music, voice messages and more.
Control+I: the chat's info: what it is about, its link and its members.
Under the list are buttons for the same: Open chat, Shared media and Chat info. Tab goes to them from the list.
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
Control+M: the chat's shared media: photos, videos, files, links, music, voice messages and more.
Control+I: the chat's info: what it is about, its link and its members.
Escape: back to the list of chats.
There is a button for each of these too, and each button says its key. Tab goes from the messages to the message box, then to the buttons: Send and Voice message; for the selected message, Reply, Edit, Delete, Play, Open attachment, Save attachment and Say again; then Older messages, Newest message, Find in this chat, Shared media, Chat info, and Back to chats.
While you reply, edit or record, a button beside the message box stops it: Stop replying, Stop editing, or Throw away the voice message.
The search has its buttons beside the box: Find, Next older match, Next newer match and Close search.
F1: this help. Control+Q: quit."""

HELP_MEDIA = """Sona Telegram, shared media.
Everything shared in the chat, by kind, the way Telegram's own apps show it in a chat's info.
First comes the list of kinds: Photos, Videos, Photos and videos, Files, Links, Music, Voice messages, Video messages, GIFs, Polls, Mentions, Pinned messages and Chat photos. Each says how many there are. Kinds with none are left out.
Up and Down arrows: choose a kind. Enter or Tab: go to what was shared.
Alt+K: the list of kinds. Alt+F: the Search box. Tab and Shift+Tab go through the kinds, the buttons of the kinds, the Search box, what was shared, and the other buttons.
Under the list of kinds is a button for each kind. Tab comes to them once; the Left and Right arrows go from one to the next, and Enter or Space shows that kind. The one shown says it is pressed.
In the list of what was shared, each item says what it is first, then who sent it and when. Files say their name and size, links their title and address, music its title, performer and length, voice messages who sent them, when, and how long they are.
More are loaded as you go down. At the end, you hear that it is the end of the list.
Enter: open it, or play it. Voice messages and music play here. Escape stops them.
Control+O: open it with the usual program. Control+S: save it in your Downloads folder. Control+L: copy the link, for links.
Control+G: go to the message in the chat.
F2: say the item again.
Typing a letter, or Control+F, goes to the Search box: what you type there finds the items with those words. Enter or Down goes back to the list. Escape clears the search.
Alt+A, Search all chats: the same kinds, from all your chats. Each item then also says which chat it is in.
Under what was shared are buttons for the selected item: Open, Play (it says Stop playing while it plays), Save, Copy link, Go to the message, Say again, and More, which loads more. Clear search is beside the Search box. Each button says its key.
Control+I: the chat's info.
Escape: back to where you were.
F1: this help. Control+Q: quit."""

HELP_INFO = """Sona Telegram, chat info.
First, what the chat is: its name, whether it is a private chat, a group or a channel, what it is about, its link, and how many members it has.
Alt+L, Copy the link: copy the chat's link, to give to someone. Control+L does the same.
Alt+M, Shared media, or Control+M: the chat's photos, files, links and more.
The list of members, or a channel's subscribers, when Telegram lets you see them: each says the name, and whether they are the owner, an admin, a bot, or online. More are loaded as you go down. When Telegram does not let you see them, you hear why.
Enter on a member: open your private chat with them.
Under the members: Open a chat with this member, and More members, which loads more.
Escape, or the Back button: back to where you were.
F1: this help. Control+Q: quit."""

HELP_LOGIN = """Sona Telegram, logging in.
Type your phone number with its country code, like +1 555 123 4567, and press Enter.
Telegram then sends you a code, in the Telegram app on another device, by text message or by a call. Type the code, and press Enter.
If your account has a two-step verification password, type it next, and press Enter.
Use another number goes back to the phone number. Send the code again asks for a new code.
F1: this help. Control+Q: quit."""

ENTER = ("Return", "KP_Enter", "ISO_Enter")
DOWN = ("Down", "KP_Down", "Page_Down", "KP_Page_Down", "End", "KP_End")
MEDIA_PLACES = ("media_types", "kind_buttons", "media_items", "media_search", "media")
CHAT_PLACES = ("chats", "filter", "chats_page", "messages", "composer", "search", "search_buttons",
               "chat", "info", "members") + MEDIA_PLACES
LIST_PLACES = ("chats", "messages", "media_types", "kind_buttons", "media_items", "members")


def media_action(place, key, lower, ctrl, shift, alt):
    """Keys of the Shared media screen."""
    if key == "Escape":
        if place == "media_search":
            return "clear_media_search"
        return "media_back"
    if ctrl and not alt and not shift:
        if lower == "f":
            return "media_find"
        if lower == "o":
            return "media_open"
        if lower == "s":
            return "media_save"
        if lower == "l":
            return "media_copy_link"
        if lower == "g":
            return "media_go"
    if ctrl or alt:
        return None
    if key == "F2":
        return "media_repeat"
    if place == "kind_buttons":
        # Enter and Space press the button; GTK does that.
        if key in ("Left", "KP_Left", "Up", "KP_Up"):
            return "kind_button_previous"
        if key in ("Right", "KP_Right", "Down", "KP_Down"):
            return "kind_button_next"
        return None
    if place == "media_types" and key in ENTER:
        return "to_media_items"
    if place == "media_search" and (key in ENTER or key in ("Down", "KP_Down")):
        return "to_media_items"
    if place == "media_items":
        if key in ENTER or key == "space":
            return "media_activate"
        if key in DOWN:
            return "media_maybe_more"
        # A letter or digit starts a search (the list has the role "list",
        # so Linda leaves letters to it).
        if len(key) == 1 and key.isalnum():
            return "media_type_letter"
    return None


def action(place, key, ctrl=False, shift=False, alt=False):
    """The action for a key at a place, or None to leave it to GTK."""
    lower = key.lower() if len(key) == 1 else key
    # Everywhere.
    if key == "F1" and not (ctrl or alt):
        return "help"
    if ctrl and not alt and lower == "q":
        return "quit"
    # Tab leaves a list, instead of going through its rows one by one.
    if place in LIST_PLACES and key in ("Tab", "ISO_Left_Tab", "KP_Tab") and not (ctrl or alt):
        return "tab_back" if shift or key == "ISO_Left_Tab" else "tab_out"
    # A chat's shared media and its info, from the chats and in a chat.
    if ctrl and not alt and not shift and place in CHAT_PLACES:
        if lower == "m":
            return "shared_media"
        if lower == "i":
            return "chat_info"
    if place in MEDIA_PLACES:
        return media_action(place, key, lower, ctrl, shift, alt)
    if place in ("info", "members"):
        if key == "Escape":
            return "info_back"
        if ctrl and not alt and lower == "l":
            return "info_copy_link"
        if place == "members" and not (ctrl or alt or shift):
            if key in ENTER:
                return "member_open"
            if key in DOWN:
                return "members_maybe_more"
        return None
    if place in ("chats", "filter", "chats_page"):
        if ctrl and not alt and lower == "f":
            return "find_chat"
        if place == "filter" and key == "Escape":
            return "clear_filter"
        if place == "filter" and key in ("Down",) and not ctrl:
            return "to_chats"
        if place == "chats" and key in ENTER and not (ctrl or alt or shift):
            return "open_chat"
        return None
    if place not in ("messages", "composer", "search", "search_buttons", "chat"):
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
        return {"composer": "leave_composer", "search": "close_search",
                "search_buttons": "close_search"}.get(place, "back")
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
