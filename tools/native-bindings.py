#!/usr/bin/env python3
"""Read inert Ren'Py AST records to verify native dialogue bindings offline."""

import argparse
import ast
import collections
import hashlib
import io
import json
import pickle
import pickletools
import re
import struct
import zlib
from pathlib import Path

HEADER = b"RENPY RPC2"
MAX_EXPANDED = 64 * 1024 * 1024
INERT_MODULES = {
    "renpy.ast", "renpy.astsupport", "renpy.atl", "renpy.display.image",
    "renpy.display.layout", "renpy.parameter", "renpy.sl2.slast", "renpy.ui",
}
SAFE_CONTAINERS = {
    ("builtins", "list"): list,
    ("builtins", "dict"): dict,
    ("builtins", "set"): set,
    ("builtins", "frozenset"): frozenset,
    ("collections", "defaultdict"): collections.defaultdict,
    ("renpy.revertable", "RevertableDict"): dict,
    ("renpy.revertable", "RevertableList"): list,
    ("renpy.revertable", "RevertableSet"): set,
}
BLOCKED_OPCODES = {"EXT1", "EXT2", "EXT4", "PERSID", "BINPERSID", "NEXT_BUFFER"}


class Record:
    def __new__(cls, *args, **kwargs):
        return object.__new__(cls)

    def __init__(self, *args, **kwargs):
        self.state = None

    def __setstate__(self, state):
        self.state = state


class NeutralReader(pickle.Unpickler):
    def __init__(self, stream):
        super().__init__(stream)
        self.types = {}

    def find_class(self, module, name):
        key = module, name
        if key in SAFE_CONTAINERS:
            return SAFE_CONTAINERS[key]
        if module not in INERT_MODULES or not name.isidentifier():
            raise ValueError(f"Unsupported compiled-script record {module}.{name}")
        # Never import, instantiate or execute a game or Ren'Py type.
        if key not in self.types:
            self.types[key] = type(name, (Record,), {})
        return self.types[key]

    def persistent_load(self, pid):
        raise ValueError("External compiled-script record references are forbidden")


def compiled_tree(raw):
    if not raw.startswith(HEADER):
        raise ValueError("Expected a version 2 compiled script")
    for cursor in range(len(HEADER), len(raw)-11, 12):
        slot, start, count = struct.unpack_from("<III", raw, cursor)
        if slot == 0:
            break
        if slot != 2:
            continue
        if start + count > len(raw):
            raise ValueError("Compiled script slot exceeds file size")
        inflater = zlib.decompressobj()
        payload = inflater.decompress(raw[start:start+count], MAX_EXPANDED + 1)
        if len(payload) > MAX_EXPANDED or not inflater.eof:
            raise ValueError("Invalid or oversized compiled script slot")
        for opcode, _, _ in pickletools.genops(payload):
            if opcode.name in BLOCKED_OPCODES:
                raise ValueError(f"Unsupported pickle opcode {opcode.name}")
        envelope = NeutralReader(io.BytesIO(payload)).load()
        if not isinstance(envelope, tuple) or len(envelope) != 2 or not isinstance(envelope[1], list):
            raise ValueError("Unexpected compiled script root")
        return envelope[1]
    raise ValueError("Compiled script lacks its restructured slot")


def record_values(tree):
    stack = [tree]
    seen = set()
    while stack:
        value = stack.pop()
        if id(value) in seen:
            continue
        seen.add(id(value))
        if isinstance(value, Record):
            state = getattr(value, "state", None)
            if isinstance(state, tuple):
                fields = {}
                for part in state:
                    if isinstance(part, dict):
                        fields.update(part)
            else:
                fields = state
            if isinstance(fields, dict):
                yield type(value).__name__, fields
                stack.append(state)
        elif isinstance(value, dict):
            stack.extend(reversed(list(value.values())))
        elif isinstance(value, (tuple, list)):
            stack.extend(reversed(value))


def say_text(literal):
    # Ren'Py string whitespace and escape handling precedes AST serialization.
    if literal.startswith(("r'", 'r"')):
        return ast.literal_eval(literal)
    text = re.sub("[ \\n]+", " ", literal[1:-1])
    escapes = {"{": "{{", "[": "[[", "%": "%%", "n": "\n"}

    def dequote(match):
        if match[2]:
            return chr(int(match[2], 16))
        return escapes.get(match[1], match[1])

    return re.sub(r"\\(u([0-9a-fA-F]{1,4})|.)", dequote, text)


def validate(game, inventory):
    by_script = collections.defaultdict(list)
    choices = collections.defaultdict(collections.Counter)
    compiled = {}
    for row in inventory["visible"]:
        if row["kind"] == "choice":
            path = row["id"].rsplit(":", 2)[0]
            choices[path][say_text(row["literal"])] += 1
        if row["kind"] in {"dialogue", "narration", "special-visible-state"}:
            path, line, _ = row["id"].rsplit(":", 2)
            by_script[path].append((int(line), row))
    chosen, missing, mismatched, menu_counts, menu_errors = [], [], [], {}, []
    for path in sorted(by_script.keys() | choices.keys()):
        rows = by_script[path]
        blob = (game / path).with_suffix(".rpyc").read_bytes()
        compiled[path] = hashlib.sha256(blob).hexdigest()
        ast_rows = collections.defaultdict(list)
        captions = collections.Counter()
        for kind, fields in record_values(compiled_tree(blob)):
            if kind in {"TranslateSay", "Say"} and fields.get("identifier"):
                ast_rows[fields.get("linenumber")].append(fields)
            if kind == "Menu":
                captions.update(item[0] for item in fields["items"])
        if choices[path] != captions:
            menu_errors.append(path)
        if captions:
            menu_counts[path] = sum(captions.values())
        for line, row in rows:
            possibilities = ast_rows[line]
            matching = [
                fields for fields in possibilities
                if fields.get("what") == say_text(row["literal"])
                and fields.get("who") == row.get("speaker")
            ]
            if len(matching) == 1:
                chosen.append({"id": row["id"], "renpy_id": matching[0]["identifier"]})
            elif possibilities:
                mismatched.append(row["id"])
            else:
                missing.append(row["id"])
    if len({row["renpy_id"] for row in chosen}) != len(chosen):
        raise ValueError("Duplicate native dialogue bindings")
    return {"bindings": chosen, "compiled_sha256": compiled, "missing": missing,
            "mismatched": mismatched, "menu_counts": menu_counts, "menu_errors": menu_errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    inventory = json.loads(args.inventory.read_bytes())
    result = validate(args.app / "Contents/Resources/autorun/game", inventory)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print({key: len(value) for key, value in result.items()})
    for key in ("missing", "mismatched", "menu_errors"):
        if result[key]:
            print(key, result[key][:12])
    print(f'Verified choice occurrences: {sum(result["menu_counts"].values())}')
    return 1 if any(result[key] for key in ("missing", "mismatched", "menu_errors")) else 0


if __name__ == "__main__":
    raise SystemExit(main())
