#!/usr/bin/env python3
"""Stories: whose there are, looking at them, playing, answering and
reacting; your own: posting one, who has seen it, changing and deleting
it. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_stories.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOB, CAROL, ME, NEWS  # noqa: E402
from ui_writing import make_files  # noqa: E402

TREE = "list item|Photo: Our tree is up. Link: https://sonalinux.com/christmas. "
SNOW = "list item|Video, 15 seconds: Snow at last, see @bob_example. For close friends. "


def opened(r, chat_id, story_id):
    return lambda q: q["story_poster_chat_id"] == chat_id and q["story_id"] == story_id


def to_stories(r):
    """The page with those who have stories, from anywhere."""
    r.key("alt+1", "Home")
    r.on("list item|Stories, ", "the row above the chats")
    r.key("Return")
    r.both("TITLE Stories", "FOCUS list item|", "opens the page")


def row_says(r, words, what):
    """The row the keyboard is on has other words now."""
    r.key("Tab", "shift+Tab")
    r.on("list item|" + words, what)


def whose(r):
    r.requested("loadActiveStories", lambda q: q["story_list"]["@type"] == "storyListArchive",
                "asked for until all are there, the hidden ones too")
    r.key("alt+1", "Home")
    r.expect("FOCUS list item|Stories, 3 chats, 1 with new ones", "above the chats: how many have stories")
    if r.entries() != ["Open", "New story..."]:
        driver.fail("the row's menu is another one")
    r.key("Return")
    r.both("TITLE Stories", "FOCUS list item|Mine, 1 story, ", "Enter: a page with those chats, yours first")
    r.key("Down")
    r.expect("FOCUS list item|Alice Example, 2 new stories, ", "somebody with new ones")
    r.key("Down")
    r.expect("FOCUS list item|Sona News, 1 story, ", "a channel; you saw its story")
    r.tab_order(["button|Show", "button|New story...", "button|Hidden stories, 1 chat", "button|Stories on my profile",
                 "button|My old stories", "button|My close friends..."])
    r.key("Escape")
    r.on("list item|Stories, 3 chats", "Escape: back at the row")


def looking(r):
    to_stories(r)
    r.key("Down", "Return")
    r.both("TITLE Stories from Alice Example", "FOCUS " + TREE, "at the first new one: all there is about it")
    r.requested("openStory", opened(r, ALICE, 11), "it counts as seen")
    r.tab_order(["button|Show the photo", "text|Answer Alice Example", "button|Send"])
    r.press_to("shift+Tab", TREE[:40], 4)
    r.key("Down")
    r.expect("FOCUS " + SNOW, "Down: the next one")
    r.requested("closeStory", opened(r, ALICE, 11), "Telegram hears that you left the one")
    r.requested("openStory", opened(r, ALICE, 12), "and are at the other")
    r.key("Return")
    r.expect("SAY Downloading", "Enter on a video")
    r.expect("PLAY ", "plays its sound")
    r.expect("SAY Playing. Escape stops.", "said")
    r.tab_order(["button|Pause"])
    r.key("space")
    r.expect("SAY Paused.", "the button pauses it")
    r.key("shift+Tab", "Tab")
    r.expect("FOCUS button|Go on", "and says so")
    r.key("shift+Tab", "Return")
    r.expect("SAY Playing.", "Enter goes on")
    r.key("Return")
    r.expect("SAY Paused.", "Enter pauses it too")
    r.key("Escape")
    r.expect("SAY Stopped.", "Escape stops it")
    r.tab_order(["button|Play"])
    r.key("shift+Tab")
    r.on(SNOW, "still at the story")
    r.choose("Open in another program")
    r.expect("OPEN story-12.mp4", "the picture, with the usual program")
    r.key("Up", "Return")
    r.expect("OPEN photo", "Enter on a photo shows it")
    r.key("Escape")
    r.on("list item|Alice Example, 2 stories, ", "Escape: back at the chat; nothing new there now")
    r.requested("closeStory", opened(r, ALICE, 12), "none is open now")
    r.key("Escape")
    r.on("list item|Stories, 3 chats", "and back at the chats")
    if "new" in r.last_focus():
        driver.fail("there is nothing new any more: " + r.last_focus())


def what_to_do(r):
    """The menu of a story."""
    to_stories(r)
    r.key("Down", "Return")
    r.expect("FOCUS " + TREE, "Alice's stories; none is new, so the first")
    for name in ("Who has seen it", "Change the words", "Delete", "Save", "Show the stories"):
        if any(x.startswith(name) for x in r.entries()):
            driver.fail("%s has no place here" % name)
    print("ok: only what can be done with it")
    r.choose("Links", "https://sonalinux.com/christmas")
    r.expect("OPEN https://sonalinux.com/christmas", "a link on the picture")
    r.choose("Copy the words")
    r.expect("COPIED Our tree is up", "its words")
    r.choose("Translate")
    r.requested("translateText", lambda q: q["text"]["text"] == "Our tree is up", "translated by Telegram")
    r.expect("FOCUS text|Translation", "in a window")
    r.key("Escape")
    r.choose("Read it in a window")
    r.expect("FOCUS text|Story", "all about it, line by line")
    r.key("Escape")
    r.choose("Copy its link")
    r.expect("COPIED https://t.me/alice_example/s/11", "its link")
    r.choose("React...")
    r.choose("red heart", key="")
    r.requested("setStoryReaction", lambda q: q["story_id"] == 11 and q["reaction_type"]["emoji"] == "\u2764",
                "a reaction")
    r.expect("SAY Your reaction: red heart.", "said")
    r.choose("Take back your reaction")
    r.requested("setStoryReaction", lambda q: q["story_id"] == 11 and not q.get("reaction_type"), "and taken back")
    r.expect("SAY Taken back.", "said")
    r.choose("Send it to somebody...")
    r.expect("FOCUS list item|", "to whom")
    r.press_to("Down", "list item|Bob Example")
    r.key("space", "Return")
    r.requested("sendMessage", lambda q: q["chat_id"] == BOB and q["input_message_content"] == {
        "@type": "inputMessageStory", "story_poster_chat_id": ALICE, "story_id": 11}, "sent on")
    r.expect("SAY Sent to Bob Example.", "said")
    r.choose("Report...")
    r.expect("FOCUS list item|Spam", "why")
    r.key("Return")
    r.requested("reportStory", lambda q: q["story_id"] == 11 and q["option_id"] == "c3BhbQ==", "Telegram hears it")
    r.expect("SAY Reported. Thank you.", "said")


def answering(r):
    r.on(TREE, "at a story")
    r.type("Lovely")
    r.expect("FOCUS text|Answer Alice Example", "typing goes into the box for an answer")
    r.key("Return")
    q = r.requested("sendMessage", lambda q: (q.get("reply_to") or {}).get("@type") == "inputMessageReplyToStory",
                    "Enter sends it")
    if q["chat_id"] != ALICE or q["reply_to"]["story_id"] != 11 or q["input_message_content"]["text"]["text"] != "Lovely":
        driver.fail("another answer: %s" % q)
    r.expect("SAY Your answer was sent.", "said")
    r.key("Return")
    r.expect("SAY Type your answer first.", "nothing typed")
    r.fail_next("sendMessage", "USER_PRIVACY_RESTRICTED")
    r.type("Again")
    r.key("Return")
    r.expect("SAY Not sent.", "refused: said")
    r.key("ctrl+a", "ctrl+c")
    r.key("BackSpace", "Escape")
    r.on("list item|Alice Example, 2 stories", "Escape: back")
    # In the chat: the answer says what it answers, and Left what that was.
    r.key("Escape")
    r.open_chat("Alice Example")
    r.key("ctrl+End")
    r.expect("FOCUS list item|You, not seen: Replying to a story. Lovely", "the answer is in the chat")
    r.key("Left")
    r.expect("SAY Story from Alice Example. Photo: Our tree is up.", "Left says what the story was")
    r.key("Left")
    r.expect("TITLE Stories from Alice Example", "twice: goes there")
    r.on(TREE, "at that story")
    r.key("Escape")
    r.on("list item|You, not seen: Replying to a story. Lovely", "Escape: back in the chat")


def in_a_chat(r):
    """A story that somebody sent, and a link to one."""
    r.new(ALICE, 4000, {"@type": "messageStory", "story_poster_chat_id": NEWS, "story_id": 3, "via_mention": False})
    r.expect("SAY Story from Sona News", "a story comes as a message")
    r.key("ctrl+End")
    r.expect("FOCUS list item|Story from Sona News", "at it")
    r.tab_order(["button|Reply"])
    r.press_to("Right", "button|Show the story", 6)
    r.key("space")
    r.expect("TITLE Stories from Sona News", "the button shows it")
    r.on("list item|Photo: Sona 26 is out. ", "with how many saw it")
    if "58 views, 4 reactions" not in r.last_focus():
        driver.fail("not how many saw it: " + r.last_focus())
    if any(x.startswith("text|Answer") for x in r.go_round()):
        driver.fail("a channel's story can't be answered")
    print("ok: a channel's can't be answered")
    r.key("Escape")
    r.on("list item|Story from Sona News", "back at the message")
    r.follow("https://t.me/alice_example/s/12")
    r.expect("TITLE Stories from Alice Example", "a link to a story")
    r.on(SNOW, "at that one")
    r.key("Escape")
    r.follow("https://t.me/alice_example/s/7")
    r.expect("SAY This story is not there any more.", "a link to one that is gone")


def slowly(r):
    """Telegram takes its time, or can't be reached."""
    to_stories(r)
    r.key("Down")
    r.slow("getStory")
    r.key("Return")
    r.expect("SAY Loading.", "it takes a while: said")
    r.slow("getStory", False)
    r.expect("TITLE Stories from Alice Example", "there they are")
    r.key("Escape")
    r.fail_next("getStory", "network is unreachable", 406)
    r.fail_next("getStory", "network is unreachable", 406)
    r.key("Return")
    r.expect("SAY Not loaded. Telegram can't be reached.", "no internet: said")
    r.on("list item|Alice Example, 2 stories", "still there")
    r.key("Escape")


def profile(r):
    """Those that are kept on a profile."""
    r.to_chat("Alice Example")
    r.key("ctrl+i")
    r.expect("PAGE info", "Alice's info")
    r.press_to("Tab", "button|Open the chat", 6)
    r.press_to("Right", "button|Stories", 8)
    r.key("space")
    r.choose("Stories on the profile", key="")
    r.expect("TITLE Stories on the profile of Alice Example", "a way to those on the profile")
    r.on("list item|Photo: Summer, picture 4.", "the newest first")
    r.requested("openStory", opened(r, ALICE, 4), "it counts as seen")
    r.key("Down", "Down")
    r.expect("FOCUS list item|Photo: Summer, picture 2.", "older ones")
    r.key("Down")
    r.expect("FOCUS list item|Photo: Summer, picture 1.", "more of them came by themselves")
    r.key("Escape")
    r.on("button|Stories", "back in the info")
    r.key("Escape")
    r.to_chat("Alice Example")
    r.choose("Stories")
    r.expect("TITLE Stories from Alice Example", "in the chat's menu too")
    r.key("Escape")
    r.expect("FOCUS list item|Alice Example", "back at the chat")


def hiding(r):
    to_stories(r)
    r.key("Down")
    r.choose("Hide their stories")
    r.requested("setChatActiveStoriesList", lambda q: q["chat_id"] == ALICE and q["story_list"]["@type"]
                == "storyListArchive", "hidden")
    r.expect("SAY Hidden. They are under Hidden stories now.", "said")
    r.on("list item|Sona News, 1 story", "not in this list any more")
    r.press_to("Tab", "button|Hidden stories, 1 chat", 6)     # as it was made with the page
    r.key("space")
    r.both("TITLE Hidden stories", "FOCUS list item|Alice Example, 2 stories", "there they are")
    r.key("Down")
    r.expect("FOCUS list item|Dave Stranger", "with the ones Telegram had hidden")
    r.key("Up")
    r.choose("Show their stories with the others")
    r.expect("SAY Shown with the others again.", "and back")
    r.on("list item|Dave Stranger", "only the other one is left")
    r.key("Escape")
    r.expect("FOCUS button|Hidden stories, 1 chat", "back")
    r.key("Escape")
    r.key("ctrl+9")
    r.expect("FOCUS list item|", "the archive")
    r.key("Home")
    r.press_to("Down", "list item|Hidden stories, 1 chat, 1 with new ones", 2, "it has the hidden ones on top")
    r.key("Return")
    r.expect("TITLE Hidden stories", "Enter shows them")
    r.key("Escape")
    r.key("ctrl+1")


def news(r):
    """Somebody posts one, while you are elsewhere, and while you look."""
    def posts(number, words, minutes=0):
        s = world.story(number, BOB, world.story_photo(930 + number), minutes, world.text(words))
        s["date"] = int(time.time())
        r.inject({"@type": "standinStory", "story": s})
    r.to_chat("Quiz Bot")
    posts(1, "Quiet one")
    r.never("has a new story", 0.8)
    r.settings_page("Notifications and sounds")
    r.press_to("Tab", "check box|New stories of people", 12)
    r.key("space")
    r.requested("setScopeNotificationSettings", lambda q: q["scope"]["@type"] == "notificationSettingsScopePrivateChats"
                and q["notification_settings"]["mute_stories"] is False
                and q["notification_settings"]["use_default_mute_stories"] is False, "told of new ones from now on")
    r.key("Escape")
    r.to_chat("Quiz Bot")
    posts(2, "Look here")
    r.expect("SAY Bob Example has a new story.", "said")
    to_stories(r)
    r.key("Down")
    r.expect("FOCUS list item|Bob Example, 2 new stories", "the newest is first now")
    r.choose("Tell me about their new stories")
    r.requested("setChatNotificationSettings", lambda q: q["chat_id"] == BOB and q["notification_settings"][
        "mute_stories"] is True and q["notification_settings"]["use_default_mute_stories"] is False, "not Bob's")
    r.expect("SAY New stories from Bob Example stay quiet.", "said")
    r.key("Return")
    r.expect("FOCUS list item|Photo: Quiet one.", "Bob's stories")
    r.key("Down")
    r.inject({"@type": "updateStoryDeleted", "story_poster_chat_id": BOB, "story_id": 2})
    r.on("list item|Photo: Quiet one.", "the one you are on is deleted: at the one beside")
    r.key("Escape", "Escape")


def next_ones(r):
    """From one chat's stories to the next with new ones."""
    r.inject({"@type": "standinSet", "what": "story_read", "value": {}})
    for number, who in ((5, BOB), (6, CAROL)):
        s = world.story(number, who, world.story_photo(940 + number), 0, world.text("New one"))
        s["date"] = int(time.time()) + number
        r.inject({"@type": "standinStory", "story": s})
    r.expect("SAY Carol Sample has a new story.", "one you hear of")
    to_stories(r)
    r.key("Down")
    r.expect("FOCUS list item|Carol Sample, 1 new story", "the newest")
    r.key("Return")
    r.expect("TITLE Stories from Carol Sample", "Carol's")
    r.button("Next: Bob Example, ")
    r.expect("TITLE Stories from Bob Example", "the button goes on to Bob's")
    r.expect("FOCUS list item|Photo: ", "at his")
    r.key("Escape")
    r.on("list item|Bob Example, ", "Escape goes to the list, at Bob")
    r.key("Escape")


def mine(r):
    """What you posted."""
    to_stories(r)
    r.key("Return")
    r.both("TITLE My stories", "FOCUS list item|Photo: My new desk. Everybody can see it. ", "yours, and who sees it")
    if "3 views, 1 reaction" not in r.last_focus():
        driver.fail("not how many saw it: " + r.last_focus())
    r.choose("Who has seen it...")
    r.both("TITLE Seen by 3 people", "FOCUS list item|Alice Example, ", "who saw it")
    r.key("Down", "Down")
    r.expect("FOCUS list item|Carol Sample, ", "the third one came by itself")
    r.key("Return")
    r.expect("PAGE chat", "Enter: write to them")
    to_stories(r)
    r.key("Return")
    r.expect("TITLE My stories", "yours again")
    r.choose("Change the words...")
    r.expect("FOCUS text|Words", "its words")
    r.type(" at home")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("editStory", lambda q: q["story_id"] == 21 and q["caption"]["text"] == "My new desk at home", "changed")
    r.expect("SAY Changed.", "said")
    row_says(r, "Photo: My new desk at home. ", "and in the row")
    r.choose("Who can see it...")
    r.expect("FOCUS toggle button|Who can see it: Everybody", "who")
    r.key("Down")
    r.tab_to("button|Save")
    r.key("Return")
    r.requested("setStoryPrivacySettings", lambda q: q["story_id"] == 21 and q["privacy_settings"]["@type"]
                == "storyPrivacySettingsContacts", "only your contacts")
    row_says(r, "Photo: My new desk at home. Your contacts can see it. ", "and in the row")
    r.choose("Keep it on the profile")
    r.expect("SAY It stays on the profile.", "kept")
    r.choose("Save")
    r.expect("SAY Saved in Downloads as photo", "saved on this computer")
    r.choose("Delete...")
    r.sure("Delete")
    r.requested("deleteStory", lambda q: q["story_id"] == 21, "deleted")
    r.expect("SAY Deleted.", "said")
    r.expect("SAY No stories here.", "none is left: said")
    r.key("Escape")
    r.on("list item|", "back in the list, which has none of yours now")
    r.press_to("Tab", "button|My old stories", 8)
    r.key("space")
    r.both("TITLE My old stories", "FOCUS list item|Photo: My old desk.", "those of long ago")
    r.key("Escape")
    r.press_to("shift+Tab", "button|Stories on my profile", 3)
    r.key("space")
    r.expect("SAY There are no stories on the profile.", "none there: said")
    r.key("Escape")


def may_post(r, kind, **more):
    """What Telegram says when it is asked whether you can post one."""
    r.inject({"@type": "standinSet", "what": "may_post", "value": dict({"@type": "canPostStoryResult" + kind}, **more)})
    time.sleep(0.4)


def post_it(r):
    """The button at the end, after Cancel."""
    r.tab_to("button|Cancel")
    r.tab_order(["button|Post"])
    r.key("Return")


def post(r):
    """A new one: which photo, its words, who sees it."""
    folder = os.path.join(r.tmp, "home", "Pictures")
    make_files(folder)
    r.key("alt+1", "Home")
    r.choose("New story...")
    r.choose_file(os.path.join(folder, "notes.txt"))
    r.expect("SAY Only photos can be a story from here.", "a file that is no photo")
    to_stories(r)
    r.button("New story...")
    r.choose_file(os.path.join(folder, "a.png"))
    r.expect("FOCUS text|Words with it", "a window for the rest")
    r.type("Snow " * 45)
    post_it(r)
    r.expect("SAY At most 200 letters. These are 224.", "too many words")
    r.press_to("Tab", "text|Words with it", 8)
    r.key("ctrl+a")
    r.type("A *new* day")
    r.tab_order(["toggle button|Post it as: Sam Tester", "toggle button|Who can see it: Everybody",
                 "check box|Keep it on the profile after that", "check box|Others may save it and pass it on"])
    r.key("space")
    r.press_to("shift+Tab", "toggle button|Who can see it", 3)
    r.key("Down")
    post_it(r)
    q = r.requested("postStory", lambda q: q["chat_id"] == ME, "posted")
    if (q["privacy_settings"]["@type"], q["active_period"], q["is_posted_to_chat_page"], q["protect_content"]) != (
            "storyPrivacySettingsContacts", 86400, False, True) or not q["content"]["photo"]["path"].endswith(".jpg"):
        driver.fail("another story: %s" % q)
    r.expect("SAY Posting your story.", "said")
    r.expect("SAY Your story is there for others now.", "and that it is there")
    r.press_to("shift+Tab", "list item|", 6)
    r.key("Home")
    r.on("list item|Mine, 2 stories", "in the list")
    r.key("Return")
    r.expect("TITLE My stories", "yours")
    r.key("Down")
    r.expect("FOCUS list item|Photo: A new day. Your contacts can see it.", "the new one")
    if len([x for x in r.lines()[-3:] if "Being posted" in x]):
        driver.fail("the one on its way is still there")
    r.key("Down")
    r.never("FOCUS", 0.5)
    # Only for some people, who are asked for.
    for kind, name in (("My close friends", "Your close friends"), ("People I choose", "People who can see it")):
        r.button("New story...")
        r.choose_file(os.path.join(folder, "b.png"))
        r.expect("FOCUS text|Words with it", "another one")
        r.tab_to("toggle button|Who can see it")
        r.press_to("Down", "toggle button|Who can see it: " + kind, 4)
        post_it(r)
        r.expect("FOCUS list item|Alice Example", name)
        r.key("space", "Return")
        r.expect("SAY Your story is there for others now.", "there")
        r.press_to("shift+Tab", "list item|", 6)
    r.requested("setCloseFriends", lambda q: q["user_ids"] == [ALICE], "Alice is a close friend now")
    r.requested("postStory", lambda q: q["privacy_settings"]["@type"] == "storyPrivacySettingsCloseFriends",
                "for the close friends")
    r.requested("postStory", lambda q: q["privacy_settings"] == {
        "@type": "storyPrivacySettingsSelectedUsers", "user_ids": [ALICE]}, "for the chosen ones")
    r.key("Escape")


def limits(r):
    """Telegram does not take it."""
    folder = os.path.join(r.tmp, "home", "Pictures")
    r.inject({"@type": "standinSet", "what": "post_fails", "value": "STORY_SEND_FAILED"})
    time.sleep(0.4)
    r.key("alt+1", "Home")
    r.choose("New story...")
    r.choose_file(os.path.join(folder, "a.png"))
    r.expect("FOCUS text|Words with it", "one that goes wrong")
    post_it(r)
    r.expect("SAY Your story was not posted. Telegram said: story send failed.", "said")
    r.inject({"@type": "standinSet", "what": "post_fails", "value": ""})
    # You may post none yourself, but the channel may.
    may_post(r, "PremiumNeeded")
    r.choose("New story...")
    r.choose_file(os.path.join(folder, "a.png"))
    r.expect("FOCUS text|Words with it", "for the channel only")
    r.tab_order(["check box|Keep it on the profile after that"])
    r.key("space")
    may_post(r, "BoostNeeded")
    post_it(r)
    r.expect("SAY This chat needs more boosts from its members before it can have stories.", "not that either")
    may_post(r, "WeeklyLimitExceeded", retry_after=7200)
    r.inject({"@type": "standinSet", "what": "channels_to_post", "value": []})
    time.sleep(0.4)
    r.choose("New story...")
    r.expect("SAY You have posted as many stories as Telegram allows this week. You can post the next one in 2 hours.",
             "none at all: said at once")
    may_post(r, "Ok", story_count=3)
    # With Premium: for how long. And for nobody at all any more.
    r.inject({"@type": "updateOption", "name": "is_premium", "value": {"@type": "optionValueBoolean", "value": True}})
    time.sleep(0.4)
    r.choose("New story...")
    r.choose_file(os.path.join(folder, "a.png"))
    r.expect("FOCUS text|Words with it", "with Premium")
    r.tab_to("toggle button|How long it is there: A day")
    r.key("Down")
    post_it(r)
    r.requested("postStory", lambda q: q["active_period"] == 2 * 86400, "for two days")
    r.expect("SAY Your story is there for others now.", "there")
    to_stories(r)
    r.button("My close friends...")
    r.expect("FOCUS list item|Alice Example", "your close friends")
    r.key("space")
    r.expect("SAY Not chosen. 0 in all.", "none of them any more")
    r.key("Return")
    r.requested("setCloseFriends", lambda q: q["user_ids"] == [], "and saved so")
    r.expect("SAY Saved.", "said")
    r.key("Escape")


def run(r):
    r.open()
    driver.through(r, whose, looking, what_to_do, answering, in_a_chat, slowly, profile, hiding, news, next_ones, mine,
                   post, limits)


if __name__ == "__main__":
    driver.main(run, __doc__)
