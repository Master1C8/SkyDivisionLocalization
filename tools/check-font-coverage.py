#!/usr/bin/env python3
"""Report cmap coverage of the complete authored text using the bundled fonts."""

import argparse
import hashlib
import json
import re
import subprocess
import unicodedata
from collections import defaultdict
from pathlib import Path


def codepoints(value):
    rendered = re.sub(r"\{[^{}]*\}|\[[^\[\]]*\]", "", value)
    return {ord(char) for char in rendered if not unicodedata.category(char).startswith("C")}


def repertoire(inventory, locale):
    groups = defaultdict(set)
    translations = {}
    digest = hashlib.sha256()
    for path in sorted(locale.glob("[0-9]*.json")):
        content = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + content)
        for key, value in json.loads(content).items():
            if key in translations:
                raise ValueError(f"Duplicate translation ID {key}")
            translations[key] = value
    rows = json.loads(inventory.read_bytes())["visible"]
    if set(translations) != {row["id"] for row in rows}:
        raise ValueError("Run the complete text check before computing font coverage")
    for row in rows:
        kind = row["kind"]
        if kind.startswith("engine-ui"):
            group = "engine interface"
        elif kind in {"choice", "game-ui", "input-placeholder", "input-prompt"}:
            group = "authored interface"
        else:
            group = "dialogue and names"
        groups[group].update(codepoints(translations[row["id"]]))
    path = locale / "display-mappings.json"
    content = path.read_bytes()
    digest.update(path.name.encode() + b"\0" + content)
    for name, mapping in json.loads(content).items():
        for value in mapping.values():
            groups[name].update(codepoints(value))
    return groups, digest.hexdigest()


def font_charset(path):
    output = subprocess.check_output(
        ["fc-query", "--format", "%{family}\t%{style}\n%{charset}", str(path)], text=True
    )
    face, ranges = output.split("\n", 1)
    points = set()
    for token in ranges.split():
        start, _, end = token.partition("-")
        points.update(range(int(start, 16), int(end or start, 16) + 1))
    return face, points


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("locale", type=Path)
    args = parser.parse_args()
    groups, digest = repertoire(args.inventory, args.locale)
    all_points = set.union(*groups.values())
    print(f"Corpus SHA-256: {digest}; distinct code points: {len(all_points)}")
    base = args.bundle / "Contents/Resources/autorun"
    for relative in (
        "game/futurarener.regular.otf",
        "renpy/common/DejaVuSans.ttf",
        "renpy/common/DejaVuSans-Bold.ttf",
        "renpy/common/_OpenDyslexic3-Regular.ttf",
    ):
        path = base / relative
        face, points = font_charset(path)
        print(f"{path.name} ({face}): {len(points & all_points)}/{len(all_points)}")
        print(f"  SHA-256: {hashlib.sha256(path.read_bytes()).hexdigest()}")
        for name, required in groups.items():
            missing = required - points
            codes = " ".join(f"U+{point:04X}" for point in sorted(missing))
            print(f"  {name}: {len(required) - len(missing)}/{len(required)} {codes}".rstrip())


if __name__ == "__main__":
    main()
