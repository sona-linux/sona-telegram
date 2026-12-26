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
# When none is found, and you have no api.json of your own, Sona's shared
# one is fetched once from https://sonalinux.com/telegram-api.json (over
# HTTPS, with the certificate checked) and saved as your api.json, only
# yours to read (mode 600). Your own file always wins: it is never
# overwritten. SONA_TELEGRAM_API_URL names another address, for tests;
# plain http is allowed only with SONA_TELEGRAM_API_ALLOW_HTTP=1.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import hashlib
import hmac
import json
import os
import re
import shutil
import ssl
import urllib.error
import urllib.parse
import urllib.request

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


def account_dir(number):
    """TDLib's folder of an account. The first one's is the program's own,
    as it was before there could be several."""
    return data_dir() if number == 1 else os.path.join(data_dir(), "accounts", str(number))


def has_login(number):
    """Whether TDLib has something of an account here."""
    try:
        return bool(os.listdir(os.path.join(account_dir(number), "database")))
    except OSError:
        return False


def accounts_here():
    """The numbers of the accounts that have a login on this computer."""
    try:
        more = [int(name) for name in os.listdir(os.path.join(data_dir(), "accounts"))
                if re.fullmatch(r"[2-9]|[1-9][0-9]", name)]
    except OSError:
        more = []
    return [number for number in [1] + sorted(more) if has_login(number)]


def free_number(used):
    """A number for one more account, that nothing is there of yet."""
    number = 1
    while number in used or has_login(number) or number != 1 and os.path.exists(account_dir(number)):
        number += 1
    return number


def remove_account(number):
    """What is left of an account that is logged out: nothing. (TDLib has
    deleted its own files by then.)"""
    for name in ("database", "files"):
        shutil.rmtree(os.path.join(account_dir(number), name), ignore_errors=True)
    if number != 1:
        shutil.rmtree(account_dir(number), ignore_errors=True)
    try:
        os.remove(positions_path(number))
    except OSError:
        pass


def state_dir():
    base = os.environ.get("XDG_STATE_HOME") or home(".local", "state")
    return os.path.join(base, "sona-telegram")


def positions_path(number=1):
    """Where you were in the chats of an account."""
    return os.path.join(state_dir(), "positions.json" if number == 1 else "positions-%d.json" % number)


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


def system_name():
    """What this computer runs, as its own words say it: "Fedora Linux 45
    (Workstation Edition)", "Sona". It is how the login is named in
    Telegram's list of devices."""
    names = {}
    for path in ("/etc/os-release", "/usr/lib/os-release"):
        try:
            with open(os.environ.get("SONA_TELEGRAM_OS_RELEASE") or path, encoding="utf-8") as f:
                for line in f:
                    key, eq, value = line.strip().partition("=")
                    if eq:
                        names[key] = value.strip("\"'")
            break
        except OSError:
            continue
    # Sona is NixOS or Arch underneath, and says so in os-release.
    if os.environ.get("XDG_CURRENT_DESKTOP", "").split(":")[0] == "Sona" or os.path.isdir("/etc/sona"):
        return "Sona"
    return names.get("PRETTY_NAME") or names.get("NAME") or "Linux"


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


def own_api_path():
    return os.path.join(config_dir(), "api.json")


SONA_API_URL = "https://sonalinux.com/telegram-api.json"
FETCH_TIMEOUT = 10      # seconds
FETCH_LIMIT = 4096      # bytes; the real answer is far smaller


def api_url():
    return os.environ.get("SONA_TELEGRAM_API_URL") or SONA_API_URL


def check_fetched(data):
    """The fetched answer, checked: {"api_id": N, "api_hash": 32 hex}."""
    if not isinstance(data, dict):
        raise ApiProblem("The answer was not what Sona Telegram expected.")
    api_id, api_hash = data.get("api_id"), data.get("api_hash")
    if isinstance(api_id, bool) or not isinstance(api_id, int) or api_id <= 0:
        raise ApiProblem("The answer had no good api_id.")
    if not isinstance(api_hash, str) or not re.fullmatch(r"[0-9a-fA-F]{32}", api_hash):
        raise ApiProblem("The answer had no good api_hash.")
    return {"api_id": api_id, "api_hash": api_hash}


def save_own_api(api):
    """Saves api as your api.json (mode 600, in a folder of mode 700).
    An api.json that is already there is kept: False then."""
    folder = private_dir(config_dir())
    path = own_api_path()
    tmp = os.path.join(folder, ".api.json.%d.new" % os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(api, f)
            f.write("\n")
        os.chmod(tmp, 0o600)
        try:
            os.link(tmp, path)      # never replaces a file that is there
        except FileExistsError:
            return False
        return True
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def fetch_api(timeout=FETCH_TIMEOUT):
    """(api, problem): Sona's shared API ID, fetched, checked and saved
    as your api.json. Never says the values themselves."""
    url = api_url()
    scheme = urllib.parse.urlsplit(url).scheme
    if scheme == "http" and os.environ.get("SONA_TELEGRAM_API_ALLOW_HTTP") == "1":
        context = None
    elif scheme == "https":
        context = ssl.create_default_context()
    else:
        return None, "Sona Telegram only fetches its API ID over HTTPS."
    host = urllib.parse.urlsplit(url).hostname or url
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "sona-telegram"})
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context)) \
            if context else urllib.request.build_opener()
        with opener.open(req, timeout=timeout) as answer:
            body = answer.read(FETCH_LIMIT + 1)
        if len(body) > FETCH_LIMIT:
            raise ApiProblem("The answer was too long.")
        api = check_fetched(json.loads(body.decode("utf-8")))
    except ApiProblem as e:
        return None, "%s gave a wrong answer. %s" % (host, e)
    except urllib.error.HTTPError as e:
        e.close()
        return None, "%s answered with error %d." % (host, e.code)
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, "reason", None) or e
        return None, "%s could not be reached (%s)." % (host, reason)
    except (ValueError, UnicodeDecodeError):
        return None, "%s gave a wrong answer: it was not JSON." % host
    try:
        save_own_api(api)
    except OSError as e:
        return None, "%s could not be saved: %s" % (own_api_path(), e.strerror or e)
    try:
        return read_api(own_api_path()), None
    except (OSError, ValueError, ApiProblem) as e:
        return None, "%s can't be read: %s" % (own_api_path(), e)


def get_api(fetch=True):
    """(api, problem, fetched): like find_api, but when nothing is found
    and you have no api.json of your own, Sona's shared one is fetched.
    fetched says whether a fetch was tried and failed."""
    api, problem = find_api()
    if api or not fetch or os.path.exists(own_api_path()):
        return api, problem, False
    api, why = fetch_api()
    if api:
        return api, None, False
    return None, " ".join(p for p in (why, problem) if p), True


FETCH_FAILED = """Sona Telegram could not get Sona's Telegram API ID by itself.
Check that this computer is on the internet, then choose Try again.

"""

MISSING_API = """Sona Telegram needs a Telegram API ID before it can log in.

Sona Telegram gets Sona's own one by itself. You can also make your own, once, like this:
1. Open https://my.telegram.org in a web browser, and log in with your phone number.
2. Choose API development tools.
3. Fill in the form. App title: Sona Telegram. Short name: sonatelegram. Platform: Desktop. The other boxes may stay empty.
4. Telegram then shows an api_id, a number, and an api_hash, 32 letters and digits.
5. Make a text file called api.json in the folder %s with this in it, using your own two values:
{"api_id": 1234567, "api_hash": "0123456789abcdef0123456789abcdef"}
6. Then choose Try again.

Your own api.json always wins over Sona's. Keep the api_hash to yourself.
"""


def missing_api_words(problem="", fetched=False):
    text = (FETCH_FAILED if fetched else "") + MISSING_API % config_dir()
    if problem:
        text += "\nWhat was found: " + problem + "\n"
    return text


# ---------- settings ----------

SPEAK_CHOICES = [("all", "All chats"), ("private", "Only private chats"), ("off", "Off")]
SENDER_CHOICES = [("groups", "Only in groups and channels"), ("always", "Always")]
DEFAULTS = {
    "speak": "all",             # new messages: which are said (SPEAK_CHOICES)
    "sound": True,              # ... and whether there is a sound
    "read_open": True,          # new messages of the open chat are read out
    "senders": "groups",        # where each message says who sent it
    "speed": 1.0,               # of voice messages
    "ring": True,               # when somebody calls
    "microphone": "",           # for calls: its name; empty: the usual one
    "speaker": "",
    "clean_sound": True,        # echo and noise are taken out of what the microphone hears
    "translate_to": "",         # a language code; empty: this computer's
    "recent_emoji": "",         # the emoji you used last, spaces between
    "asked_to_join": [],        # groups whose admins have to let you in: [number, name, when, account]
    "account": 1,               # the number of the one that the window showed last
    "all_accounts": True,       # notices of all accounts, or only of the one that is shown
    "passcode": "",             # its hash (passcode_hash), when there is one
    "lock_after": 0,            # minutes away until it locks by itself; 0: never
}


def language():
    """This computer's language, as Telegram names it: "en", "de"."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        code = (os.environ.get(name) or "").split(".")[0].split("_")[0].lower()
        if code and code not in ("c", "posix"):
            return code
    return "en"


def passcode_hash(passcode, salt=None):
    """A passcode as it is kept: "salt:hash", never the passcode itself."""
    salt = salt or os.urandom(16).hex()
    return "%s:%s" % (salt, hashlib.pbkdf2_hmac("sha256", passcode.encode(), bytes.fromhex(salt), 200000).hex())


def passcode_right(passcode, kept):
    salt = (kept or "").partition(":")[0]
    try:
        return bool(kept) and hmac.compare_digest(passcode_hash(passcode, salt), kept)
    except ValueError:
        return False


def write_json(path, data):
    """Writes a file of ours: whole, or not at all; only you can read it."""
    private_dir(os.path.dirname(path))
    tmp = path + ".new"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


class Settings:
    def __init__(self, path=None):
        self.path = path or os.path.join(config_dir(), "settings.json")
        self.values = dict(DEFAULTS)
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        for key, default in DEFAULTS.items() if isinstance(data, dict) else ():
            value = data.get(key)
            if isinstance(default, float) and isinstance(value, int) and not isinstance(value, bool):
                value = float(value)
            if type(value) is type(default):
                self.values[key] = value
        for key, choices in (("speak", SPEAK_CHOICES), ("senders", SENDER_CHOICES)):
            if self.values[key] not in dict(choices):
                self.values[key] = DEFAULTS[key]

    def __getitem__(self, key):
        return self.values[key]

    def __setitem__(self, key, value):
        if value != self.values[key]:
            self.values[key] = value
            self.save()

    def save(self):
        write_json(self.path, self.values)


class Downloads:
    """What you saved from Telegram: only where the files are."""

    KEEP = 200

    def __init__(self, path=None):
        self.path = path or os.path.join(state_dir(), "downloads.json")
        try:
            with open(self.path, encoding="utf-8") as f:
                self.paths = [str(p) for p in json.load(f)]
        except (OSError, ValueError, TypeError):
            self.paths = []

    def there(self):
        """The ones that are still where they were saved, the newest
        first."""
        return [p for p in reversed(self.paths) if os.path.isfile(p)]

    def add(self, path):
        self.paths = ([p for p in self.paths if p != path] + [path])[-self.KEEP:]
        self.save()

    def forget(self, path):
        self.paths = [p for p in self.paths if p != path]
        self.save()

    def clear(self):
        self.paths = []
        self.save()

    def save(self):
        try:
            write_json(self.path, self.paths)
        except OSError:
            pass


class Positions:
    """Where you were in each chat: message numbers only, never text."""

    def __init__(self, path=None):
        self.path = path or positions_path()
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
            write_json(self.path, self.values)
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
