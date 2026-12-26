# Sona Telegram: several accounts in the window: going from one to another,
# adding one, and their page in the settings. What each account does by
# itself is in account.py, and which are there in app.py.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

from . import keys, menus
from .login import TITLE
from .pages import PageList


class Accounts:
    """Your accounts (a part of window.Window)."""

    def account_entries(self):
        """For the main menu: the one that the window shows is chosen, and
        another one is a key press away."""
        app, entries = self.app, []
        if len(app.accounts) > 1:
            entries = [menus.Check(a.words(), a is app.account, lambda a=a: self.to_account(a), radio=True)
                       for a in app.accounts]
        return entries + [app.room_for_more() and ("Add an account...", self.add_account)]

    def to_account(self, account):
        if account is self.app.account:
            self.announce("%s is the one you see now." % account.name())
        else:
            self.app.show_account(account)

    def account_of(self, number):
        return next((a for a in self.app.accounts if a.number == number), None)

    def key_account_number(self):
        accounts, n = self.app.accounts, int(self.key_char or 1)
        if len(accounts) < 2:
            self.announce("You have one account here. The main menu, %s, can add another one."
                          % keys.shortcut("main_menu").split(" or ")[0])
        elif n > len(accounts):
            self.announce("You have only %d accounts here." % len(accounts))
        else:
            self.to_account(accounts[n - 1])

    def add_account(self):
        if self.app.room_for_more():
            self.stop_recording()
            self.app.add_account()
        else:
            self.announce("There can be no more accounts here: Telegram allows three, and one more for each that has "
                          "Premium.")

    def key_stop_adding(self):
        """Escape, or Back, on the login page of one more account."""
        if not self.app.account.adding:
            return False
        self.app.stop_adding()
        return True

    def other_account(self):
        """The window shows another account now: what is known of it."""
        self.fill()
        account = self.app.account
        if account.ready() and not self.locked:
            self.show_right("none")
            self.show_chats(focus=True)
            self.announce(account.name() + ".")

    def update_title(self):
        """With several accounts, the title of the window says whose chats
        these are; not while a passcode keeps others from them."""
        account = self.app.account
        several = len(self.app.accounts) > 1 and account.ready() and account.has_name() and not self.locked
        self.set_title(TITLE + (", " + account.name() if several else ""))

    # ----- their page in the settings -----
    def account_row(self, account):
        return account.words() + (", the one you see now" if account is self.app.account else "")

    def accounts_settings(self):
        app = self.app

        def go(number):
            self.to_account(self.account_of(number))

        def fill(box):
            self.account_list = PageList(
                self, "Your accounts", [(a.number, self.account_row(a)) for a in app.accounts], open_row=go,
                buttons=(("Go to it", go, "Enter"), ("Log out...", lambda n: self.log_out(self.account_of(n)))))
            box.pack_start(self.account_list, True, True, 0)
            if app.room_for_more():
                self.add_button(box, "Add an account...", self.add_account,
                                "You log in with another phone number, and go from one account to the other.")
            self.add_check(box, "New messages of all accounts", app.settings["all_accounts"],
                           lambda on: app.settings.__setitem__("all_accounts", on),
                           "Off: you are told only those of the account that you see.")
        self.open_page("Accounts", fill)

    def accounts_changed(self):
        """One has more new messages, or fewer, or another name, or is
        gone."""
        self.update_title()
        self.show_back()
        lst = self.account_list
        if lst is None or not lst.get_mapped():
            return
        there = {a.number: a for a in self.app.accounts}
        for row in lst.list.get_children():
            if row.key not in there:
                lst.take(row.key)
        for number, account in there.items():
            lst.put(number, self.account_row(account))
