# Sona Telegram: links: web addresses open in the browser, and Telegram's
# own (t.me, tg:) open here: a chat, a message, an invitation.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import re

from . import entities, notices, wording

OURS = re.compile(r"^(?:tg:|(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog|[\w-]+\.t\.me)(?:/|$))", re.I)


class Links:
    """What happens when a link is followed (a part of window.Window)."""

    def follow(self, kind, value):
        """kind and value as entities.links() gives them."""
        if kind == "url":
            self.follow_url(value)
        elif kind == "user":
            self.write_to(value)
        elif kind == "mention":
            self.open_username(value)
        elif kind == "hashtag":
            if self.page() == "chat" and self.current_chat:
                self.search_bar.show()
                self.search_entry.set_text(value)
                self.key_find_in_chat()
        elif kind == "command":
            if self.may_write():
                self.send_content({"@type": "inputMessageText", "text": entities.plain(value)})
        elif kind == "email":
            self.open_url("mailto:" + value)
        elif kind == "phone":
            self.open_phone(value)

    def follow_url(self, url):
        if not OURS.match(url or ""):
            self.open_url(entities.as_url(url))
            return
        address = url if url.lower().startswith("tg:") else entities.as_url(url)

        def got(result):
            if result.get("@type") != "error":
                self.open_inside(result, address)
            elif address.lower().startswith("tg:"):
                # Not to another program: that would be this one again.
                self.announce("Telegram does not know this link.")
            else:
                self.open_url(address)
        self.app.client.request({"@type": "getInternalLinkType", "link": address}, got)

    def open_url(self, url):
        notices.test_log("OPEN", url)
        if notices.start(["xdg-open", url]):
            self.announce("Opening %s." % url)
        else:
            self.announce("There is no program to open it.")

    def open_username(self, name, then=None):
        def got(result):
            if result.get("@type") == "error":
                self.announce("There is nobody called @%s on Telegram." % name)
                return
            self.open_chat(result["id"])
            if then:
                then(result["id"])
        self.app.client.request({"@type": "searchPublicChat", "username": name}, got)

    def open_phone(self, number):
        def got(result):
            if result.get("@type") == "error":
                self.copy(number)
                self.announce("Nobody with this number is on Telegram, or they don't show it. The number is copied.")
            else:
                self.write_to(result["id"])
        self.app.client.request({"@type": "searchUserByPhoneNumber", "phone_number": number, "only_local": False}, got)

    def fill_draft(self, formatted):
        """Words that a link brings go into the message box, not out."""
        if wording.text_of(formatted) and not self.composer_text():
            self.fill_box(formatted)

    def open_inside(self, link, address):
        """An InternalLinkType."""
        kind = link.get("@type", "")[len("internalLinkType"):]
        if kind == "PublicChat":
            self.open_username(link.get("chat_username", ""),
                               lambda c: self.fill_draft(entities.plain(link.get("draft_text", ""))))
        elif kind == "UserPhoneNumber":
            self.open_phone(link.get("phone_number", ""))
        elif kind == "Message":
            self.ask({"@type": "getMessageLinkInfo", "url": link.get("url", address)}, self.open_message_link)
        elif kind == "ChatInvite":
            self.ask({"@type": "checkChatInviteLink", "invite_link": link.get("invite_link", "")},
                     lambda info: self.invited(info, link.get("invite_link", "")))
        elif kind == "ChatFolderInvite":
            self.ask({"@type": "checkChatFolderInviteLink", "invite_link": link.get("invite_link", "")},
                     lambda info: self.folder_invited(info, link.get("invite_link", "")))
        elif kind == "BotStart":
            def start(chat_id):
                # Only bots that you have used start by themselves: what the
                # link says goes to them at once.
                if link.get("autostart") or self.question(
                        "Start %s?" % self.model.chat(chat_id), "The bot then gets what the link says, and may write "
                        "to you.", (("_Start", 1),)):
                    self.ask({"@type": "sendBotStartMessage", "bot_user_id": self.model.user_of(chat_id),
                              "chat_id": chat_id, "parameter": link.get("start_parameter", "")})
            self.open_username(link.get("bot_username", ""), start)
        elif kind == "UserToken":
            self.ask({"@type": "searchUserByToken", "token": link.get("token", "")},
                     lambda user: self.write_to(user["id"]))
        elif kind == "MessageDraft":
            def fill(chats, *_):
                self.open_chat(chats[0])
                self.fill_draft(link.get("text"))
            self.where_to("Send to", "_Choose", fill)
        elif kind == "StickerSet":
            self.ask({"@type": "searchStickerSet", "name": link.get("sticker_set_name", ""), "ignore_cache": False},
                     lambda s: self.sticker_set_of({"content": {"sticker": {"set_id": s["id"]}}}))
        elif kind == "Story":
            self.ask({"@type": "searchPublicChat", "username": link.get("story_poster_username", "")},
                     lambda chat: self.open_story(chat["id"], link.get("story_id")))
        elif kind == "VideoChat":
            self.open_username(link.get("chat_username", ""),
                               lambda c: self.go_voice(c, link.get("invite_hash", "")))
        elif kind == "SavedMessages":
            self.key_saved_messages()
        elif kind == "ContactsPage":
            self.open_contacts()
        elif kind == "Settings":
            self.key_settings()
        elif kind in ("NewGroupChat", "NewPrivateChat", "NewChannelChat"):
            self.key_new_chat()
        elif kind == "ChatBoost" or kind == "InstantView":
            self.open_url(link.get("fallback_url") or link.get("url") or address)
        elif kind == "Proxy":
            self.add_proxy(link.get("proxy") or {})
        else:
            self.announce("This link needs one of Telegram's own programs.")

    def open_message_link(self, info):
        if not info.get("chat_id"):
            self.announce("You can't see that chat. Join it first.")
            return
        message = info.get("message") or {}
        self.open_chat(info["chat_id"], target=message.get("id", 0), topic=info.get("topic_id"))

    def invited(self, info, link):
        """An invitation to a group or channel: what it is, then the
        question."""
        if info.get("chat_id") and info["chat_id"] in self.model.chats and \
                self.model.can_write(info["chat_id"]) != "join":
            self.open_chat(info["chat_id"])
            return
        channel = (info.get("type") or {}).get("@type") == "inviteLinkChatTypeChannel"
        kind = "channel" if channel else "group"
        about = [wording.plural(info.get("member_count", 0), "subscriber" if channel else "member")]
        if info.get("description"):
            about.append(info["description"])
        if info.get("creates_join_request"):
            about.append("Its admins decide who comes in")
        if self.question("Join the %s %s?" % (kind, info.get("title", "")), wording.sentences(about) + ".",
                         (("_Join", 1),)):
            self.ask({"@type": "joinChatByInviteLink", "invite_link": link},
                     lambda result: self.joined(result, info.get("chat_id", 0), info.get("title", "")))

    def folder_invited(self, info, link):
        missing = info.get("missing_chat_ids") or []
        name = wording.text_of(((info.get("chat_folder_info") or {}).get("name") or {}).get("text"))
        if not missing:
            self.announce("You have all chats of the folder %s." % name)
            return
        got = self.choose("Add the folder " + name, [(i, self.model.chat(i)) for i in missing], "_Add", many=True,
                          chosen=missing, name="Chats to join")
        if got:
            self.ask({"@type": "addChatFolderByInviteLink", "invite_link": link, "chat_ids": got}, done="Folder added.")
