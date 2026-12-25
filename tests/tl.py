"""Telegram's own description of TDLib's interface, to check requests by.

tests/td_api.tl.gz is td/generate/scheme/td_api.tl out of TDLib's source
(Boost Software License 1.0, github.com/tdlib/td), packed. It lists every
request, answer and update with its fields and their types. The stand-in
TDLib (standin_td.py) and the unit tests check with it that

  - each request the program sends exists, and has only fields that TDLib
    knows, of the right type, and
  - what the stand-in says back looks like what the real TDLib says.

TDLib leaves out nothing but objects that are null, so complete() fills
in what a made-up answer left out.

SONA_TELEGRAM_TL names another td_api.tl to check with: the flake's "api"
check does that with the one of the TDLib that nixpkgs has now.
    python3 tests/tl.py getChatHistory message      shows those two
"""

import gzip
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COPY = os.path.join(HERE, "td_api.tl.gz")

NUMBERS = {"int32": 32, "int53": 53, "int64": 64}


class Schema:
    def __init__(self, text):
        self.types = {}         # constructor -> (fields {name: type}, class name)
        self.functions = {}     # request -> (fields, class name of the answer)
        self.classes = {}       # class name -> [constructors]
        self.may_be_null = set()    # (name, field)
        into = self.types
        docs = []
        for line in text.splitlines():
            line = line.strip()
            if line == "---functions---":
                into = self.functions
            elif line.startswith("//"):
                docs.append(line)
            elif not line:
                docs = []
            elif line.endswith(";"):
                m = re.match(r"(\w+)\s*(.*?)\s*=\s*([\w<>]+);$", line)
                if m and not m.group(2).startswith(("?", "{")):
                    name, rest, answer = m.groups()
                    fields = dict(f.split(":", 1) for f in rest.split())
                    into[name] = (fields, answer)
                    if into is self.types:
                        self.classes.setdefault(answer, []).append(name)
                    self.note_nulls(name, fields, docs)
                docs = []

    def note_nulls(self, name, fields, docs):
        words = " ".join(d.lstrip("/-").strip() for d in docs)
        for part in re.split(r"\s@", " " + words):
            key, _, about = part.partition(" ")
            key = {"param_description": "description"}.get(key, key)
            if key in fields and re.search(r"\bnull\b", about):
                self.may_be_null.add((name, key))

    # ----- checking -----
    def request_problems(self, query):
        name = query.get("@type")
        if name not in self.functions:
            return ["there is no request %s" % name]
        return self.object_problems(query, self.functions[name][0], name, True)

    def object_problems(self, obj, fields, path, strict):
        out = []
        for key, value in obj.items():
            if key.startswith("@"):
                continue
            if key not in fields:
                out.append("%s has no field %s" % (path, key))
                continue
            out += self.value_problems(value, fields[key], "%s.%s" % (path, key), strict,
                                       (obj.get("@type"), key) in self.may_be_null)
        if strict:
            for key, kind in fields.items():
                if key not in obj and self.is_object(kind) and (obj.get("@type"), key) not in self.may_be_null:
                    out.append("%s needs %s" % (path, key))
        return out

    def is_object(self, kind):
        return kind not in NUMBERS and kind not in ("double", "Bool", "string", "bytes") \
            and not kind.startswith("vector<")

    def value_problems(self, value, kind, path, strict, null=False):
        if kind.startswith("vector<"):
            if not isinstance(value, list):
                return ["%s should be a list" % path]
            out = []
            for n, item in enumerate(value):
                out += self.value_problems(item, kind[7:-1], "%s[%d]" % (path, n), strict)
            return out
        if kind in NUMBERS:
            if kind == "int64" and isinstance(value, str) and re.fullmatch(r"-?\d+", value):
                return []
            if isinstance(value, bool) or not isinstance(value, int):
                return ["%s should be a whole number, not %r" % (path, value)]
            if abs(value) >= 2 ** (NUMBERS[kind] - (kind != "int53")):
                return ["%s is too big for %s: %r" % (path, kind, value)]
            if kind == "int64" and abs(value) >= 2 ** 53:
                return ["%s has to be a string, it is too big for JSON: %r" % (path, value)]
            return []
        if kind == "double":
            return [] if isinstance(value, (int, float)) and not isinstance(value, bool) \
                else ["%s should be a number, not %r" % (path, value)]
        if kind == "Bool":
            return [] if isinstance(value, bool) else ["%s should be true or false, not %r" % (path, value)]
        if kind in ("string", "bytes"):
            return [] if isinstance(value, str) else ["%s should be text, not %r" % (path, value)]
        # An object: of a class (Message...), or of one constructor.
        if value is None:
            return [] if null or not strict else ["%s should not be null" % path]
        if not isinstance(value, dict):
            return ["%s should be a %s, not %r" % (path, kind, value)]
        name = value.get("@type")
        allowed = self.classes.get(kind) or ([kind] if kind in self.types else [])
        if name not in allowed:
            if name is None and len(allowed) == 1:
                name = allowed[0]       # TDLib knows it without being told
            else:
                return ["%s should be a %s, not %s" % (path, kind, name)]
        return self.object_problems(dict(value, **{"@type": name}), self.types[name][0], path, strict)

    # ----- answers -----
    def answer_problems(self, obj):
        name = (obj or {}).get("@type")
        if name not in self.types:
            return ["there is no answer or update %s" % name]
        return self.object_problems(obj, self.types[name][0], name, False)

    def complete(self, obj):
        """A made-up answer with everything the real TDLib would have in it
        too: 0, false, "" or [] where nothing was said."""
        if isinstance(obj, list):
            return [self.complete(x) for x in obj]
        if not isinstance(obj, dict) or obj.get("@type") not in self.types:
            return obj
        fields = self.types[obj["@type"]][0]
        out = {k: v for k, v in obj.items() if k.startswith("@") or k not in fields}
        for key, kind in fields.items():
            value = obj.get(key)
            if kind.startswith("vector<"):
                inner = kind[7:-1]
                out[key] = [self.complete(self.named(x, inner)) for x in value or []]
            elif self.is_object(kind):
                if value is not None:
                    out[key] = self.complete(self.named(value, kind))
            elif value is None:
                out[key] = {"double": 0.0, "Bool": False, "string": "", "bytes": "",
                            "int64": "0"}.get(kind, 0)
            else:
                out[key] = str(value) if kind == "int64" else value
        return out

    def named(self, value, kind):
        if isinstance(value, dict) and "@type" not in value:
            made = self.classes.get(kind) or [kind]
            if len(made) == 1 and made[0] in self.types:
                return dict(value, **{"@type": made[0]})
        return value


def read(path=None):
    path = path or os.environ.get("SONA_TELEGRAM_TL") or COPY
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        return Schema(f.read())


def main():
    schema = read()
    for name in sys.argv[1:]:
        for what in (schema.functions, schema.types):
            if name in what:
                fields, answer = what[name]
                print("%s = %s" % (name, answer))
                for key, kind in fields.items():
                    print("    %s: %s%s" % (key, kind, "  (may be null)" if (name, key) in schema.may_be_null else ""))
        if name in schema.classes:
            print("%s: %s" % (name, ", ".join(schema.classes[name])))


if __name__ == "__main__":
    main()
