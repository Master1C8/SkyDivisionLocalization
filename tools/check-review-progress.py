#!/usr/bin/env python3
"""Verify editorial receipts against the unchanged Russian first draft."""

import argparse
import hashlib
import json
from pathlib import Path
import runpy


def verify(inventory, bindings, root, draft_files=None):
    source = json.loads(inventory.read_bytes())
    source_ids = {row["id"] for row in source["visible"]}
    display = "display-mappings.json"
    plan = root / "data/special-scenes.json"
    if draft_files is None:
        pin = json.loads((root / "data/editorial/decisions-01.json").read_bytes())["firstDraftCorpusSHA256"]
        draft_files = runpy.run_path(str(root / "tools/prepare-editorial.py"))["first_draft"](root, pin)
    rows = {}
    draft_hash = hashlib.sha256()
    for name, content in sorted(draft_files.items()):
        draft_hash.update(name.encode() + b"\0" + content)
        if name != display:
            rows[f"locales/ru/{name}"] = (content, json.loads(content))

    reviewed = set()
    proposed = set()
    reviewed_paths = []
    display_reviewed = 0
    glossary_hash = None
    receipts = sorted((root / "data/editorial").glob("semantic-*.json"))
    pins = {
        "sourceInventorySHA256": hashlib.sha256(inventory.read_bytes()).hexdigest(),
        "nativeBindingsSHA256": hashlib.sha256(bindings.read_bytes()).hexdigest(),
        "firstDraftCorpusSHA256": draft_hash.hexdigest(),
    }
    for path in receipts:
        receipt = json.loads(path.read_bytes())
        for name, expected in pins.items():
            if receipt[name] != expected:
                raise ValueError(f"{path.name}: changed {name}")
        if glossary_hash is None:
            glossary_hash = receipt["glossarySHA256"]
        elif receipt["glossarySHA256"] != glossary_hash:
            raise ValueError(f"{path.name}: inconsistent glossary fingerprint")
        count = 0
        for packet in receipt["packets"]:
            target = packet["target"]
            raw, batch = rows[target]
            packet_ids = packet["reviewIds"]
            if (packet_ids != list(batch)
                    or packet["targetSHA256"] != hashlib.sha256(raw).hexdigest()
                    or set(packet_ids) & reviewed
                    or not set(packet_ids) <= source_ids):
                raise ValueError(f"{path.name}: invalid or overlapping packet {target}")
            for finding in packet["findings"]:
                key = finding["id"]
                if key not in batch or key in proposed or not finding["reason"] or not finding["proposed"]:
                    raise ValueError(f"{path.name}: invalid finding {key}")
                proposed.add(key)
            reviewed.update(packet_ids)
            reviewed_paths.append(target)
            count += len(packet_ids)
        if count != receipt["reviewedOccurrences"]:
            raise ValueError(f"{path.name}: invalid reviewed count")
        if "displayReview" in receipt:
            if display_reviewed:
                raise ValueError(f"{path.name}: duplicate display review")
            review = receipt["displayReview"]
            if (review["sourcePlanSHA256"] != hashlib.sha256(plan.read_bytes()).hexdigest()
                    or review["targetMappingsSHA256"] != hashlib.sha256(draft_files[display]).hexdigest()
                    or {name: set(keys) for name, keys in review["reviewed"].items()}
                    != {name: set(keys) for name, keys in json.loads(draft_files[display]).items()}):
                raise ValueError(f"{path.name}: changed or incomplete display review")
            display_reviewed = sum(len(keys) for keys in review["reviewed"].values())
    targets = list(rows)
    if reviewed_paths != targets[:len(reviewed_paths)]:
        raise ValueError("Receipts must form a contiguous prefix in authored batch order")
    print(f"Receipt coverage: {len(reviewed)}/{len(source_ids)} script occurrences")
    print(f"Display mappings in receipts: {display_reviewed}")
    print(f"Proposed corrections: {len(proposed)}")
    if len(reviewed_paths) < len(targets):
        print(f"Next packet: {targets[len(reviewed_paths)]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("bindings", type=Path)
    args = parser.parse_args()
    try:
        verify(args.inventory, args.bindings, Path(__file__).resolve().parent.parent)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
