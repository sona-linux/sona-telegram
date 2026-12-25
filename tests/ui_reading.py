#!/usr/bin/env python3
"""What counts as read, and which new messages you are told of: by the
rules of the real Telegram, which its library goes by. One of the window
tests: ui_test.py runs them all.

    python3 tests/ui_reading.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOB, BOT, CAROL, CLUB, HELP, IDEAS, M, ME, NEWS, TALK, USERS  # noqa: E402

FIRST = M(160)          # the post in the talk group, and its two comments
COMMENTS = M(170), M(180)


def viewed(r, chat_id):
    """The messages that were named as looked at, in the order they were."""
    return [q["message_ids"] for q in r.asked("viewMessages", lambda q: q["chat_id"] == chat_id)]


def one_by_one(r):
    """Each message counts as read when you are on it; a new one at the
    end does not make all of them read."""
    r.open_chat("Sona News Chat")
    r.requested("viewMessages", lambda q: q["chat_id"] == TALK, "at the first unread message, which counts as read")
    r.new(TALK, 300, "One more at the end", BOB)
    r.expect("SAY Bob Example: One more at the end", "a new one is read out")
    time.sleep(0.5)
    if viewed(r, TALK) != [[M(191)]]:
        driver.fail("others count as read too: %s" % viewed(r, TALK))
    print("ok: but the ones before it wait for you")
    r.key("Down")
    r.requested("viewMessages", lambda q: q["message_ids"] == [M(192)], "the next one, when you come to it")
    r.key("Up", "Down")
    time.sleep(0.4)
    if len(viewed(r, TALK)) != 2:
        driver.fail("asked again: %s" % viewed(r, TALK))
    print("ok: each is told only once")
    r.key("Escape")
    r.on("list item|Sona News Chat, group, 58 new messages", "the chat's row says how many are left")


def by_looking(r):
    """A reaction, a mention and a vote are seen by being on the message."""
    r.open_chat("Alice Example")
    r.press_to("Up", "list item|You, not seen: Replying to Alice Example. Bring the book!")
    r.wait_for(lambda: viewed(r, ALICE).count([M(13)]) == 1, "at a message of yours")
    r.inject({"@type": "standinNews", "what": "reaction", "chat_id": ALICE, "id": M(13)})
    r.wait_for(lambda: viewed(r, ALICE).count([M(13)]) == 2, "a reaction to the message you are on: seen")
    r.key("Up")
    r.inject({"@type": "standinNews", "what": "reaction", "chat_id": ALICE, "id": M(13)})
    time.sleep(0.5)
    r.press_to("Tab", "button|Next reaction, 1 new", 20)
    r.key("space")
    r.expect("FOCUS list item|You, not seen: Replying to Alice Example. Bring the book!", "to another one: a button goes there")
    r.on("list item|You, not seen: Replying", "with the keyboard")
    stops = r.go_round()
    if any("Next reaction" in x for x in stops):
        driver.fail("the button is still there: %s" % stops)
    print("ok: and is gone, for it was seen")
    r.open_chat("Sona News, channel")
    r.inject({"@type": "standinNews", "what": "vote", "chat_id": NEWS, "id": M(49)})
    time.sleep(0.5)
    r.press_to("Tab", "button|Next vote, 1 new", 20)
    r.key("space")
    r.expect("FOCUS list item|Sona News: Poll: Which reader do you use?", "somebody voted: a button goes to the poll")
    r.requested("searchChatMessages", lambda q: (q.get("filter") or {}).get("@type") == "searchMessagesFilterUnreadPollVote",
                "Telegram knows where")
    r.key("Escape")


def quiet(r):
    """What you are not told of."""
    r.new(ME, 2000, "Kept from Alice", ALICE, topic_id={
        "@type": "messageTopicSavedMessages", "saved_messages_topic_id": ALICE})
    r.never("Kept from Alice", 0.8)
    group = world.supergroups()[201]
    r.inject({"@type": "updateSupergroup", "supergroup": dict(group, status={"@type": "chatMemberStatusLeft"})})
    r.new(TALK, 301, "You are not in it", BOB)
    r.never("You are not in it", 0.8)
    r.inject({"@type": "updateSupergroup", "supergroup": group})
    r.inject({"@type": "updateChatNotificationSettings", "chat_id": CLUB, "notification_settings": world.notify(10 ** 6)})
    r.new(CLUB, 400, "Quiet group", ALICE)
    r.new(CLUB, 401, "Sam, are you coming?", BOB, contains_unread_mention=True)      # whom you muted
    r.never("SAY Book Club", 0.8)
    r.new(CLUB, 402, "Sam, please answer", ALICE, contains_unread_mention=True)
    r.expect("SAY Book Club, from Alice Example: Sam, please answer", "in a muted group, one that mentions you")
    r.inject({"@type": "updateChatNotificationSettings", "chat_id": CLUB, "notification_settings": world.notify()})


def topics(r):
    """A muted topic in a group that is not muted. Telegram says so only
    when it is asked."""
    r.inject({"@type": "standinSet", "what": "topics", "key": IDEAS, "value": dict(
        world.topics()[IDEAS], notification_settings=world.notify(10 ** 6))})
    for number, words, sender, topic in ((430, "In the quiet topic", BOB, IDEAS), (431, "In the other one", CAROL, HELP)):
        r.new(USERS, number, words, sender, topic_id={"@type": "messageTopicForum", "forum_topic_id": topic})
    r.expect("SAY Sona Users, from Carol Sample: In the other one", "a message in a topic that is not muted")
    if any("quiet topic" in x for x in r.lines()):
        driver.fail("the muted topic was said")
    print("ok: and nothing of the muted one")
    if len(r.asked("getForumTopics")) > 2:
        driver.fail("the topics were asked for more than once")
    r.inject({"@type": "updateChatIsMarkedAsUnread", "chat_id": USERS, "is_marked_as_unread": True})
    r.to_chat("Sona Users")
    r.key("Return")
    r.expect("FOCUS list item|General, pinned", "its topics")
    r.requested("toggleChatIsMarkedAsUnread", lambda q: q["chat_id"] == USERS and not q["is_marked_as_unread"],
                "not marked any more, once you looked")
    r.key("Down")
    r.expect("FOCUS list item|Help, 4 new messages. Carol Sample: In the other one.", "all of them, in Telegram's order")
    r.key("Down")
    r.expect("FOCUS list item|Ideas, closed, 1 new message, muted. Bob Example: In the quiet topic.", "the third one too")
    r.new(USERS, 432, "Still here?", CAROL, topic_id={"@type": "messageTopicForum", "forum_topic_id": HELP})
    r.expect("SAY Sona Users, from Carol Sample: Still here?", "a new message")
    r.key("Up")
    r.expect("FOCUS list item|Help, 5 new messages. Carol Sample: Still here?", "its topic's row has it")
    r.choose("Mark as read")
    r.requested("viewMessages", lambda q: q["chat_id"] == USERS and q["message_ids"] == [M(432)] and q["source"][
        "@type"] == "messageSourceForumTopicHistory", "all of the topic, read")
    r.expect("SAY Marked as read.", "said")
    r.key("Up", "Down")
    r.expect("FOCUS list item|Help. Carol Sample: Still here?", "and the row does not count any more")
    r.key("Escape")


def comments(r):
    """How far you read the comments of a post, and what you wrote there
    and did not send."""
    def go_in():
        r.open_chat("Sona News, channel")
        r.key("ctrl+End")
        r.choose("Show the comments")
        r.expect("FOCUS list|Messages in Comments", "the comments")
    go_in()
    r.expect("FOCUS list item|Bob Example: Replying to Sona News. Hello from a reader.", "at the first one")
    r.requested("viewMessages", lambda q: q["chat_id"] == TALK and q["message_ids"] == [COMMENTS[0]] and q["source"][
        "@type"] == "messageSourceMessageThreadHistory", "it counts as read, there")
    r.press_to("Up", "Sona News: hello", 4, "the post itself is above them")
    r.key("alt+d")
    r.type("My thoughts")
    r.key("Escape")
    r.requested("setChatDraftMessage", lambda q: (q.get("topic_id") or {}).get("message_thread_id") == FIRST,
                "half a comment is kept")
    go_in()
    r.expect("FOCUS list item|", "in again")
    r.on("list item|Alice Example: Replying to Sona News. And from another one.", "at the first that you did not read")
    r.key("alt+d")
    r.expect("FOCUS text|Message", "the message box")
    r.type(" on it")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("text", {}).get("text") == "My thoughts on it",
                "with what you wrote before")
    r.key("Escape", "Escape")


def planned(chat_id, number, words, minutes):
    return dict(world.msg(M(number), chat_id, ME, world.plain(words), 0, True), scheduling_state={
        "@type": "messageSchedulingStateSendAtDate", "send_date": int(time.time()) + minutes})


def later(r):
    """A scheduled message goes out, and a reminder comes."""
    r.key("Escape")
    r.to_chat("Quiz Bot")
    for chat_id, words, said in (
            (ALICE, "Happy birthday!", "Your scheduled message to Alice Example was sent: Happy birthday!"),
            (ME, "Water the plants", "Reminder: Water the plants")):
        r.inject({"@type": "standinSet", "what": "scheduled", "key": chat_id, "value": [
            planned(chat_id, 3000, words, 2)]})
        r.inject({"@type": "updateChatHasScheduledMessages", "chat_id": chat_id, "has_scheduled_messages": True})
        r.requested("getChatScheduledMessages", lambda q, c=chat_id: q["chat_id"] == c, "what is planned")
        r.inject({"@type": "standinGoesOut", "chat_id": chat_id})
        r.expect("SAY " + said, "its time has come: said")
    r.new(ALICE, 3500, "Written on the phone", ME, is_outgoing=True)
    r.never("Written on the phone", 0.8)


def marked(r):
    r.to_chat("Quiz Bot")
    r.choose("Mark as unread")
    r.expect("SAY Marked as unread.", "a chat, marked as unread")
    r.key("Return")
    r.requested("toggleChatIsMarkedAsUnread", lambda q: q["chat_id"] == BOT and not q["is_marked_as_unread"],
                "opened: not any more")
    r.expect("PAGE chat", "open")


def many_found(r):
    """A search goes on after the first page of what is found."""
    r.open_chat("Sona News Chat")
    r.key("ctrl+f")
    r.expect("FOCUS text|Search this chat", "the search in the chat")
    r.type("Talk number")
    r.key("Return")
    r.expect("SAY 147 messages found. F3 goes to the next.", "many")
    r.expect("FOCUS list item|Alice Example: Talk number 150.", "at the newest")
    for _ in range(19):
        r.key("F3")
    r.expect("Talk number 131.", "to the end of the first page", kind="FOCUS")
    r.key("F3")
    r.expect("Talk number 130.", "and on", kind="FOCUS")
    r.requested("searchChatMessages", lambda q: q["query"] == "Talk number" and q["from_message_id"] == M(230),
                "from where the first page ended")
    r.key("Escape")


def run(r):
    r.open()
    driver.through(r, one_by_one, by_looking, quiet, topics, comments, later, marked, many_found)


if __name__ == "__main__":
    driver.main(run, __doc__)
