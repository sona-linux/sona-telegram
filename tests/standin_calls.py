"""The stand-in's calls (standin_td.py), which go through the same states as
those of the real TDLib (CallActor.cpp). The other side is the test: what
they do there comes as a line of its own,

    {"@type": "standinCall", "what": WHAT, ...}

    comes       somebody (user_id) calls you, with a picture if is_video
    rings       your call has reached their Telegram
    answers     ... and they take it
    ends        it is over, not by you: reason, duration, need_rating
    wrong       Telegram says that it does not work: code, message
"""

import base64
import time

import standin_world as world
from standin_world import ALICE, ME

KEY = base64.b64encode(bytes(range(256))).decode()
EMOJI = ["\U0001F428", "\U0001F34C", "\U0001F3E0", "\U0001F511"]        # koala, banana, house, key
SERVERS = [
    {"@type": "callServer", "id": "1", "ip_address": "10.0.0.1", "port": 599, "type": {
        "@type": "callServerTypeTelegramReflector", "peer_tag": base64.b64encode(bytes(16)).decode()}},
    {"@type": "callServer", "id": "2", "ip_address": "10.0.0.2", "port": 1400, "type": {
        "@type": "callServerTypeWebrtc", "username": "a", "password": "b", "supports_turn": True}}]
FEW = 3                 # so many of the calls so far at a time


class Calls:
    def start_calls(self):
        self.calls = {}         # those that are not over
        self.rated = {}         # call: what you said of it
        self.p2p = True

    def tell_call(self, c, state, **more):
        c["state"] = dict({"@type": "callState" + state}, **more)
        self.send("updateCall", call=c)

    def the_call(self, q):
        if q["call_id"] not in self.calls:
            raise self.error(400, "Call not found")
        return self.calls[q["call_id"]]

    def new_call(self, user_id, outgoing, video):
        self.last_call = getattr(self, "last_call", 0) + 1
        c = self.calls[self.last_call] = {
            "@type": "call", "id": self.last_call, "unique_id": "0", "user_id": user_id, "is_outgoing": outgoing,
            "is_video": video}
        return c

    # ----- what you do -----
    def do_createCall(self, q):
        """The update can come before the answer."""
        self.do_getUser(q)
        self.check_protocol(q)
        c = self.new_call(q["user_id"], True, q["is_video"])
        self.tell_call(c, "Pending", is_created=False, is_received=False)
        return {"@type": "callId", "id": c["id"]}

    def check_protocol(self, q):
        p = q["protocol"]
        if p["min_layer"] != 65 or p["max_layer"] != 92 or not p["library_versions"]:
            self.problem("a call with a wrong protocol: %s" % p)

    def do_acceptCall(self, q):
        c = self.the_call(q)
        self.check_protocol(q)
        if c["is_outgoing"] or c["state"]["@type"] != "callStatePending":
            raise self.error(400, "Unexpected acceptCall")
        self.taken(c)

    def taken(self, c):
        self.tell_call(c, "ExchangingKeys")
        self.tell_call(c, "Ready", protocol={
            "@type": "callProtocol", "udp_p2p": True, "udp_reflector": True, "min_layer": 65, "max_layer": 92,
            "library_versions": ["9.0.0", "8.0.0"]}, servers=SERVERS, config="{}", encryption_key=KEY, emojis=EMOJI,
            allow_p2p=self.p2p, custom_parameters='{"network_standalone_reflectors": true}')

    def do_sendCallSignalingData(self, q):
        if self.the_call(q)["state"]["@type"] != "callStateReady":
            raise self.error(400, "Call is not active")
        base64.b64decode(q["data"], validate=True)

    def do_discardCall(self, q):
        c = self.the_call(q)
        kind = c["state"]["@type"]
        if kind == "callStatePending":
            reason = "Missed" if c["is_outgoing"] else "Declined"
        else:
            reason = "Disconnected" if q["is_disconnected"] else "HungUp"
        self.tell_call(c, "HangingUp")
        self.over(c, reason, q["duration"])

    def over(self, c, reason, duration=0, need_rating=False):
        """It has ended; a message about it stays in the chat."""
        del self.calls[c["id"]]
        reason = {"@type": "callDiscardReason" + reason}
        if need_rating:
            self.rated[c["id"]] = None
        self.tell_call(c, "Discarded", reason=reason, need_rating=need_rating)
        self.next_id += 1 << 20
        chat_id = c["user_id"]
        self.arrived(world.msg(self.next_id, chat_id, ME if c["is_outgoing"] else chat_id, {
            "@type": "messageCall", "unique_id": "0", "is_video": c["is_video"], "discard_reason": reason,
            "duration": duration}, 0, c["is_outgoing"], date=int(time.time())))

    def do_sendCallRating(self, q):
        number = q["call_id"].get("call_id")
        if self.rated.get(number, "") is not None or not 1 <= q["rating"] <= 5:
            raise self.error(400, "Call not found")
        self.rated[number] = q

    def do_toggleSessionCanAcceptCalls(self, q):
        if str(q["session_id"]) == "0":
            self.send("updateOption", name="can_accept_calls", value={
                "@type": "optionValueBoolean", "value": q["can_accept_calls"]})

    # ----- the calls so far -----
    def call_messages(self, missed=False):
        def wanted(m):
            reason = (m["content"].get("discard_reason") or {}).get("@type")
            return m["content"]["@type"] == "messageCall" and (not missed or not m["is_outgoing"] and reason in (
                "callDiscardReasonMissed", "callDiscardReasonDeclined"))
        return sorted((m for there in self.messages.values() for m in there if wanted(m)),
                      key=lambda m: (m["date"], m["id"]), reverse=True)

    def do_searchCallMessages(self, q):
        found, start = self.call_messages(q["only_missed"]), int(q["offset"] or 0)
        some = found[start:start + min(FEW, q["limit"])]
        return {"@type": "foundMessages", "total_count": len(found), "messages": some,
                "next_offset": str(start + len(some)) if start + len(some) < len(found) else ""}

    def do_deleteAllCallMessages(self, q):
        for m in self.call_messages():
            self.do_deleteMessages({"chat_id": m["chat_id"], "message_ids": [m["id"]]})

    # ----- what they do -----
    def their_side(self, obj):
        what = obj["what"]
        if what == "comes":
            self.tell_call(self.new_call(obj.get("user_id", ALICE), False, obj.get("is_video", False)), "Pending",
                           is_created=True, is_received=True)
            return
        c = self.calls[self.last_call]
        if what == "rings":
            self.tell_call(c, "Pending", is_created=True, is_received=True)
        elif what == "answers":
            self.taken(c)
        elif what == "ends":
            self.over(c, obj["reason"], obj.get("duration", 0), obj.get("need_rating", False))
        elif what == "wrong":
            del self.calls[c["id"]]
            self.tell_call(c, "Error", error={"@type": "error", "code": obj.get("code", 400),
                                              "message": obj["message"]})
