"""Is TDLib still the one Sona Telegram was written for?

    python3 tests/api_check.py TD_API_TL

Compares Telegram's description of TDLib kept here (td_api.tl.gz, see
tl.py) with another one, for every request, answer and update that the
program or the stand-in TDLib names. What is gone or of another type
ends it with 1; what is only new is told, and does no harm. The flake's
"api" check runs it with the TDLib that nixpkgs has.
"""

import glob
import os
import re
import sys

import tl

TOP = os.path.dirname(tl.HERE)


def named(schema):
    """The requests and types that the program or the stand-in names."""
    out = set()
    for path in glob.glob(os.path.join(TOP, "sona_telegram", "*.py")) + glob.glob(os.path.join(tl.HERE, "standin*.py")):
        with open(path, encoding="utf-8") as f:
            out.update(re.findall(r'"([a-z]\w+)"', f.read()))
    return sorted(out & (set(schema.functions) | set(schema.types)))


def compare(old, new, names):
    """(what is wrong, what is new), each a list of lines."""
    wrong, more = [], []
    for name in names:
        for what in ("functions", "types"):
            before, after = getattr(old, what).get(name), getattr(new, what).get(name)
            if before is None:
                continue
            if after is None:
                wrong.append("%s is gone" % name)
                continue
            if before[1] != after[1]:
                wrong.append("%s is a %s now, not a %s" % (name, after[1], before[1]))
            for field, kind in before[0].items():
                if field not in after[0]:
                    wrong.append("%s has no %s any more" % (name, field))
                elif after[0][field] != kind:
                    wrong.append("%s: %s is %s now, not %s" % (name, field, after[0][field], kind))
            more += ["%s has %s: %s" % (name, f, kind) for f, kind in after[0].items() if f not in before[0]]
    return wrong, more


def main():
    old, new = tl.read(tl.COPY), tl.read(sys.argv[1])
    names = named(old)
    wrong, more = compare(old, new, names)
    for line in more:
        print("new: " + line)
    for line in wrong:
        print("CHANGED: " + line)
    print("%d requests and types compared" % len(names))
    return 1 if wrong or len(names) < 100 else 0


if __name__ == "__main__":
    sys.exit(main())
