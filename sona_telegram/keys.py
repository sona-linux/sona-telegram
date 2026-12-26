# Sona Telegram: which key does what, where.
#
# Kept apart from the window so it can be tested without one, and one
# table for both: the keys, and the help that F1 shows. The keys are
# those of Unigram, the Telegram program for Windows, and of UnigramPlus,
# the add-on that blind people use with it, so that who knows them is at
# home here.
#
# A key is given by its GDK name ("r", "Return", "F2") and its modifiers;
# the place is where the keyboard is:
#   "chats"       the list of chats          "search"      the Search box
#   "tabs"        the chat folders, and Chats and Settings at the bottom
#   "results"     what the search found
#   "settings"    the list of the settings   "left_buttons"  the buttons for several chosen chats
#   "left"        anything else on the left
#   "messages"    the messages               "composer"    the message box
#   "chat_search" the Search this chat box   "buttons"     the buttons of the selected message
#   "right"       anything else on the right
#   "media_types", "kind_buttons", "media_items", "media_search", "media"
#                 Shared media: the kinds, their buttons, what was shared,
#                 its Search box, anything else
#   "members"     Chat info: the list of members
#   "info"        Chat info: anything else
#   "page"        any other page on the right (settings, contacts...)
#   "page_list"   a list on such a page
#   "login", "wait", "missing"   before you are logged in; "locked": the passcode
#
# No key here is used by Linda, Orca, GNOME or the Sona desktop inside a
# window, and none has Control and Alt together: those are the desktop's.
# The message list has the plain role "list" (chatview.py), so that Linda
# leaves its letter keys alone: what you type there goes into the message
# box, as in Unigram.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

ENTER = ("Return", "KP_Enter", "ISO_Enter")
DOWN = ("Down", "KP_Down", "Page_Down", "KP_Page_Down", "End", "KP_End")
MEDIA_PLACES = ("media_types", "kind_buttons", "media_items", "media_search", "media")
INFO_PLACES = ("info", "members")
LEFT_PLACES = ("chats", "search", "results", "tabs", "settings", "left_buttons", "left")
CHAT_PLACES = ("messages", "composer", "chat_search", "buttons", "right")
OUTSIDE = ("login", "wait", "missing", "locked")
LISTS = ("chats", "results", "settings", "messages", "media_types", "kind_buttons", "media_items", "members",
         "page_list")

# (keys, action, what the help says). An empty help: said with another.
WINDOW = [
    ("F1, alt+h", "help", "this help"),
    ("F10, alt+m", "main_menu", "the main menu: your profile, contacts, new groups, settings and more"),
    ("ctrl+e, ctrl+shift+f", "search_chats", "search your chats, people and messages"),
    ("ctrl+n", "new_chat", "write to somebody, or make a group or a channel"),
    ("ctrl+Page_Down, alt+Down", "next_chat", "the next chat"),
    ("ctrl+Page_Up, alt+Up", "previous_chat", "the chat before it"),
    ("ctrl+Tab", "recent_chat", "the chat you were in before this one"),
    ("ctrl+1, ctrl+2, ctrl+3, ctrl+4, ctrl+5, ctrl+6, ctrl+7, ctrl+8", "folder_number",
     "a chat folder, by its number"),
    ("ctrl+9", "archive", "the archived chats"),
    ("ctrl+0", "saved_messages", "Saved Messages, your own notes"),
    ("ctrl+shift+1, ctrl+shift+2, ctrl+shift+3, ctrl+shift+4, ctrl+shift+5, ctrl+shift+6", "account_number",
     "another of your accounts, by its number, when you have several"),
    ("ctrl+shift+Down", "next_folder", "the next chat folder"),
    ("ctrl+shift+Up", "previous_folder", "the folder before it"),
    ("ctrl+j", "downloads", "your downloads"),
    ("ctrl+comma", "settings", "the settings"),
    ("ctrl+l", "lock", "lock Sona Telegram, when it has a passcode"),
    ("alt+1", "to_chats", "go to the list of chats"),
    ("alt+4", "to_folders", "go to the chat folders"),
    ("alt+2", "to_last_message", "go to the last message of the open chat"),
    ("alt+3", "to_unread", "go to the first unread message"),
    ("alt+5", "to_title", "go to the chat's name; Enter there opens its info"),
    ("alt+6", "to_topics",
     "go to the topics of a group that has them; in Saved Messages, to what you saved from each chat"),
    ("alt+d", "to_composer", "go to the message box, and back to the messages"),
    ("alt+t", "say_chat", "say which chat is open, and whether they are there"),
    ("alt+Left", "back", "back to where you were"),
    ("alt+Right", "forward", "forward again"),
    ("alt+p, ctrl+shift+space", "play_pause", "pause what plays, and go on"),
    ("alt+s", "play_speed", "play voice messages faster, or slower again"),
    ("alt+e, ctrl+shift+w", "stop_player", "stop what plays"),
    ("alt+shift+c", "call", "call the person whose chat you are in, or on; in a group, go to its voice chat"),
    ("alt+y", "answer_call", "take a call"),
    ("alt+n", "end_call", "don't take a call; or hang up; or leave the voice chat"),
    ("alt+a", "mute_call", "in a call or a voice chat: your microphone off, or on again"),
    ("Escape", "escape", "stops what is going on, or goes back"),
    ("ctrl+w, ctrl+F4", "close_window", "close the window; new messages are still said"),
    ("ctrl+q", "quit", "quit"),
]
CHAT = [
    ("ctrl+f", "find", "search this chat; F3 goes to the next older match, Shift+F3 to the next newer one"),
    ("F3", "next_match", ""),
    ("shift+F3", "previous_match", ""),
    ("ctrl+End", "newest", "the newest message"),
    ("ctrl+r", "record", "record a voice message; again, it is sent"),
    ("ctrl+d", "discard", "throw the recording away"),
    ("ctrl+p", "pause_recording", "pause the recording, and go on"),
    ("ctrl+o", "send_file", "send a file, a photo, a video or music"),
    ("alt+shift+a", "attach", "everything you can send: photos, files, a poll, a place, a contact"),
    ("ctrl+shift+e", "emoji", "emoji"),
    ("ctrl+shift+s", "stickers", "stickers"),
    ("ctrl+shift+g", "gifs", "GIFs"),
    ("ctrl+m", "shared_media", "the chat's photos, videos, files, links, music and voice messages"),
    ("ctrl+i, alt+shift+p", "chat_info", "the chat's info: what it is about, its link, its members"),
    ("alt+l", "auto_read", "read new messages of the open chat by themselves, or not"),
    ("alt+shift+r", "mark_read", "mark the whole chat as read"),
]
CHATS = [
    ("Return", "open_chat", "open the chat"),
    ("Delete", "delete_chat", "delete the chat, or leave the group, after a question"),
    ("ctrl+space", "select_chat", "select several chats; the buttons under them do something with all"),
    ("ctrl+m", "shared_media", ""),
    ("ctrl+i, alt+shift+p", "chat_info", ""),
    ("alt+shift+r", "mark_read", ""),
    ("ctrl+f", "search_chats", ""),
]
SEARCH = [
    ("Return, Down", "to_results", "from the Search box to what was found"),
]
MESSAGES = [
    ("Return", "reply", "reply to the message"),
    ("space", "activate", "play a voice message, music or the sound of a video, and pause it; open a photo or a file; "
     "vote in a poll"),
    ("BackSpace", "edit", "edit your own message"),
    ("Delete", "delete", "delete it, after a question"),
    ("alt+f", "forward_message", "forward it"),
    ("ctrl+c", "copy", "copy its words"),
    ("ctrl+s", "save", "save its photo or file in your Downloads folder"),
    ("Left", "say_replied", "say the message it replies to; twice goes to it"),
    ("alt+w", "say_details", "say when it was sent, who has seen it, and its reactions"),
    ("alt+c", "text_window", "its words in a window of their own, to read them line by line"),
    ("F2", "repeat", "say it again"),
    ("ctrl+space", "select_message", "select several messages, to forward, copy or delete them together"),
    ("ctrl+Right", "seek_forward", "ten seconds on, in what plays"),
    ("ctrl+Left", "seek_back", "ten seconds back"),
]
COMPOSER = [
    ("Return", "send", "send"),
    ("shift+Return", "newline", "a new line"),
    ("Up", "edit_last", "in the empty box: edit the last message you sent"),
    ("Down", "next_suggestion", ""),
    ("Tab", "take_suggestion", ""),
    ("Page_Up", "box_page_up", ""),
    ("Page_Down", "box_page_down", ""),
    ("ctrl+Up", "reply_previous", "reply to the message before"),
    ("ctrl+Down", "reply_next", "reply to the next one"),
    ("ctrl+b", "bold", "bold"),
    ("ctrl+i", "italic", "italic"),
    ("ctrl+u", "underline", "underlined"),
    ("ctrl+shift+x", "strike", "crossed out"),
    ("ctrl+shift+m", "mono", "like typed code"),
    ("ctrl+shift+p", "spoiler", "hidden until it is shown"),
    ("ctrl+shift+greater, ctrl+shift+period", "quote", "a quote"),
    ("ctrl+k", "link", "a link"),
    ("ctrl+shift+n", "regular", "plain again"),
]

# What works where: the place's own table first.
TABLES = {
    "chats": [CHATS, WINDOW], "search": [SEARCH, WINDOW], "results": [CHATS[:1], WINDOW],
    "tabs": [WINDOW], "settings": [WINDOW], "left_buttons": [WINDOW], "left": [WINDOW],
    "messages": [MESSAGES, CHAT, WINDOW], "composer": [COMPOSER, CHAT, WINDOW],
    "chat_search": [CHAT, WINDOW], "buttons": [CHAT, WINDOW], "right": [CHAT, WINDOW],
    "page": [WINDOW], "page_list": [WINDOW],
}


def chord(key, ctrl=False, shift=False, alt=False):
    """A key and its modifiers as the tables write them: ctrl+shift+f."""
    lower = key.lower() if len(key) == 1 else key
    if key in ENTER:
        lower = "Return"
    elif key.startswith("KP_") and key[3:] in ("Up", "Down", "Left", "Right", "Home", "End", "Delete",
                                               "Page_Up", "Page_Down", "0", "1", "2", "3", "4", "5", "6",
                                               "7", "8", "9"):
        lower = key[3:]
    elif key == "ISO_Left_Tab":
        lower = "Tab"
    return "+".join([m for m, on in (("ctrl", ctrl), ("alt", alt), ("shift", shift)) if on] + [lower])


def table(entries):
    return {one.strip(): action for keys, action, _help in entries for one in keys.split(",")}


LOOKUP = {place: [table(t) for t in tables] for place, tables in TABLES.items()}
# In Shared media and Chat info, Alt and a letter presses a button; the
# window's other keys work there too.
PAGE_KEYS = {k: a for k, a in table(WINDOW).items()
             if not (k.startswith("alt+") and len(k) == 5 and k[4].isalpha())}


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
        if key == "Delete":
            return "media_delete"
        # A letter or digit starts a search (the list has the role "list",
        # so Linda leaves letters to it).
        if len(key) == 1 and key.isalnum():
            return "media_type_letter"
    return None


def info_action(place, key, lower, ctrl, shift, alt):
    """Keys of Chat info."""
    if key == "Escape":
        return "info_back"
    if ctrl and not alt and lower == "l":
        return "info_copy_link"
    if ctrl and not alt and not shift and lower in ("m", "i"):
        return "shared_media" if lower == "m" else "chat_info"
    if place == "members" and not (ctrl or alt or shift):
        if key in ENTER:
            return "member_open"
        if key in DOWN:
            return "members_maybe_more"
    return None


def action(place, key, ctrl=False, shift=False, alt=False):
    """The action for a key at a place, or None to leave it to GTK."""
    lower = key.lower() if len(key) == 1 else key
    pressed = chord(key, ctrl, shift, alt)
    if place in OUTSIDE:
        if place == "login" and pressed == "Escape":
            return "stop_adding"
        return {"F1": "help", "ctrl+q": "quit", "ctrl+w": "close_window"}.get(pressed)
    # Tab leaves a list, instead of going through its rows one by one.
    if place in LISTS and lower in ("Tab", "ISO_Left_Tab", "KP_Tab") and not (ctrl or alt):
        return "tab_back" if shift or key == "ISO_Left_Tab" else "tab_out"
    if place in MEDIA_PLACES or place in INFO_PLACES:
        own = media_action if place in MEDIA_PLACES else info_action
        if place in MEDIA_PLACES and ctrl and not (alt or shift) and lower in ("m", "i"):
            return "shared_media" if lower == "m" else "chat_info"
        return own(place, key, lower, ctrl, shift, alt) or PAGE_KEYS.get(pressed)
    if place == "tabs" and not (ctrl or alt or shift):
        if pressed in ("Left", "Up"):
            return "tab_left"
        if pressed in ("Right", "Down"):
            return "tab_right"
    if place in ("buttons", "left_buttons") and not (ctrl or alt or shift):
        if pressed in ("Left", "Up"):
            return "button_left"
        if pressed in ("Right", "Down"):
            return "button_right"
    if place == "chat_search" and pressed == "Return":
        return "find_in_chat"
    if place == "messages" and not (ctrl or alt or shift):
        if pressed in ("Up", "Home", "Page_Up"):
            return "maybe_older"
        if pressed in ("Down", "End", "Page_Down"):
            return "maybe_newer"
    for one in LOOKUP.get(place, []):
        if pressed in one:
            return one[pressed]
    return None


# ---------- the help ----------

NAMES = {"Return": "Enter", "Page_Up": "Page Up", "Page_Down": "Page Down", "BackSpace": "Backspace",
         "space": "Space", "comma": "comma", "greater": "period", "Up": "Up arrow", "Down": "Down arrow",
         "Left": "Left arrow", "Right": "Right arrow"}


def key_words(keys):
    """ "ctrl+e, ctrl+shift+f" as people say it: Control+E or
    Control+Shift+F."""
    out = []
    for one in keys.split(","):
        parts = one.strip().split("+")
        last = parts[-1]
        mods = [{"ctrl": "Control", "alt": "Alt", "shift": "Shift"}[m] for m in parts[:-1]]
        words = "+".join(mods + [NAMES.get(last, last.upper() if len(last) == 1 else last)])
        if words not in out:
            out.append(words)
    return " or ".join(out)


SHORT = {"ctrl+1, ctrl+2, ctrl+3, ctrl+4, ctrl+5, ctrl+6, ctrl+7, ctrl+8": "Control+1 to Control+8",
         "ctrl+shift+1, ctrl+shift+2, ctrl+shift+3, ctrl+shift+4, ctrl+shift+5, ctrl+shift+6":
             "Control+Shift+1 to Control+Shift+6"}


def shortcut(name, *tables):
    """The key of an action, for its button's description."""
    for t in tables or (WINDOW, CHAT, MESSAGES, CHATS, COMPOSER):
        for keys, action_name, _help in t:
            if action_name == name:
                return SHORT.get(keys) or key_words(keys)
    return ""


def lines(entries):
    return "\n".join("%s: %s." % (SHORT.get(keys) or key_words(keys), words)
                     for keys, _action, words in entries if words)


HELP = """Sona Telegram is laid out like Unigram. On the left, from the top: the main menu button, the Search box, New message, the chat folders, your chats, and Chats and Settings. On the right: the open chat, with its name, its buttons, the messages, and the message box.
Tab goes through these in that order. In a list, the arrow keys go through it, and Tab leaves it.
The menu key, or Shift+F10, on a chat, a message, a folder or a member opens a menu with everything you can do with it. Everything also has a button.

ANYWHERE
%s

IN THE LIST OF CHATS
Up and Down arrows: your chats. Stories and archived chats come first, when there are any.
%s
%s

IN THE MESSAGES
Up and Down arrows: read the messages. Up on the first one loads older ones.
Typing: what you type goes into the message box.
%s

IN THE MESSAGE BOX
%s
Page Up at the start of the box, and Page Down at its end: go to the messages.
Tab: takes a suggestion, while you type a name after @, an emoji after a colon, or a command after a slash. The Down arrow goes to the next one.
A bot can find things for you: type its name and some words, like @gif cat, @pic sunset, @wiki Texas or @youtube piano. What it finds comes as suggestions, and Tab sends the one you are on.

IN A CHAT, ANYWHERE
%s

STORIES
Stories, above your chats, says how many chats have some. Enter shows those chats, and Enter on one shows its stories, a row for each: what it is, its words, its links, and when it was posted.
The story you are on counts as seen, and whoever posted it can see that.
Enter: shows the photo, or plays the sound of the video. Enter again pauses it, and Escape stops it.
Typing: your answer goes into the box under the stories. Enter sends it.
The menu key: react to it, copy or translate its words, send it to somebody, and more. For your own: who has seen it, who can see it, and deleting it.
Next, under the stories, goes to the next chat with new ones.
New story, on the page with the chats that have some, posts a photo of yours.

CALLS
Call, beside the name of a person at the top of their chat, calls them, and so does Alt+Shift+C. You hear a tone while it rings there, and a short high sound when they take the call.
When somebody calls you, it rings, and a window comes that says who it is. Answer has the keyboard; Alt+Y takes the call and Alt+N does not. For the first second, and while you go on typing something else, the keys of this window do nothing, so that you don't take a call by accident.
The window of a call has a button for everything: your microphone, hanging up, other microphones and speakers, and how the call is. F1 there says its keys. Escape goes to your chats, and the call goes on. These have a row for the call at the top.
Calls, in the main menu, has the calls so far. The settings have a page for calls too.

VOICE CHATS
A group can have a voice chat, where many people talk with each other, and a channel a live stream. In your chats, "voice chat now" says that one goes on. When you open the group, a button above the messages takes you into it, and so does Alt+Shift+C.
You come in with your microphone off. Alt+A switches it on, and off again. Where not everybody may speak, Alt+A raises your hand, and an admin can let you speak.
Its window has the people who are there, what they write, and a button for everything. F1 there says its keys. Escape goes to your chats, and the voice chat goes on: they have a row for it at the top. Closing its window leaves it.
In a group that you run, the button beside its name starts a voice chat, or plans one for later.

When you close the window, Sona Telegram keeps running, so you still hear new messages and calls. Control+Q quits it.""" % (
    lines(WINDOW), lines(CHATS), lines(SEARCH), lines(MESSAGES), lines(COMPOSER), lines(CHAT))

HELP_MEDIA = """Sona Telegram, shared media.
Everything shared in the chat, by kind, the way Telegram's own apps show it in a chat's info.
First comes the list of kinds: Photos, Videos, Photos and videos, Files, Links, Music, Voice messages, Video messages, GIFs, Polls, Mentions, Pinned messages and Chat photos. Each says how many there are. Kinds with none are left out.
Up and Down arrows: choose a kind. Enter or Tab: go to what was shared.
Alt+K: the list of kinds. Alt+F: the Search box. Tab and Shift+Tab go through the kinds, the buttons of the kinds, the Search box, what was shared, and the other buttons.
Under the list of kinds is a button for each kind. Tab comes to them once; the Left and Right arrows go from one to the next, and Enter or Space shows that kind. The one shown says it is pressed.
In the list of what was shared, each item says what it is first, then who sent it and when. Files say their name and size, links their title and address, music its title, performer and length, voice messages who sent them, when, and how long they are.
More are loaded as you go down. At the end, you hear that it is the end of the list.
Enter: open it, or play it. Voice messages, music and the sound of videos play here: Enter again pauses them, and Escape stops them.
Control+O: open it with the usual program. Control+S: save it in your Downloads folder. Control+L: copy the link, for links.
Control+G: go to the message in the chat. Delete: delete it, after a question.
F2: say the item again. The menu key, or Shift+F10: everything you can do with it.
Typing a letter, or Control+F, goes to the Search box: what you type there finds the items with those words. Enter or Down goes back to the list. Escape clears the search.
Alt+A, Search all chats: the same kinds, from all your chats. Each item then also says which chat it is in.
Under what was shared are buttons for the selected item: Open, Play (it says Stop playing while it plays), Save, Copy link, Go to the message, Forward, Delete, Say again, and More, which loads more. Clear search is beside the Search box. Each button says its key.
Control+I: the chat's info.
Escape: back to where you were.
F1: this help. Control+Q: quit."""

HELP_INFO = """Sona Telegram, chat info.
First, what the chat is: its name, whether it is a private chat, a group or a channel, what it is about, its link, and how many members it has.
Then a row of buttons. Tab comes to it once; the Left and Right arrows go from one to the next, and Enter or Space presses it. They are Open the chat; Mute; Shared media; Copy the link; Add to contacts and the groups you share, for a person; Add members, where you may do that; Manage, for a group or channel you run; Stories, when there are some; and More, with everything else you can do with the chat.
Control+M: the chat's photos, files, links and more. Control+L: copy the chat's link, to give to someone.
The list of members, or a channel's subscribers, when Telegram lets you see them: each says the name, and whether they are the owner, an admin, a bot, or online. More are loaded as you go down. When Telegram does not let you see them, you hear why.
Search the members, the box above the list in a big group: type a name there, then Enter to go to what was found.
Enter on a member: open your private chat with them.
The menu key, or Shift+F10, on a member: their info, and, in a group you run, their admin rights, what they may do, and Remove.
Under the members are buttons for the same: Open a chat with this member, What you can do with them, and More members, which loads more.
Escape, or the Back button: back to where you were.
F1: this help. Control+Q: quit."""

HELP_CALL = """Sona Telegram, a call.
Alt+Y: take the call. Alt+N: don't take it; or hang up.
Alt+A: your microphone off, or on again.
F2, or Alt+T: say who it is, how long you talk already, and whether the microphones are on.
Escape: to your chats; the call goes on. While it rings, Escape stops the ringing and puts this window away. You can still take the call in the window with your chats.
Control+W, or closing this window: hang up.
Tab goes from one button to the next.
Microphone and speaker: which ones are used. You can change them in the middle of the call. With headphones, the other person does not hear your screen reader.
Write to them: opens your chat, to send something while you talk.
Emoji to compare: four small pictures that both of you see. Say them to each other. When they are the same, nobody else can listen, not even Telegram.
For the first second, and while you go on typing something else, the keys do nothing here, so that you don't take a call by accident."""

HELP_VOICE = """Sona Telegram, a voice chat.
Alt+A: your microphone on, or off again. Where you may not speak, it raises your hand, or takes it down.
Alt+N: leave. So does Control+W, or closing this window.
F2, or Alt+T: say how many people are there, who speaks now, and whether your microphone is on.
Escape: to your chats; the voice chat goes on. The row at the top there brings you back.
Alt+D: to the box for a message to everybody here, and back to the people.
F10, or Alt+M: what else there is: inviting people, its link, what you want to hear of. For those who run it also its title, who may speak and write, recording it, and ending it for everybody.
Tab goes from one part to the next: the buttons, the people, the messages, and the box to write one.

IN THE LIST OF PEOPLE
Up and Down arrows: who is there, and whether their microphone is on. You come first, then those who can speak, then those who only listen.
Left and Right arrows: this one quieter, or louder. That is only for you; but when you run the group, it is for everybody.
Enter, the menu key or Shift+F10: what you can do with them, like muting them for you, or writing to them. When you run the group, you let them speak here, or mute them for everybody.

Microphone and speaker: which ones are used. You can change them while you are here. With headphones, the others do not hear your screen reader.

Where very many people listen, you hear everybody about three seconds late, until an admin lets you speak. And when somebody sends with another program, like OBS, you hear only that, and nobody can speak: then there is no button for your microphone, and no list of people."""

HELP_LOGIN = """Sona Telegram, logging in.
Type your phone number with its country code, like +1 555 123 4567, and press Enter.
Telegram then sends you a code, in the Telegram app on another device, by text message or by a call. Type the code, and press Enter.
If your account has a two-step verification password, type it next, and press Enter.
Use another number goes back to the phone number. Send the code again asks for a new code.
When you add one more account, Escape, or the Back button, goes back to the one you have.
F1: this help. Control+Q: quit."""
