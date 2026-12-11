#!/usr/bin/env python3
"""Export text patches for the Russian activation or multilingual name input."""

import argparse
from difflib import diff_bytes, unified_diff
import hashlib
import json
from pathlib import Path
import re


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


def verified_native_manifest(native):
    manifest = json.loads((native / "manifest.json").read_bytes())
    actual = {str(path.relative_to(native)) for path in native.rglob("*") if path.is_file()}
    if actual != manifest["files"].keys() | {"manifest.json"}:
        raise ValueError("Native export contains missing or unexpected files")
    for path, expected in manifest["files"].items():
        if digest((native / path).read_bytes()) != expected:
            raise ValueError(f"Native file differs from the accepted manifest: {path}")
    return manifest


def patch_records(game, records):
    patch = bytearray()
    for path, record in sorted(records.items()):
        source = (game / path).read_bytes()
        target = checked_edit(source, record)
        patch.extend(b"".join(diff_bytes(
            unified_diff, source.splitlines(keepends=True), target.splitlines(keepends=True),
            fromfile=f"a/{path}".encode(), tofile=f"b/{path}".encode(),
        )))
        if not patch.endswith(b"\n"):
            raise ValueError(f"Unexpected unterminated hunk in {path}")
    return bytes(patch)


def activation_patch(game, native):
    report = json.loads((ROOT / "data/editorial/independent-02.json").read_bytes())
    manifest_hash = digest((native / "manifest.json").read_bytes())
    if (report["status"] != "clean" or report["findings"]
            or manifest_hash != report["nativeExportManifestSHA256"]):
        raise ValueError("The native manifest is outside the accepted independent audit")
    verified_native_manifest(native)
    activation = json.loads((native / "activation.json").read_bytes())
    if activation["language"] != "ruso" or activation["sourceEdits"].keys() != SCRIPT_PATHS:
        raise ValueError("Unexpected scope for the Russian source patch")
    return patch_records(game, activation["sourceEdits"])


def player_input_patch(game, inventory_path, layers):
    raw_inventory = inventory_path.read_bytes()
    inventory_hash = digest(raw_inventory)
    report = json.loads((ROOT / "data/editorial/independent-02.json").read_bytes())
    if inventory_hash != report["sourceInventorySHA256"]:
        raise ValueError("Inventory differs from the supported Sky Division build")
    inventory = json.loads(raw_inventory)
    script_hash = next(row["sha256"] for row in inventory["files"] if row["path"] == "script.rpy")
    required = {
        "?": {"script.rpy:2156:29"},
        "Player": {"script.rpy:2156:44", "script.rpy:2162:20"},
    }
    languages = set()
    for native in layers:
        manifest = verified_native_manifest(native)
        language = manifest.get("language")
        if language is None and digest((native / "manifest.json").read_bytes()) == report["nativeExportManifestSHA256"]:
            language = json.loads((native / "activation.json").read_bytes())["language"]
        if (not isinstance(language, str) or not re.fullmatch(r"[A-Za-z_]\w*", language, re.ASCII)
                or language in languages
                or manifest["sourceInventorySHA256"] != inventory_hash
                or manifest["nativeBindingsSHA256"] != report["nativeBindingsSHA256"]):
            raise ValueError(f"Unexpected language or source bindings in {native}")
        if not all(origins <= set(manifest["stringOrigins"].get(key, []))
                   for key, origins in required.items()):
            raise ValueError(f"Missing player-name string bindings in {native}")
        languages.add(language)
    if not languages:
        raise ValueError("At least one verified native locale layer is required")

    condition = f"_preferences.language in {tuple(sorted(languages))!r}"
    prompt = f'renpy.translate_string("?") if {condition} else "?"'
    default = f'renpy.translate_string("Player") if {condition} else "Player"'
    replacements = [
        {"old": '    $ Myname = renpy.input ("?", default = "Player")',
         "new": f"    $ Myname = renpy.input ({prompt}, default = {default})"},
        {"old": '        $ Myname = "Player"',
         "new": f"        $ Myname = {default}"},
    ]
    source = (game / "script.rpy").read_bytes()
    if digest(source) != script_hash:
        raise ValueError("Player input source differs from the pinned script")
    newline = b"\r\n" if b"\r\n" in source else b"\n"
    target = source
    for edit in replacements:
        before = edit["old"].encode() + newline
        if target.count(before) != 1:
            raise ValueError("A player input source anchor is absent or ambiguous")
        target = target.replace(before, edit["new"].encode() + newline, 1)
    return patch_records(game, {"script.rpy": {
        "sourceSHA256": script_hash,
        "resultSHA256": digest(target),
        "replacements": replacements,
    }})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--player-input", type=Path, metavar="INVENTORY",
                        help="Generate the shared player-input patch for the supplied native layers")
    parser.add_argument("--layer", type=Path, action="append", default=[], metavar="NATIVE")
    args = parser.parse_args()
    if args.layer and not args.player_input:
        parser.error("--layer requires --player-input")
    try:
        game = args.app / "Contents/Resources/autorun/game"
        if args.player_input:
            patch = player_input_patch(game, args.player_input, [args.native, *args.layer])
        else:
            patch = activation_patch(game, args.native)
        with args.output.open("xb") as stream:
            stream.write(patch)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Activation patch SHA-256: {digest(patch)}")


if __name__ == "__main__":
    main()
