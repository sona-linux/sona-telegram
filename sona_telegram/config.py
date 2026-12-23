# Sona Telegram: its folders, its settings, and the Telegram API ID.
#
# Telegram lets a program in only with an API ID and hash of its own,
# made at https://my.telegram.org. None is in this repository. One is
# looked for, the first found counts:
#   $SONA_TELEGRAM_API              a file named by this, for testing
#   ~/.config/sona-telegram/api.json   your own
#   /etc/sona/telegram-api.json        one Sona hands out
#   the one built into the package     (package.nix, apiFile)
# Each is a small JSON file: {"api_id": 1234567, "api_hash": "0123...cdef"}
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import json
import os
import re

APP_ID = "org.sona.Telegram"


def home(*parts):
    return os.path.join(os.path.expanduser("~"), *parts)


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or home(".config")
    return os.path.join(base, "sona-telegram")


def data_dir():
    """TDLib's database: the login and the chats. Only you may read it."""
    base = os.environ.get("XDG_DATA_HOME") or home(".local", "share")
    return os.path.join(base, "sona-telegram")


def state_dir():
    base = os.environ.get("XDG_STATE_HOME") or home(".local", "state")
    return os.path.join(base, "sona-telegram")


def cache_dir():
    base = os.environ.get("XDG_CACHE_HOME") or home(".cache")
    return os.path.join(base, "sona-telegram")


def private_dir(path):
    """Makes the folder if needed, and keeps it to you alone (mode 700)."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def downloads_dir():
    try:
        import subprocess
        out = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True,
                             timeout=3).stdout.strip()
        if out and out != os.path.expanduser("~"):
            return out
    except Exception:  # noqa: BLE001  (no xdg-user-dir: the usual folder)
        pass
    return home("Downloads")


# ---------- the API ID ----------

SYSTEM_API = "/etc/sona/telegram-api.json"
BUILT_IN_API = os.path.join(os.path.dirname(os.path.abspath(__file__)), "api.json")


def api_places():
    places = []
    if os.environ.get("SONA_TELEGRAM_API"):
        places.append(os.environ["SONA_TELEGRAM_API"])
    places += [os.path.join(config_dir(), "api.json"), SYSTEM_API,
               os.environ.get("SONA_TELEGRAM_BUILT_IN_API") or BUILT_IN_API]
    return places


class ApiProblem(Exception):
    pass


def read_api(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ApiProblem("%s is not a JSON object." % path)
    try:
        api_id = int(data.get("api_id"))
    except (TypeError, ValueError):
        raise ApiProblem("In %s, api_id is not a number." % path) from None
    api_hash = str(data.get("api_hash", "")).strip()
    if api_id <= 0:
        raise ApiProblem("In %s, api_id is missing." % path)
    if not re.fullmatch(r"[0-9a-fA-F]{32}", api_hash):
        raise ApiProblem("In %s, api_hash should be 32 letters and digits." % path)
    return {"api_id": api_id, "api_hash": api_hash, "from": path}


def find_api():
    """(api, problem): the API ID and hash, or None and what is wrong."""
    problems = []
    for path in api_places():
        if not path or not os.path.exists(path):
            continue
        try:
            return read_api(path), None
        except (OSError, ValueError) as e:
            problems.append("%s can't be read: %s" % (path, e))
        except ApiProblem as e:
            problems.append(str(e))
    return None, " ".join(problems)


MISSING_API = """Sona Telegram needs a Telegram API ID before it can log in.

Telegram gives one to each program. Make yours once, like this:
1. Open https://my.telegram.org in a web browser, and log in with your phone number.
2. Choose API development tools.
3. Fill in the form. App title: Sona Telegram. Short name: sonatelegram. Platform: Desktop. The other boxes may stay empty.
4. Telegram then shows an api_id, a number, and an api_hash, 32 letters and digits.
5. Make a text file called api.json in the folder %s with this in it, using your own two values:
{"api_id": 1234567, "api_hash": "0123456789abcdef0123456789abcdef"}
6. Then choose Check again.

Keep the api_hash to yourself.
"""


def missing_api_words(problem=""):
    text = MISSING_API % config_dir()
    if problem:
        text += "\nWhat was found: " + problem + "\n"
    return text


# ---------- settings ----------

SPEAK_CHOICES = [("all", "All chats"), ("private", "Only private chats"), ("off", "Off")]
DEFAULTS = {"speak": "all", "sound": True}


class Settings:
    def __init__(self, path=None):
        self.path = path or os.path.join(config_dir(), "settings.json")
        self.values = dict(DEFAULTS)
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for key in DEFAULTS:
                    if key in data and isinstance(data[key], type(DEFAULTS[key])):
                        self.values[key] = data[key]
        except (OSError, ValueError):
            pass
        if self.values["speak"] not in dict(SPEAK_CHOICES):
            self.values["speak"] = DEFAULTS["speak"]

    def __getitem__(self, key):
        return self.values[key]

    def __setitem__(self, key, value):
        self.values[key] = value
        self.save()

    def save(self):
        private_dir(os.path.dirname(self.path))
        tmp = self.path + ".new"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.values, f, indent=1)
        os.replace(tmp, self.path)


class Positions:
    """Where you were in each chat: message numbers only, never text."""

    def __init__(self, path=None):
        self.path = path or os.path.join(state_dir(), "positions.json")
        try:
            with open(self.path, encoding="utf-8") as f:
                self.values = {str(k): int(v) for k, v in json.load(f).items()}
        except (OSError, ValueError, AttributeError, TypeError):
            self.values = {}

    def get(self, chat_id):
        return self.values.get(str(chat_id), 0)

    def put(self, chat_id, message_id):
        if not message_id or self.values.get(str(chat_id)) == message_id:
            return
        self.values[str(chat_id)] = int(message_id)
        try:
            private_dir(os.path.dirname(self.path))
            tmp = self.path + ".new"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.values, f)
            os.replace(tmp, self.path)
        except OSError:
            pass


def sona_quiet():
    """Sona's "do not disturb" (sona-notify quiet on)."""
    base = os.environ.get("XDG_CONFIG_HOME") or home(".config")
    try:
        with open(os.path.join(base, "sona", "notifications.json"), encoding="utf-8") as f:
            return bool(json.load(f).get("quiet"))
    except (OSError, ValueError, AttributeError):
        return False
