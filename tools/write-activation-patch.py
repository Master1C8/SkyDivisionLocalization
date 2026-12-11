#!/usr/bin/env python3
"""Export a text patch for the two accepted Ren'Py activation edits."""

import argparse
from difflib import diff_bytes, unified_diff
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATHS = {"screens.rpy", "script.rpy"}


def digest(content):
    return hashlib.sha256(content).hexdigest()


def checked_edit(source, record):
    if digest(source) != record["sourceSHA256"]:
        raise ValueError("The original script does not match the accepted source hash")
    newline = b"\r\n" if b"\r\n" in source else b"\n"
    replacements = [
        (edit['old'].encode('utf-8') + newline,
         edit['new'].encode('utf-8').replace(b"\n", newline) + newline)
        for edit in record["replacements"]
    ]
    target = source
    for old, new in replacements:
        if target.count(old) != 1 or new in target:
            raise ValueError("The original edit anchor is absent or ambiguous")
        target = target.replace(old, new, 1)
    if digest(target) != record["resultSHA256"]:
        raise ValueError("The edited script does not match the accepted target hash")
    reversed_target = target
    for old, new in reversed(replacements):
        if reversed_target.count(new) != 1:
            raise ValueError("The reverse edit anchor is absent or ambiguous")
        reversed_target = reversed_target.replace(new, old, 1)
    if reversed_target != source:
        raise ValueError("The accepted edits do not reverse to the original bytes")
    return target


def activation_patch(game, native):
    report = json.loads((ROOT / "data/editorial/independent-02.json").read_bytes())
    manifest_bytes = (native / "manifest.json").read_bytes()
    if (report["status"] != "clean" or report["findings"]
            or digest(manifest_bytes) != report["nativeExportManifestSHA256"]):
        raise ValueError("The native manifest is outside the accepted independent audit")
    manifest = json.loads(manifest_bytes)
    actual = {str(path.relative_to(native)) for path in native.rglob("*") if path.is_file()}
    if actual != manifest["files"].keys() | {"manifest.json"}:
        raise ValueError("Native export contains missing or unexpected files")
    for path, expected in manifest["files"].items():
        if digest((native / path).read_bytes()) != expected:
            raise ValueError(f"Native file differs from the accepted manifest: {path}")
    activation_bytes = (native / "activation.json").read_bytes()
    activation = json.loads(activation_bytes)
    if activation["language"] != "ruso" or activation["sourceEdits"].keys() != SCRIPT_PATHS:
        raise ValueError("Unexpected scope for the Russian source patch")
    patch = bytearray()
    for path, record in sorted(activation["sourceEdits"].items()):
        source = (game / path).read_bytes()
        target = checked_edit(source, record)
        patch.extend(b"".join(diff_bytes(
            unified_diff, source.splitlines(keepends=True), target.splitlines(keepends=True),
            fromfile=f"a/{path}".encode(), tofile=f"b/{path}".encode(),
        )))
        if not patch.endswith(b"\n"):
            raise ValueError(f"Unexpected unterminated hunk in {path}")
    return bytes(patch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        patch = activation_patch(args.app / "Contents/Resources/autorun/game", args.native)
        with args.output.open("xb") as stream:
            stream.write(patch)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Activation patch SHA-256: {digest(patch)}")


if __name__ == "__main__":
    main()
