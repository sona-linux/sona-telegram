# Voice chats without a window, a sound or Telegram: what is said of who is
# there, and what becomes of the connection.

import unittest
from types import SimpleNamespace
from unittest import mock

import helpers  # noqa: F401
from standin_world import ALICE, BOB, CLUB, ME, user_id

try:
    import gi
    gi.require_version("Gtk", "3.0")
    from sona_telegram import voicechat
    HAVE = True
except (ImportError, ValueError):
    HAVE = False


def person(who=ALICE, **more):
    return dict({"participant_id": user_id(who), "audio_source_id": 2000 + who, "is_current_user": who == ME,
                 "is_muted_for_all_users": True, "can_unmute_self": True, "volume_level": 10000, "order": "1"}, **more)


@unittest.skipUnless(HAVE, "GTK is not here")
class Words(unittest.TestCase):
    def test_who_is_there(self):
        for more, words in (
                ({}, "Alice, microphone off"),
                ({"is_muted_for_all_users": False}, "Alice, microphone on"),
                ({"is_muted_for_all_users": False, "is_speaking": True}, "Alice, speaks now, microphone on"),
                ({"can_unmute_self": False}, "Alice, only listens"),
                ({"can_unmute_self": False, "is_hand_raised": True}, "Alice, wants to speak, only listens"),
                ({"volume_level": 5000}, "Alice, microphone off, volume 50 percent"),
                ({"volume_level": 0}, "Alice, microphone off"),
                ({"volume_level": 5000, "is_muted_for_current_user": True}, "Alice, microphone off, muted for you"),
                ({"video_info": {}, "screen_sharing_video_info": None}, "Alice, microphone off"),
                ({"video_info": {"x": 1}, "screen_sharing_video_info": {"x": 1}},
                 "Alice, microphone off, camera on, shows their screen")):
            self.assertEqual(voicechat.person_words("Alice", person(**more)), words)
        self.assertEqual(voicechat.person_words("Alice", person(is_speaking=True), speaks=False),
                         "Alice, microphone off")

    def test_how_loud(self):
        self.assertEqual([voicechat.loud(person(**more)) for more in (
            {}, {"volume_level": 20000}, {"volume_level": 100}, {"volume_level": 0},
            {"is_muted_for_current_user": True})], [1.0, 2.0, 0.01, 1.0, 0.0])


class Room:
    """The sound: it writes down what it is told."""

    def __init__(self, test, ready, changed, **more):
        self.test, self.ready, self.changed, self.told = test, ready, changed, []
        self.deaf, self.speaker, self.film = False, more["speaker"], more.get("film")
        test.rooms.append(self)

    def start(self):
        self.ready(4000000001, "{}")

    def __getattr__(self, name):
        return lambda *what: self.told.append((name,) + what)


@unittest.skipUnless(HAVE, "GTK is not here")
class Connection(unittest.TestCase):
    def setUp(self):
        self.rooms, self.asked, self.said, self.timers, self.pauses, self.now = [], [], [], [], [], 1000.0
        client = SimpleNamespace(request=lambda q, then: self.asked.append((q, then)))
        model = SimpleNamespace(voice_words=lambda _c: "voice chat", chat=lambda _c: "Book Club",
                                sender=lambda s: {ALICE: "Alice", BOB: "Bob", ME: "You"}[s["user_id"]])
        self.account = SimpleNamespace(number=1, client=client, model=model, tell=self.said.append, shown=lambda: True)
        app = SimpleNamespace(window=None, tell=self.said.append, closed_to_others=lambda: False, settings={
            "microphone": "", "speaker": "headset", "clean_sound": True, "voice_people": True, "voice_messages": True})
        self.voice = voicechat.Voice(app)
        self.voice.sounds = self.voice.awake = mock.Mock()
        self.voice.show = lambda: None

        def timeout(milliseconds, do, *more):
            self.timers.append((do, more))
            self.pauses.append(milliseconds // 1000)
            return len(self.timers)
        def stream(_request, number, changed, speaker, film):
            self.assertEqual(number, 7)
            return Room(self, lambda *_: changed("state", "connected"), changed, speaker=speaker, film=film)
        for one in (mock.patch.object(voicechat, "engine", lambda name: SimpleNamespace(
                Room=lambda *a, **more: Room(self, *a, **more)) if name == "voiceengine" else SimpleNamespace(
                    Stream=stream)),
                mock.patch.object(voicechat, "GLib", SimpleNamespace(
                    timeout_add=timeout, source_remove=lambda _n: None, Error=OSError)),
                mock.patch.object(voicechat.time, "monotonic", lambda: self.now)):
            one.start()
            self.addCleanup(one.stop)

    def asks(self, kind):
        return [q for q, _then in self.asked if q["@type"] == kind]

    def answer(self, result, number=-1):
        """What the last one that wants to come in gets."""
        [then for q, then in self.asked if q["@type"] == "joinVideoChat"][number](result)

    def time_goes(self, seconds):
        self.now += seconds
        timers, self.timers = self.timers, []
        for do, more in timers:
            do(*more)

    def come(self, *people):
        """You are in, with these."""
        self.voice.known[1, 7] = {"id": 7, "is_active": True, "is_joined": True, "participant_count": 1 + len(people)}
        self.voice.begin(self.account, CLUB, 7)
        for p in (person(ME),) + people:
            self.voice.person(self.account, 7, p)
        self.answer({"@type": "text", "text": "{}"})
        self.assertEqual(self.rooms[-1].told[-1], ("joined", "{}"))
        self.rooms[-1].changed("state", "connected")
        self.assertEqual(self.voice.now.state, "in")
        self.said.clear()

    def test_the_way_is_looked_for_for_two_minutes(self):
        self.come()
        self.rooms[-1].changed("state", "lost")
        self.assertEqual(self.said, ["The connection is gone. Trying to get it back."])
        for _ in range(50):
            if self.voice.now is None:
                break
            self.time_goes(8)
            if self.voice.now is not None:
                self.answer({"@type": "error", "code": 500, "message": "Request aborted"})
        self.assertEqual(self.now, 1000 + 16 * 8)
        self.time_goes(0.6)
        self.assertEqual(self.said, ["The connection is gone. Trying to get it back.",
                                     "The connection to the voice chat was lost."])
        self.assertEqual(len(self.asks("leaveGroupCall")), 1)

    def test_it_never_was_there(self):
        self.voice.known[1, 7] = {"id": 7, "is_active": True}
        self.voice.begin(self.account, CLUB, 7)
        while self.voice.now is not None:
            self.answer({"@type": "error", "code": 500, "message": "Request aborted"})
            self.time_goes(8)
        self.time_goes(0.6)
        self.assertEqual(self.said, ["The voice chat could not be reached."])
        # First at once, then ever more slowly: no more than that is asked.
        self.assertLess(len(self.asks("joinVideoChat")), 20)

    def test_one_that_never_holds_for_long(self):
        """It is looked for more and more slowly. One that did hold is looked
        for at once."""
        self.come()
        pauses = []
        for seconds in [3] * 7 + [40]:
            self.rooms[-1].changed("state", "lost")
            pauses.append(self.pauses[-1])
            self.time_goes(0)
            self.answer({"@type": "text", "text": "{}"})
            self.rooms[-1].changed("state", "connected")
            self.now += seconds
        self.rooms[-1].changed("state", "lost")
        self.assertEqual(pauses + [self.pauses[-1]], [0, 1, 2, 4, 8, 8, 8, 8, 0])
        self.assertEqual(set(self.said), {"The connection is gone. Trying to get it back.", "The connection is back."})

    def test_a_speaker_that_breaks(self):
        """The voice chat begins again with the same one: it may only have
        been the computer's sound that started anew. When it breaks at once
        once more, the usual one has to do, until you choose another."""
        self.come()
        for speaker in ("headset", "", ""):
            self.now += 5
            self.rooms[-1].deaf = True
            self.rooms[-1].changed("state", "lost")
            self.time_goes(0)
            self.assertEqual(self.rooms[-1].speaker, speaker)
            self.answer({"@type": "text", "text": "{}"})
            self.rooms[-1].changed("state", "connected")
        self.voice.use("speaker", "other headset")
        self.assertEqual(self.rooms[-1].told[-1], ("use", "speaker", "other headset"))
        self.rooms[-1].changed("state", "lost")
        self.time_goes(0)
        self.assertEqual(self.rooms[-1].speaker, "headset", "the settings say which one it is")

    def test_the_microphone_can_always_be_switched_off(self):
        self.come()
        self.voice.mute()
        self.assertEqual(self.said.pop(), "Microphone on.")
        self.rooms[-1].changed("state", "lost")
        self.said.clear()
        self.voice.mute()
        self.assertEqual(self.said, ["Microphone off."])
        self.time_goes(0)
        self.assertEqual(self.asks("joinVideoChat")[-1]["join_parameters"]["is_muted"], True)
        self.assertEqual(self.rooms[-1].told[0], ("mute", True))

    def test_what_you_do_while_the_connection_is_gone(self):
        """Telegram does not let you speak; and you are somebody else there
        from now on, which must not begin it a second time."""
        self.come()
        self.rooms[-1].changed("state", "lost")
        self.voice.mute()
        self.asked[-1][1]({"@type": "error", "code": 400, "message": "GROUPCALL_FORBIDDEN"})
        self.assertTrue(self.voice.now.muted)
        self.assertIn("Your microphone stays off.", self.said[-1])
        self.voice.speak_as(user_id(BOB))
        self.time_goes(0)
        self.assertEqual(len(self.rooms), 2)
        self.assertEqual(self.asks("joinVideoChat")[-1]["participant_id"], user_id(BOB))

    def test_an_answer_that_comes_too_late(self):
        """You chose somebody else to be there as, meanwhile."""
        self.come()
        self.voice.speak_as(user_id(ME))
        self.voice.speak_as(user_id(ME))
        first, second = self.rooms[-2:]
        self.answer({"@type": "error", "code": 400, "message": "GROUPCALL_FORBIDDEN"}, -2)
        self.assertIsNotNone(self.voice.now, "the old one took us out")
        self.answer({"@type": "text", "text": "new"})
        self.assertIn(("stop",), first.told)
        self.assertNotIn("joined", [t[0] for t in first.told])
        self.assertEqual(second.told[-1], ("joined", "new"))
        first.changed("state", "lost")
        self.assertEqual(self.voice.now.room, second)

    def test_who_comes_and_goes(self):
        self.come(person(ALICE))
        self.voice.person(self.account, 7, person(BOB))
        self.time_goes(1)
        self.assertEqual(self.said, [], "Bob was there before, and is only told now")
        self.voice.person(self.account, 7, person(BOB, order=""))
        self.time_goes(5)
        self.voice.person(self.account, 7, person(BOB))
        self.voice.person(self.account, 7, person(ALICE, order=""))
        self.assertEqual(self.said, [])
        self.time_goes(1.5)
        self.assertEqual(self.said, ["Bob came. Alice left."])
        self.assertIn(("forget", 2000 + ALICE), self.rooms[-1].told)

    # ----- as one stream -----
    def comes_as_stream(self, me, **more):
        """You are in one that comes as a stream; me: what Telegram says of you."""
        self.voice.known[1, 7] = dict({"id": 7, "is_active": True, "is_joined": True, "participant_count": 2}, **more)
        self.voice.begin(self.account, CLUB, 7)
        for p in (me, person(ALICE, volume_level=5000)):
            self.voice.person(self.account, 7, p)
        self.rooms[-1].changed("state", "stream")

    def kinds(self):
        """What there was: a "room", a "stream" or a "film"."""
        return ["room" if r.film is None else "film" if r.film else "stream" for r in self.rooms]

    def test_a_stream(self):
        listener = person(ME, can_unmute_self=False)
        self.comes_as_stream(listener)
        self.assertEqual(self.kinds(), ["room", "stream"])
        self.assertIn(("stop",), self.rooms[0].told)
        self.assertEqual(self.rooms[1].speaker, "headset")
        self.assertIn(("volume", 2000 + ALICE, 0.5), self.rooms[1].told)
        self.assertEqual(self.said, ["You are in. 2 people. You may only listen. Alt+A raises your hand."])
        # You may speak: once more in, and there is no word of it.
        self.said.clear()
        self.voice.person(self.account, 7, dict(listener, can_unmute_self=True))
        self.assertEqual(self.kinds(), ["room", "stream", "room"])
        self.assertIn(("stop",), self.rooms[1].told)
        self.rooms[-1].changed("state", "connected")
        self.assertEqual(self.said, ["You may speak now. Alt+A switches your microphone on."])
        self.voice.person(self.account, 7, dict(listener, can_unmute_self=True, is_hand_raised=False))
        self.assertEqual(len(self.rooms), 3)

    def test_who_may_speak_and_gets_a_stream(self):
        """They get in once more, but not for ever."""
        self.comes_as_stream(person(ME))
        self.assertEqual(self.kinds(), ["room", "room"])
        self.assertEqual(self.said, [])
        self.rooms[-1].changed("state", "stream")
        self.assertEqual(self.kinds(), ["room", "room", "stream"])
        self.assertEqual(self.said, ["You are in. 2 people. You only listen."])
        self.assertEqual(self.voice.mute_words(self.voice.now), "")
        self.voice.person(self.account, 7, person(ME, volume_level=9000))
        self.voice.mute()
        self.assertEqual(self.said[1:], ["You can only listen at the moment."])
        self.assertEqual(len(self.rooms), 3)
        # When you may not speak for a while, it is tried again after that.
        self.voice.person(self.account, 7, person(ME, can_unmute_self=False))
        self.assertEqual(self.voice.mute_words(self.voice.now), "Raise your hand")
        self.voice.person(self.account, 7, person(ME))
        self.assertEqual(self.kinds(), ["room", "room", "stream", "room"])

    def test_you_may_speak_while_the_connection_is_gone(self):
        """It is looked for again anyway: so you don't get in twice."""
        self.comes_as_stream(person(ME, can_unmute_self=False))
        self.rooms[-1].changed("state", "lost")
        self.voice.person(self.account, 7, person(ME))
        self.assertEqual(self.kinds(), ["room", "stream"])
        self.time_goes(1)
        self.assertEqual(self.kinds(), ["room", "stream", "room"])
        self.rooms[-1].changed("state", "connected")
        self.time_goes(1)
        self.assertEqual(len(self.asks("joinVideoChat")), 2)
        self.assertIsNotNone(self.voice.now.room)

    def test_your_microphone_was_on(self):
        """The connection is lost while you speak, and then Telegram lets you
        only listen: you must know that nobody hears you."""
        self.come()
        self.voice.mute()
        self.rooms[-1].changed("state", "lost")
        self.said.clear()
        self.time_goes(1)
        self.rooms[-1].changed("state", "stream")
        self.assertEqual(self.said, [])
        self.assertFalse(self.asks("joinVideoChat")[-1]["join_parameters"]["is_muted"])
        self.rooms[-1].changed("state", "stream")
        self.assertEqual(self.said, ["Your microphone is off now.", "The connection is back."])
        self.assertTrue(self.voice.now.muted)
        self.assertTrue(self.asks("toggleGroupCallParticipantIsMuted")[-1]["is_muted"], "the others see that it is off")

    def test_a_film(self):
        """Another program sends."""
        self.comes_as_stream(person(ME), is_rtmp_stream=True)
        self.assertEqual(self.kinds(), ["room", "film"])
        self.assertEqual(self.said, ["You are in. 2 people. You only listen."])
        self.said.clear()
        for value in (True, False, False, True):
            self.rooms[-1].changed("sends", value)
        self.assertEqual(self.said, ["Nothing is sent at the moment. It begins by itself."])
        self.voice.mute()
        self.assertEqual(self.said[1:], ["Nobody can speak here. Another program sends what you hear."])

    def test_an_admin_switches_your_microphone_off(self):
        self.come()
        self.voice.mute()
        self.voice.person(self.account, 7, person(ME, is_muted_for_all_users=False))
        self.said.clear()
        self.voice.person(self.account, 7, person(ME, can_unmute_self=False))
        self.assertEqual(self.said, ["An admin has switched your microphone off. Alt+A raises your hand."])
        self.assertEqual(self.rooms[-1].told[-1], ("mute", True))
        self.assertTrue(self.voice.now.muted)
        self.voice.mute()
        self.assertTrue(self.asks("toggleGroupCallParticipantIsHandRaised")[0]["is_hand_raised"])
        self.assertTrue(self.voice.now.muted)


if __name__ == "__main__":
    unittest.main()
