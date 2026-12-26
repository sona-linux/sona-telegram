"""The made-up world of the stand-in Telegram (standin_td.py).

A made-up account, Sam Tester (+1 555 555 0100, code 12345, two-step
password "banana"), and:

  Alice Example     a contact: text, a voice message, a file, a reaction
  Bob Example       a contact, muted: one message of many kinds
  Carol Sample      a contact without a chat
  Quiz Bot          a bot, with buttons, commands and an inline mode
  Dave Stranger     not a contact, in the archive
  Book Club         a small group, pinned; Alice owns it
  Sona News         a channel of Sam's, with comments and many files
  Sona News Chat    its group: 150 messages, 60 of them unread
  Sona Users        a group of Sam's, with topics

Alice has two new stories, Sona News and Sam have one each, and Dave's
are hidden.

Nobody here is real, and no address here is asked for by the tests.
What is left out of an object is filled in by tl.py's complete(), as the
real TDLib has everything.
"""

import time

PHONE = "15555550100"
CODE = "12345"
PASSWORD = "banana"
RECOVERY = "123456"         # the code in the email for a forgotten password
API_ID = 12345

ME, ALICE, BOB, CAROL, BOT, DAVE = 1, 2, 3, 4, 5, 6
CLUB = -100
NEWS, TALK, USERS = -1000000000200, -1000000000201, -1000000000300
READERS = 60        # the channel's readers, besides Sam
FAMILY, CHANNELS = 1, 2     # the chat folders
GENERAL, HELP, IDEAS = 1, 5, 9      # the topics of Sona Users

# What everybody can react with.
REACTIONS = "\U0001F44D\u2764\U0001F525\U0001F389\U0001F602\U0001F622\U0001F92F\U0001F44F\U0001F64F\U0001F914"

NOW = int(time.time())
MINUTE, HOUR, DAY = 60, 3600, 86400


def M(n):
    """TDLib's message numbers are big: the server's, times 2 to the 20."""
    return n << 20


def phone_of(number):
    """The phone number of one of your accounts."""
    return PHONE if number == 1 else "1555555020%d" % number


LATER = object()        # what a request gets whose answer comes later


def user_id(uid):
    return {"@type": "messageSenderUser", "user_id": uid}


def chat_sender(chat_id):
    return {"@type": "messageSenderChat", "chat_id": chat_id}


def text(s, *entities):
    """Words with entities: (kind, part of the words, more fields)."""
    made = []
    for kind, part, *more in entities:
        start = s.index(part)
        made.append({"@type": "textEntity", "offset": units(s[:start]), "length": units(part),
                     "type": dict({"@type": "textEntityType" + kind}, **(more[0] if more else {}))})
    return {"@type": "formattedText", "text": s, "entities": made}


def units(s):
    """As Telegram counts: UTF-16 units."""
    return len(s.encode("utf-16-le")) // 2


def plain(s, *entities, **extra):
    return dict({"@type": "messageText", "text": text(s, *entities)}, **extra)


def msg(mid, chat, sender, content, minutes_ago, outgoing=False, **extra):
    m = {"@type": "message", "id": mid, "chat_id": chat,
         "sender_id": user_id(sender) if sender > 0 else chat_sender(sender),
         "is_outgoing": outgoing, "date": int(NOW - minutes_ago * 60), "edit_date": 0, "can_be_saved": True,
         "is_channel_post": chat == NEWS, "content": content}
    m.update(extra)
    return m


def a_file(fid, size, path=""):
    return {"@type": "file", "id": fid, "size": size, "expected_size": size,
            "local": {"@type": "localFile", "path": path, "can_be_downloaded": True,
                      "is_downloading_completed": bool(path), "downloaded_size": size if path else 0},
            "remote": {"@type": "remoteFile", "id": "r%d" % fid, "is_uploading_completed": True}}


def photo(fid, size):
    return {"@type": "photo", "has_stickers": False, "sizes": [
        {"@type": "photoSize", "type": "x", "width": 800, "height": 600, "photo": a_file(fid, size)}]}


def voice(fid, seconds, path=""):
    return {"@type": "voiceNote", "duration": seconds, "mime_type": "audio/ogg", "waveform": "",
            "voice": a_file(fid, 12000, path)}


def sticker(fid, emoji, set_id=7001):
    return {"@type": "sticker", "id": str(fid), "set_id": str(set_id), "width": 512, "height": 512, "emoji": emoji,
            "format": {"@type": "stickerFormatWebp"}, "full_type": {"@type": "stickerFullTypeRegular"},
            "sticker": a_file(fid, 20000)}


def animation(fid, name):
    return {"@type": "animation", "duration": 3, "width": 320, "height": 240, "file_name": name,
            "mime_type": "video/mp4", "animation": a_file(fid, 200000)}


def rights(*names, **more):
    """Rights of an admin."""
    return dict({"@type": "chatAdministratorRights"}, **{n: True for n in names}, **more)


ALL_RIGHTS = rights(
    "can_manage_chat", "can_change_info", "can_post_messages", "can_edit_messages", "can_delete_messages",
    "can_invite_users", "can_restrict_members", "can_pin_messages", "can_manage_topics", "can_promote_members",
    "can_manage_video_chats", "can_post_stories", "can_edit_stories", "can_delete_stories")

EVERYONE_MAY = ("can_send_basic_messages", "can_send_audios", "can_send_documents", "can_send_photos",
                "can_send_videos", "can_send_video_notes", "can_send_voice_notes", "can_send_polls",
                "can_send_other_messages", "can_add_link_previews", "can_react_to_messages", "can_invite_users")


def permissions(*more, without=()):
    return dict({"@type": "chatPermissions"},
                **{n: True for n in EVERYONE_MAY + more if n not in without})


OWNER = {"@type": "chatMemberStatusCreator", "is_member": True}
MEMBER = {"@type": "chatMemberStatusMember"}
ADMIN = {"@type": "chatMemberStatusAdministrator", "can_be_edited": False,
         "rights": rights("can_manage_chat", "can_delete_messages", "can_invite_users", "can_pin_messages")}


ALL_ADMIN = dict(ADMIN, rights=ALL_RIGHTS)


def member(uid, status):
    return {"@type": "chatMember", "member_id": user_id(uid), "inviter_user_id": 0,
            "joined_chat_date": NOW - DAY, "status": status}


def usernames(*names):
    return {"@type": "usernames", "active_usernames": list(names), "editable_username": names[0] if names else ""}


def a_user(uid, first, last="", **more):
    u = {"@type": "user", "id": uid, "first_name": first, "last_name": last, "have_access": True,
         "type": {"@type": "userTypeRegular"}, "status": {"@type": "userStatusRecently"}}
    u.update(more)
    return u


def reader(uid):
    """One of the channel's many readers."""
    return a_user(uid, "Reader", str(uid - 1000),
                  status={"@type": "userStatusOnline", "expires": NOW + 300} if uid == 1001
                  else {"@type": "userStatusRecently"})


def users():
    return {u["id"]: u for u in (
        a_user(ME, "Sam", "Tester", usernames=usernames("sam_tester"), phone_number=PHONE,
               status={"@type": "userStatusOnline", "expires": NOW + 300}),
        a_user(ALICE, "Alice", "Example", usernames=usernames("alice_example"), phone_number="15555550102",
               is_contact=True, is_mutual_contact=True,
               status={"@type": "userStatusOffline", "was_online": NOW - 600}),
        a_user(BOB, "Bob", "Example", phone_number="15555550103", is_contact=True),
        a_user(CAROL, "Carol", "Sample", phone_number="15555550104", is_contact=True,
               status={"@type": "userStatusOnline", "expires": NOW + 300}),
        a_user(BOT, "Quiz Bot", usernames=usernames("quiz_test_bot"), type={
            "@type": "userTypeBot", "can_join_groups": True, "is_inline": True,
            "inline_query_placeholder": "Search the quizzes"}),
        a_user(DAVE, "Dave", "Stranger"),
        a_user(7, "Gif Bot", usernames=usernames("gif"), type={"@type": "userTypeBot", "is_inline": True}),
        a_user(8, "Erin", "Public", usernames=usernames("erin_public")),
    )}


def notify(mute=None):
    """A chat's notification settings: like the others, or muted."""
    return {"@type": "chatNotificationSettings", "use_default_mute_for": mute is None, "mute_for": mute or 0,
            "use_default_sound": True, "use_default_show_preview": True, "show_preview": True,
            "use_default_mute_stories": True, "use_default_story_sound": True, "use_default_show_story_poster": True,
            "use_default_disable_pinned_message_notifications": True, "use_default_disable_mention_notifications": True}


def a_chat(chat_id, title, kind, read=0, unread=0, **more):
    c = {"@type": "chat", "id": chat_id, "title": title, "type": kind, "positions": [], "unread_count": unread,
         "last_read_inbox_message_id": read, "last_read_outbox_message_id": 0, "notification_settings": notify(),
         "permissions": permissions(), "can_be_deleted_only_for_self": True,
         "available_reactions": {"@type": "chatAvailableReactionsAll", "max_reaction_count": 11},
         "video_chat": {"@type": "videoChat"}}
    c.update(more)
    return c


def chats():
    def private(uid):
        return {"@type": "chatTypePrivate", "user_id": uid}

    def supergroup(number, channel=False):
        return {"@type": "chatTypeSupergroup", "supergroup_id": number, "is_channel": channel}
    return {c["id"]: c for c in (
        a_chat(ALICE, "Alice Example", private(ALICE), M(13), 2, last_read_outbox_message_id=M(11),
               can_be_deleted_for_all_users=True),
        a_chat(BOB, "Bob Example", private(BOB), M(799), notification_settings=notify(2147483647),
               can_be_deleted_for_all_users=True),
        a_chat(BOT, "Quiz Bot", private(BOT), M(62), reply_markup_message_id=M(62)),
        a_chat(DAVE, "Dave Stranger", private(DAVE), 0, 1, can_be_reported=True,
               action_bar={"@type": "chatActionBarReportAddBlock", "can_unarchive": True}),
        a_chat(CLUB, "Book Club", {"@type": "chatTypeBasicGroup", "basic_group_id": 100}, M(41), 1,
               unread_mention_count=1),
        a_chat(NEWS, "Sona News", supergroup(200, True), M(51)),
        a_chat(TALK, "Sona News Chat", supergroup(201), M(190), 60, can_be_reported=True),
        a_chat(USERS, "Sona Users", supergroup(300), M(420), 3, view_as_topics=True, pending_join_requests={
                   "@type": "chatJoinRequestsInfo", "total_count": 1, "user_ids": [8]}),
    )}


def basic_groups():
    return {100: {"@type": "basicGroup", "id": 100, "member_count": 3, "status": MEMBER, "is_active": True}}


def supergroups():
    return {
        200: {"@type": "supergroup", "id": 200, "is_channel": True, "member_count": READERS + 1, "date": NOW - 90 * DAY,
              "usernames": usernames("sonanews"), "status": OWNER, "has_linked_chat": True,
              "join_to_send_messages": True},
        201: {"@type": "supergroup", "id": 201, "is_channel": False, "member_count": 12, "date": NOW - 90 * DAY,
              "status": MEMBER, "has_linked_chat": True},
        300: {"@type": "supergroup", "id": 300, "is_channel": False, "member_count": 4, "date": NOW - 60 * DAY,
              "usernames": usernames("sonausers"), "status": OWNER, "is_forum": True, "join_to_send_messages": True},
    }


def group_members():
    """Who is in each group or channel: {chat: [chatMember]}."""
    return {
        CLUB: [member(ALICE, OWNER), member(BOB, ADMIN), member(ME, MEMBER)],
        NEWS: [member(ME, OWNER)] + [member(1000 + n, MEMBER) for n in range(1, READERS + 1)],
        TALK: [member(ALICE, OWNER), member(ME, MEMBER), member(BOB, MEMBER)],
        USERS: [member(ME, OWNER), member(ALICE, dict(ADMIN, can_be_edited=True)), member(BOB, MEMBER),
                member(CAROL, MEMBER)],
    }


def reaction(emoji, count, mine=False, by=()):
    return {"@type": "messageReaction", "type": {"@type": "reactionTypeEmoji", "emoji": emoji},
            "total_count": count, "is_chosen": mine, "recent_sender_ids": [user_id(u) for u in by]}


def interaction(views=0, reactions=(), replies=None):
    info = {"@type": "messageInteractionInfo", "view_count": views}
    if reactions:
        info["reactions"] = {"@type": "messageReactions", "reactions": list(reactions),
                             "can_get_added_reactions": True}
    if replies is not None:
        info["reply_info"] = {"@type": "messageReplyInfo", "reply_count": replies,
                              "recent_replier_ids": [user_id(ALICE)]}
    return info


def shared_media():
    """What the group and the channel shared, older than their messages."""
    page = "https://sonalinux.com/book-club"
    club = [
        msg(M(33), CLUB, ALICE, {"@type": "messageDocument",
                                 "document": {"@type": "document", "file_name": "minutes.pdf",
                                              "mime_type": "application/pdf", "document": a_file(510, 250000)},
                                 "caption": text("Notes from the last meeting")}, 5000),
        msg(M(34), CLUB, BOB, {"@type": "messageAudio",
                               "audio": {"@type": "audio", "duration": 185, "title": "Reading Music",
                                         "performer": "The Quiet Band", "file_name": "reading.mp3",
                                         "mime_type": "audio/mpeg", "audio": a_file(511, 3000000)},
                               "caption": text("")}, 4800),
        msg(M(35), CLUB, ALICE, {"@type": "messageVoiceNote", "is_listened": True, "voice_note": voice(512, 42),
                                 "caption": text("")}, 4700),
        # A link with a preview, with a letter before it that is two
        # UTF-16 units, as Telegram counts.
        msg(M(36), CLUB, BOB, plain("\U0001F4D6 Our page: " + page, ("Url", page), link_preview={
            "@type": "linkPreview", "url": page, "display_url": "sonalinux.com/book-club",
            "site_name": "Sona Linux", "title": "Sona Book Club", "description": text(""),
            "type": {"@type": "linkPreviewTypeArticle"}}), 4600),
        msg(M(37), CLUB, ALICE, {"@type": "messagePhoto", "photo": photo(513, 90000),
                                 "caption": text("The cover")}, 4500, is_pinned=True),
        msg(M(38), CLUB, BOB, plain("@sam_tester can you bring chairs?", ("Mention", "@sam_tester")), 4400,
            contains_unread_mention=True),
        msg(M(39), CLUB, ALICE, {"@type": "messageChatChangePhoto", "photo": {
            "@type": "chatPhoto", "id": "77", "added_date": NOW - 4300 * 60,
            "sizes": [{"@type": "photoSize", "type": "c", "width": 640, "height": 640,
                       "photo": a_file(514, 40000)}]}}, 4300),
    ]
    news = [
        msg(M(20) + k, NEWS, NEWS, {"@type": "messageDocument",
                                    "document": {"@type": "document", "file_name": "sona-news-%02d.pdf" % (k + 1),
                                                 "mime_type": "application/pdf",
                                                 "document": a_file(700 + k, 1500000)},
                                    "caption": text("")}, 9000 - k * 100)
        for k in range(25)
    ] + [
        msg(M(46), NEWS, NEWS, {"@type": "messageVideo",
                                "video": {"@type": "video", "duration": 95, "file_name": "tour.mp4",
                                          "mime_type": "video/mp4", "video": a_file(520, 9000000)},
                                "caption": text("A tour of Sona")}, 3000),
        msg(M(47), NEWS, NEWS, {"@type": "messageAnimation", "animation": animation(521, "wave.mp4"),
                                "caption": text("")}, 2900),
        msg(M(48), NEWS, NEWS, {"@type": "messageVideoNote",
                                "video_note": {"@type": "videoNote", "duration": 12, "length": 240,
                                               "video": a_file(522, 800000)}}, 2800),
        msg(M(49), NEWS, NEWS, {"@type": "messagePoll", "poll": poll("9", "Which reader do you use?",
                                                                     ("Linda", "Orca")),
                                "description": text("")}, 2700),
    ]
    return club, news


def poll(number, question, answers, voted=0, several=False, mine=False):
    return {"@type": "poll", "id": number, "question": text(question), "total_voter_count": voted,
            "options": [{"@type": "pollOption", "id": str(n), "text": text(a)} for n, a in enumerate(answers)],
            "is_anonymous": not mine, "can_get_voters": mine, "allows_multiple_answers": several,
            "allows_revoting": True, "option_order": list(range(len(answers))), "type": {"@type": "pollTypeRegular"}}


def bob_messages():
    """One message of many kinds, for what can be done with each."""
    at = 900
    kinds = [
        plain("Look at the Sona page or write to @alice_example, #reading",
              ("TextUrl", "Sona page", {"url": "https://sonalinux.com"}), ("Mention", "@alice_example"),
              ("Hashtag", "#reading")),
        {"@type": "messagePhoto", "photo": photo(530, 80000), "caption": text("Our garden")},
        {"@type": "messageSticker", "sticker": sticker(531, "\U0001F602")},
        {"@type": "messageLocation", "location": {"@type": "location", "latitude": 41.88, "longitude": -87.63}},
        {"@type": "messageContact", "contact": {"@type": "contact", "phone_number": "15555550106",
                                                "first_name": "Dave", "last_name": "Stranger", "user_id": DAVE}},
        {"@type": "messagePoll", "poll": poll("10", "When shall we meet?", ("Friday", "Saturday", "Sunday"), 1,
                                              mine=True), "description": text("")},
        {"@type": "messageChecklist", "list": {
            "@type": "checklist", "title": text("Picnic"), "can_mark_tasks_as_done": True,
            "others_can_mark_tasks_as_done": True, "tasks": [
                {"@type": "checklistTask", "id": 1, "text": text("Bread")},
                {"@type": "checklistTask", "id": 2, "text": text("Cheese"), "completed_by": user_id(BOB),
                 "completion_date": NOW - DAY}]}},
        {"@type": "messageAnimation", "animation": animation(532, "dance.mp4"), "caption": text("")},
        plain("The end is a surprise", ("Spoiler", "a surprise")),
        {"@type": "messageCall", "is_video": False, "duration": 65,
         "discard_reason": {"@type": "callDiscardReasonHungUp"}},
        plain("Guten Tag, wie geht es dir?"),
    ]
    out = [msg(M(780 + n), BOB, BOB, content, at - n) for n, content in enumerate(kinds)]
    # An album: two photos that belong together.
    for n, words in ((1, "The first of two"), (2, "")):
        out.append(msg(M(794 + n), BOB, BOB, {"@type": "messagePhoto", "photo": photo(535 + n, 70000),
                                              "caption": text(words)}, at - 20, media_album_id="4242"))
    # One that did not go out.
    out.append(msg(M(797), BOB, ME, plain("This one did not go out"), at - 25, True, sending_state={
        "@type": "messageSendingStateFailed", "error": {"@type": "error", "code": 429, "message": "Too Many Requests"},
        "can_retry": True}))
    out.append(msg(M(799), BOB, BOB, plain("Muted chat message"), 600))
    return out


def inline_row(*buttons):
    return [{"@type": "inlineKeyboardButton", "text": words, "style": {"@type": "buttonStyleDefault"},
             "type": dict({"@type": "inlineKeyboardButtonType" + kind}, **fields)}
            for words, kind, fields in buttons]


def bot_messages():
    question = msg(M(61), BOT, BOT, plain("What is the capital of France?"), 51, reply_markup={
        "@type": "replyMarkupInlineKeyboard", "rows": [
            inline_row(("Paris", "Callback", {"data": "cGFyaXM="}), ("Rome", "Callback", {"data": "cm9tZQ=="})),
            inline_row(("Read about it", "Url", {"url": "https://sonalinux.com/paris"}),
                       ("Copy the code", "CopyText", {"text": "QUIZ-1"})),
            inline_row(("Log in to the site", "LoginUrl", {"url": "https://quiz.example/login", "id": 7}),
                       ("Quiz a friend", "SwitchInline", {"query": "paris", "target_chat": {
                           "@type": "targetChatCurrent"}}))]})
    keyboard = msg(M(62), BOT, BOT, plain("Choose a level"), 50, reply_markup={
        "@type": "replyMarkupShowKeyboard", "resize_keyboard": True, "is_persistent": True, "is_personal": True,
        "input_field_placeholder": "Pick one", "rows": [
            [{"@type": "keyboardButton", "text": w, "style": {"@type": "buttonStyleDefault"},
              "type": {"@type": "keyboardButtonTypeText"}} for w in ("Easy", "Hard")]]})
    return [msg(M(60), BOT, ME, plain("/start", ("BotCommand", "/start")), 52, True), question, keyboard]


def talk_messages():
    """A long chat: 150 messages, and a post of the channel with two
    comments among them."""
    names = (ALICE, BOB, ALICE)
    out = [msg(M(100 + n), TALK, names[n % 3], plain("Talk number %d" % (n + 1)), 2000 - n * 10)
           for n in range(150)]
    post = out[60]
    post.update({"sender_id": chat_sender(NEWS), "content": plain("Sona News: hello"),
                 "forward_info": {"@type": "messageForwardInfo", "date": NOW - 2000 * 60, "origin": {
                     "@type": "messageOriginChannel", "chat_id": NEWS, "message_id": M(51)}}})
    thread = {"@type": "messageTopicThread", "message_thread_id": post["id"]}
    for n, words in ((70, "Hello from a reader"), (80, "And from another one")):
        out[n].update({"content": plain(words), "topic_id": thread, "reply_to": {
            "@type": "messageReplyToMessage", "chat_id": TALK, "message_id": post["id"]}})
    return out


def users_messages():
    """A group with topics: each message is in one of them."""
    def in_topic(m, topic):
        return dict(m, topic_id={"@type": "messageTopicForum", "forum_topic_id": topic})
    return [
        in_topic(msg(M(400), USERS, ME, {"@type": "messageSupergroupChatCreate", "title": "Sona Users"}, 9000, True),
                 GENERAL),
        in_topic(msg(M(401), USERS, ALICE, plain("Good morning everybody"), 300), GENERAL),
        in_topic(msg(M(405), USERS, ME, {"@type": "messageForumTopicCreated", "name": "Help", "icon": {
            "@type": "forumTopicIcon", "color": 7322096}}, 290, True), HELP),
        in_topic(msg(M(409), USERS, ME, {"@type": "messageForumTopicCreated", "name": "Ideas", "icon": {
            "@type": "forumTopicIcon", "color": 7322096}}, 280, True), IDEAS),
        in_topic(msg(M(410), USERS, BOB, plain("A darker theme, please"), 270), IDEAS),
        in_topic(msg(M(421), USERS, BOB, plain("My sound is gone"), 60), HELP),
        in_topic(msg(M(422), USERS, CAROL, plain("Try the other output"), 50), HELP),
        in_topic(msg(M(423), USERS, BOB, plain("That was it, thank you"), 40), HELP),
    ]


def topics():
    """The topics of Sona Users: {number: forumTopic}."""
    def topic(number, name, closed=False, general=False, **more):
        return dict({"@type": "forumTopic", "info": {
            "@type": "forumTopicInfo", "chat_id": USERS, "forum_topic_id": number, "name": name,
            "icon": {"@type": "forumTopicIcon", "color": 7322096}, "creation_date": NOW - 60 * DAY,
            "creator_id": user_id(ME), "is_general": general, "is_outgoing": True, "is_closed": closed},
            "notification_settings": notify()}, **more)
    return {
        HELP: topic(HELP, "Help", unread_count=3, last_read_inbox_message_id=M(405)),
        IDEAS: topic(IDEAS, "Ideas", closed=True, last_read_inbox_message_id=M(410)),
        GENERAL: topic(GENERAL, "General", general=True, is_pinned=True, last_read_inbox_message_id=M(401)),
    }


def messages():
    club, news = shared_media()
    return {
        ALICE: [
            msg(M(10), ALICE, ALICE, plain("Hi Sam! Are you coming to the book club?"), 300),
            msg(M(11), ALICE, ME, plain("Yes, I will be there."), 290, True),
            msg(M(12), ALICE, ALICE, plain("Great, see you Friday"), 280, edit_date=NOW - 270 * 60,
                interaction_info=interaction(reactions=[reaction("\U0001F44D", 1, True, [ME])])),
            msg(M(13), ALICE, ME, plain("Bring the book!"), 200, True,
                reply_to={"@type": "messageReplyToMessage", "chat_id": ALICE, "message_id": M(12)}),
            msg(M(14), ALICE, ALICE, {"@type": "messageVoiceNote", "is_listened": False, "voice_note": voice(501, 7),
                                      "caption": text("")}, 20),
            msg(M(15), ALICE, ALICE, {"@type": "messageDocument",
                                      "document": {"@type": "document", "file_name": "reading-list.txt",
                                                   "mime_type": "text/plain", "document": a_file(502, 2100)},
                                      "caption": text("The list for next month")}, 10,
                forward_info={"@type": "messageForwardInfo", "date": NOW - 3000,
                              "origin": {"@type": "messageOriginUser", "sender_user_id": BOB}}),
        ],
        BOB: bob_messages(),
        BOT: bot_messages(),
        DAVE: [msg(M(70), DAVE, DAVE, plain("Hello, is this Sam?"), 3000)],
        CLUB: club + [
            msg(M(40), CLUB, ALICE, {"@type": "messageChatAddMembers", "member_user_ids": [ME, BOB]}, 1000),
            msg(M(41), CLUB, BOB, plain("Welcome everyone"), 900),
            msg(M(42), CLUB, BOB, plain("Chapter three for next week"), 30),
        ],
        NEWS: news + [msg(M(51), NEWS, NEWS, plain("Sona News: hello"), 2000, is_channel_post=True,
                          interaction_info=interaction(120, [reaction("\u2764", 3)], replies=2))],
        TALK: talk_messages(),
        USERS: users_messages(),
    }


OWN_STORY = {"can_be_deleted": True, "can_be_edited": True, "can_set_privacy_settings": True,
             "can_toggle_is_posted_to_chat_page": True, "can_get_interactions": True, "can_be_replied": False}


def story(number, chat_id, content, minutes_ago, caption=None, **more):
    return dict({"@type": "story", "id": number, "poster_chat_id": chat_id, "date": int(NOW - minutes_ago * 60),
                 "poster_id": user_id(chat_id) if chat_id > 0 else None, "can_be_forwarded": True,
                 "can_be_replied": chat_id > 0, "privacy_settings": {"@type": "storyPrivacySettingsEveryone"},
                 "content": content, "caption": caption or text("")}, **more)


def story_photo(fid):
    return {"@type": "storyContentPhoto", "photo": photo(fid, 90000)}


def stories():
    """{chat: [story]}, the oldest first. "old": not among the active ones."""
    area = {"@type": "areaPosition", "x_percentage": 50, "y_percentage": 50, "width_percentage": 20,
            "height_percentage": 10}
    page = "https://sonalinux.com/christmas"
    return {
        ALICE: [
            story(n, ALICE, story_photo(900 + n), 40 * 24 * 60 - n * 60, text("Summer, picture %d" % n),
                  is_posted_to_chat_page=True, old=True) for n in range(1, 5)] + [
            story(11, ALICE, story_photo(911), 130, text("Our tree is up"), areas=[
                {"@type": "storyArea", "position": area, "type": {"@type": "storyAreaTypeLink", "url": page}}]),
            story(12, ALICE, {"@type": "storyContentVideo", "video": {
                "@type": "storyVideo", "duration": 15.2, "width": 720, "height": 1280, "video": a_file(912, 900000)}}, 45,
                text("Snow at last, see @bob_example", ("Mention", "@bob_example")),
                privacy_settings={"@type": "storyPrivacySettingsCloseFriends"})],
        NEWS: [story(3, NEWS, story_photo(903), 600, text("Sona 26 is out"), interaction_info={
            "@type": "storyInteractionInfo", "view_count": 58, "reaction_count": 4})],
        ME: [
            story(20, ME, story_photo(920), 3000, text("My old desk"), old=True, **OWN_STORY),
            story(21, ME, story_photo(921), 300, text("My new desk"), interaction_info={
                "@type": "storyInteractionInfo", "view_count": 3, "reaction_count": 1,
                "recent_viewer_user_ids": [ALICE, BOB]}, **OWN_STORY)],
        DAVE: [story(5, DAVE, story_photo(905), 200, text("Buy this"))],
    }


def folders():
    """The chat folders: {number: chatFolder}."""
    def folder(name, chats, **more):
        return dict({"@type": "chatFolder", "name": {"@type": "chatFolderName", "text": text(name)},
                     "included_chat_ids": chats}, **more)
    return {FAMILY: folder("Family", [ALICE, BOB], is_shareable=True),
            CHANNELS: folder("Channels", [], include_channels=True)}


def sticker_set(number, title, name, installed=True, emoji="\U0001F602\U0001F622\U0001F389"):
    return {"@type": "stickerSet", "id": str(number), "title": title, "name": name, "is_installed": installed,
            "sticker_type": {"@type": "stickerTypeRegular"},
            "stickers": [sticker(number * 10 + n, e, number) for n, e in enumerate(emoji)],
            "emojis": [{"@type": "emojis", "emojis": [e]} for e in emoji]}


def sticker_sets():
    return {s["id"]: s for s in (sticker_set(7001, "Happy Cat", "HappyCat"),
                                 sticker_set(7002, "Sad Dog", "SadDog", False, "\U0001F622"))}


def sessions():
    def one(number, model, app, days, **more):
        return dict({"@type": "session", "id": str(number), "application_name": app, "application_version": "1",
                     "device_model": model, "platform": "Linux", "system_version": "7.3", "is_official_application": False,
                     "device_type": {"@type": "sessionDeviceTypeLinux"}, "log_in_date": NOW - 30 * DAY,
                     "last_active_date": NOW - days * DAY, "location": "Testland", "can_accept_calls": True}, **more)
    return [one(1, "Sona", "Sona Telegram", 0, is_current=True), one(2, "Phone", "Telegram Android", 2)]
