# Helpers for Sona Telegram's tests: the stand-in TDLib, in this process.

import os
import queue
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import standin_td  # noqa: E402

API = {"api_id": standin_td.API_ID, "api_hash": "0123456789abcdef0123456789abcdef"}


class InProcess:
    """Looks like td.TdJson to the Client, but is the stand-in."""

    def __init__(self):
        self.out = queue.Queue()
        self.standin = standin_td.Standin(self.out.put)

    def execute(self, query):
        return {"@type": "ok"}

    def new_client(self):
        return 1

    def send(self, number, query):
        self.standin.handle(query)

    def receive(self, timeout):
        try:
            return 1, self.out.get(timeout=timeout)
        except queue.Empty:
            return None

    def let_go(self, number):
        pass

    def stop(self):
        pass


class Session:
    """A Client and a Model driven by hand: pump() hands over everything
    the stand-in has said so far, in order, on this thread."""

    def __init__(self, folder):
        from sona_telegram import model, td
        self.td = InProcess()
        self.model = model.Model()
        self.events = []
        self.library = td.Library(self.td)
        self.library.running = True         # pump() does what its thread would
        self.client = td.Client(self.library, self.update)
        self.folder = folder

    def update(self, u):
        self.events += self.model.apply(u)
        if (u.get("@type") == "updateAuthorizationState" and
                u["authorization_state"]["@type"] == "authorizationStateWaitTdlibParameters"):
            q = {"@type": "setTdlibParameters", "database_directory": self.folder,
                 "files_directory": self.folder}
            q.update(API)
            self.client.request(q)

    def pump(self):
        while True:
            got = self.td.receive(0)
            if got is None:
                return
            self.library.handle(*got)

    def ask(self, query):
        """A request, pumped; its answer."""
        got = []
        self.client.request(query, got.append)
        self.pump()
        return got[0] if got else None

    def start(self):
        self.client.start()
        self.pump()

    def log_in(self):
        self.start()
        self.ask({"@type": "setAuthenticationPhoneNumber", "phone_number": "+1 555 555 0100"})
        self.ask({"@type": "checkAuthenticationCode", "code": standin_td.CODE})
        self.ask({"@type": "checkAuthenticationPassword", "password": standin_td.PASSWORD})
        self.ask({"@type": "loadChats", "chat_list": {"@type": "chatListMain"}, "limit": 100})
