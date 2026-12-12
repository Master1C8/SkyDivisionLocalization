#!/usr/bin/env python3
"""Build the Windows language package from the original Sky Division 18 PC bundle."""

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import tempfile
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

WINDOWS = Path(__file__).resolve().parent
SHARED = runpy.run_path(str(WINDOWS.parent / "build-payload.py"))
PREFIX = "Contents/Resources/autorun/"
SCREENS = "game/screens.rpy"


def original_hash(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def restore_fonts(cache, resources):
    pins = json.loads((WINDOWS / "font-pins.json").read_text())
    cache.mkdir(parents=True, exist_ok=True)
    notices = resources / "Font Licenses"
    notices.mkdir()
    fonts = {"dejavu": "../renpy/common/DejaVuSans.ttf"}
    for key, row in pins.items():
        local = cache / row["filename"]
        if not local.exists():
            with urlopen(row["url"], timeout=90) as response:
                blob = response.read(25_000_001)
            if hashlib.sha256(blob).hexdigest() != row["sha256"]:
                raise ValueError(f"Unexpected bytes for font dependency: {key}")
            with local.open("xb") as output:
                output.write(blob)
        if original_hash(local) != row["sha256"]:
            raise ValueError(f"The cached font dependency differs: {key}")
        if key.endswith("-OFL"):
            shutil.copyfile(local, notices / local.name)
        else:
            fonts[key] = str(local.resolve())
    return fonts


def relative(path):
    if not path.startswith(PREFIX):
        raise ValueError(f"Expected a game-relative payload path: {path}")
    return path[len(PREFIX):]


def build(game, resources, cache):
    if not (game / "skydivision.exe").is_file():
        raise ValueError("Select the original extracted Sky Division 18 PC folder.")
    fonts = restore_fonts(cache, resources)
    preferred = {tag: (tag, 0) for tag in ("zh", "zh-TW", "ja", "ko", "hi", "th")}
    with tempfile.TemporaryDirectory(prefix="skydivision-windows-") as temp:
        root = Path(temp)
        # The inventory/export recipes expect this layout. Use a view of the
        # untouched PC bundle so all input hashes still reflect Windows files.
        source = root / "source"
        autorun = source / PREFIX
        autorun.parent.mkdir(parents=True)
        autorun.symlink_to(game, target_is_directory=True)
        stage = root / "stage"
        stage.mkdir()
        raw_files, config = SHARED["assemble"](source, stage, fonts, preferred, windows=True)

    files = {}
    for path, content in raw_files.items():
        # Ren'Py already supplies this face in its own common directory.
        files[relative(path)] = content.replace(b"0@vn_sky_dejavu.ttf", b"DejaVuSans.ttf")
    for path, target in config.pop("fontLinks").items():
        if target != fonts["dejavu"]:
            files[relative(path)] = Path(target).read_bytes()
    config["baseFiles"] = {relative(path): digest for path, digest in config["baseFiles"].items()}
    config["removals"] = [relative(path) for path in config["removals"]]
    config["files"] = {path: hashlib.sha256(content).hexdigest() for path, content in files.items()}

    steam = json.loads((WINDOWS / "steam-pins.json").read_text())
    overrides = steam["baseFileOverrides"]
    if SCREENS not in overrides or overrides.keys() - config["baseFiles"].keys():
        raise ValueError("Steam fingerprints do not match the installer source inventory")
    patreon_button = b'        textbutton _("Patreon") action OpenURL("https://www.patreon.com/Mariusaxe")'
    if files[SCREENS].count(patreon_button) != 1:
        raise ValueError("Could not identify the menu entry disabled by the Steam build")
    steam_screens = files[SCREENS].replace(patreon_button, b"        #" + patreon_button.lstrip(), 1)
    (resources / "SteamScreens.rpy").write_bytes(steam_screens)
    config["steam"] = {
        **steam,
        "fileOverrides": {SCREENS: hashlib.sha256(steam_screens).hexdigest()},
    }

    archive = resources / "Languages.zip"
    with ZipFile(archive, "x") as bundle:
        for name, content in sorted(files.items()):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=6)
    config["archiveSHA256"] = original_hash(archive)
    (resources / "PackageConfig.json").write_bytes(SHARED["encoded"](config))
    with ZipFile(archive) as bundle:
        if bundle.testzip() or len(bundle.infolist()) != len(files):
            raise ValueError("The completed Windows language archive did not validate")
    print(f"Packaged {len(config['languages'])} Windows languages in {archive.stat().st_size:,} bytes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_game", type=Path)
    parser.add_argument("output_resources", type=Path)
    parser.add_argument("font_cache", type=Path)
    args = parser.parse_args()
    build(args.original_game.resolve(strict=True), args.output_resources.resolve(strict=True), args.font_cache)
