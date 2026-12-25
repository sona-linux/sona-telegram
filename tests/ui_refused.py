#!/usr/bin/env python3
"""Where you may not write, and what stands there instead; what a message
can't do; a bot's rarer buttons; recording that does not work. One of the
window tests: ui_test.py runs them all.

    python3 tests/ui_refused.py tests/standin_td.py [COMMAND]
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
import standin_world as world  # noqa: E402
from standin_world import ALICE, BOB, BOT, CLUB, M, NEWS, TALK  # noqa: E402


def group_is(r, number, status, **more):
    """You are something else in a group or channel now."""
    r.inject({"@type": "updateSupergroup", "supergroup": dict(world.supergroups()[number], status=status, **more)})


def no_chat(r):
    """Keys for a chat, while none is open."""
    for key in ("alt+5", "alt+3", "alt+2", "alt+d", "alt+t"):
        r.key(key)
        r.expect("SAY No chat is open.", key + " with no chat open")
    r.key("alt+Left")
    r.expect("SAY There is nothing to go back to.", "Alt+Left, with nothing to go back to")
    r.key("alt+Right")
    r.expect("SAY There is nothing to go forward to.", "nor forward")
    r.key("alt+p")
    r.expect("SAY Nothing is playing.", "nothing plays")


def no_words(r):
    """A group where only admins write."""
    r.inject({"@type": "updateChatPermissions", "chat_id": CLUB, "permissions": world.permissions(without=(
        "can_send_basic_messages",))})
    r.open_chat("Book Club")
    for key, what in (("alt+d", "Alt+D"), ("x", "a letter"), ("Return", "Enter, to reply"), ("ctrl+r", "Control+R"),
                      ("alt+shift+a", "Alt+Shift+A"), ("ctrl+shift+e", "Control+Shift+E")):
        r.key(key)
        r.expect("SAY You can't write in this group.", what + " says why not")
    r.key("BackSpace")
    r.expect("SAY You can only edit your own messages.", "somebody else's message can't be edited")
    r.inject({"@type": "updateChatPermissions", "chat_id": CLUB, "permissions": world.permissions()})
    time.sleep(0.4)
    r.to_box()
    print("ok: and when the group lets you, the message box is there")


def blocked(r):
    """Somebody you blocked: a button lets them write again."""
    r.open_chat("Alice Example")
    r.to_box()
    r.inject({"@type": "updateChatBlockList", "chat_id": ALICE, "block_list": {"@type": "blockListMain"}})
    r.expect("FOCUS button|Unblock", "the message box goes, and the keyboard with it")
    r.key("space")
    r.requested("setMessageSenderBlockList", lambda q: q.get("block_list") is None, "Unblock")
    r.expect("FOCUS text|Message", "the message box is there again")


def reader(r):
    """A channel of somebody else: only Mute; a group that decides who
    comes in; a topic that is closed."""
    group_is(r, 200, world.MEMBER)
    r.open_chat("Sona News, channel")
    r.key("alt+d")
    r.expect("FOCUS button|Mute", "a channel you only read: Mute stands there")
    r.key("space")
    r.requested("setChatNotificationSettings", lambda q: q["chat_id"] == NEWS and q["notification_settings"][
        "mute_for"] > 0, "muted")
    r.wait_for(lambda: r.key("alt+d", "alt+d") or r.last_focus().startswith("button|Unmute"), "then it is Unmute")
    left = {"@type": "chatMemberStatusLeft"}
    group_is(r, 201, left)
    r.open_chat("Sona News Chat")
    r.to_box()
    print("ok: in the group for a channel's comments you may write without joining")
    group_is(r, 201, left, join_by_request=True, join_to_send_messages=True)
    r.on("button|Join the group", "a group that wants you to join first: the button comes in place of the box")
    r.to_chat("Sona News Chat")
    if "Join" not in r.entries():
        driver.fail("no Join in the chat's menu")
    r.key("Escape")
    r.key("Return")
    r.expect("FOCUS list item|", "in the chat again")
    r.key("alt+d")
    r.expect("FOCUS button|Join the group", "a group you are not in: Join")
    r.key("space")
    r.requested("joinChat", lambda q: q["chat_id"] == TALK, "asked to join")
    r.expect("SAY The admins have to let you in. You hear when they did.", "the admins decide")
    group_is(r, 201, world.MEMBER, date=int(time.time()))
    r.expect("SAY You were let in to Sona News Chat.", "and they did: said")
    group_is(r, 300, world.MEMBER)
    r.to_chat("Sona Users")
    r.key("Return")
    r.press_to("Down", "list item|Ideas", 6)
    r.key("Return")
    r.expect("FOCUS list|Messages in Ideas", "a topic that is closed")
    r.expect("FOCUS list item|", "it can be read")
    r.key("alt+d")
    r.expect("SAY This topic is closed.", "but not written in")
    r.key("Escape", "Escape")


def secret(r):
    """A secret chat waits for the other one, and ends."""
    r.open_chat("Alice Example")
    r.tab_to("button|More options", back=True)
    r.choose("Secret chat", key="space")
    r.requested("createNewSecretChat", what="a secret chat")
    r.expect("FOCUS text|Message", "ready")
    made = [q for q in r.asked("openChat")][-1]["chat_id"]
    number = made + 2000000000000

    def state(kind):
        r.inject({"@type": "updateSecretChat", "secret_chat": {
            "@type": "secretChat", "id": number, "user_id": ALICE, "is_outbound": True, "state": {"@type": kind}}})
        time.sleep(0.4)
    state("secretChatStatePending")
    r.key("alt+d")
    r.expect("SAY They have to be online once to start the secret chat.", "it waits for them")
    state("secretChatStateClosed")
    r.key("alt+d")
    r.expect("SAY This secret chat has ended.", "they ended it")


def starting(r):
    """A bot that you never wrote to."""
    r.key("ctrl+n")
    r.expect("TITLE New message", "a new chat")
    r.button("Write to a username...")
    r.expect("FOCUS text|", "by its username")
    r.type("gif")
    r.key("Return")
    r.expect("PAGE chat", "the bot's chat")
    r.key("alt+d")
    r.on("button|Start the bot", "a button starts it")
    r.key("space")
    r.requested("sendBotStartMessage", lambda q: q["bot_user_id"] == 7, "started")
    r.expect("SAY Started.", "said")


def bot_buttons(r):
    """What a bot can ask for, under the message box."""
    r.open_chat("Quiz Bot")

    def keyboard(*buttons, **more):
        r.inject({"@type": "updateChatReplyMarkup", "chat_id": BOT, "reply_markup_message": world.msg(
            M(1500), BOT, BOT, world.plain("What now?"), 0, reply_markup=dict({
                "@type": "replyMarkupShowKeyboard", "resize_keyboard": True, "input_field_placeholder": "", "rows": [
                    [{"@type": "keyboardButton", "text": words, "style": {"@type": "buttonStyleDefault"},
                      "type": dict({"@type": "keyboardButtonType" + kind}, **fields)}]
                    for words, kind, fields in buttons]}, **more))})
        time.sleep(0.4)
        r.to_box()
        r.press_to("Tab", "button|" + buttons[0][0], 12)
    keyboard(("My number", "RequestPhoneNumber", {}), ("Where I am", "RequestLocation", {}),
             ("A poll", "RequestPoll", {"force_regular": False, "force_quiz": False}),
             ("The shop", "WebApp", {"url": "https://shop.example"}))
    r.key("space")
    r.expect("FOCUS button|Cancel", "a bot that wants your phone number: a question first")
    r.tab_to("button|Send", back=True)
    r.key("Return")
    r.expect("SAY Your number was sent.", "sent")
    r.requested("sendMessage", lambda q: q["chat_id"] == BOT and q["input_message_content"].get("contact", {}).get(
        "phone_number") == world.PHONE, "to the bot")
    r.press_to("Tab", "button|My number", 12)
    r.key("Right", "space")
    r.expect("FOCUS text|Where", "one that wants to know where you are")
    r.key("Escape")
    r.press_to("Tab", "button|Where I am", 12)
    r.key("Right", "space")
    r.expect("FOCUS text|Question", "one that wants a poll")
    r.key("Escape")
    r.press_to("Tab", "button|A poll", 12)
    r.key("Right", "space")
    r.expect("SAY This button needs one of Telegram's own programs.", "and one that can't be done here")
    keyboard(("Yes", "Text", {}), one_time=True)
    r.key("Escape")
    r.expect("FOCUS text|Message", "Escape on its buttons: the message box")
    r.press_to("Tab", "button|Yes", 12)
    r.key("space")
    r.requested("sendMessage", lambda q: q["input_message_content"].get("text", {}).get("text") == "Yes", "an answer")
    r.expect("FOCUS text|Message", "the box again")
    for _ in range(12):
        r.key("Tab")
        if r.last_focus().startswith("button|Yes"):
            driver.fail("buttons for one time are still there")
    print("ok: buttons for one time go after they were pressed")
    r.new(BOT, 1600, "What is your name?", BOT, reply_markup={
        "@type": "replyMarkupForceReply", "is_personal": True, "input_field_placeholder": "Your name"})
    time.sleep(0.3)
    r.inject({"@type": "updateChatReplyMarkup", "chat_id": BOT, "reply_markup_message": world.msg(
        M(1600), BOT, BOT, world.plain("What is your name?"), 0, reply_markup={
            "@type": "replyMarkupForceReply", "is_personal": True, "input_field_placeholder": "Your name"})})
    r.expect("FOCUS text|Message, replying to Quiz Bot", "a question that wants an answer: replying to it")
    r.key("Escape")


def recording(r):
    """Nothing recorded; a chat left while recording; no microphone."""
    r.open_chat("Bob Example")
    r.key("ctrl+p")
    r.expect("SAY Nothing is being recorded.", "Control+P, with nothing to pause")
    r.key("ctrl+r")
    r.expect("SAY Recording. ", "recording")
    r.key("ctrl+r")
    r.expect("SAY Nothing was recorded.", "sent before it began: nothing")
    r.key("ctrl+r")
    r.expect("RECORDING started", "recording")
    r.key("alt+Left")
    r.expect("FOCUS list|Messages in ", "another chat")
    time.sleep(0.5)
    if r.asked("sendMessage", lambda q: q["input_message_content"]["@type"] == "inputMessageVoiceNote"):
        driver.fail("leaving the chat sent the voice message")
    print("ok: a recording ends when you leave its chat")
    os.remove(os.path.join(r.stubs, "voice-recorder"))
    r.open_chat("Bob Example")
    r.key("ctrl+r")
    r.expect("SAY Recording did not start.", "a microphone that does not work: said")
    r.to_box()


def not_with_this(r):
    """What a message can't do, said."""
    r.key("alt+d")
    r.key("Home")
    r.press_to("Down", "list item|Look at the Sona page")
    r.key("Left")
    r.expect("SAY This message replies to nothing.", "Left on a message that is no reply")
    r.key("ctrl+s")
    r.expect("SAY This message has no attachment.", "Control+S with nothing to save")
    r.new(BOB, 1700, "Only for you", BOB, can_be_saved=False)
    r.key("End")
    r.press_to("End", "Only for you", 5)
    r.key("ctrl+c")
    r.expect("SAY This can't be copied", "a message that may not be copied")
    r.key("alt+f")
    r.expect("SAY This chat does not let its messages be forwarded.", "nor forwarded")


def run(r):
    r.open()
    driver.through(r, no_chat, no_words, blocked, reader, secret, starting, bot_buttons, recording, not_with_this)


if __name__ == "__main__":
    driver.main(run, __doc__)
