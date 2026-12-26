"""The stand-in's voice chats (standin_td.py), with what the real TDLib
tells of them and lets you do (GroupCallManager.cpp). The others there are
the test: what they do comes as a line of its own,

    {"@type": "standinVoice", "chat_id": CHAT, "what": WHAT, ...}

    starts      there is a voice chat: people (who is in it), and fields of
                a groupCall, like title, or scheduled_start_date: planned.
                as_stream: so many listen that who may not speak gets all
                voices as one stream; and so many times who may as well
    comes       one more (who), with their microphone off, or on
    is          something is new about somebody (who): fields of what
                person() has, like mic
    leaves      somebody (who) leaves
    says        somebody (who) writes a message (text)
    answers     you may come in, with this answer (text): as long as
                STANDIN_PEOPLE is set, the sound is real, and people.py
                says what the answer is
    changes     fields of the groupCall that are new
    begins      the planned one starts
    ends        for everybody

The sound of it, and with it the connection, is standin_engine.py's Room; or
its Stream. With STANDIN_PEOPLE, a stream is a real one too: whose microphone
is on hums a tone in it (standin_stream.py).
"""

import json
import os
import time

import standin_world as world
from standin_world import ALICE, ME, chat_sender, user_id

# What the sound of a voice chat asks Telegram, and what it hears from it:
# the same in standin_engine.py.
PAYLOAD, ANSWER, STREAM = '{"made": "up"}', '{"transport": {"made": "up"}}', '{"stream": true}'
HELPS = ("can_manage_video_chats",)
AHEAD = 8 * 86400       # seconds: how far ahead one can be planned


def key_of(sender):
    return sender.get("user_id") or sender.get("chat_id")


class VoiceChats:
    def start_voice(self):
        self.voices = {}        # number: its groupCall
        self.there = {}         # number: {who: what is known of them; see person()}
        self.speakers = {}      # chat: as whom you can be in its voice chat, besides yourself
        self.last_voice = 70
        self.said_there = 0     # the number of the last message there
        self.at_the_door = None     # the request that waits for its answer
        self.first_people = 100     # so many are told of when you come in, the others when they are asked for
        self.stream_keys = {}       # chat: the how manyth key for a program that sends there
        self.studios = {}           # number of a voice chat: who makes the parts of its stream

    # ----- telling -----
    @staticmethod
    def told(v):
        return {k: x for k, x in v.items() if k not in ("chat", "me", "as_stream")}

    def tell_voice(self, v):
        v["participant_count"] = len(self.there[v["id"]])
        self.send("updateGroupCall", group_call=self.told(v))

    def tell_there(self, v):
        """What the chat says of its voice chat."""
        c = self.chats[v["chat"]]
        there = v["is_active"] or v["scheduled_start_date"]
        c["video_chat"] = dict(c["video_chat"], group_call_id=v["id"] if there else 0,
                               has_participants=bool(there and self.there[v["id"]]))
        self.send("updateChatVideoChat", chat_id=v["chat"], video_chat=c["video_chat"])

    def person(self, who, mic="off", **more):
        """mic: "on", "off" (their own doing), "not allowed" (an admin's)."""
        self.last_sound = getattr(self, "last_sound", 2000) + 1
        return dict({"who": who, "mic": mic, "sound": self.last_sound, "hand": False, "volume": 10000, "speaks": False,
                     "quiet": False, "gone": False}, **more)

    def runs(self, v, who):
        """Whether somebody is an admin there."""
        found = next((m for m in self.members[v["chat"]] if key_of(m["member_id"]) == who), None)
        return who == v["chat"] or found is not None and (
            found["status"]["@type"] in ("chatMemberStatusCreator", "chatMemberStatusAdministrator"))

    def tell_person(self, v, p):
        """A groupCallParticipant, with what you may do about them; as
        GroupCallParticipant::update_can_be_muted has it."""
        if not v["is_joined"] and not v.get("need_rejoin") and not p["gone"]:
            return
        me, manage, on, barred = p["who"] == v["me"], v["can_be_managed"], p["mic"] == "on", p["mic"] == "not allowed"
        if me:
            can = [on, p["mic"] == "off", False, False]
        elif self.runs(v, p["who"]):
            can = [manage and p["mic"] != "off", False, not manage and not p["quiet"], not manage and p["quiet"]]
        else:
            can = [manage and not barred, manage and barred, not manage and not p["quiet"], not manage and p["quiet"]]
        more = {}
        if p.get("camera"):
            more["video_info"] = {"@type": "groupCallParticipantVideoInfo", "endpoint_id": "1"}
        self.send("updateGroupCallParticipant", group_call_id=v["id"], participant=dict({
            "@type": "groupCallParticipant",
            "participant_id": user_id(p["who"]) if p["who"] > 0 else chat_sender(p["who"]),
            "audio_source_id": p["sound"], "is_current_user": me, "is_speaking": p["speaks"],
            "is_hand_raised": p["hand"], "can_be_muted_for_all_users": can[0], "can_be_unmuted_for_all_users": can[1],
            "can_be_muted_for_current_user": can[2], "can_be_unmuted_for_current_user": can[3],
            "is_muted_for_all_users": not on, "is_muted_for_current_user": p["quiet"],
            "can_unmute_self": p["mic"] == "off", "volume_level": p["volume"],
            "order": "" if p["gone"] else "%04d" % (9999 - p["sound"] % 1000)}, **more))

    # ----- finding -----
    def voice(self, q, joined=False):
        v = self.voices.get(q["group_call_id"])
        if v is None:
            raise self.error(400, "Wrong group call identifier specified")
        if joined and not v["is_joined"]:
            raise self.error(400, "GROUPCALL_JOIN_MISSING")
        return v

    def running(self, q):
        v = self.voice(q)
        if not v["can_be_managed"]:
            raise self.error(400, "Not enough rights in the chat")
        return v

    def somebody(self, v, sender):
        p = self.there[v["id"]].get(key_of(sender))
        if p is None:
            raise self.error(400, "Can't find group call participant")
        return p

    def new_voice(self, chat_id, people=(), **more):
        """A voice chat that is there from now on, or planned."""
        self.last_voice += 1
        planned = more.get("scheduled_start_date", 0)
        manage = self.may_run(chat_id)
        v = self.voices[self.last_voice] = dict({
            "@type": "groupCall", "id": self.last_voice, "unique_id": str(self.last_voice), "title": "",
            "scheduled_start_date": 0, "is_active": not planned, "is_video_chat": True, "is_joined": False,
            "need_rejoin": False, "can_be_managed": manage, "loaded_all_participants": False, "is_rtmp_stream": False,
            "mute_new_participants": False, "can_toggle_mute_new_participants": manage and not planned,
            "can_send_messages": True, "are_messages_allowed": True,
            "can_toggle_are_messages_allowed": manage and not planned, "record_duration": 0, "chat": chat_id, "me": ME},
            **more)
        self.there[v["id"]] = {who: self.person(who) for who in people}
        self.tell_voice(v)
        self.tell_there(v)
        return v

    def mine(self, chat_id):
        """What you are there."""
        return next((m["status"] for m in self.members[chat_id] if m["member_id"].get("user_id") == ME), {})

    def may_run(self, chat_id):
        mine = self.mine(chat_id)
        return mine["@type"] == "chatMemberStatusCreator" or bool((mine.get("rights") or {}).get(HELPS[0]))

    def note_voice(self, v, content, sender, minutes=0):
        """The message in the chat that says it."""
        self.next_id += 1 << 20
        self.arrived(world.msg(self.next_id, v["chat"], sender, content, minutes, sender == ME, date=int(time.time())))

    # ----- getting in, and out -----
    def do_getGroupCall(self, q):
        return self.told(self.voice(q))

    def do_joinVideoChat(self, q):
        v, how, real = self.voice(q), q["join_parameters"], os.environ.get("STANDIN_PEOPLE")
        if not v["is_active"]:
            raise self.error(400, "GROUPCALL_FORBIDDEN")
        if how["payload"] != PAYLOAD and not real or not -1 << 31 <= how["audio_source_id"] < 1 << 31:
            self.problem("a voice chat is joined with something wrong: %s" % how)
        me = key_of(q.get("participant_id") or user_id(ME))
        if me != ME and me not in self.speakers.get(v["chat"], ()):
            raise self.error(400, "Can't access sender chat")
        if real and not v["is_rtmp_stream"] and "as_stream" not in v:
            self.at_the_door = q
            return world.LATER
        told = self.let_in(v, me, q, ANSWER)
        if self.as_stream(v, self.there[v["id"]][me]):
            told["text"] = STREAM
        return told

    @staticmethod
    def as_stream(v, me):
        """Whether you get all voices as one stream."""
        if v["is_rtmp_stream"] or "as_stream" in v and me["mic"] == "not allowed":
            return True
        again = v.get("as_stream", 0)
        v.update({"as_stream": again - 1} if again else {})
        return again > 0

    def let_in(self, v, me, q, answer):
        how, old = q["join_parameters"], self.there[v["id"]].pop(v["me"], None)
        barred = v["mute_new_participants"] and not v["can_be_managed"] and not q.get("invite_hash") and (
            old is None or old["mic"] == "not allowed")
        v.update(is_joined=True, need_rejoin=False, me=me)
        self.there[v["id"]][me] = dict(
            old or self.person(me), who=me, sound=how["audio_source_id"],
            mic="not allowed" if barred else "off" if how["is_muted"] else "on")
        self.tell_voice(v)
        self.tell_person(v, self.there[v["id"]][me])
        for p in list(self.there[v["id"]].values())[:self.first_people]:
            if p["who"] != me:
                self.tell_person(v, p)
        self.tell_there(v)
        return {"@type": "text", "text": answer}

    def do_loadGroupCallParticipants(self, q):
        v = self.voice(q, joined=True)
        if v["loaded_all_participants"]:
            return
        for p in list(self.there[v["id"]].values())[self.first_people:]:
            self.tell_person(v, p)
        v["loaded_all_participants"] = True
        self.tell_voice(v)

    def do_leaveGroupCall(self, q):
        v = self.voice(q)
        if not v["is_joined"] and not v["need_rejoin"]:
            raise self.error(400, "GROUPCALL_JOIN_MISSING")
        self.gone_from(v)

    def gone_from(self, v):
        """You are not in it any more."""
        v.update(is_joined=False, need_rejoin=False, loaded_all_participants=False)
        for p in self.there[v["id"]].values():
            self.tell_person(v, dict(p, gone=True))
        self.there[v["id"]].pop(v["me"], None)
        self.tell_voice(v)
        self.tell_there(v)

    def do_getVideoChatAvailableParticipants(self, q):
        who = [user_id(ME)] + [chat_sender(c) for c in self.speakers.get(q["chat_id"], ())]
        return {"@type": "messageSenders", "total_count": len(who), "senders": who}

    def do_setVideoChatDefaultParticipant(self, q):
        c = self.chat(q["chat_id"])
        c["video_chat"] = dict(c["video_chat"], default_participant_id=q["default_participant_id"])
        self.send("updateChatVideoChat", chat_id=q["chat_id"], video_chat=c["video_chat"])

    # ----- the stream -----
    def do_getGroupCallStreams(self, q):
        """(Telegram answers this only for a film.)"""
        if not self.voice(q, joined=True)["is_rtmp_stream"]:
            raise self.error(400, "Group call can't be streamed")
        return self.from_studio(q)

    def do_getGroupCallStreamSegment(self, q):
        return self.from_studio(q)

    def from_studio(self, q):
        v = self.voice(q, joined=True)
        if v["id"] not in self.studios:
            import standin_stream
            self.studios[v["id"]] = standin_stream.Studio(film=v["is_rtmp_stream"])
        studio = self.studios[v["id"]]
        studio.voices = {p["sound"] % (1 << 32): 440 + 110 * i for i, p in enumerate(self.there[v["id"]].values())
                         if p["mic"] == "on" and p["who"] != v["me"]}
        told = studio.reply(q)
        if told["@type"] == "error":
            raise self.error(told["code"], told["message"])
        return told

    # ----- the people -----
    def do_setGroupCallParticipantIsSpeaking(self, q):
        v = self.voice(q, joined=True)
        p = next((p for p in self.there[v["id"]].values() if p["sound"] == q["audio_source"]
                  or not q["audio_source"] and p["who"] == v["me"]), None)
        if p is None:
            raise self.error(404, "Can't find speaking participant")
        p["speaks"] = q["is_speaking"]
        self.tell_person(v, p)
        return user_id(p["who"]) if p["who"] > 0 else chat_sender(p["who"])

    def do_toggleGroupCallParticipantIsMuted(self, q):
        v = self.voice(q, joined=True)
        p, on = self.somebody(v, q["participant_id"]), q["is_muted"]
        if p["who"] == v["me"]:
            if not on and p["mic"] == "not allowed":
                raise self.error(400, "Can't unmute")
            p["mic"] = "off" if on and p["mic"] != "not allowed" else p["mic"] if on else "on"
        elif not v["can_be_managed"]:
            p["quiet"] = on
        elif self.runs(v, p["who"]):
            if not on:
                raise self.error(400, "Can't unmute")
            p["mic"] = "off"
        else:
            p.update(mic="not allowed" if on else "off", hand=False)
        self.tell_person(v, p)

    def do_setGroupCallParticipantVolumeLevel(self, q):
        v = self.voice(q, joined=True)
        p = self.somebody(v, q["participant_id"])
        if p["who"] == v["me"] or not 1 <= q["volume_level"] <= 20000:
            raise self.error(400, "Can't change self volume level")
        p["volume"] = q["volume_level"]
        self.tell_person(v, p)

    def do_toggleGroupCallParticipantIsHandRaised(self, q):
        v = self.voice(q, joined=True)
        p, up = self.somebody(v, q["participant_id"]), q["is_hand_raised"]
        if p["who"] != v["me"] and (up or not v["can_be_managed"]):
            raise self.error(400, "Can't raise others hand")
        p["hand"] = up
        self.tell_person(v, p)

    def do_inviteVideoChatParticipants(self, q):
        v = self.voice(q)
        if not 1 <= len(q["user_ids"]) <= 10:
            raise self.error(400, "Too many users specified")
        self.note_voice(v, {"@type": "messageInviteVideoChatParticipants", "group_call_id": v["id"],
                            "user_ids": q["user_ids"]}, ME)

    # ----- the messages -----
    def do_sendGroupCallMessage(self, q):
        v = self.voice(q, joined=True)
        if not v["can_send_messages"] or not q["text"]["text"].strip() or q["paid_message_star_count"]:
            raise self.error(400, "Can't send messages to the group call")
        self.write_there(v, v["me"], q["text"])
        if self.failing.get("a message there"):
            code, message = self.failing["a message there"].pop(0)
            self.send("updateGroupCallMessageSendFailed", group_call_id=v["id"], message_id=self.said_there, error={
                "@type": "error", "code": code, "message": message})

    def write_there(self, v, who, text):
        self.said_there += 1
        self.send("updateNewGroupCallMessage", group_call_id=v["id"], message={
            "@type": "groupCallMessage", "message_id": self.said_there, "date": int(time.time()), "text": text,
            "sender_id": user_id(who) if who > 0 else chat_sender(who)})

    # ----- running it -----
    def do_createVideoChat(self, q):
        chat_id, at = q["chat_id"], q["start_date"]
        if not self.may_run(chat_id):
            raise self.error(400, "Not enough rights in the chat")
        if self.chat(chat_id)["video_chat"].get("group_call_id"):
            raise self.error(400, "GROUPCALL_ALREADY_STARTED")
        if len(q["title"]) > 64 or at and not 10 <= at - time.time() <= AHEAD:
            raise self.error(400, "GROUPCALL_SCHEDULE_DATE_INVALID")
        v = self.new_voice(chat_id, title=q["title"], scheduled_start_date=at, is_rtmp_stream=q["is_rtmp_stream"])
        self.note_voice(v, {"@type": "messageVideoChatScheduled", "group_call_id": v["id"], "start_date": at} if at else
                        {"@type": "messageVideoChatStarted", "group_call_id": v["id"]}, ME)
        return {"@type": "groupCallId", "id": v["id"]}

    def do_getVideoChatRtmpUrl(self, q):
        if not self.may_run(q["chat_id"]):
            raise self.error(400, "Not enough rights in the chat")
        return {"@type": "rtmpUrl", "url": "rtmps://dc9-1.rtmp.example/s/",
                "stream_key": "%d:key%d" % (-q["chat_id"], self.stream_keys.setdefault(q["chat_id"], 1))}

    def do_replaceVideoChatRtmpUrl(self, q):
        if self.mine(q["chat_id"])["@type"] != "chatMemberStatusCreator":
            raise self.error(400, "Not enough rights in the chat")
        self.stream_keys[q["chat_id"]] = self.stream_keys.get(q["chat_id"], 1) + 1
        return self.do_getVideoChatRtmpUrl(q)

    def do_startScheduledVideoChat(self, q):
        self.begins(self.running(q))

    def begins(self, v):
        v.update(scheduled_start_date=0, is_active=True, enabled_start_notification=False,
                 can_toggle_mute_new_participants=v["can_be_managed"],
                 can_toggle_are_messages_allowed=v["can_be_managed"])
        self.tell_voice(v)
        self.tell_there(v)

    def do_toggleVideoChatEnabledStartNotification(self, q):
        v = self.voice(q)
        v["enabled_start_notification"] = q["enabled_start_notification"]
        self.tell_voice(v)

    def do_setVideoChatTitle(self, q):
        v = self.running(q)
        v["title"] = q["title"]
        self.tell_voice(v)

    def do_toggleVideoChatMuteNewParticipants(self, q):
        v = self.running(q)
        v["mute_new_participants"] = q["mute_new_participants"]
        self.tell_voice(v)

    def do_toggleGroupCallAreMessagesAllowed(self, q):
        v = self.running(q)
        v["are_messages_allowed"] = v["can_send_messages"] = q["are_messages_allowed"]
        self.tell_voice(v)

    def do_startGroupCallRecording(self, q):
        v = self.running(q)
        v["record_duration"] = 1
        self.tell_voice(v)

    def do_endGroupCallRecording(self, q):
        v = self.running(q)
        v["record_duration"] = 0
        self.tell_voice(v)

    def do_getVideoChatInviteLink(self, q):
        v = self.voice(q)
        names = ((self.supergroups.get(-v["chat"] - 1000000000000) or {}).get("usernames") or {}).get(
            "active_usernames")
        if not names:
            raise self.error(400, "PUBLIC_CHANNEL_MISSING")
        if q["can_self_unmute"] and not v["can_be_managed"]:
            raise self.error(400, "Not enough rights in the chat")
        return {"@type": "httpUrl", "url": "https://t.me/%s?%s" % (
            names[0], "voicechat=speak1" if q["can_self_unmute"] else "voicechat")}

    def do_endGroupCall(self, q):
        self.ends(self.running(q))

    def ends(self, v):
        """Of the people who were there nothing more is said."""
        planned = v["scheduled_start_date"]
        v.update(scheduled_start_date=0, is_active=False, is_joined=False, need_rejoin=False, can_be_managed=False)
        self.there[v["id"]] = {}
        self.tell_voice(v)
        self.tell_there(v)
        if not planned:
            self.note_voice(v, {"@type": "messageVideoChatEnded", "duration": 65}, ALICE)

    # ----- what the others do -----
    def voice_news(self, obj):
        what, chat_id, who = obj["what"], obj["chat_id"], obj.get("who")
        more = {k: x for k, x in obj.items() if k not in ("@type", "what", "chat_id", "who", "people", "text")}
        if what == "starts":
            v = self.new_voice(chat_id, obj.get("people", ()), **more)
            at = v["scheduled_start_date"]
            self.note_voice(v, {"@type": "messageVideoChatScheduled", "group_call_id": v["id"], "start_date": at} if at
                            else {"@type": "messageVideoChatStarted", "group_call_id": v["id"]}, ALICE)
            return
        v = self.voices[self.chats[chat_id]["video_chat"]["group_call_id"]]
        people = self.there[v["id"]]
        if what == "comes":
            people[who] = self.person(who, **more)
        elif what == "is":
            people[who].update(more)
        elif what == "leaves":
            self.tell_person(v, dict(people.pop(who), gone=True))
        elif what == "says":
            self.write_there(v, who, world.text(obj["text"]))
        elif what == "answers":
            q, self.at_the_door = self.at_the_door, None
            if q is not None:
                self.say(self.let_in(v, key_of(q.get("participant_id") or user_id(ME)), q, obj["text"]), q["@extra"])
        elif what == "begins":
            self.begins(v)
        elif what == "ends":
            self.ends(v)
        elif what == "changes":
            v.update(more)
        else:
            raise ValueError(json.dumps(obj))
        if what in ("comes", "is"):
            self.tell_person(v, people[who])
        if what in ("comes", "leaves", "changes"):
            self.tell_voice(v)
            self.tell_there(v)
