"""The stand-in's account: your profile, notifications, privacy, the
two-step password, devices, storage and proxies (standin_td.py)."""

import standin_world as world
from standin_world import DAVE, ME, NOW, PASSWORD, user_id

SCOPES = ("PrivateChats", "GroupChats", "ChannelChats")


class Account:
    def start_account(self):
        self.bio = "Tester of things"
        self.birthdate = None
        self.scopes = {s: {"@type": "scopeNotificationSettings", "mute_for": 0, "show_preview": True,
                           "use_default_mute_stories": True, "show_story_poster": True} for s in SCOPES}
        self.privacy = {}
        self.blocked = [user_id(DAVE)]
        self.password = PASSWORD
        self.recovery = self.new_recovery = ""
        self.new_password = None        # one that waits for the code from the email
        self.mails = 0                  # how many emails were sent
        self.account_days = 365
        self.sessions = world.sessions()
        self.session_days = 180
        self.websites = [{"@type": "connectedWebsite", "id": "31", "domain_name": "quiz.example", "bot_user_id": world.BOT,
                          "browser": "Firefox", "platform": "Linux", "log_in_date": NOW - world.DAY,
                          "last_active_date": NOW - 3600, "location": "Testland"}]
        self.delete_after = 0
        self.proxies = []
        self.stored = 52000000

    def ready_account(self):
        for scope, settings in self.scopes.items():
            self.after("updateScopeNotificationSettings", scope={"@type": "notificationSettingsScope" + scope},
                       notification_settings=settings)

    def do_confirmSession(self, q):
        for s in self.sessions:
            if s["id"] == str(q["session_id"]):
                s["is_unconfirmed"] = False

    def do_setOption(self, q):
        if q.get("value") is not None:
            self.send("updateOption", name=q["name"], value=q["value"])

    # ----- your profile -----
    def me(self, **changes):
        self.users[ME].update(changes)
        self.send("updateUser", user=self.users[ME])

    def do_setName(self, q):
        if not q["first_name"]:
            raise self.error(400, "FIRSTNAME_INVALID")
        self.me(first_name=q["first_name"], last_name=q["last_name"])

    def do_setBio(self, q):
        if len(q["bio"]) > 70:
            raise self.error(400, "ABOUT_TOO_LONG")
        self.bio = q["bio"]

    def do_setBirthdate(self, q):
        self.birthdate = q.get("birthdate")

    def do_setUsername(self, q):
        if q["username"] == "alice_example":
            raise self.error(400, "USERNAME_OCCUPIED")
        self.me(usernames=world.usernames(q["username"]) if q["username"] else None)

    def do_setProfilePhoto(self, q):
        self.file_of(q["photo"]["photo"])
        f = world.a_file(690, 1000)
        self.me(profile_photo={"@type": "profilePhoto", "id": "88", "small": f, "big": f})

    def do_deleteProfilePhoto(self, q):
        self.me(profile_photo=None)

    def do_sendPhoneNumberCode(self, q):
        digits = "".join(ch for ch in q["phone_number"] if ch.isdigit())
        if len(digits) < 8:
            raise self.error(400, "PHONE_NUMBER_INVALID")
        self.new_phone = digits
        return {"@type": "authenticationCodeInfo", "phone_number": "+" + digits, "timeout": 60,
                "type": {"@type": "authenticationCodeTypeSms", "length": 5}}

    def do_checkPhoneNumberCode(self, q):
        if q["code"] != world.CODE:
            raise self.error(400, "PHONE_CODE_INVALID")
        self.me(phone_number=self.new_phone)

    # ----- notifications -----
    def do_setScopeNotificationSettings(self, q):
        scope = q["scope"]["@type"].replace("notificationSettingsScope", "")
        self.scopes[scope] = q["notification_settings"]
        self.send("updateScopeNotificationSettings", scope=q["scope"], notification_settings=q["notification_settings"])

    def do_resetAllNotificationSettings(self, q):
        for chat_id in list(self.chats):
            self.change(chat_id, "updateChatNotificationSettings", notification_settings=world.notify())

    # ----- privacy -----
    def do_getUserPrivacySettingRules(self, q):
        kind = q["setting"]["@type"]
        rules = self.privacy.get(kind) or {"@type": "userPrivacySettingRules", "rules": [
            {"@type": "userPrivacySettingRuleAllowContacts"} if "PhoneNumber" in kind
            else {"@type": "userPrivacySettingRuleAllowAll"}]}
        return rules

    def do_setUserPrivacySettingRules(self, q):
        self.privacy[q["setting"]["@type"]] = q["rules"]

    def do_getBlockedMessageSenders(self, q):
        there = self.blocked[q["offset"]:q["offset"] + q["limit"]]
        return {"@type": "messageSenders", "total_count": len(self.blocked), "senders": there}

    def password_state(self):
        state = {"@type": "passwordState", "has_password": bool(self.password), "password_hint": "a fruit"
                 if self.password else "", "has_recovery_email_address": bool(self.recovery)}
        if self.new_recovery:
            state["recovery_email_address_code_info"] = {
                "@type": "emailAddressAuthenticationCodeInfo", "email_address_pattern": "s***@example.com", "length": 6}
        return state

    def do_getPasswordState(self, q):
        return self.password_state()

    def do_setPassword(self, q):
        """With a recovery email, nothing counts until the code from the
        email is typed."""
        if q["old_password"] != self.password:
            raise self.error(400, "PASSWORD_HASH_INVALID")
        if q["set_recovery_email_address"] and q["new_recovery_email_address"]:
            self.new_password, self.new_recovery = q["new_password"], q["new_recovery_email_address"]
            self.mails += 1
            return self.password_state()
        self.password = q["new_password"]
        if not self.password:
            self.recovery = self.new_recovery = ""
        return self.password_state()

    def do_resendRecoveryEmailAddressCode(self, q):
        if not self.new_recovery:
            raise self.error(400, "EMAIL_HASH_EXPIRED")
        self.mails += 1
        return self.password_state()

    def do_cancelRecoveryEmailAddressVerification(self, q):
        self.new_password, self.new_recovery = None, ""
        return self.password_state()

    def do_setRecoveryEmailAddress(self, q):
        if q["password"] != self.password:
            raise self.error(400, "PASSWORD_HASH_INVALID")
        self.new_recovery = q["new_recovery_email_address"]
        self.mails += 1
        return self.password_state()

    def do_checkRecoveryEmailAddressCode(self, q):
        if q["code"] != "123456":
            raise self.error(400, "CODE_INVALID")
        self.recovery, self.new_recovery = self.new_recovery, ""
        if self.new_password is not None:
            self.password, self.new_password = self.new_password, None
        return self.password_state()

    def do_getAccountTtl(self, q):
        return {"@type": "accountTtl", "days": self.account_days}

    def do_setAccountTtl(self, q):
        self.account_days = q["ttl"]["days"]

    def do_getDefaultMessageAutoDeleteTime(self, q):
        return {"@type": "messageAutoDeleteTime", "time": self.delete_after}

    def do_setDefaultMessageAutoDeleteTime(self, q):
        self.delete_after = q["message_auto_delete_time"]["time"]

    def do_getConnectedWebsites(self, q):
        return {"@type": "connectedWebsites", "websites": self.websites}

    def do_disconnectWebsite(self, q):
        self.websites = [w for w in self.websites if w["id"] != str(q["website_id"])]

    def do_disconnectAllWebsites(self, q):
        self.websites = []

    # ----- devices -----
    def do_getActiveSessions(self, q):
        return {"@type": "sessions", "sessions": self.sessions, "inactive_session_ttl_days": self.session_days}

    def do_terminateSession(self, q):
        self.sessions = [s for s in self.sessions if s["id"] != str(q["session_id"])]

    def do_terminateAllOtherSessions(self, q):
        self.sessions = self.sessions[:1]

    def do_setInactiveSessionTtl(self, q):
        self.session_days = q["inactive_session_ttl_days"]

    # ----- storage and proxies -----
    def do_getStorageStatisticsFast(self, q):
        return {"@type": "storageStatisticsFast", "files_size": self.stored, "file_count": 12,
                "database_size": 3000000}

    def do_optimizeStorage(self, q):
        gone, self.stored = self.stored, 0
        return {"@type": "storageStatistics", "size": gone if q["return_deleted_file_statistics"] else 0, "count": 12}

    def do_getProxies(self, q):
        return {"@type": "addedProxies", "proxies": self.proxies}

    def do_addProxy(self, q):
        made = {"@type": "addedProxy", "id": len(self.proxies) + 1, "is_enabled": q["enable"], "proxy": q["proxy"],
                "comment": q["comment"]}
        if q["enable"]:
            for p in self.proxies:
                p["is_enabled"] = False
        self.proxies.append(made)
        return made

    def do_enableProxy(self, q):
        for p in self.proxies:
            p["is_enabled"] = p["id"] == q["proxy_id"]

    def do_disableProxy(self, q):
        for p in self.proxies:
            p["is_enabled"] = False

    def do_removeProxy(self, q):
        self.proxies = [p for p in self.proxies if p["id"] != q["proxy_id"]]

    def do_pingProxy(self, q):
        if (q.get("proxy") or {}).get("server") == "nowhere.example":
            raise self.error(400, "Connection timed out")
        return {"@type": "seconds", "seconds": 0.12}
