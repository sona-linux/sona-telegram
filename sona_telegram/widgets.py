# Sona Telegram: small window parts every screen uses.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, Gtk  # noqa: E402

from . import menus  # noqa: E402

LATE = 30000            # milliseconds: no key waits longer than this


def bring_forward(window):
    """Shows a window opened by a program running in the background, and
    gives it the keyboard so the screen reader reads it. Without the time
    of right now, the desktop leaves it behind what is in front."""
    window.show()
    try:
        gi.require_version("GdkX11", "3.0")
        from gi.repository import GdkX11
        window.present_with_time(GdkX11.x11_get_server_time(window.get_window()))
    except Exception:  # noqa: BLE001  (not X11)
        window.present()


def key_parts(event):
    name = Gdk.keyval_name(event.keyval) or ""
    ctrl, shift, alt = (bool(event.state & m) for m in (
        Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK, Gdk.ModifierType.MOD1_MASK))
    if ctrl and shift:
        # The digit keys type other signs with Shift, on most keyboards.
        known, plain, *_ = Gdk.Keymap.get_for_display(Gdk.Display.get_default()).translate_keyboard_state(
            event.hardware_keycode, 0, event.group)
        if known and 48 <= plain <= 57:
            name = chr(plain)
    return name, ctrl, shift, alt


def pressed_at():
    """When the key was really pressed that is dealt with now, as
    time.monotonic() counts. When the computer has much to do, that was some
    time ago. (Displays count their time with the same clock, in
    milliseconds; if one does not, now has to do.)"""
    now, then = time.monotonic(), Gtk.get_current_event_time()
    late = (int(now * 1000) - then) % (1 << 32)
    return now - late / 1000 if then and late < LATE else now


def label(text, mnemonic=False, wrap=True):
    lab = Gtk.Label.new_with_mnemonic(text) if mnemonic else Gtk.Label(label=text)
    lab.set_xalign(0)
    lab.set_line_wrap(wrap)
    return lab


def put_text(view, words):
    """Other words in a box for reading, to be read from the start: GTK
    leaves the cursor at their end."""
    buffer = view.get_buffer()
    buffer.set_text(words)
    buffer.place_cursor(buffer.get_start_iter())


def read_only_text(name, text):
    tv = Gtk.TextView()
    tv.set_editable(False)
    tv.set_cursor_visible(True)
    tv.set_wrap_mode(Gtk.WrapMode.WORD)
    tv.set_left_margin(6)
    tv.set_right_margin(6)
    put_text(tv, text)
    tv.get_accessible().set_name(name)
    sc = Gtk.ScrolledWindow()
    sc.set_vexpand(True)
    sc.add(tv)
    return tv, sc


class Said(str):
    """Words to show, with others for the screen reader: an emoji and its
    name are shown, and only the name is said, not the same thing twice."""
    def __new__(cls, shown, said):
        words = super().__new__(cls, shown)
        words.said = said
        return words


def said_of(words):
    """What the screen reader says for words that may be Said."""
    return getattr(words, "said", words)


class TextRow(Gtk.ListBoxRow):
    def __init__(self, key, text):
        super().__init__()
        self.key = key
        self.lab = label(text)
        self.lab.set_margin_top(3)
        self.lab.set_margin_bottom(3)
        self.lab.set_margin_start(6)
        self.add(self.lab)
        self.set_text(text)

    def set_text(self, text):
        self.text = text
        self.lab.set_text(text)
        self.get_accessible().set_name(said_of(text))


def describe(widget, shortcut="", about=""):
    """What a control does and its key, in its tooltip and as what a
    screen reader reads after its name (its accessible description)."""
    parts = [about] if about else []
    if shortcut:
        parts.append("Shortcut: %s." % shortcut)
    tip, reads = " ".join(parts), widget.get_accessible()
    if tip != (reads.get_description() or ""):
        reads.set_description(tip)      # Orca reads it again each time, also when it is the same
    widget.set_tooltip_text(tip or None)


def button(text, callback, shortcut="", about="", mnemonic=False):
    """A button for one thing the keys do too; shortcut names those keys.
    With mnemonic, an underscore in text marks its Alt letter; without,
    it is part of the words (a name like some_name)."""
    b = Gtk.Button.new_with_mnemonic(text) if mnemonic else Gtk.Button.new_with_label(text)
    b.connect("clicked", lambda *_: callback())
    describe(b, shortcut, about)
    return b


def button_row(*buttons):
    row = Gtk.Box(spacing=8)
    for b in buttons:
        row.pack_start(b, False, False, 0)
    return row


def framed(title, child):
    """A group with a name: the screen reader says it when the keyboard
    comes into it."""
    frame = Gtk.Frame(label=title)
    frame.get_accessible().set_name(title)
    child.set_border_width(4)
    frame.add(child)
    return frame


def scrolled(widget, expand=True, height=0):
    sc = Gtk.ScrolledWindow()
    sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sc.set_vexpand(expand)
    sc.set_can_focus(False)
    if height:
        sc.set_min_content_height(height)
    sc.add(widget)
    return sc


def strip(widget):
    """A row of buttons that is scrolled sideways, by the keyboard too,
    when the window is too narrow for all of them."""
    sc = Gtk.ScrolledWindow()
    sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
    sc.set_can_focus(False)
    sc.set_propagate_natural_width(True)
    sc.add(widget)
    return sc


def visible_rows(listbox):
    return [r for r in listbox.get_children() if r.get_visible() and r.get_child_visible()]


def focus_list(listbox):
    """The keyboard to a list: its selected row, or its first one. An
    empty list takes it itself (and can say why it is empty)."""
    row = listbox.get_selected_row()
    rows = visible_rows(listbox)
    if row is None or row not in rows:
        row = rows[0] if rows else None
    if row is not None:
        listbox.select_row(row)
        row.grab_focus()
    else:
        listbox.set_can_focus(True)
        listbox.grab_focus()


def take_row(listbox, row):
    """Takes a row away; when the keyboard was on it, it goes to the one
    beside it. That one, or None when it was the last."""
    index, had = row.get_index(), row.is_focus()
    listbox.remove(row)
    other = listbox.get_row_at_index(index) or listbox.get_row_at_index(index - 1)
    if other is not None:
        listbox.select_row(other)
        if had:
            other.grab_focus()
    elif had:
        listbox.set_can_focus(True)
        listbox.grab_focus()
    return other


def choice_box(name, choices, active):
    """A box to choose one of a few things from. The keyboard really
    lands on a button inside it, which GTK leaves without a name: it
    gets the box's name and what is chosen. Its list is a menu."""
    combo = Gtk.ComboBoxText()
    for key, words in choices:
        combo.append(key, words)
    combo.set_active_id(active)
    inner = []

    def look(widget, _data=None):
        if isinstance(widget, Gtk.ToggleButton):
            inner.append(widget)
        elif isinstance(widget, Gtk.Container):
            widget.forall(look, None)
    Gtk.Container.forall(combo, look, None)

    def named(*_):
        combo.get_accessible().set_name(name)
        for b in inner:
            b.get_accessible().set_name("%s: %s" % (name, combo.get_active_text() or "nothing chosen"))
    combo.connect("changed", named)
    named()
    menus.known_to_readers(combo.get_popup_accessible().get_widget())
    return combo


class Buttons(Gtk.Box):
    """A row of buttons that is one Tab stop: the Left and Right arrows go
    from one to the next. Its key handling is keys.py's "buttons"."""

    def __init__(self, name):
        super().__init__(spacing=6)
        self.name = name
        self.current = None
        self.get_accessible().set_name(name)

    def put(self, b):
        self.pack_start(b, False, False, 0)
        b.connect("focus-in-event", lambda w, _e: self.stop_at(w) and False)
        b.connect("notify::sensitive", lambda *_: self.settle())
        b.connect("notify::visible", lambda *_: self.settle())
        self.settle()
        return b

    def usable(self):
        return [b for b in self.get_children() if b.get_visible() and b.get_sensitive()]

    def settle(self):
        """The one button Tab comes to is one that can be pressed."""
        usable = self.usable()
        self.stop_at(self.current if self.current in usable else usable[0] if usable else None)

    def stop_at(self, b):
        self.current = b
        for other in self.get_children():
            if other.get_can_focus() != (other is b):
                other.set_can_focus(other is b)

    def step(self, by):
        usable = self.usable()
        if self.current not in usable:
            return False
        new = usable.index(self.current) + by
        if not 0 <= new < len(usable):
            return False
        usable[new].set_can_focus(True)
        usable[new].grab_focus()
        return True

    def focus(self):
        if self.current is None:
            return False
        self.current.grab_focus()
        return True


class Tabs(Gtk.Box):
    """A row of tabs (the chat folders): one Tab stop, the arrow keys go
    from one to the next and show it. Only the shown one can have the
    keyboard, so a screen reader needs to say nothing but its name."""

    def __init__(self, name, chosen):
        super().__init__(spacing=2)
        self.name = name
        self.chosen = chosen
        self.tabs = {}
        self.shown = None
        self.get_accessible().set_name(name)
        self.get_accessible().set_role(Atk.Role.PAGE_TAB_LIST)

    def fill(self, entries, active):
        """entries: (key, words)."""
        if list(self.tabs) != [k for k, _w in entries]:
            for b in self.get_children():
                self.remove(b)
            self.tabs, self.shown = {}, None
            for key, words in entries:
                b = Gtk.Button.new_with_label(words)
                b.get_accessible().set_role(Atk.Role.PAGE_TAB)
                b.connect("clicked", lambda _b, k=key: self.choose(k))
                b.show()
                self.pack_start(b, False, False, 0)
                self.tabs[key] = b
        for key, words in entries:
            if self.tabs[key].get_label() != words:
                self.tabs[key].set_label(words)
        if active in self.tabs:
            self.mark(active)

    def mark(self, key):
        """This one is the shown one: it looks pressed, and Tab comes to it."""
        self.shown = key
        for k, b in self.tabs.items():
            b.set_can_focus(k == key)
            if k == key:
                b.set_state_flags(Gtk.StateFlags.CHECKED, False)
            else:
                b.unset_state_flags(Gtk.StateFlags.CHECKED)

    def choose(self, key):
        if key in self.tabs and key != self.shown:
            self.mark(key)
            self.chosen(key)

    def step(self, by):
        """The tab beside the shown one: shown, with the keyboard."""
        names = list(self.tabs)
        new = names.index(self.shown) + by if self.shown in names else 0
        if not 0 <= new < len(names):
            return False
        # The keyboard first: the old one can't have it any more after.
        self.tabs[names[new]].set_can_focus(True)
        self.tabs[names[new]].grab_focus()
        self.choose(names[new])
        return True

    def active(self):
        return self.shown

    def focus(self):
        b = self.tabs.get(self.shown)
        if b is None:
            return False
        b.grab_focus()
        return True


def tab_stops(root):
    """What Tab comes to inside a widget, in the order it is on the
    screen. A list, a row of buttons and a row of tabs are one stop each."""
    out = []

    def look(w):
        if not (w.get_visible() and w.get_child_visible() and w.get_sensitive()):
            return
        if isinstance(w, Gtk.ListBox):
            if visible_rows(w) or w.get_can_focus():
                out.append(w)
        elif isinstance(w, Buttons):
            if w.current is not None:
                out.append(w)
        elif isinstance(w, Tabs):
            if w.active() is not None:
                out.append(w)
        elif w.get_can_focus() and not isinstance(w, (Gtk.ScrolledWindow, Gtk.Paned)):
            # (GTK switches a Paned's can-focus on by itself.)
            out.append(w)
        elif isinstance(w, Gtk.Stack):
            if w.get_visible_child() is not None:
                look(w.get_visible_child())
        elif isinstance(w, Gtk.Container):
            children = w.get_children()
            if isinstance(w, Gtk.Grid):
                def place(c):
                    a = c.get_allocation()
                    return a.y + a.height // 2, a.x
                children.sort(key=place)
            for child in children:
                look(child)
    look(root)
    return out


def enter(w):
    """The keyboard to one of tab_stops; whether it took it."""
    if isinstance(w, Gtk.ListBox):
        focus_list(w)
        return True
    if isinstance(w, (Buttons, Tabs)):
        return w.focus()
    w.grab_focus()
    return True


class Stops:
    """Tab out of a list, and the arrows in a row of buttons (a part of the
    windows that have these)."""

    def key_tab_out(self):
        return self.tab_from(1)

    def key_tab_back(self):
        return self.tab_from(-1)

    def tab_from(self, step):
        """Tab out of a list: to the next part, in the order they are on
        the screen."""
        focus = self.get_focus()
        stops = tab_stops(self.get_child())
        here = next((i for i, w in enumerate(stops) if focus is w or focus is not None and focus.is_ancestor(w)), None)
        if here is None:
            return False
        for n in range(1, len(stops)):
            if enter(stops[(here + step * n) % len(stops)]):
                return True
        return True

    def step_button(self, by):
        row = self.get_focus()
        while row is not None and not isinstance(row, Buttons):
            row = row.get_parent()
        if row is not None:
            row.step(by)
        return True

    def key_button_left(self):
        return self.step_button(-1)

    def key_button_right(self):
        return self.step_button(1)


def icon_button(icon, name, callback, shortcut="", about=""):
    """A button with a picture; its name is read, and shown as its tip."""
    b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
    b.connect("clicked", lambda *_: callback())
    b.get_accessible().set_name(name)
    parts = [about] if about else []
    if shortcut:
        parts.append("Shortcut: %s." % shortcut)
    b.set_tooltip_text(" ".join([name + "."] + parts))
    b.get_accessible().set_description(" ".join(parts))
    return b
