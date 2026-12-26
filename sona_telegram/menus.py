# Sona Telegram: menus that open on a chat, a message, a button...
#
# A menu is a list of entries:
#   None                                  a line between groups
#   (words, callback)                     an entry
#   (words, callback, "Control+C")        ... with its key, shown and read
#   (words, [entries])                    a menu in the menu
#   Check(words, on, callback)            an entry that is on or off
# An entry that is not wanted now is False (or 0, "", []): clean() leaves
# it out. So "archived and (words, callback)" can stand in the list.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import notices  # noqa: E402


class Check:
    def __init__(self, words, on, callback, radio=False):
        self.words, self.on, self.callback, self.radio = words, on, callback, radio


def clean(entries):
    """Without entries that are not wanted, and without lines at the ends
    or beside each other."""
    out = []
    for e in entries:
        if (e is not None and not e) or (e is None and (not out or out[-1] is None)):
            continue
        if isinstance(e, tuple) and isinstance(e[1], list):
            sub = clean(e[1])
            if not sub:
                continue
            e = (e[0], sub)
        out.append(e)
    while out and out[-1] is None:
        out.pop()
    return out


def build(entries):
    menu = Gtk.Menu()
    for entry in clean(entries):
        menu.append(item_of(entry))
    menu.show_all()
    known_to_readers(menu)
    return menu


def known_to_readers(menu):
    """GTK makes what a screen reader sees of a menu only when it is asked
    for, and what was chosen before that is never told: the menu opened in
    silence, and its next entry was not read either (Orca on Fedora). The
    tests' log is written from what a screen reader is told, for that."""
    last = []

    def told(_accessible):
        item = menu.get_selected_item()     # also told when the one before it is left
        if item is not None and last != [item]:
            last[:] = [item]
            notices.test_log("FOCUS", "menu item|" + words_of(item))
    for item in menu.get_children():
        item.get_accessible()
    menu.get_accessible().connect("selection-changed", told)


def words_of(item):
    return getattr(item, "words", None) or item.get_accessible().get_name() or ""


def extend(menu, entries):
    """Entries more for a menu that GTK made (the one of a text box)."""
    menu.connect("hide", lambda _m: notices.test_log("MENU", "closed"))
    for entry in entries:
        item = item_of(entry)
        item.show_all()
        menu.append(item)
    known_to_readers(menu)


def item_of(entry):
    if entry is None:
        return Gtk.SeparatorMenuItem()
    if isinstance(entry, Check):
        item = Gtk.CheckMenuItem(label=entry.words)
        item.set_draw_as_radio(entry.radio)
        item.set_active(entry.on)
        item.connect("toggled", lambda _i: entry.callback())
        words = entry.words
    else:
        words, what = entry[:2]
        item = Gtk.MenuItem(label=words)
        if hasattr(words, "said"):
            words = words.said
            item.get_accessible().set_name(words)
        if isinstance(what, list):
            item.set_submenu(build(what))
        else:
            item.connect("activate", lambda _i: what())
        if len(entry) > 2 and entry[2]:
            key = entry[2].split(" or ")[0]
            lab = item.get_child()
            lab.set_hexpand(True)
            item.remove(lab)
            box = Gtk.Box(spacing=24)
            box.pack_start(lab, True, True, 0)
            hint = Gtk.Label(label=key)
            hint.set_xalign(1)
            hint.get_style_context().add_class("dim-label")
            box.pack_start(hint, False, False, 0)
            item.add(box)
            item.get_accessible().set_name(words)
            item.get_accessible().set_description("Shortcut: %s." % key)
            words += "|" + key
    item.words = words
    return item


def popup(entries, widget, event=None):
    """Opens a menu at a widget, its first entry chosen, so that a screen
    reader reads it. The keyboard goes back to where it was after it."""
    menu = build(entries)
    if not menu.get_children():
        return None
    menu.attach_to_widget(widget, None)
    menu.connect("hide", closed)
    if event is not None and event.type == Gdk.EventType.BUTTON_PRESS:
        menu.popup_at_pointer(event)
    else:
        menu.popup_at_widget(widget, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, Gtk.get_current_event())
        menu.select_first(False)
    return menu


def closed(menu):
    """Each menu is made anew, and GTK keeps what is attached to a widget:
    without this, all that were ever open would stay. Not at once, for
    what was chosen in it is only done after it has closed."""
    notices.test_log("MENU", "closed")
    GLib.idle_add(menu.destroy)


def on_menu_key(widget, entries):
    """The menu key, Shift+F10 and the right mouse button on a widget open
    the menu that entries() gives."""
    def opened(*_):
        popup(entries() or [], widget)
        return True

    def pressed(_w, event):
        if event.button != 3:
            return False
        row = widget.get_row_at_y(int(event.y)) if isinstance(widget, Gtk.ListBox) else None
        if row is not None:
            widget.select_row(row)      # the menu is for the row under the pointer
            row.grab_focus()
        popup(entries() or [], widget, event)
        return True
    widget.connect("popup-menu", opened)
    widget.connect("button-press-event", pressed)
