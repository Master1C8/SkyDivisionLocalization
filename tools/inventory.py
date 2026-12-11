#!/usr/bin/env python3
"""Inventory the pinned Ren'Py scripts without importing or running the engine."""

import argparse
import ast
import hashlib
import io
import json
import re
import token
import tokenize
from collections import Counter
from pathlib import Path

ENGINE_STRINGS = "tl/None/common.rpym"
IGNORED = {token.ENCODING, token.INDENT, token.DEDENT, token.NL, token.ENDMARKER, token.COMMENT}
# The complete list is checked against the statements in this supported bundle.
TECHNICAL = {
    "action", "add", "background", "bar", "base_bar", "bottom_bar", "build",
    "color", "config", "elif", "font", "foreground", "id", "if", "image",
    "input", "key", "layout", "left_bar", "properties", "renpy", "scrollbars",
    "right_bar", "size_group", "style", "style_prefix", "text_color", "thumb", "timer",
    "top_bar", "variant",
}
DISPLAY_FIRST = {"text", "textbutton", "label"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def statements(raw):
    """Yield tokenized logical statements while retaining physical source locations."""
    line = []
    for part in tokenize.tokenize(io.BytesIO(raw).readline):
        if part.type in {token.NEWLINE, token.ENDMARKER}:
            if line:
                yield line
                line = []
        elif part.type not in IGNORED and part.string.strip():
            if part.type == token.ERRORTOKEN and part.string != "$":
                raise ValueError(f"Unexpected lexer token {part.string!r} at {part.start}")
            line.append(part)


def scripts(game):
    paths = [p for p in game.rglob("*.rpy") if "tl" not in p.relative_to(game).parts]
    module = game / ENGINE_STRINGS
    if not module.is_file():
        raise ValueError(f"Missing engine Spanish strings: {module}")
    paths.append(module)
    unclassified = [
        p.relative_to(game) for p in game.rglob("*.rpyc")
        if "tl" not in p.relative_to(game).parts and not p.with_suffix(".rpy").is_file()
    ]
    if unclassified:
        raise ValueError(f"Compiled scripts without editable sources: {unclassified}")
    return sorted(paths)


def translatable_call(parts, index):
    """Explicit Ren'Py _() call enclosing this string's exact token."""
    return (
        index >= 2 and index + 1 < len(parts)
        and parts[index-2:index] == ["_", "("] and parts[index+1] == ")"
    )


def classify(path, parts, index, positions, speakers, atl):
    first = parts[0]
    if path == ENGINE_STRINGS:
        return {"old": "protected-engine-key", "new": "engine-ui"}[first]
    if atl:
        return "protected-animation"
    if translatable_call(parts, index):
        return "speaker-label" if "Character" in parts[:index] and first == "define" else "game-ui"
    if positions[0] == 0:
        if index != 0:
            return "protected-choice-condition"
        if parts[-1] == ":":
            return "choice"
        return "narration"
    if first in speakers:
        if index != positions[0]:
            raise ValueError("Multiple literals in a speaker statement need explicit classification")
        return "dialogue"
    if first == "define":
        if "Character" in parts and index == positions[0]:
            return "speaker-label"
        return "protected-definition"
    if first == "$":
        if path == "script.rpy" and parts[:3] == ["$", "Myname", "="]:
            if "input" in parts:
                return "input-placeholder" if "default" in parts[:index] else "input-prompt"
            if parts[index] not in {'""', "''"}:
                return "input-placeholder"
        return "protected-assignment"
    if first in DISPLAY_FIRST:
        if index == 1:
            return "game-ui"
        return "protected-screen-argument"
    if first in {"default", "use", "play"} or first in TECHNICAL:
        return "protected-statement"
    raise ValueError(f"Unclassified string-bearing statement {first!r}")


def line_offsets(text):
    # Tokenizer columns index Unicode code points, not UTF-8 bytes.
    offsets = [0]
    for line in text.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def source_skeleton(text, replacements):
    """Bind every source character outside the editable literal spans."""
    chunks = []
    previous_end = 0
    for start, end in sorted(replacements):
        if previous_end > start:
            raise ValueError("Overlapping editable literals")
        chunks.extend((text[previous_end:start], "\0VISIBLE\0"))
        previous_end = end
    chunks.append(text[previous_end:])
    return "".join(chunks).encode("utf-8")


def framework_paragraph(text):
    lines = [line.strip() for line in text.split("\n")]
    if lines and not lines[0]:
        lines.pop(0)
    if lines and not lines[-1]:
        lines.pop()
    result, paragraph = [], []
    for line in lines:
        if not line:
            result.extend((" ".join(paragraph), "\n\n"))
            paragraph.clear()
        else:
            paragraph.append(line)
            if re.search(r"\{p[^}]*\}$", line):
                result.append(" ".join(paragraph))
                paragraph.clear()
    return "".join(result) + " ".join(paragraph)


def framework_strings(game, existing):
    """Find current framework lookup keys, using Spanish wherever the bundle supplies it."""
    common = game.parent / "renpy/common"
    skipped = {"00console.rpy", "00layout.rpy"}
    found, files = {}, []
    for path in sorted(common.glob("*")):
        if path.suffix not in {".rpy", ".rpym"} or path.name in skipped:
            continue
        raw = path.read_bytes()
        rel = f"renpy/common/{path.name}"
        files.append({"path": rel, "sha256": digest(raw)})
        for line in statements(raw):
            for i, part in enumerate(line[:-2]):
                if part.string not in {"_", "__", "___", "_p"} or line[i+1].string != "(":
                    continue
                start, end = i+2, i+2
                while end < len(line) and line[end].type == token.STRING:
                    end += 1
                if end == start or end >= len(line) or line[end].string != ")":
                    continue
                literal = " ".join(piece.string for piece in line[start:end])
                value = ast.literal_eval(literal)
                if part.string == "_p":
                    value = framework_paragraph(value)
                if not value or value in existing:
                    continue
                row = {
                    "id": f"{rel}:{line[start].start[0]}:{line[start].start[1]+1}",
                    "kind": "engine-ui-fallback",
                    "literal": literal,
                    "key": value,
                    "text": value,
                    "sourceLocale": "en",
                }
                found.setdefault(value, row)
    return files, list(found.values())


def inventory(game):
    files, visible, protected = [], [], []
    sources = {p.relative_to(game).as_posix(): p.read_bytes() for p in scripts(game)}
    syntax = {path: list(statements(raw)) for path, raw in sources.items()}
    speakers = {
        line[1].string for rows in syntax.values() for line in rows
        if len(line) > 3 and line[0].string == "define" and line[2].string == "="
        and line[3].string in {"Character", "DynamicCharacter"}
    } | {"extend", "centered"}
    for path, raw in sources.items():
        text = raw.decode("utf-8-sig")
        offsets = line_offsets(text)
        replaceable = []
        engine_key = None
        block_heads = []
        for line in syntax[path]:
            words = [part.string for part in line]
            indent = line[0].start[1]
            while block_heads and block_heads[-1][0] >= indent:
                block_heads.pop()
            atl = any(head in {"image", "transform"} for _, head in block_heads)
            if words[-1] == ":":
                block_heads.append((indent, words[0]))
            positions = [i for i, part in enumerate(line) if part.type == token.STRING]
            for index in positions:
                part = line[index]
                loc = f"{path}:{part.start[0]}:{part.start[1]+1}"
                try:
                    kind = classify(path, words, index, positions, speakers, atl)
                    value = ast.literal_eval(part.string)
                except (KeyError, ValueError, SyntaxError) as error:
                    raise ValueError(f"{loc}: {error}") from error
                if not isinstance(value, str):
                    raise ValueError(f"{loc}: expected a string")
                start = offsets[part.start[0]-1] + part.start[1]
                end = offsets[part.end[0]-1] + part.end[1]
                if text[start:end] != part.string:
                    raise ValueError(f"{loc}: lexical literal disagrees with source text")
                if kind == "game-ui" and re.fullmatch(r"\[[^\]]+\]\s*", value):
                    kind = "protected-display-expression"
                if kind == "narration" and re.fullmatch(r"\[bala\d+\]", value):
                    kind = "special-visible-state"
                row = {"id": loc, "kind": kind, "literal": part.string, "text": value}
                if kind.startswith("protected-"):
                    protected.append(row)
                else:
                    if kind == "engine-ui":
                        if engine_key is None:
                            raise ValueError(f"{loc}: engine string lacks its original lookup key")
                        row["key"] = engine_key
                        engine_key = None
                    if kind == "dialogue":
                        row["speaker"] = words[0]
                    visible.append(row)
                    replaceable.append((start, end))
                if kind == "protected-engine-key":
                    if engine_key is not None:
                        raise ValueError(f"{loc}: engine lookup key repeated before its translation")
                    engine_key = value
        if engine_key is not None:
            raise ValueError(f"{path}: engine lookup key left unpaired")
        files.append({
            "path": path,
            "sha256": digest(raw),
            "protected_sha256": digest(source_skeleton(text, replaceable)),
        })
    known_engine_keys = {row["key"] for row in visible if row["kind"] == "engine-ui"}
    framework_files, fallback = framework_strings(game, known_engine_keys)
    visible.extend(fallback)
    ids = [row["id"] for row in visible + protected]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate source IDs")
    return {"files": files, "framework_files": framework_files, "visible": visible, "protected": protected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    game = args.app / "Contents/Resources/autorun/game"
    if not game.is_dir():
        parser.error(f"Missing game directory: {game}")
    data = inventory(game)
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if args.verify:
        if args.manifest.read_bytes() != encoded:
            parser.error("Source files, ID classification, or exact values changed")
    else:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        with args.manifest.open("xb") as output:
            output.write(encoded)
    print(f'{len(data["files"])} scripts; {len(data["visible"])} visible occurrences; '
          f'{len(data["protected"])} protected string occurrences')
    print(f'Manifest SHA-256 {digest(encoded)}')
    print(dict(sorted(Counter(row["kind"] for row in data["visible"]).items())))


if __name__ == "__main__":
    main()
