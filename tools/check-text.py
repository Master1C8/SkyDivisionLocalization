#!/usr/bin/env python3
"""Verify authored locale rows against their pinned source inventory."""

import argparse
import collections
import hashlib
import json
import re
from pathlib import Path

CONTROLS = re.compile(r"\[\[|\[([^\[\]\r\n]+)\]|\{\{|\{([^{}\r\n]*)\}")
PERCENT_FORMAT = re.compile(r"%%|%(?:\([^)]+\))?[#0+\-]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[diouxXeEfFgGcrsa]")
DATE_FORMAT = re.compile(r"%[A-Za-z%]")
DATE_FIELDS = {
    "screens.rpy:658:54": ["%d", "%m", "%Y", "%H", "%M"],
    "tl/None/common.rpym:278:9": ["%d", "%b", "%H", "%M"],
}
BOUND_AS_STRING = {"choice", "engine-ui", "engine-ui-fallback", "game-ui", "speaker-label"}


def json_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"Duplicate JSON key: {key}")
        data[key] = value
    return data


def read_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=json_object)


def controls(text):
    # [_] and {_} are interpolation and text tags, unless escaped by doubling.
    return [m.group(0) for m in CONTROLS.finditer(text)]


def validate(inventory, batches, special, *, source_date_formats=False):
    source = {row["id"]: row for row in inventory["visible"]}
    expected_special = {
        key for case in special["cases"] if case["id"] == "hunt-result"
        for key in case["visibleIds"]
    }
    if expected_special != {key for key, row in source.items() if row["kind"] == "special-visible-state"}:
        raise ValueError("Translated state routes do not cover the complete source set")
    done, string_keys = {}, {}
    for path in sorted(batches):
        for key, russian in read_json(path).items():
            if key in done or key not in source:
                raise ValueError(f"{path}: duplicate or unknown source ID {key}")
            if not isinstance(russian, str) or not russian.strip():
                raise ValueError(f"{path}: missing target text for {key}")
            row = source[key]
            original = row["text"]
            if original in {"?????", "Dahk thar zent terran."} and russian != original:
                raise ValueError(f"{key}: protected literal changed")
            if key in expected_special:
                if russian != original[:-1] + "!t]":
                    raise ValueError(f"{key}: display-only state adapter altered its source field")
            elif controls(original) != controls(russian):
                raise ValueError(f"{key}: markup or placeholders changed")
            if key in DATE_FIELDS:
                fields = DATE_FORMAT.findall(russian)
                expected = DATE_FIELDS[key]
                if source_date_formats:
                    fields = sorted(fields)
                    expected = sorted(DATE_FORMAT.findall(original))
                if fields != expected:
                    raise ValueError(f"{key}: unexpected localized date fields")
            elif PERCENT_FORMAT.findall(original) != PERCENT_FORMAT.findall(russian):
                raise ValueError(f"{key}: percent-format placeholders changed")
            if row["kind"] in BOUND_AS_STRING:
                lookup = row.get("key", original)
                previous = string_keys.setdefault(lookup, russian)
                if previous != russian:
                    raise ValueError(f"{key}: inconsistent Russian outputs for one engine string key")
            done[key] = russian
    return done


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("locale", type=Path)
    parser.add_argument("--complete", action="store_true")
    args = parser.parse_args()
    base = Path(__file__).resolve().parent.parent
    registry = read_json(base / "data/special-scenes.json")
    inventory = read_json(args.inventory)
    if hashlib.sha256(args.inventory.read_bytes()).hexdigest() != registry["sourceSHA256"]:
        parser.error("Inventory does not match the pinned special-scene register")
    batches = list(args.locale.glob("[0-9]*.json"))
    if not batches:
        parser.error("No authored batches")
    try:
        done = validate(inventory, batches, registry)
        mappings = read_json(args.locale / "display-mappings.json")
        if set(mappings["hunt-result"]) != {"acierto", "fallo"}:
            raise ValueError("Both hunt-result keys must remain exact")
        if len(set(mappings["hunt-result"].values())) != 2:
            raise ValueError("The localized outcomes must remain distinguishable")
        promo = next(case for case in registry["cases"] if case["id"] == "patreon-promo")
        if set(mappings["patreon-promo"]) != set(promo["sourceText"]):
            raise ValueError("Image copy differs from the pinned source phrase set")
    except (KeyError, ValueError) as error:
        parser.error(str(error))
    total = len(inventory["visible"])
    counts = collections.Counter(row["kind"] for row in inventory["visible"] if row["id"] in done)
    print(f"{len(done)}/{total} authored script rows across {len(batches)} batch files")
    print(dict(sorted(counts.items())))
    if args.complete and len(done) != total:
        parser.error(f"{total - len(done)} source rows are still pending")


if __name__ == "__main__":
    main()
