#!/usr/bin/env python3
"""Export Russian Ren'Py text sources from the pinned editorial candidate."""

import argparse
import ast
from collections import defaultdict
import json
from pathlib import Path
import re
import runpy
import shutil
import tempfile


ROOT = Path(__file__).resolve().parent.parent
CHECK = runpy.run_path(str(ROOT / "tools/check-text.py"))
EDIT = runpy.run_path(str(ROOT / "tools/prepare-editorial.py"))
SAY_TEXT = runpy.run_path(str(ROOT / "tools/native-bindings.py"))["say_text"]
SAY_KINDS = {"dialogue", "narration", "special-visible-state"}
STRING_KINDS = CHECK["BOUND_AS_STRING"] | {"input-placeholder", "input-prompt"}


def literal(text):
    value = json.dumps(text, ensure_ascii=False)
    if ast.literal_eval(value) != text:
        raise ValueError("Source literal does not round-trip through the string-table parser")
    return value


def say_literal(text):
    value = re.sub(r" {2,}", lambda m: r"\u0020" * len(m[0]), literal(text))
    if SAY_TEXT(value) != text:
        raise ValueError("Text does not round-trip through the authored dialogue grammar")
    return value


def emit(game, inventory, bindings, targets, display_mappings):
    script_files = {entry["path"]: entry["sha256"] for entry in inventory["files"]}
    identifiers = {r["id"]: r["renpy_id"] for r in bindings["bindings"]}
    if bindings["missing"] or bindings["mismatched"] or bindings["menu_errors"]:
        raise ValueError("The source binding registry has unresolved records")
    if len(identifiers) != len(set(identifiers.values())):
        raise ValueError("Duplicate dialogue ID")
    seen_bindings, texts, source_cache = set(), defaultdict(list), {}
    translations, origins = {}, defaultdict(list)

    def add_key(key, value, stable_id):
        if translations.setdefault(key, value) != value:
            raise ValueError(f"Different translations for one string key {key!r}, including {stable_id}")
        origins[key].append(stable_id)

    for row in inventory["visible"]:
        stable_id = row["id"]
        value = targets[stable_id]
        kind = row["kind"]
        if kind in STRING_KINDS:
            key = row.get("key", row["text"])
            if kind == "choice":
                key = SAY_TEXT(row["literal"])
            add_key(key, value, stable_id)
            continue
        if kind not in SAY_KINDS:
            raise ValueError(f"Unhandled visible kind {kind}: {stable_id}")
        identifier = identifiers[stable_id]
        if not re.fullmatch(r"[A-Za-z_]\w*", identifier):
            raise ValueError(f"Invalid Ren'Py ID: {identifier}")
        seen_bindings.add(stable_id)
        path, line, column = stable_id.rsplit(":", 2)
        if path not in source_cache:
            blob = (game / path).read_bytes()
            if EDIT["sha256"](blob) != script_files[path]:
                raise ValueError(f"Source changed: {path}")
            source_cache[path] = blob.decode("utf-8").splitlines()
        source_line = source_cache[path][int(line) - 1]
        offset = int(column) - 1
        original = row["literal"]
        if source_line[offset:offset + len(original)] != original:
            raise ValueError(f"Source text span changed: {stable_id}")
        # The authored speaker can have display attributes, such as the `d 8` record.
        say = source_line[:offset].lstrip()
        say += say_literal(value) + source_line[offset + len(original):]
        texts[path].append(f"# {stable_id}\ntranslate ruso {identifier}:\n    {say}\n")

    if seen_bindings != identifiers.keys():
        raise ValueError("Native dialogue bindings and visible IDs differ")
    for key, value in display_mappings["hunt-result"].items():
        add_key(key, value, f"display-mappings:hunt-result:{key}")
    strings = [f"    old {literal(key)}\n    new {literal(value)}\n" for key, value in translations.items()]
    files = {f"tl/ruso/{path}": "\n".join(blocks).encode("utf-8") for path, blocks in texts.items()}
    files["tl/ruso/zz_skydiv_strings.rpy"] = ("translate ruso strings:\n\n" + "\n".join(strings)).encode("utf-8")
    return files, {"dialogueBindings": len(seen_bindings), "stringKeys": len(translations),
                   "stringOccurrences": sum(map(len, origins.values()))}, origins


def activation_sources(game, inventory, display_mappings):
    source_hashes = {record["path"]: record["sha256"] for record in inventory["files"]}
    changes = {
        "screens.rpy": [(
            '        textbutton _("Arabic") action Language("arabe")',
            '        textbutton _("Arabic") action Language("arabe")\n\n'
            '        textbutton "Русский" action Language("ruso") text_font "DejaVuSans.ttf"',
        )],
        "script.rpy": [(
            '    $ Myname = renpy.input ("?", default = "Player")',
            '    $ Myname = renpy.input (renpy.translate_string("?") if _preferences.language == "ruso" else "?", '
            'default = renpy.translate_string("Player") if _preferences.language == "ruso" else "Player")',
        ), (
            '        $ Myname = "Player"',
            '        $ Myname = renpy.translate_string("Player") if _preferences.language == "ruso" else "Player"',
        )],
    }
    records = {}
    for path, edits in changes.items():
        raw = (game / path).read_bytes()
        if EDIT["sha256"](raw) != source_hashes[path]:
            raise ValueError(f"Activation source changed: {path}")
        newline = "\r\n" if b"\r\n" in raw else "\n"
        text = raw.decode("utf-8")
        for old, new in edits:
            anchor = old + newline
            if text.count(anchor) != 1:
                raise ValueError(f"Activation anchor absent or ambiguous in {path}: {old}")
            text = text.replace(anchor, new.replace("\n", newline) + newline)
        # Store only the authored edits and digests, with no second copy of the game scripts.
        records[path] = {"sourceSHA256": source_hashes[path],
                         "resultSHA256": EDIT["sha256"](text.encode("utf-8")),
                         "replacements": [{"old": old, "new": new} for old, new in edits]}

    styles = set()
    style_name = None
    for line in (game / "screens.rpy").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^style (\w+)(?: is \w+)?:$", line)
        if match:
            style_name = match[1]
        elif line and not line[0].isspace():
            style_name = None
        elif style_name and line.strip().startswith("properties gui.text_properties("):
            styles.add(style_name)
    if not {"default", "input", "input_prompt", "say_label", "say_dialogue", "choice_button_text",
            "button_text", "navigation_button_text", "slot_button_text"} <= styles:
        raise ValueError("One or more Russian font surfaces were missed")
    font = "\n".join(f'translate ruso style {style}:\n    font "DejaVuSans.ttf"\n' for style in sorted(styles))
    legacy = sorted(str(path.relative_to(game)) for path in (game / "tl/ruso").rglob("*")
                    if path.is_file() and path.suffix in {".rpy", ".rpyc", ".rpym", ".rpymc"})
    if not legacy:
        raise ValueError("The pinned build has no Russian scaffold")
    activation = {
        "language": "ruso",
        "sourceEdits": records,
        "legacyScaffold": legacy,
        "fontStyles": sorted(styles),
        "localizedArtworkText": display_mappings["patreon-promo"],
        "runtime": "unrun",
        "visual": "unrun",
    }
    return font.encode("utf-8"), activation


def export(app, inventory_path, bindings_path, candidate, output):
    plan = CHECK["read_json"](candidate / "changes.json")
    for path, key in [(inventory_path, "sourceInventorySHA256"), (bindings_path, "nativeBindingsSHA256")]:
        if EDIT["sha256"](path.read_bytes()) != plan[key]:
            raise ValueError(f"Changed input {path}")
    locale = candidate / "ru"
    raw_corpus = {p.name: p.read_bytes() for p in locale.glob("*.json")}
    if EDIT["corpus_hash"](raw_corpus) != plan["resultCorpusSHA256"]:
        raise ValueError("Candidate differs from the adjudicated corpus")
    inventory = CHECK["read_json"](inventory_path)
    scenes = CHECK["read_json"](ROOT / "data/special-scenes.json")
    target = CHECK["validate"](inventory, list(locale.glob("[0-9]*.json")), scenes)
    if set(target) != {row["id"] for row in inventory["visible"]}:
        raise ValueError("Incomplete authored corpus")
    game = app / "Contents/Resources/autorun/game"
    display_mappings = CHECK["read_json"](locale / "display-mappings.json")
    files, counts, origins = emit(game, inventory, CHECK["read_json"](bindings_path), target,
                                  display_mappings)
    font, activation = activation_sources(game, inventory, display_mappings)
    files["tl/ruso/zz_skydiv_fonts.rpy"] = font
    files["activation.json"] = EDIT["json_bytes"](activation)
    manifest = {"corpusSHA256": plan["resultCorpusSHA256"], "counts": counts,
                "sourceInventorySHA256": plan["sourceInventorySHA256"],
                "nativeBindingsSHA256": plan["nativeBindingsSHA256"],
                "files": {path: EDIT["sha256"](blob) for path, blob in sorted(files.items())},
                "stringOrigins": origins}
    temporary = Path(tempfile.mkdtemp(prefix=".export-", dir=output.parent))
    try:
        for path, blob in files.items():
            destination = temporary / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(blob)
        (temporary / "manifest.json").write_bytes(EDIT["json_bytes"](manifest))
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        temporary.rename(output)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    print(json.dumps(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("app", "inventory", "bindings", "candidate", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        export(args.app, args.inventory, args.bindings, args.candidate, args.output)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
