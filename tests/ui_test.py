#!/usr/bin/env python3
"""All tests of Sona Telegram's window: each tests/ui_*.py goes through a
part of it by keyboard, on a hidden display of its own, against the
stand-in TDLib. Several run side by side.

    python3 tests/ui_test.py tests/standin_td.py [COMMAND]

COMMAND is sona-telegram (the default) or python3 -m sona_telegram.
ONLY=login,chats runs just those. SIDE_BY_SIDE=2 says how many at a time.

What keeps them apart from the person's desktop is in driver.py. Sona
Telegram's flake runs this in the Nix build sandbox (checks.ui), and
tools/test-fedora.py on Fedora.
"""

import concurrent.futures
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LONGEST = 400           # seconds for one of them


def names():
    found = sorted(f[3:-3] for f in os.listdir(HERE)
                   if f.startswith("ui_") and f.endswith(".py") and f != os.path.basename(__file__))
    only = [n for n in os.environ.get("ONLY", "").split(",") if n]
    unknown = set(only) - set(found)
    if unknown:
        raise SystemExit("There is no window test named %s, but: %s" % (", ".join(sorted(unknown)), ", ".join(found)))
    return only or found


def run(name):
    """(exit code, seconds, all it wrote)"""
    start = time.time()
    try:
        p = subprocess.run([sys.executable, "-u", os.path.join(HERE, "ui_%s.py" % name)] + sys.argv[1:],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=LONGEST, check=False,
                           stdin=subprocess.DEVNULL)
        code, out = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        code, out = 1, (e.stdout or b"") + b"\nFAIL: it did not end by itself\n"
    return code, time.time() - start, out.decode("utf-8", "replace")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    at_once = int(os.environ.get("SIDE_BY_SIDE") or max(1, min(6, (os.cpu_count() or 2) // 2)))
    failed = []
    with concurrent.futures.ThreadPoolExecutor(at_once) as pool:
        jobs = {pool.submit(run, n): n for n in names()}
        for job in concurrent.futures.as_completed(jobs):
            name = jobs[job]
            code, seconds, out = job.result()
            lines = out.splitlines()
            fine = code == 0 and "PASS" in lines
            print("%s: %s, %d checks, %d seconds" % (
                name, "PASS" if fine else "FAIL", sum(1 for x in lines if x.startswith("ok: ")), seconds), flush=True)
            if not fine:
                failed.append(name)
                print("\n".join("  " + x for x in lines[-60:]), flush=True)
    if failed:
        raise SystemExit("FAIL: " + ", ".join(sorted(failed)))
    print("PASS")


if __name__ == "__main__":
    main()
