#!/usr/bin/env python3
"""The installed program, started the way a new person starts it: with the
real TDLib and Sona's real API ID, on a hidden display.

    python3 tests/first_start.py [COMMAND]

It must reach the box for the phone number, and quit. No number is typed,
so nobody is logged in. It needs the internet for Sona's API ID
(sonalinux.com). Everything else is kept apart from the person's desktop
by driver.py, as in the window tests. tools/test-fedora.py runs it.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402


def main():
    command = sys.argv[1:] or ["sona-telegram"]
    here = os.path.dirname(os.path.abspath(__file__))
    r = driver.Run(os.path.join(here, "standin_td.py"), command)
    try:
        r.setup()
        for name in ("SONA_TELEGRAM_TD_STANDIN", "SONA_TELEGRAM_API", "SONA_TELEGRAM_BUILT_IN_API",
                     "SONA_TELEGRAM_API_URL", "SONA_TELEGRAM_API_ALLOW_HTTP"):
            r.env.pop(name, None)
        app = r.program()
        r.focus()
        r.expect("PAGE login", "a first start, with the real TDLib: the login page")
        r.expect("FOCUS text|Phone number", "the phone number box has the keyboard")
        r.key("ctrl+q")
        app.wait(driver.TIMEOUT)
        print("ok: Control+Q quits")
        print("PASS")
    finally:
        r.stop()


if __name__ == "__main__":
    main()
