# Sona Telegram: the settings, as in Unigram: their list on the left
# side, and each a page on the right: your profile, reading, notifications,
# privacy, storage, folders, devices.
#
# What Telegram keeps (privacy, folders, your name) counts on all your
# devices; what is only for this computer says so.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import datetime
import os
import re

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from . import autostart, config, entities, keys, languages, notices, quiet, wording  # noqa: E402
from .model import MAIN, list_of  # noqa: E402
from .pages import PageList  # noqa: E402
from .playing import SPEEDS  # noqa: E402
from .widgets import TextRow, scrolled  # noqa: E402

PAGES = [
    ("profile", "My profile"), ("accounts", "Accounts"), ("reading", "Reading and playing"),
    ("notifications", "Notifications and sounds"), ("calls", "Calls"),
    ("privacy", "Privacy and security"), ("data", "Data and storage"), ("folders", "Chat folders"),
    ("devices", "Devices"), ("stickers", "Stickers"), ("keys", "Keys"), ("about", "About Sona Telegram"),
    ("logout", "Log out"),
]
SCOPES = [("private", "Private chats", "notificationSettingsScopePrivateChats"),
          ("group", "Groups", "notificationSettingsScopeGroupChats"),
          ("channel", "Channels", "notificationSettingsScopeChannelChats")]
# (Telegram's name of the setting, the question, its exceptions make sense)
PRIVACY = [
    ("ShowPhoneNumber", "Who sees my phone number"),
    ("AllowFindingByPhoneNumber", "Who finds me by my phone number"),
    ("ShowStatus", "Who sees when I was last online"),
    ("ShowProfilePhoto", "Who sees my photo"),
    ("ShowBio", "Who sees what is about me"),
    ("ShowBirthdate", "Who sees my birthday"),
    ("ShowLinkInForwardedMessages", "Who can go to me from forwarded messages"),
    ("AllowChatInvites", "Who can add me to groups"),
    ("AllowPrivateVoiceAndVideoNoteMessages", "Who can send me voice messages"),
    ("AllowCalls", "Who can call me"),
    ("AllowPeerToPeerCalls", "Direct connection in calls with"),
]
EVERYBODY, CONTACTS, NOBODY = "everybody", "contacts", "nobody"
WHO = [(EVERYBODY, "Everybody"), (CONTACTS, "My contacts"), (NOBODY, "Nobody")]
DAY = 86400
NO_LIMIT = 2 ** 31 - 1
KEEP_FILES = [(3 * DAY, "3 days"), (7 * DAY, "1 week"), (30 * DAY, "1 month"), (0, "Always")]
AWAY = [(30, "1 month"), (90, "3 months"), (180, "6 months"), (365, "1 year"), (548, "18 months"), (720, "2 years")]
SESSION_DAYS = [(7, "1 week"), (30, "1 month"), (90, "3 months"), (180, "6 months"), (365, "1 year")]
LOCK_AFTER = [(0, "Never"), (1, "1 minute"), (5, "5 minutes"), (60, "1 hour"), (300, "5 hours")]


def rules_words(rules):
    """What Telegram's privacy rules say: (who, [always], [never])."""
    who, always, never = NOBODY, [], []
    for r in reversed((rules or {}).get("rules") or []):
        kind = r.get("@type", "")[len("userPrivacySettingRule"):]
        if kind == "AllowAll":
            who = EVERYBODY
        elif kind == "AllowContacts":
            who = CONTACTS
        elif kind == "RestrictAll":
            who = NOBODY
        elif kind == "AllowUsers":
            always += r.get("user_ids") or []
        elif kind == "RestrictUsers":
            never += r.get("user_ids") or []
    return who, always, never


def rules_of(who, always, never, old=None):
    """The rules for that. The ones Sona Telegram has no words for (whole
    groups, bots, Premium) stay as they were. So does "not my contacts",
    as long as it is about everybody."""
    kinds = ["AllowBots", "AllowPremiumUsers", "AllowChatMembers", "RestrictBots", "RestrictChatMembers"]
    if who == EVERYBODY:
        kinds.append("RestrictContacts")
    keep = [r for r in (old or {}).get("rules") or []
            if r.get("@type", "")[len("userPrivacySettingRule"):] in kinds]
    rules = []
    if always:
        rules.append({"@type": "userPrivacySettingRuleAllowUsers", "user_ids": always})
    if never:
        rules.append({"@type": "userPrivacySettingRuleRestrictUsers", "user_ids": never})
    rules += keep
    rules.append({"@type": "userPrivacySettingRule" + {
        EVERYBODY: "AllowAll", CONTACTS: "AllowContacts", NOBODY: "RestrictAll"}[who]})
    return {"@type": "userPrivacySettingRules", "rules": rules}


def session_words(s):
    """A device that is logged in."""
    parts = [s.get("device_model") or "A device", " ".join(x for x in (
        s.get("application_name"), s.get("application_version")) if x)]
    if s.get("is_current"):
        parts.insert(0, "This computer")
    else:
        parts.append("last used " + wording.time_words(s.get("last_active_date")))
    parts += [s.get("location", ""), "logged in " + wording.time_words(s.get("log_in_date"))]
    if s.get("is_unconfirmed"):
        parts.insert(0, "New, not confirmed")
    return ", ".join(p for p in parts if p)


def proxy_words(added):
    p = added.get("proxy") or {}
    kind = (p.get("type") or {}).get("@type", "")[len("proxyType"):]
    return ", ".join(x for x in (
        "%s:%s" % (p.get("server", ""), p.get("port", 0)),
        {"Socks5": "SOCKS5", "Http": "HTTP", "Mtproto": "MTProto"}.get(kind, kind),
        "in use" if added.get("is_enabled") else "") if x)


class SettingsPages:
    """The settings (a part of window.Window)."""

    def settings_list_page(self):
        self.settings_list = Gtk.ListBox()
        self.settings_list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.settings_list.get_accessible().set_name("Settings")
        for key, words in PAGES:
            self.settings_list.add(TextRow(key, words))
        self.settings_list.connect("row-activated", lambda _l, r: self.open_settings(r.key))
        return scrolled(self.settings_list)

    def open_settings(self, name):
        """One page of the settings."""
        self.settings_row(name)
        {"profile": self.profile_settings, "accounts": self.accounts_settings, "reading": self.reading_settings,
         "notifications": self.notification_settings, "calls": self.call_settings, "privacy": self.privacy_settings,
         "data": self.data_settings, "folders": self.folder_settings, "devices": self.device_settings,
         "stickers": self.sticker_settings, "keys": self.key_help, "about": self.about,
         "logout": self.log_out}[name]()

    def settings_row(self, name):
        """The page's row in the list, so that Escape comes back to it."""
        for row in self.settings_list.get_children():
            if row.key == name:
                self.settings_list.select_row(row)

    def key_open_settings_page(self):
        row = self.settings_list.get_selected_row()
        if row is not None:
            self.open_settings(row.key)

    # ----- my profile -----
    def profile_settings(self):
        me = self.model.me

        def show(full):
            def fill(box):
                u = self.model.users.get(me) or {}
                names = (u.get("usernames") or {}).get("editable_username") or ""
                born = full.get("birthdate") or {}
                phone = wording.phone_words(u.get("phone_number"), self.app.client.execute)
                about = wording.text_of(full.get("bio"))
                self.add_button(box, "Name: %s..." % self.model.my_name(), lambda: self.my_name(u))
                self.add_button(box, "Username: %s..." % ("@" + names if names else "none"),
                                lambda: self.my_username(names), "People find you by it.")
                self.add_button(box, "About me: %s..." % (wording.shorten(about) or "nothing"),
                                lambda: self.my_bio(full, about))
                self.add_button(box, "Birthday: %s..." % (self.birthday_words(born) or "not told"),
                                lambda: self.my_birthday(full, born))
                self.add_button(box, "Photo...", self.my_photo)
                self.add_button(box, "Phone number: %s..." % (phone or "none"), self.my_number,
                                "Moves your account to another number.")
                if names:
                    self.add_button(box, "Copy my link", lambda: self.copied("https://t.me/" + names))
                self.add_button(box, "Send my contact to somebody...", self.share_me)
                self.my_story_buttons(box)
            self.open_page("My profile", fill)
        self.ask({"@type": "getUserFullInfo", "user_id": me}, show)

    def copied(self, link):
        self.copy(link)
        self.announce("Link copied: " + link)

    @staticmethod
    def birthday_words(born):
        if not born.get("day") or not born.get("month"):
            return ""
        day = datetime.date(born.get("year") or 2000, born["month"], born["day"])
        return "%s %d%s" % (day.strftime("%B"), day.day, ", %d" % day.year if born.get("year") else "")

    def profile_again(self, *_):
        """After a change: the page, made again with what it is now."""
        if self.page() == "page" and self.pages and self.pages[-1][0] == "My profile":
            self.profile_settings()

    def my_name(self, u):
        got = self.form("My name", [("text", "first", "First name", u.get("first_name", "")),
                                    ("text", "last", "Last name", u.get("last_name", ""))],
                        check=lambda v: "" if v["first"].strip() else "Type a first name.")
        if got:
            self.ask({"@type": "setName", "first_name": got["first"].strip(), "last_name": got["last"].strip()},
                     self.profile_again, done="Saved.")

    def my_username(self, now):
        def check(values):
            name = values["name"].strip().lstrip("@")
            return "" if not name or re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,31}", name) else \
                "A username has at least 5 letters, digits and underscores, and starts with a letter."
        got = self.form("My username", [("text", "name", "Username", now)], check=check,
                        about="People can find you by it, and write to you without your number. Empty: none.")
        if got is not None:
            self.ask({"@type": "setUsername", "username": got["name"].strip().lstrip("@")}, self.profile_again,
                     done="Saved.")

    def my_bio(self, full, now):
        limit = int(self.model.options.get("bio_length_max") or 70)
        got = self.form("About me", [("text", "bio", "A few words about you", now)],
                        check=lambda v: wording.too_long("This text", v["bio"], limit))
        if got is not None:
            full["bio"] = entities.plain(got["bio"].strip())
            self.ask({"@type": "setBio", "bio": got["bio"].strip()}, self.profile_again, done="Saved.")

    def my_birthday(self, full, now):
        def born(values):
            text = values["day"].strip()
            if not text:
                return {}
            day = wording.parse_day(text)
            if day is None:
                return None
            with_year = len(re.findall(r"\d+", text)) == (2 if re.search(r"[A-Za-z]{3}", text) else 3)
            return {"@type": "birthdate", "day": day.day, "month": day.month, "year": day.year if with_year else 0}
        got = self.form("My birthday", [("text", "day", "Birthday", self.birthday_words(now),
                                         "Like December 24, or 12/24/1990")],
                        about="You can leave the year out. Empty: nobody is told.",
                        check=lambda v: "Type a day, like December 24, or 12/24/1990." if born(v) is None else "")
        if got is not None:
            full["birthdate"] = born(got)
            self.ask({"@type": "setBirthdate", "birthdate": born(got) or None}, self.profile_again, done="Saved.")

    def my_photo(self):
        has = (self.model.users.get(self.model.me) or {}).get("profile_photo") or {}
        answer = self.question("Your photo", buttons=(("_Another photo", 1), ("_Take it away", 2))) if has else 1
        if answer == 1:
            photo = self.new_photo("Choose a photo of you")
            if photo:
                self.ask({"@type": "setProfilePhoto", "photo": photo, "is_public": False},
                         done="The photo is changed.")
        elif answer == 2:
            self.ask({"@type": "deleteProfilePhoto", "profile_photo_id": has.get("id", "0")},
                     done="The photo is gone.")

    def share_me(self):
        self.where_to("Send my contact to", "_Send", lambda chats, *_: self.send_content(
            self.contact_of(self.model.me), done="Your number was sent.", chat_id=chats[0]))

    def my_number(self):
        """Moves the account to another number, with a code to the new
        one."""
        got = self.form("Another phone number", [
            ("text", "phone", "New phone number", "", "With its country code, like +1 555 123 4567")], "_Send the code",
            about="Your chats, contacts and groups come with you. Telegram sends a code to the new number.",
            check=lambda v: "" if any(c.isdigit() for c in v["phone"]) else "Type the phone number.")
        if got is None:
            return

        def sent(info):
            code = self.ask_text("Another phone number", "Code", ok="_Save",
                                 about=wording.code_type_words(info, self.app.client.execute))
            if code and code.strip():
                self.ask({"@type": "checkPhoneNumberCode", "code": code.strip()}, self.profile_again,
                         done="Your account has the new number.")
        self.ask({"@type": "sendPhoneNumberCode", "phone_number": got["phone"].strip(),
                  "type": {"@type": "phoneNumberCodeTypeChange"}}, sent)

    # ----- reading and playing: only for this computer -----
    def reading_settings(self):
        s = self.app.settings

        def set_to(key, redraw=False):
            def change(value):
                s[key] = value
                if redraw:
                    self.refresh_all()
            return change

        def fill(box):
            self.add_words(box, "These are only for this computer.")
            self.add_check(box, "Read new messages of the open chat", s["read_open"], set_to("read_open"),
                           "While its window is in front. Shortcut: %s." % keys.shortcut("auto_read"))
            self.add_choice(box, "Say who sent each message", config.SENDER_CHOICES, s["senders"],
                            set_to("senders", True))
            self.add_choice(box, "Speed of voice messages",
                            [(str(x), self.speed_words(x).capitalize()) for x in SPEEDS],
                            str(s["speed"]), lambda k: set_to("speed")(float(k)))
            now = languages.code_of(s["translate_to"] or config.language())
            self.add_button(box, "Translate to: %s..." % languages.name_of(now), self.choose_language,
                            "The language that Translate in a message's menu gives.")
        self.open_page("Reading and playing", fill)

    def choose_language(self):
        now = languages.code_of(self.app.settings["translate_to"] or config.language())
        items = sorted(languages.NAMES.items(), key=lambda x: (x[0] != now, x[1]))
        got = self.choose("Translate to", items, "_Choose", name="Languages")
        if got:
            self.app.settings["translate_to"] = got[0]
            self.redraw_page("Reading and playing")

    # ----- notifications -----
    def add_quiet(self, box):
        """Why nothing is heard, first of all."""
        if quiet.quiet():
            self.add_text(box, "Do not disturb is on", "Your computer is told not to disturb you. Until that is "
                          "switched off, no message is said here, and calls do not ring.", 60)

    def notification_settings(self):
        s = self.app.settings

        def startup(on):
            try:
                autostart.switch(on)
            except OSError as e:
                self.announce("That could not be saved: %s." % (e.strerror or e))
                return False
            self.announce("Sona Telegram starts when you log in." if on
                          else "Sona Telegram does not start when you log in any more.")

        def scope(key, kind, on, **fields):
            old = dict(self.model.scopes.get(key) or {})
            old.update(fields, **{"@type": "scopeNotificationSettings"})
            self.ask({"@type": "setScopeNotificationSettings", "scope": {"@type": kind},
                      "notification_settings": old}, done="On." if on else "Off.")

        def fill(box):
            self.add_quiet(box)
            self.add_choice(box, "Say new messages", config.SPEAK_CHOICES, s["speak"],
                            lambda k: s.__setitem__("speak", k))
            self.add_check(box, "A sound for new messages", s["sound"], lambda on: s.__setitem__("sound", on))
            fixed = autostart.fixed()
            w = self.add_check(box, "Start when you log in", autostart.is_on(), startup,
                               "Your own system settings decide this, so it can't be switched here." if fixed else
                               "Then you hear new messages with the window closed. It starts without a window.")
            w.set_sensitive(not fixed)
            self.add_words(box, "These count on all your devices. A chat that is muted stays quiet.")
            for key, words, kind in SCOPES:
                self.add_check(box, "Messages in " + words.lower(), not self.model.scope_mute.get(key),
                               lambda on, k=key, t=kind: scope(k, t, on, mute_for=0 if on else 366 * DAY),
                               "Chats that you muted or unmuted yourself keep that.")
            for words, field in (("Messages that mention me, also in muted groups", "disable_mention_notifications"),
                                 ("Pinned messages, also in muted groups",
                                  "disable_pinned_message_notifications")):
                self.add_check(box, words, not (self.model.scopes.get("group") or {}).get(field),
                               lambda on, f=field: scope("group", SCOPES[1][2], on, **{f: not on}))
            stories = self.model.scopes.get("private") or {}
            self.add_check(box, "New stories of people",
                           not stories.get("use_default_mute_stories", True) and not stories.get("mute_stories"),
                           lambda on: scope("private", SCOPES[0][2], on, use_default_mute_stories=False,
                                            mute_stories=not on),
                           "For one person: in the menu of their stories.")
            self.add_check(box, "When somebody from my contacts comes to Telegram",
                           not self.model.options.get("disable_contact_registered_notifications"),
                           lambda on: self.set_option("disable_contact_registered_notifications", not on))
            self.add_button(box, "Forget all that is muted...", self.reset_notifications,
                            "All chats are as if you had never muted or unmuted any.")
        self.open_page("Notifications and sounds", fill)

    def set_option(self, name, value):
        kind = "optionValueBoolean" if isinstance(value, bool) else "optionValueInteger"
        self.model.options[name] = value
        self.ask({"@type": "setOption", "name": name, "value": {
            "@type": kind, "value": value if isinstance(value, bool) else str(value)}})

    def reset_notifications(self):
        if self.question("Forget all that is muted?", "Messages are said from every chat again.",
                         (("_Forget it", 1),)):
            self.ask({"@type": "resetAllNotificationSettings"}, done="Done.")

    # ----- privacy and security -----
    def privacy_settings(self):
        """First every rule is asked for, so that its button says it."""
        got = {}

        def came(name, result):
            got[name] = result
            if len(got) == len(PRIVACY) + 1:
                self.show_privacy(got)
        for name, _words in PRIVACY:
            self.app.client.request({"@type": "getUserPrivacySettingRules", "setting": {
                "@type": "userPrivacySetting" + name}}, lambda r, n=name: came(n, r))
        self.app.client.request({"@type": "getAccountTtl"}, lambda r: came("ttl", r))

    @staticmethod
    def rule_words(question, rules):
        who, always, never = rules_words(rules)
        more = ", ".join(x for x in ("always %d" % len(always) if always else "",
                                     "never %d" % len(never) if never else "") if x)
        return "%s: %s%s..." % (question, dict(WHO)[who].lower(), " (%s)" % more if more else "")

    def show_privacy(self, got):
        def fill(box):
            for name, question in PRIVACY:
                if got[name].get("@type") == "error":
                    continue
                self.add_button(box, self.rule_words(question, got[name]),
                                lambda n=name, q=question: self.privacy_rule(n, q, got))
            self.add_button(box, "Blocked people", self.blocked_people)
            self.add_button(box, "Two-step password", self.two_step, "A password besides the code, for logging in.")
            self.add_button(box, "Passcode of this window", self.passcode_page,
                            "Asks for a passcode before it shows your chats.")
            self.add_button(box, "Websites you are logged in to with Telegram", self.websites)
            self.add_button(box, "New chats delete their messages...", self.default_delete)
            if got["ttl"].get("days"):
                days = got["ttl"]["days"]
                near = min(AWAY, key=lambda x: abs(x[0] - days))[0]
                self.add_choice(box, "Delete my account when I am away for", [(str(d), w) for d, w in AWAY], str(near),
                                lambda k: self.ask({"@type": "setAccountTtl", "ttl": {
                                    "@type": "accountTtl", "days": int(k)}}, done="Saved."))
            self.add_button(box, "Delete all drafts...", self.delete_drafts)
        self.open_page("Privacy and security", fill)

    def privacy_rule(self, name, question, got):
        """One rule: who, and who always or never."""
        def fill(box):
            who, always, never = rules_words(got[name])

            def save(who, always, never):
                rules = rules_of(who, always, never, got[name])

                def saved(_ok):
                    got[name] = rules
                    self.redraw_page(question)
                self.ask({"@type": "setUserPrivacySettingRules", "setting": {
                    "@type": "userPrivacySetting" + name}, "rules": rules}, saved, done="Saved.")

            def people(title, now, put):
                def show(ids):
                    # (Those chosen stand first, to be found in many.)
                    chosen = self.choose(title, self.user_items(now) + self.user_items(ids), "_Save", many=True,
                                         chosen=now, name="People", none=True)
                    if chosen is not None:
                        put(chosen)
                self.with_contacts(show)
            if name == "AllowPeerToPeerCalls":
                self.add_words(box, "Then the sound goes straight from one computer to the other, which can be "
                               "better. The other side can find out your internet address by it, and so roughly "
                               "where you are. Otherwise it goes through Telegram.")
            choices = WHO[:2] if name == "AllowFindingByPhoneNumber" else WHO
            self.add_choice(box, question, choices, who, lambda k: save(k, always, never))
            if name == "AllowFindingByPhoneNumber":
                return
            if who != EVERYBODY:
                self.add_button(box, "Always allow: %s..." % (wording.user_list(always, self.model) or "nobody chosen"),
                                lambda: people("Always allow", always, lambda ids: save(
                                    who, ids, [i for i in never if i not in ids])))
            if who != NOBODY:
                self.add_button(box, "Never allow: %s..." % (wording.user_list(never, self.model) or "nobody chosen"),
                                lambda: people("Never allow", never, lambda ids: save(
                                    who, [i for i in always if i not in ids], ids)))
        self.open_page(question, fill)

    def blocked_people(self):
        def show(result):
            senders = result.get("senders") or []
            items = [((s.get("@type"), s.get("user_id") or s.get("chat_id")), self.sender_name(s)) for s in senders]
            lists = []

            def unblock(key):
                kind, number = key
                self.ask({"@type": "setMessageSenderBlockList", "block_list": None, "sender_id": {
                    "@type": kind, "user_id" if kind == "messageSenderUser" else "chat_id": number}},
                    lambda _r: lists[0].take(key), done="Unblocked.")

            def block():
                chats = self.choose_chats("Block", "_Block", many=False, only=lambda c: (
                    self.model.is_private(c) and self.model.user_of(c) != self.model.me))
                if chats:
                    self.block(chats[0], asked=True)
                    lists[0].put(("messageSenderUser", self.model.user_of(chats[0])), self.model.chat(chats[0]))

            def fill(box):
                lists[:] = [PageList(self, "Blocked people", items, open_row=unblock,
                                     buttons=(("Unblock", unblock, "Enter"),), empty="Nobody is blocked.")]
                box.pack_start(lists[0], True, True, 0)
                self.add_button(box, "Block somebody...", block)
            self.open_page("Blocked people", fill)
        self.ask({"@type": "getBlockedMessageSenders", "block_list": {"@type": "blockListMain"}, "offset": 0,
                  "limit": 100}, show)

    def default_delete(self):
        from .people import DELETE_AFTER

        def show(result):
            now = result.get("time", 0)
            choices = list(DELETE_AFTER) if now in dict(DELETE_AFTER) else \
                list(DELETE_AFTER) + [(now, "After " + wording.span_words(now))]
            got = self.form("New chats", [("choice", "time", "Delete their messages", str(now),
                                           [(str(s), w) for s, w in choices])],
                            about="For both of you, in private chats that you start from now on.")
            if got is not None:
                self.ask({"@type": "setDefaultMessageAutoDeleteTime", "message_auto_delete_time": {
                    "@type": "messageAutoDeleteTime", "time": int(got["time"])}}, done="Saved.")
        self.ask({"@type": "getDefaultMessageAutoDeleteTime"}, show)

    def delete_drafts(self):
        if self.question("Delete all drafts?", "What you wrote and did not send goes, on all your devices.",
                         (("_Delete them", 1),)):
            self.ask({"@type": "clearAllDraftMessages", "exclude_secret_chats": False}, done="Deleted.")

    def websites(self):
        def show(result):
            lists = []

            def leave(number):
                self.ask({"@type": "disconnectWebsite", "website_id": number}, lambda _r: lists[0].take(number),
                         done="Logged out there.")

            def fill(box):
                lists[:] = [PageList(self, "Websites", [(w["id"], ", ".join(x for x in (
                    w.get("domain_name"), w.get("browser"), w.get("location"),
                    "last used " + wording.time_words(w.get("last_active_date"))) if x))
                    for w in result.get("websites") or []], open_row=leave,
                    buttons=(("Log out there", leave, "Enter"),),
                    empty="You are not logged in to any website with Telegram.")]
                box.pack_start(lists[0], True, True, 0)
                if len(result.get("websites") or []) > 1:
                    self.add_button(box, "Log out of all of them", lambda: self.ask(
                        {"@type": "disconnectAllWebsites"}, lambda _r: self.page_back(), done="Logged out."))
            self.open_page("Websites", fill)
        self.ask({"@type": "getConnectedWebsites"}, show)

    # ----- the two-step password -----
    def two_step(self):
        self.ask({"@type": "getPasswordState"}, self.show_password)

    def show_password(self, state):
        """The page, when Telegram said how it is with the password."""
        waiting = state.get("recovery_email_address_code_info")

        def fill(box):
            if state.get("has_password"):
                self.add_words(box, "Your account has a two-step password. Telegram asks for it after the code when "
                               "you log in somewhere.")
                self.add_button(box, "Change the password...", lambda: self.set_password(True))
                self.add_button(box, "Recovery email..." if state.get("has_recovery_email_address")
                                else "Add a recovery email...", self.set_recovery,
                                "Telegram sends a code there when you forget the password.")
                self.add_button(box, "Switch it off...", self.drop_password)
            else:
                self.add_words(box, "Your account has no two-step password%s. With one, nobody can log in as you with "
                               "a code alone." % (" yet" if waiting else ""))
                if not waiting:
                    self.add_button(box, "Set a password...", lambda: self.set_password(False))
            if waiting:
                self.add_words(box, self.waits_for_code(state))
                self.add_button(box, "Type the code from the email...", lambda: self.recovery_code(state))
                self.add_button(box, "Send the email again", lambda: self.ask(
                    {"@type": "resendRecoveryEmailAddressCode"}, self.show_password, done="Sent."))
                self.add_button(box, "Forget this email" if state.get("has_password") else "Forget this password",
                                lambda: self.ask({"@type": "cancelRecoveryEmailAddressVerification"},
                                                 self.show_password, done="Forgotten."))
        self.open_page("Two-step password", fill)

    def waits_for_code(self, state):
        return "Telegram sent a code to %s. Your new %s when you have typed it here." % (
            (state.get("recovery_email_address_code_info") or {}).get("email_address_pattern") or "your email",
            "recovery email counts" if state.get("has_password") else "password counts")

    def password_saved(self, state):
        """With a new recovery email nothing counts yet: first its code."""
        self.show_password(state)
        if state.get("recovery_email_address_code_info"):
            self.recovery_code(state)
        else:
            self.announce("Saved.")

    def set_password(self, has):
        def check(values):
            if not values["new"]:
                return "Type a new password."
            return "" if values["new"] == values["again"] else "The two passwords are not the same."
        fields = [("password", "old", "The password now", "")] if has else []
        fields += [("password", "new", "New password", ""), ("password", "again", "New password again", ""),
                   ("text", "hint", "A hint for you", "", "Shown to who is asked for the password")]
        if not has:
            fields.append(("text", "email", "Recovery email", "", "Telegram sends a code there when you forget it"))
        got = self.form("Two-step password", fields, check=check)
        if got is None:
            return
        email = got.get("email", "").strip()
        if not has and not email and not self.question(
                "Go on without a recovery email?", "When you forget the password, you can lose your account.",
                (("_Go on", 1),)):
            return
        self.ask({"@type": "setPassword", "old_password": got.get("old", ""), "new_password": got["new"],
                  "new_hint": got["hint"].strip(), "set_recovery_email_address": bool(email),
                  "new_recovery_email_address": email}, self.password_saved)

    def drop_password(self):
        got = self.form("Switch the two-step password off", [("password", "old", "The password now", "")],
                        "_Switch it off")
        if got:
            self.ask({"@type": "setPassword", "old_password": got["old"], "new_password": "", "new_hint": "",
                      "set_recovery_email_address": False, "new_recovery_email_address": ""}, self.password_saved)

    def set_recovery(self):
        got = self.form("Recovery email", [("password", "old", "The password now", ""),
                                           ("text", "email", "Email address", "")],
                        check=lambda v: "" if "@" in v["email"] else "Type an email address.")
        if got:
            self.ask({"@type": "setRecoveryEmailAddress", "password": got["old"],
                      "new_recovery_email_address": got["email"].strip()}, self.password_saved)

    def recovery_code(self, state):
        got = self.form("Recovery email", [("text", "code", "Code", "")], about=self.waits_for_code(state),
                        check=lambda v: "" if v["code"].strip() else "Type the code from the email.")
        if got:
            self.ask({"@type": "checkRecoveryEmailAddressCode", "code": got["code"].strip()}, self.password_saved)
        else:
            self.announce("It does not count yet. " + self.waits_for_code(state))

    # ----- the passcode of this window -----
    def passcode_page(self):
        s = self.app.settings

        def fill(box):
            if s["passcode"]:
                self.add_words(box, "Sona Telegram asks for your passcode when it starts, and after you lock it. "
                               "While it is locked, new messages are not read out, only that there are some.")
                self.add_choice(box, "Lock by itself when I am away for", [(str(n), w) for n, w in LOCK_AFTER],
                                str(s["lock_after"]), lambda k: s.__setitem__("lock_after", int(k)))
                self.add_button(box, "Lock now", self.key_lock, shortcut=keys.shortcut("lock"))
                self.add_button(box, "Change the passcode...", self.set_passcode)
                self.add_button(box, "Switch it off...", self.drop_passcode)
            else:
                self.add_words(box, "With a passcode, nobody else at this computer can read your chats in this "
                               "window. It is only for this computer.")
                self.add_button(box, "Set a passcode...", self.set_passcode)
        if self.page() == "page" and self.pages and self.pages[-1][0] == "Passcode":
            self.redraw_page()
        else:
            self.open_page("Passcode", fill)

    def right_passcode(self, title):
        """Asks for the passcode that is set; whether it was right."""
        kept = self.app.settings["passcode"]
        return self.form(title, [("password", "now", "The passcode now", "")], "_OK", check=lambda v: (
            "" if config.passcode_right(v["now"], kept) else "That is not the passcode.")) is not None

    def set_passcode(self):
        if self.app.settings["passcode"] and not self.right_passcode("Change the passcode"):
            return

        def check(values):
            if len(values["new"]) < 4:
                return "Type at least 4 letters or digits."
            return "" if values["new"] == values["again"] else "The two are not the same."
        got = self.form("Passcode", [("password", "new", "New passcode", ""),
                                     ("password", "again", "New passcode again", "")], check=check,
                        about="Any letters and digits, at least 4. If you forget it, you have to log out and in again.")
        if got:
            self.app.settings["passcode"] = config.passcode_hash(got["new"])
            self.lock_button.show()
            self.announce("Saved. %s locks." % keys.shortcut("lock"))
            self.passcode_page()

    def drop_passcode(self):
        if self.right_passcode("Switch the passcode off"):
            self.app.settings["passcode"] = ""
            self.lock_button.hide()
            self.announce("The passcode is off.")
            self.passcode_page()

    # ----- data and storage -----
    def data_settings(self):
        def show(result):
            count = result.get("file_count", 0)

            def fill(box):
                self.add_words(box, "On this computer: %s in %s, and %s for your chats and messages." % (
                    wording.size_words(result.get("files_size", 0)) or "nothing", wording.plural(count, "file"),
                    wording.size_words(result.get("database_size", 0)) or "nothing"))
                self.add_button(box, "Delete the files...", self.clear_files,
                                "They stay on Telegram, and come again when you open them.")
                keep = int(self.model.options.get("storage_max_time_from_last_access") or 0) \
                    if self.model.options.get("use_storage_optimizer") else 0
                choices = [(str(s), w) for s, w in KEEP_FILES]
                if str(keep) not in dict(choices):
                    choices.insert(0, (str(keep), wording.span_words(keep)))
                self.add_choice(box, "Keep files that you don't open for", choices, str(keep), self.keep_files)
                self.add_button(box, "Your downloads", self.key_downloads, shortcut=keys.shortcut("downloads"))
                self.add_button(box, "Proxies", self.proxies, "Another way to Telegram, where it is blocked.")
            self.open_page("Data and storage", fill)
        self.ask({"@type": "getStorageStatisticsFast"}, show)

    def keep_files(self, seconds):
        seconds = int(seconds)
        if seconds:
            self.set_option("storage_max_time_from_last_access", seconds)
            # Else TDLib keeps no more than 100 MB of them.
            self.set_option("storage_max_files_size", NO_LIMIT)
            self.set_option("storage_max_file_count", NO_LIMIT)
        self.set_option("use_storage_optimizer", bool(seconds))
        self.announce("Saved.")

    def clear_files(self):
        if self.question("Delete Telegram's files on this computer?", "Photos, videos, music and files that you "
                         "opened. They stay on Telegram. What you saved in your Downloads folder stays too.",
                         (("_Delete them", 1),)):
            self.announce("Deleting.")
            self.ask({"@type": "optimizeStorage", "size": 0, "ttl": 0, "count": 0, "immunity_delay": 0,
                      "file_types": [], "chat_ids": [], "exclude_chat_ids": [],
                      "return_deleted_file_statistics": False, "chat_limit": 0},
                     lambda _r: self.data_settings(), done="Deleted.")

    def key_downloads(self):
        """What you saved from Telegram, on this computer."""
        store = self.app.downloads
        lists = []

        def start(path):
            notices.test_log("OPEN", os.path.basename(path))
            if not notices.start(["xdg-open", path]):
                self.announce("There is no program to open it.")
            else:
                self.announce("Opening %s." % os.path.basename(path))

        def folder(path):
            start(os.path.dirname(path))

        def forget(path):
            store.forget(path)
            lists[0].take(path)
            self.announce("Off the list. The file stays in your Downloads folder.")

        def delete(path):
            if self.question("Delete %s?" % os.path.basename(path), "The file goes from your computer.",
                             (("_Delete", 1),)):
                try:
                    os.remove(path)
                except OSError as e:
                    self.announce("It could not be deleted: %s." % e.strerror)
                    return
                store.forget(path)
                lists[0].take(path)
                self.announce("Deleted.")

        def words(path):
            info = os.stat(path)
            return ", ".join((os.path.basename(path), wording.size_words(info.st_size),
                              wording.time_words(info.st_mtime)))

        def fill(box):
            there = store.there()
            lists[:] = [PageList(self, "Downloads", [(p, words(p)) for p in there], open_row=start,
                                 buttons=(("Open", start, "Enter"), ("Show its folder", folder),
                                          ("Take it off this list", forget), ("Delete the file...", delete)),
                                 empty="You have saved nothing from Telegram yet.", search=len(there) > 12)]
            box.pack_start(lists[0], True, True, 0)
        self.open_page("Downloads", fill)

    def proxies(self):
        def show(result):
            known = {p["id"]: p for p in result.get("proxies") or []}
            lists = []

            def use(number):
                if known[number].get("is_enabled"):
                    self.ask({"@type": "disableProxy"}, again, done="Switched off.")
                else:
                    self.ask({"@type": "enableProxy", "proxy_id": number}, again, done="Switched on.")

            def again(_r=None):
                self.proxies()

            def drop(number):
                self.ask({"@type": "removeProxy", "proxy_id": number}, lambda _r: lists[0].take(number),
                         done="Deleted.")

            def test(number):
                self.announce("Trying it.")
                self.ask({"@type": "pingProxy", "proxy": known[number].get("proxy")}, lambda r: self.announce(
                    "It works. Telegram answered in %d milliseconds." % round(r.get("seconds", 0) * 1000)))

            def fill(box):
                lists[:] = [PageList(self, "Proxies", [(k, proxy_words(p)) for k, p in known.items()], open_row=use,
                                     buttons=(("Use it, or not", use, "Enter"), ("Try it", test), ("Delete", drop)),
                                     empty="You have no proxies.")]
                box.pack_start(lists[0], True, True, 0)
                self.add_button(box, "New proxy...", self.new_proxy)
            self.open_page("Proxies", fill)
        self.ask({"@type": "getProxies"}, show)

    def new_proxy(self):
        def check(values):
            if not values["server"].strip():
                return "Type the server's address."
            if not values["port"].strip().isdigit():
                return "The port is a number."
            return "Type the secret." if values["kind"] == "Mtproto" and not values["secret"].strip() else ""
        got = self.form("New proxy", [
            ("choice", "kind", "Kind", "Socks5", [("Socks5", "SOCKS5"), ("Http", "HTTP"), ("Mtproto", "MTProto")]),
            ("text", "server", "Server", ""), ("text", "port", "Port", ""),
            ("text", "user", "User name", "", "Not for MTProto"), ("password", "password", "Password", ""),
            ("text", "secret", "Secret", "", "Only for MTProto")], check=check)
        if got is None:
            return
        kind = {"@type": "proxyType" + got["kind"]}
        if got["kind"] == "Mtproto":
            kind["secret"] = got["secret"].strip()
        else:
            kind.update({"username": got["user"].strip(), "password": got["password"]})
            if got["kind"] == "Http":
                kind["http_only"] = False
        self.save_proxy({"@type": "proxy", "server": got["server"].strip(), "port": int(got["port"]), "type": kind})

    def add_proxy(self, proxy):
        """A proxy from a link: only after a question."""
        if self.question("Use the proxy %s?" % proxy.get("server", ""), "All that you do on Telegram goes through it. "
                         "Its owner can't read your messages, but sees that you use Telegram.", (("_Use it", 1),)):
            self.save_proxy(proxy)

    def save_proxy(self, proxy):
        self.ask({"@type": "addProxy", "proxy": proxy, "enable": True, "comment": ""},
                 lambda _r: self.proxies() if self.page() == "page" else None, done="Switched on.")

    # ----- devices -----
    def device_settings(self):
        def show(result):
            known = {s["id"]: s for s in sorted(result.get("sessions") or [], key=lambda s: not s.get("is_current"))}
            lists = []

            def end(number):
                s = known[number]
                if s.get("is_current"):
                    self.announce("This is the computer you are at. Log out, in the settings, ends it.")
                    return
                if self.question("Log out %s?" % (s.get("device_model") or "this device"),
                                 session_words(s), (("_Log it out", 1),)):
                    self.ask({"@type": "terminateSession", "session_id": number}, lambda _r: lists[0].take(number),
                             done="Logged out.")

            def end_all():
                if self.question("Log out all other devices?", "Only this computer stays logged in.",
                                 (("_Log them out", 1),)):
                    self.ask({"@type": "terminateAllOtherSessions"}, lambda _r: self.device_settings(),
                             done="All others are logged out.")

            def confirm(number):
                if not known[number].get("is_unconfirmed"):
                    self.announce("Only new devices wait for that.")
                    return

                def confirmed(_r):
                    known[number]["is_unconfirmed"] = False
                    lists[0].put(number, session_words(known[number]))
                self.ask({"@type": "confirmSession", "session_id": number}, confirmed, done="Confirmed.")

            def details(number):
                s = known[number]
                self.text_dialog(s.get("device_model") or "Device", "\n".join(x for x in (
                    session_words(s), "System: %s %s" % (s.get("platform", ""), s.get("system_version", "")),
                    "Address: " + s["ip_address"] if s.get("ip_address") else "",
                    "One of Telegram's own programs" if s.get("is_official_application") else "") if x))

            def fill(box):
                new = [("It was me", confirm)] if any(s.get("is_unconfirmed") for s in known.values()) else []
                lists[:] = [PageList(self, "Devices", [(k, session_words(s)) for k, s in known.items()],
                                     open_row=details, buttons=[("Details", details, "Enter")] + new + [
                                         ("Log it out...", end)])]
                box.pack_start(lists[0], True, True, 0)
                if len(known) > 1:
                    self.add_button(box, "Log out all other devices...", end_all)
                days = result.get("inactive_session_ttl_days", 0)
                if days:
                    near = min(SESSION_DAYS, key=lambda x: abs(x[0] - days))[0]
                    self.add_choice(box, "Log out devices that nobody uses for", [
                        (str(d), w) for d, w in SESSION_DAYS], str(near), lambda k: self.ask(
                            {"@type": "setInactiveSessionTtl", "inactive_session_ttl_days": int(k)}, done="Saved."))
            self.open_page("Devices", fill)
        self.ask({"@type": "getActiveSessions"}, show)

    # ----- stickers -----
    def sticker_settings(self):
        def show(result):
            lists = []

            def take(number):
                self.ask({"@type": "changeStickerSet", "set_id": number, "is_installed": False, "is_archived": False},
                         lambda _r: lists[0].take(number), done="Taken away.")

            def fill(box):
                lists[:] = [PageList(self, "Your sticker sets", [
                    (s["id"], "%s, %s" % (s.get("title", ""), wording.plural(s.get("size", 0), "sticker")))
                    for s in result.get("sets") or []],
                    open_row=self.look_at_set, buttons=(("Look at it", self.look_at_set, "Enter"), ("Take away", take)),
                    empty="You have no sticker sets.")]
                box.pack_start(lists[0], True, True, 0)
                self.add_button(box, "New sets...", self.new_sets, "Sets that many people use now.")
                self.add_button(box, "Forget the recent stickers", lambda: self.ask(
                    {"@type": "clearRecentStickers", "is_attached": False}, done="Forgotten."))
            self.open_page("Stickers", fill)
        self.ask({"@type": "getInstalledStickerSets", "sticker_type": {"@type": "stickerTypeRegular"}}, show)

    def look_at_set(self, number):
        def got(result):
            self.text_dialog(result.get("title", "Stickers"), "\n".join(
                "%d: %s" % (n, wording.with_name(s.get("emoji", "")))
                for n, s in enumerate(result.get("stickers") or [], 1)))
        self.ask({"@type": "getStickerSet", "set_id": number}, got)

    def new_sets(self):
        def show(result):
            sets = [s for s in result.get("sets") or [] if not s.get("is_installed")]
            got = self.choose("New sticker sets", [(s["id"], "%s, %s" % (
                s.get("title", ""), wording.plural(s.get("size", 0), "sticker"))) for s in sets], "_Add", many=True,
                name="Sets")
            for number in got or []:
                self.ask({"@type": "changeStickerSet", "set_id": number, "is_installed": True, "is_archived": False})
            if got:
                self.announce("Added.")
                self.page_back()
        self.ask({"@type": "getTrendingStickerSets", "sticker_type": {"@type": "stickerTypeRegular"}, "offset": 0,
                  "limit": 50}, show)

    # ----- chat folders -----
    def folder_settings(self):
        lists = []

        def items():
            return [(k, n) for k, n in self.model.lists()]

        def number(key, do):
            if key == MAIN:
                self.announce("All chats is not a folder of yours: it has no chats to choose, and it stays.")
            else:
                do(int(key[7:]))

        def move(key, by):
            names = [k for k, _n in self.model.lists()]
            at, to = names.index(key), names.index(key) + by
            if not 0 <= to < len(names):
                self.announce("It is the %s one." % ("first" if by < 0 else "last"))
                return
            if MAIN in (names[at], names[to]) and not self.model.options.get("is_premium"):
                self.announce("All chats is always the first one, without Telegram Premium.")
                return
            names[at], names[to] = names[to], names[at]
            self.ask({"@type": "reorderChatFolders", "chat_folder_ids": [int(k[7:]) for k in names if k != MAIN],
                      "main_chat_list_position": names.index(MAIN)}, done="Moved, now number %d." % (to + 1))

        def fill(box):
            self.add_words(box, "Folders stand above your chats. %s goes to them, %s to one by its number."
                           % (keys.shortcut("to_folders"), keys.shortcut("folder_number")))
            lists[:] = [PageList(
                self, "Chat folders", items(), open_row=lambda k: number(k, self.edit_folder), buttons=(
                    ("Change...", lambda k: number(k, self.edit_folder), "Enter"), ("Up", lambda k: move(k, -1)),
                    ("Down", lambda k: move(k, 1)), ("Share", lambda k: number(k, self.share_folder)),
                    ("Delete...", lambda k: number(k, self.delete_folder))))]
            box.pack_start(lists[0], True, True, 0)
            self.add_button(box, "New folder...", lambda: self.edit_folder(0))
            self.add_button(box, "Folders Telegram suggests...", self.suggested_folders)
        self.open_page("Chat folders", fill)

    def edit_folder(self, number, chats=()):
        """A folder's name, what comes into it by itself, and its chats.
        number 0: a new one, with these chats."""
        def edit(old):
            name = wording.text_of((old.get("name") or {}).get("text"))
            got = self.form("Change the folder" if number else "New folder", [
                ("text", "name", "Name", name), ("note", "", "What comes into it by itself:", ""),
                ("check", "include_contacts", "Contacts", old.get("include_contacts")),
                ("check", "include_non_contacts", "People who are not in my contacts", old.get("include_non_contacts")),
                ("check", "include_groups", "Groups", old.get("include_groups")),
                ("check", "include_channels", "Channels", old.get("include_channels")),
                ("check", "include_bots", "Bots", old.get("include_bots")),
                ("note", "", "What stays out:", ""),
                ("check", "exclude_muted", "Muted chats", old.get("exclude_muted")),
                ("check", "exclude_read", "Chats without new messages", old.get("exclude_read")),
                ("check", "exclude_archived", "Archived chats", old.get("exclude_archived"))], "_Next",
                check=lambda v: "Type a name." if not v["name"].strip() else
                "A name has at most 12 letters." if len(v["name"].strip()) > 12 else "")
            if got is None:
                return
            inside = list(old.get("pinned_chat_ids") or []) + list(old.get("included_chat_ids") or []) + list(chats)
            by_itself = any(v for k, v in got.items() if k.startswith("include"))
            chosen = self.choose("Chats in " + got["name"].strip(), self.chat_items(first=inside), "_Save", many=True,
                                 chosen=inside, name="Chats", none=by_itself)
            if chosen is None:
                return
            folder = dict(old, **{k: v for k, v in got.items() if k != "name"})
            folder.update({"@type": "chatFolder", "name": {
                "@type": "chatFolderName", "text": entities.plain(got["name"].strip()), "animate_custom_emoji": False},
                "pinned_chat_ids": [i for i in old.get("pinned_chat_ids") or [] if i in chosen],
                "included_chat_ids": [i for i in chosen if i not in (old.get("pinned_chat_ids") or [])],
                "excluded_chat_ids": [i for i in old.get("excluded_chat_ids") or [] if i not in chosen]})
            folder.setdefault("color_id", -1)
            self.save_folder(number, folder)
        if number:
            self.ask({"@type": "getChatFolder", "chat_folder_id": number}, edit)
        else:
            edit({})

    def save_folder(self, number, folder, done="Saved."):
        q = {"@type": "editChatFolder", "chat_folder_id": number} if number else {"@type": "createChatFolder"}
        self.ask(dict(q, folder=folder), lambda _r: self.redraw_page("Chat folders"), done=done)

    def suggested_folders(self):
        def show(result):
            found = result.get("chat_folders") or []
            if not found:
                self.announce("Telegram suggests no more folders.")
                return
            got = self.choose("Folders Telegram suggests", [(n, "%s. %s" % (wording.text_of(
                ((f.get("folder") or {}).get("name") or {}).get("text")), f.get("description", "")))
                for n, f in enumerate(found)], "_Add", name="Folders")
            if got:
                self.save_folder(0, found[got[0]]["folder"], "Added.")
        self.ask({"@type": "getRecommendedChatFolders"}, show)

    def add_to_folder(self, number):
        key = "folder:%d" % number
        got = self.choose_chats("Add chats to " + dict(self.model.lists()).get(key, "the folder"), "_Add",
                                only=lambda c: not self.model.order(c, key))
        for chat_id in got or []:
            self.ask({"@type": "addChatToList", "chat_id": chat_id, "chat_list": list_of(key)})
        if got:
            self.announce("%s added." % wording.plural(len(got), "chat"))

    def take_from_folder(self, chat_id, number):
        def got(folder):
            by_hand = chat_id in (folder.get("included_chat_ids") or []) + (folder.get("pinned_chat_ids") or [])
            for field in ("included_chat_ids", "pinned_chat_ids"):
                folder[field] = [i for i in folder.get(field) or [] if i != chat_id]
            kinds = any(folder.get(k) for k in ("include_contacts", "include_non_contacts", "include_groups",
                                                "include_channels", "include_bots"))
            if kinds or not by_hand:
                folder["excluded_chat_ids"] = (folder.get("excluded_chat_ids") or []) + [chat_id]
            self.save_folder(number, folder,
                             "Taken out of %s." % wording.text_of((folder.get("name") or {}).get("text")))
        self.ask({"@type": "getChatFolder", "chat_folder_id": number}, got)

    def delete_folder(self, number):
        name = dict(self.model.lists()).get("folder:%d" % number, "")
        if self.question("Delete the folder %s?" % name, "Its chats stay with you.", (("_Delete", 1),)):
            self.ask({"@type": "deleteChatFolder", "chat_folder_id": number, "leave_chat_ids": []},
                     lambda _r: self.redraw_page("Chat folders"), done="Deleted.")

    def share_folder(self, number):
        """The links to a folder: who opens one gets the folder, and may
        join its chats."""
        def show(result):
            known = {one["invite_link"]: one for one in result.get("invite_links") or []}
            lists = []

            def words(one):
                names = [self.model.chat(i) for i in one.get("chat_ids") or []]
                return ", ".join(x for x in (one.get("name"), one["invite_link"], wording.plural(
                    len(names), "chat") + ": " + ", ".join(names)) if x)

            def copy(link):
                self.copy(link)
                self.announce("Link copied.")

            def drop(link):
                if self.question("Delete this link?", "Nobody can add the folder by it any more. Who has the folder "
                                 "keeps it.", (("_Delete it", 1),)):
                    self.ask({"@type": "deleteChatFolderInviteLink", "chat_folder_id": number, "invite_link": link},
                             lambda _r: lists[0].take(link), done="The link is deleted.")

            def fill(box):
                self.add_words(box, "Who opens a link to this folder gets the folder, and can join its chats.")
                lists[:] = [PageList(self, "Links to the folder", [(k, words(one)) for k, one in known.items()],
                                     open_row=copy, buttons=(("Copy", copy, "Enter"), ("Delete...", drop)),
                                     empty="There is no link to it yet.")]
                box.pack_start(lists[0], True, True, 0)
                self.add_button(box, "New link...", lambda: self.new_folder_link(number))
            self.open_page("Share " + dict(self.model.lists()).get("folder:%d" % number, "the folder"), fill)
        self.ask({"@type": "getChatFolderInviteLinks", "chat_folder_id": number}, show)

    def new_folder_link(self, number):
        def got(result):
            ids = result.get("chat_ids") or []
            if not ids:
                self.announce("This folder has no chats that you can share. They must be groups or channels that are "
                              "public, or where you may invite others.")
                return
            chosen = self.choose("Chats to share", [(i, self.model.chat(i)) for i in ids], "_Make the link", many=True,
                                 chosen=ids, name="Chats")

            def made(link):
                self.copied(link.get("invite_link", ""))
                self.share_folder(number)
            if chosen:
                self.ask({"@type": "createChatFolderInviteLink", "chat_folder_id": number, "name": "",
                          "chat_ids": chosen}, made)
        self.ask({"@type": "getChatsForChatFolderInviteLink", "chat_folder_id": number}, got)

    # ----- logging out -----
    def log_out(self, account=None):
        """This account, or another one of yours."""
        account = account or self.app.account
        if not account.ready():
            self.announce("You are not logged in.")
            return
        several = len(self.app.accounts) > 1
        if self.question("Log out of %s on this computer?" % (account.name() if several else "Telegram"),
                         "Your chats stay on Telegram, and on your other devices. To use %s here again, you log in again."
                         % ("this account" if several else "Telegram"), (("_Log out", 1),)):
            if account is self.app.account:
                self.leave_chat()
            account.log_out()
