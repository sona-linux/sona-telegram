#!/usr/bin/env python3
"""What bots put under the message box: buttons that ask for something,
buttons for one press, buttons in a group, and questions that want your
answer. One of the window tests: ui_test.py runs them all.

    python3 tests/ui_bots.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOT, CLUB, M  # noqa: E402
from ui_writing import text_of  # noqa: E402

AGAIN = "button|Show the bot's buttons"


def keyboard(*buttons, **more):
    """A bot's buttons that are meant for you, all in one row: (words,
    kind, its fields)."""
    return dict({"@type": "replyMarkupShowKeyboard", "is_personal": True, "resize_keyboard": True, "rows": [[
        {"@type": "keyboardButton", "text": words, "style": {"@type": "buttonStyleDefault"},
         "type": dict({"@type": "keyboardButtonType" + kind}, **(fields[0] if fields else {}))}
        for words, kind, *fields in buttons]]}, **more)


def question(placeholder=""):
    """A bot's message with this wants an answer from you."""
    return {"@type": "replyMarkupForceReply", "is_personal": True, "input_field_placeholder": placeholder}


def answers(q):
    """The message that a sent one is a reply to."""
    return (q["reply_to"] or {}).get("message_id")


def sent(r, words, what, to=None):
    q = r.requested("sendMessage", lambda q: text_of(q) == words, what)
    if answers(q) != to:
        driver.fail("%r was sent as a reply to %s, not to %s" % (words, answers(q), to))


def asks(r):
    """What a bot can ask for with a button."""
    r.open_chat("Quiz Bot")
    r.new(BOT, 1500, "What now?", BOT, reply_markup=keyboard(
        ("My number", "RequestPhoneNumber"), ("Where I am", "RequestLocation"),
        ("A poll", "RequestPoll", {"force_regular": False, "force_quiz": False}),
        ("A quiz", "RequestPoll", {"force_regular": False, "force_quiz": True}),
        ("The shop", "WebApp", {"url": "https://shop.example"})))
    r.expect("SAY What now?", "a message with buttons")
    r.to_box()
    r.press_to("Tab", "button|My number", 12)
    r.key("space")
    r.expect("FOCUS button|Cancel", "a bot that wants your phone number: a question first")
    r.key("Escape")
    r.on("button|My number", "Cancel: nothing happens")
    if r.asked("sendMessage"):
        driver.fail("the number was sent, though you said no")
    r.key("space")
    r.expect("FOCUS button|Cancel", "once more")
    r.tab_to("button|Send", back=True)
    r.key("Return")
    r.expect("SAY Your number was sent.", "sent")
    r.requested("sendMessage", lambda q: q["chat_id"] == BOT and q["input_message_content"].get("contact", {}).get(
        "phone_number") == world.PHONE, "to the bot")
    r.press_to("Tab", "button|My number", 12)
    r.key("Right", "space")
    r.expect("FOCUS text|Where", "one that wants to know where you are")
    r.key("Escape")
    r.on("button|Where I am", "Escape: back at it")
    r.key("Right", "space")
    r.expect("FOCUS text|Question", "one that wants a poll")
    r.key("Escape")
    r.on("button|A poll", "Escape: back at it")
    r.key("Right", "space")
    r.expect("FOCUS text|Question", "one that wants a quiz")
    r.type("Two and two?")
    r.press_to("Tab", "text|Choices, one on each line", 12)
    r.type("Four")
    r.key("Return")
    r.type("Five")
    r.tab_to("button|Send")
    r.key("Return")
    r.expect("FOCUS list item|Four", "asks which answer is right, though you ticked nothing")
    r.key("Return")
    r.expect("FOCUS text|What people read after a wrong answer", "and what people read")
    r.key("Return")
    r.expect("SAY Poll sent.", "sent")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("type", {}).get("@type") == "inputPollTypeQuiz",
                "a quiz")
    r.press_to("Tab", "button|A quiz", 12, "Tab comes to the button you pressed last")
    r.key("Right", "space")
    r.expect("SAY This button needs one of Telegram's own programs.", "and one that can't be done here")


def once(r):
    """Buttons for one press close, on all your devices, and can come back."""
    r.open_chat("Quiz Bot")
    r.new(BOT, 1510, "Go on?", BOT, reply_markup=keyboard(
        ("Yes", "Text"), ("No", "Text"), one_time=True, input_field_placeholder="Yes or no"))
    r.expect("SAY Go on?", "buttons for one press")
    r.to_box()
    if r.last_focus() != "text|Message|Yes or no":
        driver.fail("the box does not say what the bot wants: " + r.last_focus())
    r.press_to("Tab", "button|Yes", 12)
    r.key("Escape")
    r.expect("FOCUS text|Message", "Escape on its buttons: the message box")
    r.press_to("Tab", "button|Yes", 12)
    r.key("space")
    sent(r, "Yes", "one pressed")
    r.expect("FOCUS text|Message", "the box again")
    r.requested("deleteChatReplyMarkup", lambda q: (q["chat_id"], q["message_id"]) == (BOT, M(1510)), "they close")
    r.press_to("Tab", AGAIN, 12)
    r.key("space")
    r.on("button|Yes", "a button brings them back")
    r.key("Right", "space")
    sent(r, "No", "the other one")
    r.press_to("Tab", AGAIN, 12)
    if len(r.go_round()) < 5:
        driver.fail("the way round the window is not right")
    r.open_chat("Alice Example")
    r.open_chat("Quiz Bot")
    r.to_box()
    r.press_to("Tab", AGAIN, 12, "they are still closed when you come back")


def in_a_group(r):
    """There a bot sees your answer only when it is a reply to it."""
    r.open_chat("Book Club")
    r.new(CLUB, 1520, "Who reads next?", BOT, reply_markup=keyboard(("I do", "Text")))
    r.expect("Who reads next?", "a bot asks in a group", kind="SAY")
    r.to_box()
    r.press_to("Tab", "button|I do", 12)
    r.key("space")
    sent(r, "I do", "the answer is a reply to the bot", M(1520))
    r.press_to("Tab", "button|I do", 12, "these stay")
    r.to_box()
    r.type("By the way")
    r.key("Return")
    sent(r, "By the way", "what you write yourself is no reply")


def wants_an_answer(r):
    """A question: the box is ready for the answer, and the keyboard stays
    where it is."""
    r.open_chat("Quiz Bot")
    r.new(BOT, 1530, "What is your name?", BOT, reply_markup=question("Your name"))
    r.expect("SAY What is your name?", "a question that wants an answer")
    r.never("Replying to", 0.6)
    if not r.last_focus().startswith("list item|"):
        driver.fail("the keyboard did not stay in the messages, it is on " + r.last_focus())
    r.key("alt+d")
    r.expect("FOCUS text|Message, replying to Quiz Bot|Your name", "the message box is ready for the answer")
    r.key("Escape")
    r.expect("SAY Reply stopped.", "Escape: you don't want to")
    r.requested("deleteChatReplyMarkup", lambda q: q["message_id"] == M(1530), "it does not ask again")
    r.new(BOT, 1531, "And your town?", BOT, reply_markup=question())
    r.expect("SAY Replying to Quiz Bot.", "one that comes while you are in the box: said")
    r.type("Smallville")
    r.key("Return")
    sent(r, "Smallville", "answered", M(1531))
    r.requested("deleteChatReplyMarkup", lambda q: q["message_id"] == M(1531), "and done")
    r.type("Thanks")
    r.key("Return")
    sent(r, "Thanks", "the next one is no reply")


def not_over_yours(r):
    """A question does not take away what you are at."""
    r.key("alt+2")
    r.press_to("Up", "And your town?", 6)
    r.key("Return")
    r.expect("FOCUS text|Message, replying to Quiz Bot", "you reply to something")
    r.new(BOT, 1532, "How old are you?", BOT, reply_markup=question())
    r.expect("SAY How old are you?", "another question comes")
    r.type("A small one")
    r.key("Return")
    sent(r, "A small one", "your reply goes where you wanted", M(1531))


def later(r):
    """A question from before: when you open the chat it waits there, and
    it is no draft of yours."""
    r.open_chat("Alice Example")
    r.new(BOT, 1540, "One more thing?", BOT, reply_markup=question())
    r.expect("One more thing?", "a question in another chat", kind="SAY")
    r.open_chat("Quiz Bot")
    r.key("alt+d")
    r.expect("FOCUS text|Message, replying to Quiz Bot", "its chat: the box is ready for the answer")
    r.open_chat("Alice Example")
    time.sleep(0.4)
    if r.asked("setChatDraftMessage", lambda q: q["chat_id"] == BOT and q["draft_message"]):
        driver.fail("the bot's question was kept as a draft of yours")
    if r.asked("deleteChatReplyMarkup", lambda q: q["message_id"] == M(1540)):
        driver.fail("leaving the chat was taken for an answer")
    print("ok: leaving the chat keeps the question, and no draft")
    r.open_chat("Quiz Bot")
    r.key("alt+d")
    r.type("Not yet")
    r.open_chat("Alice Example")
    q = r.requested("setChatDraftMessage", lambda q: q["chat_id"] == BOT and q["draft_message"], "words you wrote are kept")
    if (q["draft_message"]["reply_to"] or {}).get("message_id") != M(1540):
        driver.fail("the draft does not know what it answers: %s" % q["draft_message"])
    r.open_chat("Quiz Bot")
    r.key("alt+d")
    r.expect("FOCUS text|Message, replying to Quiz Bot", "and are there again")
    r.key("Return")
    sent(r, "Not yet", "sent", M(1540))
    r.requested("deleteChatReplyMarkup", lambda q: q["message_id"] == M(1540), "answered")
    if r.asked("sendMessage", lambda q: q["chat_id"] == ALICE):
        driver.fail("something went to Alice")


def run(r):
    r.open()
    driver.through(r, asks, once, in_a_group, wants_an_answer, not_over_yours, later)


if __name__ == "__main__":
    driver.main(run, __doc__)
