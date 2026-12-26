# Sona Telegram: pages on the right side: the settings, contacts, a group's
# members... Each is made when it is opened, from its title and a function
# that puts its parts in. Escape, or Back, goes to what was there before,
# with the keyboard where it was.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, Gtk  # noqa: E402

from . import keys, menus, notices  # noqa: E402
from .widgets import (Buttons, TextRow, button, choice_box, describe, enter, focus_list, label,  # noqa: E402
                      read_only_text, scrolled, strip, tab_stops, take_row, visible_rows)

KEPT = ("page", "media", "info")        # on the right side: Escape comes back to them, as they were


class PageList(Gtk.Box):
    """A list on a page, with a search box when it is long, and the
    buttons of the selected row under it. Its one Tab stop is the row."""

    def __init__(self, window, name, items, open_row=None, entries=None, buttons=(), empty="Nothing here.",
                 search=False, more=None):
        """items: (key, words). open_row(key): Enter. entries(key): its
        menu; without it, the menu has the buttons. buttons: (words,
        do(key), key's name). more(): when you come near the end."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.window, self.name = window, name
        self.open_row, self.entries, self.more = open_row, entries, more
        self.list = Gtk.ListBox()
        self.list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.list.get_accessible().set_name(name)
        self.type_into = None       # what a letter goes into that is typed in the list
        self.placeholder = label(empty)
        self.placeholder.show()
        self.list.set_placeholder(self.placeholder)
        self.find = None
        if search:
            self.find = Gtk.SearchEntry()
            self.find.set_placeholder_text("Search")
            self.find.get_accessible().set_name("Search " + name.lower())
            self.find.connect("search-changed", lambda *_: self.searched())
            self.find.connect("activate", lambda *_: self.focus())
            self.find.connect("key-press-event", lambda _w, e: Gdk.keyval_name(e.keyval) == "Down" and self.focus())
            self.pack_start(self.find, False, False, 0)
            self.list.set_filter_func(self.shown)
            self.type_into = self.find
        self.pack_start(scrolled(self.list), True, True, 0)
        self.list.connect("row-activated", lambda _l, r: self.open_row and self.open_row(r.key))
        self.list.connect("key-press-event", self.pressed)
        self.list.connect("focus-in-event", self.empty_said)
        self.list.connect("focus", self.tab_in)
        self.list.connect("row-selected", self.near_end)
        if entries or buttons:
            menus.on_menu_key(self.list, self.row_menu)
        self.buttons = Buttons("The selected one")
        for text, do, *key in buttons:
            self.buttons.put(button(text, lambda do=do: self.with_key(do), key[0] if key else ""))
        if entries:
            self.buttons.put(button("More", self.options, "The menu key or Shift+F10"))
        if self.buttons.get_children():
            self.pack_start(strip(self.buttons), False, False, 0)
            self.buttons.show_all()
            self.buttons.set_no_show_all(True)
        for key, words in items:
            self.put(key, words)
        self.settle()
        self.set_vexpand(True)

    def settle(self):
        """An empty list can have the keyboard, so that its words are
        read; and there is nothing for its buttons to do."""
        empty = not self.list.get_children()
        if not empty and self.list.is_focus():
            focus_list(self.list)
        self.list.set_can_focus(empty)
        focus = self.window.get_focus()
        inside = focus is not None and focus.is_ancestor(self.buttons)
        self.buttons.set_visible(not empty)
        if empty and inside:
            self.list.grab_focus()

    def put(self, key, words, at=-1):
        """A row; one that is there gets the new words, and stays where it
        is. at: the place of a new one; -1 is the end."""
        row = self.row_of(key)
        if row is None:
            row = TextRow(key, words)
            row.show_all()
            self.list.insert(row, at)
            if row.get_index() == 0:
                self.settle()
        elif row.text != words:
            row.set_text(words)
        return row

    def row_of(self, key):
        return next((r for r in self.list.get_children() if r.key == key), None)

    def key(self):
        row = self.list.get_selected_row()
        return row.key if row is not None else None

    def with_key(self, do):
        if self.key() is None:
            self.window.announce("Choose something in the list first.")
        else:
            do(self.key())

    def row_menu(self):
        """The menu of the selected row: what can be done with it."""
        if self.key() is None:
            return []
        return self.entries(self.key()) if self.entries else [
            (b.get_label(), b.clicked) for b in self.buttons.usable()]

    def options(self):
        menus.popup(self.row_menu(), self.buttons)

    def take(self, key):
        """Takes a row away; the keyboard goes to the one beside."""
        row = self.row_of(key)
        if row is None:
            return
        if take_row(self.list, row) is None:
            self.settle()

    def shown(self, row):
        words = self.find.get_text().strip().lower()
        return not words or words in row.text.lower()

    def searched(self):
        self.list.invalidate_filter()
        if self.find.get_text().strip():
            self.window.announce("%d found." % len(visible_rows(self.list)))

    def focus(self):
        focus_list(self.list)
        return True

    def pressed(self, _w, event):
        """A letter in the list goes to its search box, or its answer box."""
        letter = chr(Gdk.keyval_to_unicode(event.keyval) or 0)
        if self.type_into is not None and letter.isalnum() and not event.state & (
                Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
            self.type_into.grab_focus()
            self.type_into.set_text(self.type_into.get_text() + letter)
            self.type_into.set_position(-1)
            return True
        return False

    def answers_in(self, entry):
        """What you type in the list goes into this box. With the plain
        role "list", Linda leaves the letters to the window."""
        self.type_into = entry
        self.list.get_accessible().set_role(Atk.Role.LIST)

    def tab_in(self, lst, _direction):
        """GTK's Tab passes by an empty list: then nobody would hear that
        there is nothing."""
        if lst.get_children() or lst.is_focus():
            return False
        lst.grab_focus()
        return True

    def empty_said(self, *_):
        if not self.list.get_children():
            self.window.announce(self.placeholder.get_text())
        return False

    def near_end(self, _l, row):
        if self.more and row is not None and row.get_index() >= len(self.list.get_children()) - 5:
            self.more()


class Pages:
    """Pages on the right side (a part of window.Window)."""

    def pages_part(self):
        self.pages = []             # [title, fill, where the keyboard was, as focus_place() gives it]
        self.under = []             # what is under the page on the right side; see put_under()
        self.page_box_now = self.page_body = None
        self.page_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        return self.page_holder

    # ---------- back to what was there before ----------
    def put_under(self):
        """A page is about to come on the right side: what is there now is
        kept, so that Escape goes back to it, with the keyboard where it
        was. Opened from the left side, Escape goes back there."""
        page = self.page()
        if self.place() in keys.LEFT_PLACES or page not in KEPT + ("chat",):
            self.under = [("left", None)]
        elif page == "chat":
            self.under = [("chat", self.composer.is_focus())]       # whether you were writing
        else:
            self.under.append((page, getattr(self, "keep_" + page)()))

    def is_under(self, page, chat_id):
        """This page, of this chat, is what Escape goes back to."""
        return (self.place() not in keys.LEFT_PLACES and bool(self.under) and self.under[-1][0] == page
                and self.under[-1][1]["chat"] == chat_id)

    def back_right(self):
        """Back from a page, to what it came from."""
        self.leave_focus(self.right_place)
        what, kept = self.under.pop() if self.under else ("left", None)
        if what in KEPT:
            getattr(self, "bring_" + what)(kept)
        elif what == "chat" and self.current_chat and kept and self.write_row.get_visible():
            self.show_right("chat")
            self.composer.grab_focus()
        elif what == "chat" and self.current_chat:
            self.focus_messages()
        else:
            self.show_right("chat" if self.current_chat else "none")
            self.back_to_left(at_current=False)

    def keep_page(self):
        self.pages[-1][2] = self.focus_place()
        return self.pages

    def bring_page(self, pages):
        self.pages = pages
        self.draw_page()

    def keyboard_at(self):
        """Where the keyboard is, for keyboard_to(): a row by its list
        and key, as the row itself may be made anew."""
        focus = self.get_focus()
        return (focus.get_parent(), focus.key) if isinstance(focus, TextRow) else (focus, None)

    def keyboard_to(self, place):
        """The keyboard to where it was; when that is gone, to the first
        thing on the right side."""
        w, key = place
        if isinstance(w, Gtk.ListBox):
            lst, w = w, next((r for r in visible_rows(w) if r.key == key), None)
            if w is not None:
                lst.select_row(w)
        if w is None or not w.is_visible() or not w.get_sensitive():
            self.focus_right()
            return
        w.set_can_focus(True)
        w.grab_focus()

    # ---------- the pages ----------
    def open_page(self, title, fill):
        """fill(box) puts the parts of the page into the box. A page with
        the title of the one on top takes its place: something on it
        changed, and the keyboard stays where it was."""
        if self.page() == "page" and self.pages and self.place() not in keys.LEFT_PLACES:
            self.keep_page()
            if self.pages[-1][0] == title:
                self.pages[-1][1] = fill
                self.draw_page(again=True)
                return
        else:
            self.put_under()
            self.pages = []
        self.pages.append([title, fill, None])
        self.draw_page()

    def focus_place(self):
        """Where the keyboard is on a page: (a list row's key, a name, how
        many Tab stops from the start, {list's name: its selected row's key})."""
        focus = self.get_focus()
        if focus is None:
            return None
        stops = tab_stops(self.page_body) if self.page_body is not None else []
        at = next((n for n, w in enumerate(stops) if w is focus or focus.is_ancestor(w)), 0)
        return (focus.key if isinstance(focus, TextRow) else None, focus.get_accessible().get_name() or "", at,
                {l.name: l.key() for l in self.page_lists()})

    def page_lists(self):
        """The lists on the page on top."""
        return [w for w in self.page_body.get_children() if isinstance(w, PageList)] if self.page_body else []

    def draw_page(self, again=False, stay=False):
        """Makes the page on top anew; the keyboard goes where it was. With
        stay it is elsewhere, and does not come here."""
        title, fill, place = self.pages[-1]
        self.page_clear()
        outer = self.page_box_now = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(8)
        head = Gtk.Box(spacing=8)
        heading = label(title, wrap=False)
        head.pack_start(button("Back", self.page_back, "Escape"), False, False, 0)
        head.pack_start(heading, True, True, 0)
        outer.pack_start(head, False, False, 0)
        body = self.page_body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        body.get_accessible().set_name(title)
        outer.pack_start(body, True, True, 0)
        fill(body)
        self.page_holder.pack_start(outer, True, True, 0)
        outer.show_all()
        self.show_right("page")
        if not again:
            notices.test_log("TITLE", title)
            self.announce(title)
        for one in self.page_lists() if place else ():
            # What the buttons under a list are for: the same row as before.
            row = one.row_of(place[3].get(one.name))
            if row is not None:
                one.list.select_row(row)
        if stay:
            return
        if place is None:
            self.focus_in(body)
        elif not self.focus_in(body, *place[:2]):
            # What you were on is gone, or has another name: what stands there now.
            stops = tab_stops(body)
            if not stops or not enter(stops[min(place[2], len(stops) - 1)]):
                self.focus_in(body)

    def page_clear(self):
        """Takes the parts of the page away."""
        old, self.page_box_now, self.page_body = self.page_box_now, None, None
        if old is not None:
            self.leave_focus(old)
            self.page_holder.remove(old)

    def focus_in(self, box, key=None, name=None):
        """The keyboard to the first part of a page, or to the row with
        that key, or to what has that name. A button like "Birthday:
        March 3..." is found by what stands before the colon, too."""
        found, near = [], []
        first = key is None and not name
        start = name.split(":")[0] + ":" if ":" in (name or "") else ""

        def named(w):
            words = w.get_accessible().get_name() or ""
            if first or name and words == name:
                found.append(w)
            elif start and words.startswith(start):
                near.append(w)

        def look(w):
            if not w.get_visible():
                return
            if isinstance(w, Buttons):
                # Any of them, not only the one that Tab comes to.
                for b in w.usable() if name else filter(None, [w.current]):
                    named(b)
                return
            if isinstance(w, PageList):
                if w.find is not None and name and w.find.get_accessible().get_name() == name:
                    found.append(w.find)
                rows = visible_rows(w.list)
                chosen = w.list.get_selected_row()
                if first:
                    hit = chosen if chosen in rows else rows[0] if rows else w.list
                else:
                    hit = next((r for r in rows if key is not None and r.key == key), None) or next(
                        (r for r in rows if name and r.text == name), None)
                if hit is not None:
                    found.append(hit)
                look(w.buttons)
                return
            if w.get_can_focus() and w.get_sensitive() and not isinstance(w, Gtk.ScrolledWindow):
                named(w)
                return
            if isinstance(w, Gtk.Container):
                w.forall(look)
        box.forall(look)
        if not found + near:
            return False
        w = (found + near)[0]
        if isinstance(w, TextRow):
            w.get_parent().select_row(w)
        w.set_can_focus(True)
        w.grab_focus()
        return True

    def page_back(self):
        """Back from a page: to the page before, or what was there."""
        self.pages.pop()
        if self.pages:
            self.draw_page()
        else:
            self.back_right()

    def redraw_page(self, title=None):
        """The same page again, after something on it changed."""
        if self.page() == "page" and self.pages and (title is None or self.pages[-1][0] == title):
            focus = self.get_focus()
            self.keep_page()
            self.draw_page(again=True, stay=focus is not None and not focus.is_ancestor(self.page_holder))

    def list_page(self, title, name, items, **how):
        """A page that is just a list."""
        def fill(box):
            box.pack_start(PageList(self, name, items() if callable(items) else items, **how), True, True, 0)
        self.open_page(title, fill)

    # ----- parts of a page -----
    def add_words(self, box, words):
        box.pack_start(label(words), False, False, 0)

    def add_text(self, box, name, words, height=120):
        tv, sc = read_only_text(name, words)
        tv.set_accepts_tab(False)
        sc.set_vexpand(False)
        sc.set_min_content_height(height)
        box.pack_start(sc, False, False, 0)
        return tv

    def add_button(self, box, words, do, about="", shortcut=""):
        b = button(words, do, shortcut, about)
        b.set_halign(Gtk.Align.START)
        box.pack_start(b, False, False, 0)
        return b

    def switched(self, changed, value, back):
        """A box was switched, and changed(value) does what it is for.
        back() puts the box back: when changed says False (you thought
        better of it), or Telegram refuses what it asks."""
        self.put_back = back
        try:
            if changed(value) is False:
                back()
        finally:
            self.put_back = None

    def add_check(self, box, words, on, changed, about=""):
        """changed(on) when it is switched."""
        w = Gtk.CheckButton(label=words)
        w.set_active(bool(on))
        if about:
            describe(w, about=about)

        def toggled(_w):
            now = w.get_active()

            def back():
                with w.handler_block(number):
                    w.set_active(not now)
            self.switched(changed, now, back)
        number = w.connect("toggled", toggled)
        box.pack_start(w, False, False, 0)
        return w

    def add_choice(self, box, words, choices, active, changed):
        """changed(key) when another one is chosen."""
        row = Gtk.Box(spacing=8)
        lab = label(words + ":", wrap=False)
        combo = choice_box(words, choices, active)
        lab.set_mnemonic_widget(combo)
        now = [combo.get_active_id()]

        def chosen(_c):
            was, now[0] = now[0], combo.get_active_id()

            def back():
                now[0] = was
                with combo.handler_block(number):
                    combo.set_active_id(was)
            self.switched(changed, now[0], back)
        number = combo.connect("changed", chosen)
        row.pack_start(lab, False, False, 0)
        row.pack_start(combo, False, False, 0)
        box.pack_start(row, False, False, 0)
        return combo
