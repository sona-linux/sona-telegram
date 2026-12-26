#!/usr/bin/env python3
"""Shared media and Chat info: every kind, searching, all chats, playing,
saving; what a chat is about, and its members. One of the window tests:
ui_test.py runs them all.

    python3 tests/ui_media.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_world import BOB, CLUB, NEWS  # noqa: E402


def filter_of(name):
    return lambda q: (q.get("filter") or {}).get("@type") == "searchMessagesFilter" + name


def kinds(r):
    r.to_chat("Book Club")
    r.key("ctrl+m")
    r.both("PAGE media", "FOCUS list item|Photos", "Control+M: its shared media, the kinds take the keyboard")
    r.requested("getChatMessageCount", filter_of("VoiceNote"), "each kind is counted")
    r.wait_for(lambda: len(r.asked("getChatMessageCount")) >= 13, "all of them")
    r.settle()
    r.key("Down")
    r.expect("FOCUS list item|Photos and videos, 1", "Down: no Videos (none), but Photos and videos, 1")
    r.key("Down")
    r.expect("FOCUS list item|Files, 1", "Files, with their count")
    # A button for each kind, one Tab stop, at the kind shown.
    r.key("Tab")
    r.expect("FOCUS toggle button|Files, 1|Shows the files.", "Tab: the buttons of the kinds, at Files")
    r.key("Left")
    r.expect("FOCUS toggle button|Photos and videos, 1", "Left: the kind before")
    r.key("space")
    r.expect("SAY Showing photos and videos.", "Space shows that kind")
    r.requested("searchChatMessages", lambda q: filter_of("PhotoAndVideo")(q) and q["chat_id"] == CLUB,
                "photos and videos are asked for")
    r.tab_order(["text|Search photos and videos", "button|Clear search", "list item|Photo, from Alice Example"])
    r.tab_order(["button|Clear search", "text|Search", "toggle button|Photos and videos, 1"], back=True)
    r.key("Right")
    r.expect("FOCUS toggle button|Files, 1", "Right: the next kind")
    r.key("Return")
    r.expect("SAY Showing files.", "Enter shows it")
    r.tab_order(["text|Search files", "button|Clear search",
                 "list item|minutes.pdf, 250 kilobytes, from Alice Example, "])
    r.key("ctrl+s")
    r.expect("SAY Saved in Downloads as minutes.pdf.", "Control+S saves it in Downloads")
    if not os.path.exists(os.path.join(r.env["HOME"], "Downloads", "minutes.pdf")):
        driver.fail("minutes.pdf is not in Downloads")
    r.key("ctrl+o")
    r.expect("OPEN minutes.pdf", "Control+O opens it with the usual program")
    r.key("F1")
    r.expect("FOCUS text|Keys", "F1: the keys of Shared media")
    r.key("Escape")
    r.tab_order(["button|Clear search", "text|Search", "toggle button|Files, 1", "list item|Files, 1"], back=True)


def links(r):
    r.key("Down", "Return")
    r.expect("FOCUS list item|Sona Book Club, https://sonalinux.com/book-club, from Bob Example",
             "Links: the title and the address")
    r.key("ctrl+l")
    r.expect("COPIED https://sonalinux.com/book-club", "Control+L copies the link")
    r.expect("SAY Link copied", "copying is said")
    r.key("Return")
    r.expect("OPEN https://sonalinux.com/book-club", "Enter opens the link")
    r.key("alt+l")
    r.expect("COPIED https://sonalinux.com/book-club", "Copy link (Alt+L)")
    r.key("alt+s")
    r.expect("SAY A link has no file to save. Control+L copies it.", "Save (Alt+S) on a link says why not")
    r.key("alt+p")
    r.expect("SAY Only voice messages, music and the sound of videos play here.", "Play (Alt+P) on a link says why not")
    r.key("alt+n")
    r.expect("SAY Sona Book Club, https://sonalinux.com/book-club", "Say again (Alt+N)")


def playing(r):
    r.tab_order(["button|Clear search", "text|Search", "toggle button|Links, 1"], back=True)
    r.key("Right")
    r.expect("FOCUS toggle button|Music, 1", "Right: Music")
    r.key("space")
    r.expect("SAY Showing music.", "shown")
    r.tab_order(["text|Search music", "button|Clear search",
                 "list item|Reading Music, by The Quiet Band, 3 minutes 5 seconds"])
    r.key("Return")
    r.expect("PLAY ", "Enter plays the music here")
    r.key("Return")
    r.expect("SAY Paused.", "Enter again: a pause")
    r.key("Escape")
    r.expect("SAY Stopped.", "Escape stops it")
    r.key("alt+p")
    r.expect("PLAY ", "Play (Alt+P) plays it")
    r.key("alt+p")
    r.expect("SAY Stopped.", "the button, now Stop playing, stops it")
    r.key("alt+s")
    r.expect("SAY Saved in Downloads as reading.mp3.", "Save (Alt+S)")
    r.key("alt+l")
    r.expect("SAY This has no link.", "Copy link (Alt+L) on music says why not")
    r.key("alt+k", "Down", "Return")
    r.expect("FOCUS list item|Voice message from Alice Example, ", "Voice: who sent it, when, its length")
    r.seen -= 1
    r.expect("42 seconds", "and how long it is")
    r.key("F2")
    r.expect("SAY Voice message from Alice Example", "F2 says it again")
    r.key("Down")
    r.expect("SAY That is the end of the list, 1 item.", "the end of the list is said")
    r.key("ctrl+g")
    r.both("PAGE chat", "Voice message, 42 seconds", "Control+G: the chat, at the voice message", kind="FOCUS")
    r.key("ctrl+m")
    r.both("PAGE media", "FOCUS list item|Photos", "Control+M in a chat: its kinds")
    r.key("Escape")
    r.both("PAGE chat", "Voice message, 42 seconds", "Escape: back to the chat, at the same message", kind="FOCUS")
    r.key("Escape")
    r.on("list item|Book Club", "and back to the chats")


def many(r):
    """A channel with many files: they come as you go down; searching."""
    r.to_chat("Sona News, channel")
    r.key("ctrl+m")
    r.both("PAGE media", "FOCUS list item|Videos, 1", "with no photos, the first kind is Videos")
    r.press_to("Down", "list item|Files, 25")
    r.key("Return")
    r.expect("FOCUS list item|sona-news-25.pdf, 1.5 megabytes, ", "the newest file first")
    r.key("End")
    r.expect("FOCUS list item|sona-news-06.pdf", "End: the last loaded file")
    r.requested("searchChatMessages", lambda q: q["chat_id"] == NEWS and q["from_message_id"] != 0,
                "near the end, the next page is asked for, from the last one")
    r.settle()
    r.key("Down")
    r.expect("FOCUS list item|sona-news-05.pdf", "Down: into the next page")
    r.key("End", "Down")
    r.expect("SAY That is the end of the list, 25 items.", "and the end is said")
    r.key("n")
    r.expect("FOCUS text|Search files", "typing a letter: the Search box")
    r.type("ews-07")
    r.expect("SAY 1 item found.", "what is typed is searched for")
    r.requested("searchChatMessages", lambda q: q["query"] == "news-07", "by Telegram")
    r.key("Down")
    r.expect("FOCUS list item|sona-news-07.pdf", "Down: what was found")
    r.key("ctrl+f", "Escape")
    r.expect("SAY Search cleared.", "Escape clears the search")
    # The same kind, from every chat.
    r.key("alt+a")
    r.expect("SAY Searching all your chats.", "Alt+A: Search all chats")
    r.requested("searchMessages", filter_of("Document"), "asked of all chats")
    r.key("alt+k")
    r.expect("FOCUS list item|Files", "Alt+K: the kinds, Files still chosen")
    r.key("Return")
    r.expect("FOCUS list item|", "the newest file of all")
    r.key("alt+m")
    r.expect("SAY Loading more.", "More (Alt+M): the next page")
    r.requested("searchMessages", lambda q: q["offset"] not in ("", None), "from where the first page ended")
    r.expect("FOCUS list item|sona-news-", "the keyboard goes to the first of it")
    r.key("Home")
    r.expect("FOCUS list item|reading-list.txt, 2 kilobytes, from Alice Example", "Home: the newest again")
    r.key("alt+g")
    r.both("PAGE chat", "File: reading-list.txt", "Go to the message (Alt+G) opens its chat, there", kind="FOCUS")


def person(r):
    r.key("ctrl+i")
    r.both("PAGE info", "SAY Alice Example A private chat About: Reads a lot. Loves long novels.",
           "Control+I: the chat's info, said")
    said = [x for x in r.lines() if x.startswith("SAY Alice Example A private chat")][-1]
    for words in ("Link: https://t.me/alice_example", "Phone: +1 555 555 0102", "Username: @alice_example"):
        if words not in said:
            driver.fail("the info has no %r: %s" % (words, said))
    print("ok: with the link, the phone number and the username")
    r.key("alt+l")
    r.expect("COPIED https://t.me/alice_example", "Alt+L copies the link")
    r.key("Escape")
    r.both("PAGE chat", "File: reading-list.txt", "Escape: back to the chat", kind="FOCUS")


def group(r):
    r.to_chat("Book Club")
    r.key("ctrl+i")
    r.expect("SAY Book Club A group About: We read a book a month. Link: https://t.me/+BookClub123 3 members",
             "the group's info")
    r.tab_to("list item|Alice Example, owner")
    r.key("Down", "Down")
    r.expect("FOCUS list item|You", "the members: you too")
    r.key("Down")
    r.expect("SAY That is the end of the list, 3 members.", "the end of the members")
    r.key("Up")
    r.expect("FOCUS list item|Bob Example, admin", "an admin says so")
    r.key("Return")
    r.requested("createPrivateChat", lambda q: q["user_id"] == BOB, "Enter: the private chat")
    r.expect("PAGE chat", "it opens")


def subscribers(r):
    """A channel's subscribers, a page at a time."""
    r.to_chat("Sona News, channel")
    r.key("ctrl+i")
    r.expect("SAY Sona News A channel About: News about Sona Linux. Link: https://t.me/sonanews 61 subscribers",
             "the channel's info")
    r.tab_to("list item|You, owner")
    r.key("Down")
    r.expect("FOCUS list item|Reader 1, online", "who is online says so")
    r.key("alt+e")
    r.expect("SAY Loading more.", "More members (Alt+E)")
    r.expect("FOCUS list item|Reader 25", "the next page, the keyboard at its first")
    r.requested("getSupergroupMembers", lambda q: q["offset"] == 25, "the next page of members")
    r.key("End")
    r.expect("FOCUS list item|Reader 49", "End: the last loaded")
    r.requested("getSupergroupMembers", lambda q: q["offset"] == 50, "near the end, the last page")
    r.settle()
    r.key("End")
    r.expect("FOCUS list item|Reader 60", "the last subscriber")
    r.key("Down")
    r.expect("SAY That is the end of the list, 61 subscribers.", "the end of the list, of subscribers")
    r.tab_order(["button|Open a chat with this member", "button|What you can do with them", "button|More members",
                 "button|Back"])
    r.tab_order(["button|More members", "button|What you can do with them", "button|Open a chat with this member",
                 "list item|Reader 60"], back=True)
    r.tab_to("text|Search the members", back=True)
    r.type("reader 31")
    r.expect("SAY 1 subscriber found.", "searching them")
    r.requested("getSupergroupMembers", lambda q: (q.get("filter") or {}).get("query") == "reader 31", "by Telegram")
    r.key("Return")
    r.expect("FOCUS list item|Reader 31", "Enter: who was found")
    r.key("Escape")
    r.on("list item|Sona News, channel", "Escape: back to the chats")


def run(r):
    r.open()
    driver.through(r, kinds, links, playing, many, person, group, subscribers)


if __name__ == "__main__":
    driver.main(run, __doc__)
