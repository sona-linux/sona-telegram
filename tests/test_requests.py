"""Every request written in the program, against TDLib's own description:
the ones that no other test makes too. Read out of the source, without
running it: each {"@type": "...", ...} has only fields that TDLib knows,
all the objects it needs, and fixed values of the right type."""

import ast
import glob
import os
import unittest

import tl

HERE = os.path.dirname(os.path.abspath(__file__))
UNKNOWN = object()          # a value that is only known when the program runs


def literal(node):
    """What a piece of source stands for, as far as it can be read."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
        return -node.operand.value
    if isinstance(node, ast.Dict):
        out = {}
        for key, value in zip(node.keys, node.values):
            if key is None:
                out["**"] = UNKNOWN
            elif isinstance(key, ast.Constant):
                out[key.value] = literal(value)
        return out
    if isinstance(node, ast.List):
        return [literal(x) for x in node.elts]
    return UNKNOWN


def later(tree):
    """The dicts that get more fields later, as in q = {...} and then
    dict(q, chat_id=...): {the dict: the names of those fields}."""
    out = {}
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef):
            continue
        inside = list(ast.walk(function))
        for call in inside:
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "dict" \
                    and call.args and isinstance(call.args[0], ast.Name):
                for given in inside:
                    if isinstance(given, ast.Assign) and any(
                            isinstance(t, ast.Name) and t.id == call.args[0].id for t in given.targets):
                        values = [given.value.body, given.value.orelse] if isinstance(given.value, ast.IfExp) \
                            else [given.value]
                        for v in values:
                            if isinstance(v, ast.Dict):
                                out[v] = [k.arg or "**" for k in call.keywords]
    return out


def requests():
    """(file, line, request) for every request in the program."""
    for path in sorted(glob.glob(os.path.join(HERE, "..", "sona_telegram", "*.py"))):
        if os.path.basename(path) == "callsetup.py":
            continue            # what it says goes to the other program in a call, not to TDLib
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        more = later(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                got = literal(node)
                if isinstance(got.get("@type"), str):
                    got.update((name, UNKNOWN) for name in more.get(node, ()))
                    yield os.path.basename(path), node.lineno, got


class Requests(unittest.TestCase):
    def setUp(self):
        self.schema = tl.read(tl.COPY)

    def problems(self, obj, fields, name, whole):
        """Without the values that are not known yet."""
        out = []
        for key, value in obj.items():
            if key.startswith("@") or key == "**":
                continue
            if key not in fields:
                out.append("%s has no field %s" % (name, key))
            elif value is not UNKNOWN and not self.has_unknown(value):
                out += self.schema.value_problems(value, fields[key], "%s.%s" % (name, key), True,
                                                  (name, key) in self.schema.may_be_null)
            elif isinstance(value, dict) and isinstance(value.get("@type"), str):
                kind = value["@type"]
                allowed = self.schema.classes.get(fields[key], [fields[key]])
                if kind not in allowed:
                    out.append("%s.%s is a %s, not a %s" % (name, key, fields[key], kind))
        if whole and "**" not in obj:
            for key, kind in fields.items():
                if key not in obj and self.schema.is_object(kind) and (name, key) not in self.schema.may_be_null:
                    out.append("%s needs %s" % (name, key))
        return out

    def has_unknown(self, value):
        if isinstance(value, dict):
            return "**" in value or any(self.has_unknown(v) for v in value.values())
        if isinstance(value, list):
            return any(self.has_unknown(v) for v in value)
        return value is UNKNOWN

    def test_every_request_and_object(self):
        wrong, seen = [], set()
        for path, line, obj in requests():
            name = obj["@type"]
            seen.add(name)
            for what in (self.schema.functions, self.schema.types):
                if name in what:
                    for p in self.problems(obj, what[name][0], name, len(obj) > 1 or what is self.schema.functions):
                        wrong.append("%s:%d: %s" % (path, line, p))
                    break
            else:
                wrong.append("%s:%d: TDLib has no %s" % (path, line, name))
        self.assertEqual(wrong, [])
        self.assertGreater(len(seen & set(self.schema.functions)), 150)


if __name__ == "__main__":
    unittest.main()
