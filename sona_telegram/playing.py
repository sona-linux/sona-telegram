# Sona Telegram: what plays: voice messages, music and the sound of
# videos, here in the window, with a row of buttons for them, as in
# Unigram: Pause, ten seconds back and on, Speed, Stop. After a voice
# message the next one plays, when you did not hear it yet.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import os
import shutil

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import config, keys, notices, wording  # noqa: E402
from .model import attachment, is_voice, was_played  # noqa: E402
from .shared import PLAYS, can_play  # noqa: E402
from .widgets import Buttons, button, label, strip  # noqa: E402

SPEEDS = [1.0, 1.5, 2.0]


class Playing:
    """The player, and files that are opened or saved (a part of
    window.Window)."""

    def player_bar(self):
        self.now_playing = None         # the message that plays
        bar = Gtk.Box(spacing=8)
        self.playing_words = label("", wrap=False)
        self.playing_words.set_ellipsize(3)
        bar.pack_start(self.playing_words, True, True, 0)
        self.player_buttons = Buttons("Player")
        put = self.player_buttons.put
        self.player_pause = put(button("Pause", self.key_play_pause, keys.shortcut("play_pause")))
        put(button("10 seconds back", self.key_seek_back, keys.shortcut("seek_back")))
        put(button("10 seconds on", self.key_seek_forward, keys.shortcut("seek_forward")))
        self.player_speed = put(button("Speed", self.key_play_speed, keys.shortcut("play_speed")))
        put(button("Stop playing", self.key_stop_player, keys.shortcut("stop_player")))
        bar.pack_start(strip(self.player_buttons), False, False, 0)
        bar.set_border_width(6)
        bar.show_all()
        bar.set_no_show_all(True)
        bar.hide()
        self.player_box = bar
        return bar

    # ----- playing -----
    def play_here(self, m, quiet=False):
        """A voice message, music, or the sound of a video. While it
        plays: pauses it, and goes on, as in Unigram."""
        if self.plays_now(m) and not quiet:
            self.key_play_pause()
            return
        what = "story" if m.get("@story") else PLAYS.get((m.get("content") or {}).get("@type"), "sound")
        speed = self.app.settings["speed"] if is_voice(m) else 1.0

        def ended(fine):
            self.now_playing = None
            self.playing_changed()
            if not fine:
                # A kind of sound that nothing here knows.
                self.announce("The %s can't be played here." % what)
                self.open_attachment(m)
                return
            following = self.next_voice(m)
            if following is not None:
                self.play_here(following, quiet=True)
                return
            self.announce("End of the %s." % what)

        def play(path, _name):
            self.app.player.set_speed(speed)
            if self.app.player.play(path, ended):
                notices.test_log("PLAY", path)
                self.now_playing = m
                self.playing_changed()
                if not quiet:
                    self.announce("Playing. Escape stops.")
                self.was_opened(m)
            else:
                self.announce("The %s can't be played: GStreamer is missing." % what)
        self.with_file(m, play)

    def was_opened(self, m, account=None):
        """Telegram hears it, and who sent it can see it. (A story has no
        number here: that you saw it was told already.)"""
        if m["id"]:
            (account or self.app.account).client.request({
                "@type": "openMessageContent", "chat_id": m["chat_id"], "message_id": m["id"]})

    def plays_now(self, m):
        """Whether this message, or story, is the one that plays, or is
        paused."""
        def which(x):
            return x["chat_id"], x["id"], x.get("@story")
        return bool(self.app.player.playing and self.now_playing) and which(self.now_playing) == which(m)

    def next_voice(self, m):
        """The voice message after this one, when it is new too."""
        if not is_voice(m) or m.get("chat_id") != self.current_chat or m.get("is_outgoing"):
            return None
        later = [x for x in self.model.sorted_messages() if x["id"] > m["id"]]
        if later and is_voice(later[0]) and not later[0].get("is_outgoing") and not was_played(later[0]):
            return later[0]
        return None

    def stop_playing(self):
        """Stops what plays; whether something did."""
        stopped = self.app.player.stop()
        self.now_playing = None
        self.playing_changed()
        return stopped

    def playing_changed(self):
        """The player's buttons, and the Play buttons that say Stop playing
        while something plays."""
        player = self.app.player
        focus = self.get_focus()
        inside = focus is not None and focus.is_ancestor(self.player_box)
        self.player_box.set_visible(player.playing)
        if player.playing:
            self.playing_words.set_text("Playing: " + self.what_plays(self.now_playing or {}))
            self.player_pause.set_label("Go on" if player.paused else "Pause")
            self.player_speed.set_label("Speed: %s" % self.speed_words(player.speed))
        elif inside:
            self.focus_right()
        for b, plain, stop in ((self.play_button, "Play", "Stop playing"),
                               (getattr(self, "media_play_button", None), "_Play", "Stop _playing")):
            text = stop if player.playing else plain
            if b is not None and b.get_label() != text:
                b.set_label(text)
                b.set_use_underline(plain.startswith("_"))
        if self.current_chat:
            self.update_message_buttons()
        self.update_story_buttons()

    def what_plays(self, m):
        content = m.get("content") or {}
        kind = content.get("@type", "")
        if m.get("@story"):
            return self.story_poster_words(m["chat_id"])
        if kind == "messageAudio":
            return wording.audio_name(content.get("audio") or {})
        if kind == "messageDocument":
            return (content.get("document") or {}).get("file_name") or "a file with no name"
        return "%s, %s" % (wording.big(PLAYS.get(kind, "")), wording.sender_words(m, self.model))

    def play_clicked(self):
        """The Play button of a chat: plays the selected voice message,
        music or video, or stops it."""
        if self.stop_playing():
            self.announce("Stopped.")
            return
        m = self.need_message()
        if m is None:
            return
        if can_play(m):
            self.play_here(m)
        else:
            self.announce("Only voice messages, music and the sound of videos play here.")

    def plays(self):
        if not self.app.player.playing:
            self.announce("Nothing is playing.")
        return self.app.player.playing

    def key_play_pause(self):
        player = self.app.player
        if self.plays():
            player.pause(not player.paused)
            self.playing_changed()
            self.announce("Paused." if player.paused else "Playing.")

    def key_stop_player(self):
        if self.plays():
            self.stop_playing()
            self.announce("Stopped.")

    @staticmethod
    def speed_words(speed):
        return {1.0: "normal", 1.5: "one and a half times", 2.0: "twice as fast"}.get(speed, "%g times" % speed)

    def key_play_speed(self):
        old = self.app.settings["speed"]
        new = SPEEDS[(SPEEDS.index(old) + 1) % len(SPEEDS)] if old in SPEEDS else 1.0
        self.app.settings["speed"] = new
        if self.app.player.playing:
            self.app.player.set_speed(new)
            self.playing_changed()
        self.announce("Speed: %s." % self.speed_words(new))

    def key_seek_forward(self):
        self.seek(10)

    def key_seek_back(self):
        self.seek(-10)

    def seek(self, by):
        if self.plays():
            self.announce(wording.duration_words(self.app.player.jump(by)))

    # ----- the file of a message -----
    def with_file(self, m, then, stays=False):
        """then(path, name) when the file is here. stays: also when you have
        gone to another of your accounts meanwhile."""
        f, name = attachment(m)
        if not f:
            self.announce("This message has no attachment.")
            return
        local = f.get("local") or {}
        if local.get("is_downloading_completed") and os.path.exists(local.get("path", "")):
            then(local["path"], name)
            return
        size = f.get("size") or f.get("expected_size") or 0
        self.announce("Downloading%s." % (", " + wording.size_words(size) if size > 5e6 else ""))
        account, number = self.app.account, f.get("id")
        if size > 5e6:
            self.watch_download(account, number, size, stays)

        def answer(result):
            self.downloading.pop((account, number), None)
            if result.get("@type") == "error":
                self.announce("It could not be downloaded. " + wording.error_words(result))
                return
            path = (result.get("local") or {}).get("path", "")
            if path and os.path.exists(path):
                then(path, name)
            else:
                self.announce("It could not be downloaded.")
        (account.client if stays else self.app.client).request({
            "@type": "downloadFile", "file_id": number, "priority": 16, "offset": 0, "limit": 0, "synchronous": True},
            answer)

    def watch_download(self, account, number, size, stays):
        """Says how far a large download is, now and then."""
        key = account, number
        self.downloading[key] = 0           # as many percent were told

        def tell():
            if account not in self.app.accounts or not stays and account is not self.app.account:
                self.downloading.pop(key, None)
            if key not in self.downloading:
                return False
            got = ((account.model.files.get(number) or {}).get("local") or {}).get("downloaded_size", 0) * 100 // size
            if got > self.downloading[key]:
                self.downloading[key] = got
                self.announce("%d percent downloaded." % got)
            return True
        GLib.timeout_add_seconds(10, tell)

    def key_open_attachment(self):
        """The Open button: of a video, that shows its picture too."""
        m = self.need_message()
        if m is not None:
            (self.open_attachment if can_play(m) else self.open_message)(m)

    def open_attachment(self, m):
        account = self.app.account

        def opened(path, name):
            notices.test_log("OPEN", name)
            if notices.start(["xdg-open", path]):
                self.announce("Opening %s." % name)
                # What goes away after it was opened is taken away by Telegram:
                # the program that shows it needs a moment to read it first.
                GLib.timeout_add_seconds(3 if m.get("self_destruct_type") else 0, tell)
            else:
                self.announce("There is no program to open it.")

        def tell():
            self.was_opened(m, account)
            return False
        self.with_file(m, opened)

    def key_save(self):
        found = [m for m in self.acted_on() if attachment(m)[0]]
        if not found:
            if self.selected_message() is not None:
                self.announce("This message has no attachment.")
            return
        if not all(m.get("can_be_saved", True) for m in found):
            self.announce("This can't be saved: whoever sent it, or this chat, does not allow it.")
            return
        for m in found:
            self.save_attachment(m)

    def save_attachment(self, m):
        def save(path, name):
            folder = config.downloads_dir()
            try:
                os.makedirs(folder, exist_ok=True)
                base, ext = os.path.splitext(os.path.basename(name) or "file")
                target = os.path.join(folder, base + ext)
                n = 2
                while os.path.exists(target):
                    target = os.path.join(folder, "%s (%d)%s" % (base, n, ext))
                    n += 1
                shutil.copyfile(path, target)
            except OSError as e:
                self.announce("It could not be saved: %s." % e.strerror)
                return
            notices.test_log("SAVED", target)
            self.app.downloads.add(target)
            self.announce("Saved in %s as %s." % (os.path.basename(folder) or folder, os.path.basename(target)))
        self.with_file(m, save, stays=True)
