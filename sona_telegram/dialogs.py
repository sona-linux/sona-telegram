# Sona Telegram: the windows that ask something: a question, a text, some
# chats, a time, a form with several boxes.
#
# Every box has its name, the first one has the keyboard, Enter does what
# the window is for, and Escape does nothing at all.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import datetime
import os
import re

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, GObject, Gtk  # noqa: E402

from . import notices, wording  # noqa: E402
from .widgets import TextRow, choice_box, describe, focus_list, label, read_only_text, scrolled  # noqa: E402

OK, CANCEL = Gtk.ResponseType.OK, Gtk.ResponseType.CANCEL
CAN_ANNOUNCE = "announcement" in GObject.signal_list_names(Atk.Object)


def parse_time(words):
    """(hour, minute) of a time as people type it: 3:05 PM, 15:05, 3pm."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:. ]?(\d{2}))?\s*([ap])?\.?\s*m?\.?\s*", (words or "").lower())
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3):
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if m.group(3) == "p" else 0)
    return (hour, minute) if hour < 24 and minute < 60 else None


class Dialogs:
    """What a window says and asks (a part of window.Window, and of the
    windows of a call and of a voice chat)."""

    put_back = None         # see switched() in pages.py

    def announce(self, text):
        """Said by the screen reader, in its own voice."""
        if not text:
            return
        notices.test_log("SAY", text)
        if CAN_ANNOUNCE:
            self.get_accessible().emit("announcement", text)
        else:
            notices.speak(text)

    def copy(self, text):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_text(text, -1)
        clip.store()
        notices.test_log("COPIED", text)

    def on_focus(self, window, widget):
        """For the tests: where the keyboard is, as a screen reader reads
        it. In a window that is not in front it is nowhere."""
        if os.environ.get("SONA_TELEGRAM_TEST_LOG") and widget is not None and window.is_active():
            acc = widget.get_accessible()
            line = "%s|%s" % (acc.get_role().value_nick.replace("-", " "), acc.get_name() or "")
            if widget.get_tooltip_text():
                line += "|" + widget.get_tooltip_text()
            notices.test_log("FOCUS", line)

    def dialog(self, d):
        d.connect("set-focus", self.on_focus)
        d.connect("notify::is-active", lambda d, _p: d.is_active() and self.on_focus(d, d.get_focus()))
        return d

    def answer_of(self, d):
        """What was answered in a window. What is asked of Telegram in the
        meantime is not for the box that opened it (see switched() in
        pages.py)."""
        back, self.put_back = self.put_back, None
        answer = d.run()
        self.put_back = back
        return answer

    def new_dialog(self, title, ok=None, cancel="_Cancel"):
        """A window with its buttons; ok: the words of the one for Enter."""
        d = self.dialog(Gtk.Dialog(title=title, transient_for=self, modal=True))
        d.add_button(cancel, CANCEL)
        if ok:
            d.add_button(ok, OK)
            d.set_default_response(OK)
        d.set_default_size(460, -1)
        box = d.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)
        return d, box

    def question(self, words, more="", buttons=(("_Yes", 1),)):
        """Asks; the number of the button, or 0. Cancel has the keyboard."""
        notices.test_log("ASK", " ".join((words + " " + more).split()))
        d = self.dialog(Gtk.MessageDialog(transient_for=self, modal=True,
                                          message_type=Gtk.MessageType.QUESTION, text=words))
        if more:
            d.format_secondary_text(more)
        for text, number in buttons:
            d.add_button(text, number)
        d.add_button("_Cancel", CANCEL)
        d.set_default_response(CANCEL)
        d.get_widget_for_response(CANCEL).grab_focus()
        answer = self.answer_of(d)
        d.destroy()
        return answer if answer > 0 else 0

    def text_dialog(self, title, text):
        """Words to read, line by line."""
        notices.test_log("TEXT", " ".join(text.split()))
        d, box = self.new_dialog(title, cancel="_Close")
        d.set_default_size(560, 420)
        tv, sc = read_only_text(title, text)
        box.pack_start(sc, True, True, 0)
        d.show_all()
        tv.grab_focus()
        self.answer_of(d)
        d.destroy()

    def ask_text(self, title, name, value="", ok="_OK", about="", many_lines=False):
        """One text, or None."""
        got = self.form(title, [("long" if many_lines else "text", "text", name, value)], ok, about)
        return None if got is None else got["text"]

    def form(self, title, fields, ok="_Save", about="", check=None):
        """Several boxes: (kind, key, name, value, more...). Kinds: text,
        password, number, long (several lines), check, choice (more: its
        choices), note (only words). check(values) says what is wrong, or
        "". The values by their keys, or None."""
        d, box = self.new_dialog(title, ok)
        if about:
            box.pack_start(label(about), False, False, 0)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        inner = scrolled(grid) if len(fields) > 9 else grid
        if inner is not grid:
            inner.set_min_content_height(420)
        box.pack_start(inner, True, True, 0)
        gets, first = {}, None
        for n, field in enumerate(fields):
            kind, key, name, value = field[:4]
            if kind == "note":
                grid.attach(label(name), 0, n, 2, 1)
                continue
            if kind == "check":
                w = Gtk.CheckButton(label=name)
                w.set_active(bool(value))
                if len(field) > 4:
                    describe(w, about=field[4])
                gets[key] = w.get_active
                grid.attach(w, 0, n, 2, 1)
            else:
                lab = label(name + ":", wrap=False)
                grid.attach(lab, 0, n, 1, 1)
                shown = w = None
                if kind == "choice":
                    w = shown = choice_box(name, field[4], value)
                    gets[key] = w.get_active_id
                elif kind == "long":
                    w = Gtk.TextView()
                    w.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
                    w.set_accepts_tab(False)
                    w.get_buffer().set_text(value or "")
                    shown = scrolled(w, height=90)
                    shown.set_hexpand(True)
                    gets[key] = (lambda b: lambda: b.get_text(b.get_start_iter(), b.get_end_iter(), False))(
                        w.get_buffer())
                else:
                    w = shown = Gtk.Entry()
                    w.set_text(str(value if value is not None else ""))
                    w.set_hexpand(True)
                    w.set_activates_default(True)
                    if kind == "password":
                        w.set_visibility(False)
                        w.set_input_purpose(Gtk.InputPurpose.PASSWORD)
                    if len(field) > 4 and field[4]:
                        w.set_placeholder_text(field[4])
                        describe(w, about=field[4])
                    gets[key] = w.get_text
                if kind != "choice":
                    w.get_accessible().set_name(name)
                lab.set_mnemonic_widget(w)
                grid.attach(shown, 1, n, 1, 1)
            first = first or w
        wrong = label("")
        box.pack_start(wrong, False, False, 0)
        d.show_all()
        if first is not None:
            first.grab_focus()
        out = None
        while self.answer_of(d) == OK:
            values = {k: get() for k, get in gets.items()}
            words = check(values) if check else ""
            if not words:
                out = values
                break
            wrong.set_text(words)
            self.announce(words)
        d.destroy()
        return out

    def choose(self, title, items, ok="_OK", many=False, comment="", chosen=(), name="Choose", checks=(), rank=None,
               none=False):
        """Some of a list of (key, words), or None. With many, Space
        chooses several; otherwise Enter takes the one it is on. comment:
        the name of a box for words to go with it. rank(words): the keys
        that fit, the best first, instead of those with the words in them.
        checks: (key, words) of boxes to tick. none: you may choose nothing
        at all. Returns keys; with a comment or checks (keys, words,
        {check: on})."""
        d, box = self.new_dialog(title, ok)
        d.set_default_size(460, 520)
        find = Gtk.SearchEntry()
        find.get_accessible().set_name("Search")
        find.set_placeholder_text("Search")
        lst = Gtk.ListBox()
        lst.set_selection_mode(Gtk.SelectionMode.BROWSE)
        lst.get_accessible().set_name(name)
        picked = set(chosen)
        words_of, place_of, best = {}, {}, {}
        box.pack_start(find, False, False, 0)
        box.pack_start(scrolled(lst), True, True, 0)
        count = label("")
        if many:
            describe(lst, about="Space chooses, or not.")
            box.pack_start(count, False, False, 0)
        entry = Gtk.Entry()
        if comment:
            entry.set_placeholder_text(comment)
            entry.get_accessible().set_name(comment)
            entry.set_activates_default(True)
            box.pack_start(entry, False, False, 0)
        ticks = {}
        for key, words in checks:
            ticks[key] = Gtk.CheckButton(label=words)
            box.pack_start(ticks[key], False, False, 0)

        def redo(row):
            words = words_of[row.key]
            row.set_text(words + ", chosen" if row.key in picked else words)

        def add(key, words):
            if key in words_of:
                return
            words_of[key] = words
            place_of[key] = len(place_of)
            row = TextRow(key, words)
            redo(row)
            row.show_all()
            lst.add(row)

        def shown(row):
            typed = find.get_text().strip().lower()
            if not typed or row.key in picked:
                return True
            return row.key in best if rank else typed in words_of[row.key].lower()

        def place(row):
            return best.get(row.key, len(best)), place_of[row.key]

        def toggle(row):
            if row is None:
                return
            picked.symmetric_difference_update({row.key})
            redo(row)
            count.set_text("%d chosen" % len(picked) if picked else "")
            self.announce(("Chosen. " if row.key in picked else "Not chosen. ") + "%d in all." % len(picked))

        def activated(_l, row):
            if many:
                toggle(row)
            else:
                picked.clear()
                picked.add(row.key)
                d.response(OK)

        def key(_w, event):
            pressed = Gdk.keyval_name(event.keyval)
            if pressed == "space" and many:
                toggle(lst.get_selected_row())
                return True
            if pressed in ("Tab", "ISO_Left_Tab"):
                # Out of the list, instead of through its rows.
                if pressed == "Tab":
                    (entry if comment else next(iter(ticks.values()), None)
                     or d.get_widget_for_response(OK)).grab_focus()
                else:
                    find.grab_focus()
                return True
            letter = chr(Gdk.keyval_to_unicode(event.keyval) or 0)
            if letter.isalnum() and not event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
                find.grab_focus()
                find.set_text(find.get_text() + letter)
                find.set_position(-1)
                return True
            return False

        def searched(*_):
            typed = find.get_text().strip()
            if rank:
                best.clear()
                best.update({k: n for n, k in enumerate(rank(typed) if typed else [])})
                lst.invalidate_sort()
            lst.invalidate_filter()
            if typed:
                self.announce("%d found." % sum(1 for r in lst.get_children() if shown(r)))

        def leave_find(*_):
            focus_first()
            return True

        def focus_first():
            row = next((r for r in lst.get_children() if shown(r)), None)
            if row is not None:
                lst.select_row(row)
                row.grab_focus()
        for one, words in items:
            add(one, words)
        lst.set_filter_func(shown)
        if rank:
            lst.set_sort_func(lambda a, b: (place(a) > place(b)) - (place(a) < place(b)))
        lst.connect("row-activated", activated)
        lst.connect("key-press-event", key)
        find.connect("search-changed", searched)
        find.connect("activate", leave_find)
        find.connect("key-press-event", lambda _w, e: Gdk.keyval_name(e.keyval) == "Down" and leave_find())
        d.show_all()
        focus_list(lst)
        if not lst.get_children():
            find.grab_focus()
        answer = None
        while self.answer_of(d) == OK:
            if not many:
                # Enter in the list presses the button: it means the row you
                # are on, whatever was chosen before.
                row = lst.get_selected_row()
                if row is not None and not shown(row):
                    focus_first()       # the search hid it: hear another one first
                    continue
                picked.clear()
                picked.update({row.key} if row is not None else ())
            if picked or none or many and not items:
                answer = [k for k in words_of if k in picked]
                break
            self.announce("Choose at least one. Space chooses." if many else "There is nothing to choose.")
        said = entry.get_text().strip()
        ticked = {key: w.get_active() for key, w in ticks.items()}
        d.destroy()
        if answer is None:
            return None
        return (answer, said, ticked) if comment or checks else answer

    # ----- chats and people to choose from -----
    def chat_items(self, only=None, first=()):
        """Your chats to choose from: those in first, Saved Messages, the
        others."""
        m = self.model
        mine = [i for i in m.chats if m.me and m.user_of(i) == m.me and not m.is_secret(i)]
        out = dict.fromkeys([i for i in first if i in m.chats] + mine + m.listed("main") + m.listed("archive"))
        return [(i, ", ".join(x for x in (m.chat(i), m.kind_words(i)) if x))
                for i in out if only is None or only(i)]

    def choose_chats(self, title, ok, many=True, comment="", only=None):
        return self.choose(title, self.chat_items(only), ok, many=many, comment=comment, name="Chats")

    def where_to(self, title, ok, then, many=False, comment="", checks=()):
        """Where something goes: a chat you may write in, or a contact you
        have no chat with yet. then(chat ids, your words, checks); False,
        when nothing was chosen."""
        m = self.model
        there = {m.user_of(i) for i in m.listed("main") + m.listed("archive") if not m.is_secret(i)}
        others = [u for u in m.contacts if u not in there and (u not in m.chats or not m.can_write(u))]
        got = self.choose(title, self.chat_items(lambda c: not m.can_write(c)) + [
            (("user", u), words) for u, words in self.user_items(others)], ok, many=many, comment=comment,
            checks=checks, name="Chats")
        chosen, said, ticked = got if got and (comment or checks) else (got, "", {})
        if not chosen:
            return False
        chats = [k for k in chosen if not isinstance(k, tuple)]
        new = [k[1] for k in chosen if isinstance(k, tuple)]

        def made(chat=None):
            if chat:
                chats.append(chat["id"])
            if new:
                self.ask({"@type": "createPrivateChat", "user_id": new.pop(), "force": False}, made)
            else:
                then(chats, said, ticked)
        made()
        return True

    def user_items(self, ids):
        m = self.model
        known = [i for i in ids if i in m.users and i != m.me]
        known.sort(key=lambda i: m.user(i).lower())
        return [(i, "%s, %s" % (m.user(i), wording.status_words(m.users[i].get("status")))) for i in known]

    def choose_time(self, title, ok, about="", at=0, days=366):
        """A day and a time in the future, as a number of seconds, or None.
        at: what is there first; else the next hour. days: how many there
        are to choose from."""
        now = datetime.datetime.now()
        choices = []
        for n in range(days):
            day = (now + datetime.timedelta(days=n)).date()
            name = "Today" if n == 0 else "Tomorrow" if n == 1 else \
                "%s, %s" % (day.strftime("%A"), wording.date_words(day, now.date()))
            choices.append((day.isoformat(), name))
        soon = datetime.datetime.fromtimestamp(at) if at > now.timestamp() else \
            (now + datetime.timedelta(hours=1)).replace(minute=0)
        found = {}

        def check(values):
            at = parse_time(values["time"])
            if at is None:
                return "Type a time, like 3:05 PM or 15:05."
            day = datetime.date.fromisoformat(values["day"])
            when = datetime.datetime.combine(day, datetime.time(*at))
            if when <= datetime.datetime.now() + datetime.timedelta(seconds=10):
                return "That time has passed. Choose a later one."
            found["when"] = int(when.timestamp())
            return ""
        got = self.form(title, [("choice", "day", "Day", soon.date().isoformat(), choices),
                                ("text", "time", "Time", wording.clock(soon), "Like 3:05 PM")],
                        ok, about, check)
        return found["when"] if got else None

    def choose_files(self, title, kinds=None, many=True):
        """Files from this computer; kinds: (words, [mime types])."""
        d = self.dialog(Gtk.FileChooserDialog(title=title, transient_for=self, modal=True,
                                              action=Gtk.FileChooserAction.OPEN))
        d.add_button("_Cancel", CANCEL)
        d.add_button("_Choose", OK)
        d.set_default_response(OK)
        d.set_select_multiple(many)
        if kinds:
            words, types = kinds
            f = Gtk.FileFilter()
            f.set_name(words)
            for t in types:
                f.add_mime_type(t)
            d.add_filter(f)
            every = Gtk.FileFilter()
            every.set_name("All files")
            every.add_pattern("*")
            d.add_filter(every)
        if getattr(self, "last_folder", None):
            d.set_current_folder(self.last_folder)
        answer = self.answer_of(d)
        paths = d.get_filenames() if answer == OK else []
        self.last_folder = d.get_current_folder()
        d.destroy()
        return paths
