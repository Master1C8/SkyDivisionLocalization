#!/usr/bin/env python3
"""Build a standalone local macOS copy with the reviewed Russian localization."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from importlib import import_module


ROOT = Path(__file__).resolve().parent.parent
GAME = Path("Contents/Resources/autorun/game")
SAVE_DIRECTORY = "skydivision2-1714112738-ru"
LOCALE = "ruso"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*command):
    subprocess.run([str(arg) for arg in command], check=True)


def apply_runtime_fixes(game):
    fixes = json.loads((ROOT / "data/ru-runtime-fixes.json").read_bytes())
    for relative, record in fixes.items():
        path = game / relative
        source = path.read_bytes()
        if hashlib.sha256(source).hexdigest() != record["sourceSHA256"]:
            raise ValueError(f"Runtime fix source differs: {relative}")
        newline = b"\r\n" if b"\r\n" in source else b"\n"
        result = source
        for replacement in record["replacements"]:
            old = replacement["old"].encode().replace(b"\n", newline)
            new = replacement["new"].encode().replace(b"\n", newline)
            if result.count(old) != 1:
                raise ValueError(f"Runtime fix has no unique anchor: {relative}")
            result = result.replace(old, new, 1)
        if hashlib.sha256(result).hexdigest() != record["resultSHA256"]:
            raise ValueError(f"Runtime fix output differs: {relative}")
        path.write_bytes(result)


def build(source, output):
    if output.exists() or output.is_symlink():
        raise ValueError(f"Choose a new output path: {output}")
    if not output.name.endswith(".app"):
        raise ValueError("Output must be a macOS .app directory")
    if source == output or source in output.parents:
        raise ValueError("Output must be outside the original app")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".skydivision-ru-", dir=output.parent) as temp:
        staging = Path(temp)
        inventory, bindings, candidate, native = [
            staging / name for name in ("inventory.json", "bindings.json", "accepted", "native")
        ]
        tool = ROOT / "tools"
        run(sys.executable, "-B", tool / "inventory.py", source, inventory)
        run(sys.executable, "-B", tool / "native-bindings.py", source, inventory, bindings)
        run(sys.executable, "-B", tool / "check-text.py", inventory, ROOT / "locales/ru", "--complete")
        run(sys.executable, "-B", tool / "prepare-editorial.py", inventory, bindings, candidate,
            "--include-independent")
        authored = {p.name: sha(p) for p in (ROOT / "locales/ru").glob("*.json")}
        accepted = {p.name: sha(p) for p in (candidate / "ru").glob("*.json")}
        if authored != accepted:
            raise ValueError("The current Russian corpus differs from the accepted editorial snapshot")
        run(sys.executable, "-B", tool / "export-native-text.py", source, inventory, bindings, candidate, native)
        # This also checks the native export against the accepted independent audit.
        edits = import_module("write-activation-patch")
        edits.activation_patch(source / GAME, native)
        activation = json.loads((native / "activation.json").read_bytes())
        staged_app = staging / output.name
        run("/usr/bin/ditto", source, staged_app)
        game = staged_app / GAME
        for relative in activation["legacyScaffold"]:
            path = Path(relative)
            if path.parts[:2] != ("tl", LOCALE) or ".." in path.parts or path.suffix not in {".rpy", ".rpyc"}:
                raise ValueError(f"Unexpected scaffold path: {relative}")
            (game / path).unlink()
        for relative, record in activation["sourceEdits"].items():
            path = game / relative
            path.write_bytes(edits.checked_edit(path.read_bytes(), record))
        apply_runtime_fixes(game)
        shutil.copytree(native / "tl" / LOCALE, game / "tl" / LOCALE, dirs_exist_ok=True)
        (game / "zz_skydivision_ru_local.rpy").write_text(
            f'define config.default_language = "{LOCALE}"\n'
            'define config.enable_language_autodetect = False\n'
            f'define config.save_directory = "{SAVE_DIRECTORY}"\n'
            'default day6 = None\n'
            'default dia8 = None\n',
            encoding="utf-8",
        )
        if output.exists():
            raise FileExistsError(output)
        staged_app.rename(output)
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        build(args.source.resolve(strict=True), args.output.resolve())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
