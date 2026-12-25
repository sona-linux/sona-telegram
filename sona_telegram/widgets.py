# Sona Telegram: small window parts every screen uses.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402


def label(text, mnemonic=False, wrap=True):
    lab = Gtk.Label.new_with_mnemonic(text) if mnemonic else Gtk.Label(label=text)
    lab.set_xalign(0)
    lab.set_line_wrap(wrap)
    return lab


def read_only_text(name, text):
    tv = Gtk.TextView()
    tv.set_editable(False)
    tv.set_cursor_visible(True)
    tv.set_wrap_mode(Gtk.WrapMode.WORD)
    tv.set_left_margin(6)
    tv.set_right_margin(6)
    tv.get_buffer().set_text(text)
    tv.get_accessible().set_name(name)
    sc = Gtk.ScrolledWindow()
    sc.set_vexpand(True)
    sc.add(tv)
    return tv, sc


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
        self.get_accessible().set_name(text)


def describe(widget, shortcut="", about=""):
    """What a control does and its key, in its tooltip and as what a
    screen reader reads after its name (its accessible description)."""
    parts = [about] if about else []
    if shortcut:
        parts.append("Shortcut: %s." % shortcut)
    tip = " ".join(parts)
    widget.set_tooltip_text(tip or None)
    widget.get_accessible().set_description(tip)


def button(text, callback, shortcut="", about=""):
    """A button with a mnemonic (text has its underscore), for one thing
    the keys do too; shortcut names those keys."""
    b = Gtk.Button.new_with_mnemonic(text)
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


def visible_rows(listbox):
    return [r for r in listbox.get_children() if r.get_visible() and r.get_child_visible()]


def focus_list(listbox):
    """The keyboard to a list: its selected row, or its first one."""
    row = listbox.get_selected_row()
    rows = visible_rows(listbox)
    if row is None or row not in rows:
        row = rows[0] if rows else None
    if row is not None:
        listbox.select_row(row)
        row.grab_focus()
    else:
        listbox.grab_focus()


def choice_box(name, choices, active):
    """A box to choose one of a few things from. The keyboard really
    lands on a button inside it, which GTK leaves without a name: it
    gets the box's name and what is chosen."""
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
    return combo
