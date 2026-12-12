#!/usr/bin/env python3
"""Rebuild the Sky Division 18 payload from accepted editable language files."""

import gzip
import io
import json
from pathlib import Path
import plistlib
import re
import runpy
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
GAME = Path("Contents/Resources/autorun/game")
EXPORT = runpy.run_path(str(TOOLS / "export-native-text.py"))
PATCH = runpy.run_path(str(TOOLS / "write-activation-patch.py"))
BUILD_RU = runpy.run_path(str(TOOLS / "build-ru-app.py"))
DIGEST = PATCH["digest"]
EDITORIAL = ROOT / "data/editorial"

# The English button uses the edited community layer. Spanish and Arabic retain their official IDs.
NAMES = {
    "bg": "Български", "cs": "Čeština", "de": "Deutsch", "el": "Ελληνικά", "en": "English",
    "fa": "فارسی", "fil": "Filipino", "fr": "Français", "he": "עברית",
    "hi": "हिन्दी", "hu": "Magyar", "id": "Indonesia", "it": "Italiano",
    "ja": "日本語", "ko": "한국어", "nl": "Nederlands", "pl": "Polski",
    "pt-BR": "Português (Brasil)", "ro": "Română", "ru": "Русский", "sr": "Српски",
    "sw": "Kiswahili", "th": "ไทย", "tr": "Türkçe", "uk": "Українська",
    "vi": "Tiếng Việt", "zh": "简体中文", "zh-TW": "繁體中文",
}
SYSTEM = Path("/System/Library/Fonts")
FONTS = {
    "dejavu": "../renpy/common/DejaVuSans.ttf",
    "fallback": str(SYSTEM / "Supplemental/Arial Unicode.ttf"),
    "zh": str(SYSTEM / "STHeiti Medium.ttc"),
    "ja": str(SYSTEM / "ヒラギノ角ゴシック W3.ttc"),
    "ko": str(SYSTEM / "Supplemental/AppleGothic.ttf"),
    "hi": str(SYSTEM / "Kohinoor.ttc"),
    "th": str(SYSTEM / "Supplemental/Thonburi.ttc"),
}
PREFERRED = {code: (code, 0) for code in ("zh", "ja", "ko", "hi", "th")}
PREFERRED["zh-TW"] = ("zh", 1)


def read(path):
    return EXPORT["CHECK"]["read_json"](path)


def run(*command):
    subprocess.run(command, check=True)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def font_name(face, font_paths):
    key, index = face
    return f"{index}@vn_sky_{key}{Path(font_paths[key]).suffix}"


def font_coverage(game, font_paths, preferred):
    coverage = {}
    for key, index in sorted({*preferred.values(), ("dejavu", 0), ("fallback", 0)}):
        path = game / font_paths[key]
        output = subprocess.check_output(
            ["fc-query", "-i", str(index), "--format", "%{charset}", path], text=True
        )
        points = set()
        for item in output.split():
            start, *end = item.split("-")
            points.update(range(int(start, 16), int(end[0] if end else start, 16) + 1))
        coverage[key, index] = points
    return coverage


def fonts_for(locale, code, targets, styles, coverage, font_paths, preferred):
    faces = [("dejavu", 0), ("fallback", 0)]
    if locale in preferred:
        faces.insert(0, preferred[locale])
    required = set(range(32, 127))
    for value in [*targets, NAMES[locale]]:
        visible = re.sub(r"\{[^{}]*\}|\[[^\[\]]*\]", "", value)
        required.update(ord(c) for c in visible if c.isprintable() and not c.isspace())
    missing = required - set().union(*(coverage[face] for face in faces))
    if missing:
        raise ValueError(f"{locale}: missing font coverage {sorted(map(hex, missing))}")
    runs = []
    for point in sorted(required):
        face = next(face for face in faces if point in coverage[face])
        if runs and runs[-1][0] == face and runs[-1][2] + 1 == point:
            runs[-1][2] = point
        else:
            runs.append([face, point, point])
    variable = f"vn_sky_font_{code}"
    lines = [f"    {variable} = FontGroup().add({font_name(faces[0], font_paths)!r}, None, None)"]
    lines.extend(f"    {variable}.add({font_name(face, font_paths)!r}, {low}, {high})"
                 for face, low, high in runs)
    lines.extend(f"\ntranslate {code} style {style}:\n    font {variable}" for style in styles)
    return ("init -1 python:\n" + "\n".join(lines) + "\n").encode()


def install_menu(languages, font_paths=FONTS, preferred=PREFERRED):
    # Autonyms and their fonts are independent of the active language.
    official = [("Español", "espanol", ("dejavu", 0)),
                ("العربية", "arabe", ("dejavu", 0))]
    rows = official + [(name, languages[tag], preferred.get(tag, ("dejavu", 0)))
                       for tag, name in NAMES.items()]
    buttons = [
        f"                textbutton {name!r} action [Hide('vn_sky_languages'), Language({code!r})]"
        f" substitute False text_font {font_name(face, font_paths)!r} text_size 36 xsize 450"
        for name, code, face in rows
    ]
    return ("screen vn_sky_languages():\n"
            "    modal True\n"
            "    zorder 200\n"
            "    key 'game_menu' action Hide('vn_sky_languages')\n"
            "    add Solid('#000b')\n"
            "    frame:\n"
            "        background Solid('#182332')\n"
            "        align (0.5, 0.5)\n"
            "        padding (36, 28)\n"
            "        vbox:\n"
            "            spacing 16\n"
            "            hbox:\n"
            "                xfill True\n"
            "                text 'Languages' font 'DejaVuSans.ttf' size 46\n"
            "                textbutton '×' action Hide('vn_sky_languages') xalign 1.0"
            " text_font 'DejaVuSans.ttf' text_size 44\n"
            "            grid 3 10:\n"
            "                spacing 10\n" + "\n".join(buttons) + "\n").encode()


def navigation(source):
    anchor = re.compile(
        rb'        textbutton _\("English"\) action Language\("english"\)\r?\n\r?\n'
        rb'        textbutton _\("Espa\xc3\xb1ol"\) action Language\("espanol"\)\r?\n\r?\n'
        rb'        textbutton _\("Arabic"\) action Language\("arabe"\)'
    )
    updated, count = anchor.subn(
        b'        textbutton "Languages" action Show("vn_sky_languages")', source
    )
    if count != 1:
        raise ValueError("The supported language navigation was not found")
    return updated


def assemble(source, stage, font_paths=FONTS, preferred=PREFERRED, *, windows=False):
    game = source / GAME
    inventory_path, bindings_path = stage / "inventory.json", stage / "bindings.json"
    run(sys.executable, "-B", TOOLS / "inventory.py", source, inventory_path)
    run(sys.executable, "-B", TOOLS / "native-bindings.py", source, inventory_path, bindings_path)
    inventory, bindings = read(inventory_path), read(bindings_path)
    review = read(EDITORIAL / "independent-02.json")
    if any(DIGEST(path.read_bytes()) != review[key] for path, key in (
        (inventory_path, "sourceInventorySHA256"), (bindings_path, "nativeBindingsSHA256")
    )):
        raise ValueError("The game differs from the accepted version 18 inventory")
    candidate, russian = stage / "candidate", stage / "ru"
    run(sys.executable, "-B", TOOLS / "prepare-editorial.py", inventory_path, bindings_path,
        candidate, "--include-independent")
    EXPORT["export"](source, inventory_path, bindings_path, candidate, russian)
    PATCH["activation_patch"](game, russian)
    activation = read(russian / "activation.json")
    russian_files = PATCH["verified_native_manifest"](russian)["files"]
    files = {str(GAME / name): (russian / name).read_bytes()
             for name in russian_files if name != "activation.json"}
    coverage = font_coverage(game, font_paths, preferred)
    layers = [russian]
    languages = {"ru": "ruso"}
    for locale in NAMES:
        folder = ROOT / "locales" / locale
        acceptance = review if locale == "ru" else read(EDITORIAL / "finalized" / f"{locale}.json")
        snapshot = {p.name: p.read_bytes() for p in folder.glob("*.json")}
        if EXPORT["EDIT"]["corpus_hash"](snapshot) != acceptance["candidateCorpusSHA256"]:
            raise ValueError(f"{locale}: authored corpus differs from accepted text")
        if locale == "ru":
            continue
        code = languages[locale] = "vn_" + locale.lower().replace("-", "_")
        layer = stage / locale
        EXPORT["export_layer"](source, inventory_path, bindings_path, folder, layer, locale, code)
        layers.append(layer)
        for relative in PATCH["verified_native_manifest"](layer)["files"]:
            files[str(GAME / relative)] = (layer / relative).read_bytes()
        targets = [value for path in folder.glob("[0-9]*.json") for value in read(path).values()]
        targets.extend(read(folder / "display-mappings.json")["hunt-result"].values())
        files[str(GAME / f"tl/{code}/zz_skydiv_fonts.rpy")] = fonts_for(
            locale, code, targets, activation["fontStyles"], coverage, font_paths, preferred
        )
        if locale == "fa":
            layout_path = str(GAME / f"tl/{code}/zz_skydiv_layout.rpy")
            layout = files[layout_path]
            files[layout_path] = layout[layout.index(f"translate {code} style".encode()):]

    files[str(GAME / "zz_skydivision_language_direction.rpy")] = (
        'init python in vn_sky_direction:\n'
        '    import renpy\n'
        '    active = False\n'
        '    previous = False\n\n'
        '    def apply():\n'
        '        global active, previous\n'
        '        if renpy.game.preferences.language in ("vn_fa", "vn_he"):\n'
        '            if not active:\n'
        '                previous = renpy.config.rtl\n'
        '            active = True\n'
        '            renpy.config.rtl = True\n'
        '        elif active:\n'
        '            renpy.config.rtl = previous\n'
        '            active = False\n\n'
        '    renpy.config.change_language_callbacks.append(apply)\n'
    ).encode()

    edited = stage / "edited"
    for relative in read(ROOT / "data/ru-runtime-fixes.json"):
        destination = edited / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        blob = (game / relative).read_bytes()
        if relative == "screens.rpy":
            blob = PATCH["checked_edit"](blob, activation["sourceEdits"][relative])
        destination.write_bytes(blob)
    BUILD_RU["apply_runtime_fixes"](edited)
    screen = edited / "screens.rpy"
    # The shared fix's source includes the legacy Russian quick button.
    screen.write_bytes(screen.read_bytes().replace(
        '        textbutton "Русский" action Language("ruso") text_font "DejaVuSans.ttf"'.encode() + b"\r\n\r\n",
        b"", 1
    ))
    screen.write_bytes(navigation(screen.read_bytes()))
    (edited / "script.rpy").write_bytes((game / "script.rpy").read_bytes())
    subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=edited,
                   input=PATCH["player_input_patch"](game, inventory_path, layers), check=True)
    for path in edited.rglob("*.rpy"):
        files[str(GAME / path.relative_to(edited))] = path.read_bytes()
    files[str(GAME / "zz_skydivision_languages.rpy")] = install_menu(languages, font_paths, preferred)
    files[str(GAME / "zz_skydivision_vn_config.rpy")] = (
        'define config.default_language = "ruso"\n'
        'define config.enable_language_autodetect = False\n'
        'define config.save_directory = "skydivision2-1714112738-vnrevival"\n'
        'default day6 = None\n'
        'default dia8 = None\n'
    ).encode()
    if files[str(GAME / "screens.rpy")].count(b'Language("ruso")'):
        raise ValueError("The obsolete Russian quick button survived")
    if not windows:
        plist_path = "Contents/Info.plist"
        plist = plistlib.loads((source / plist_path).read_bytes())
        plist["CFBundleIdentifier"] = "fun.vnrevival.skydivision.localized"
        plist["CFBundleName"] = "Sky Division"
        files[plist_path] = plistlib.dumps(plist)
    pinned = {
        str(GAME / item["path"]): item["sha256"] for item in inventory["files"]
    }
    for item in inventory["framework_files"]:
        relative = GAME.parent / item["path"] if item["path"].startswith("renpy/") else GAME / item["path"]
        if DIGEST((source / relative).read_bytes()) != item["sha256"]:
            raise ValueError(f"Unexpected framework script: {relative}")
        pinned[str(relative)] = item["sha256"]
    scaffold = {str(GAME / path) for path in activation["legacyScaffold"]}
    compiled = {
        str(relative) for path in inventory["files"]
        if (source / (relative := GAME / f"{path['path']}c")).is_file()
    }
    extras = {str(GAME.parent / "renpy/common/DejaVuSans.ttf")}
    extras.add(str(GAME.parent / "skydivision.exe") if windows else plist_path)
    for relative in scaffold | compiled | extras:
        pinned[relative] = DIGEST((source / relative).read_bytes())
    unexpected = [path for path in files.keys() - pinned.keys() if (source / path).exists()]
    if unexpected:
        raise ValueError(f"Unexpected preexisting files: {unexpected}")
    links = {str(GAME / f"vn_sky_{key}{Path(value).suffix}"): value for key, value in font_paths.items()}
    return files, {
        "baseFiles": pinned, "files": {name: DIGEST(blob) for name, blob in files.items()},
        "removals": sorted(scaffold - files.keys()), "fontLinks": links, "languages": languages,
    }


def main():
    source, output = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    with tempfile.TemporaryDirectory(prefix="skydivision-payload-") as directory:
        files, manifest = assemble(source, Path(directory))
    archive = output / "Languages.tar.gz"
    with archive.open("xb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w|") as package:
            for name, blob in sorted(files.items()):
                entry = tarfile.TarInfo(name)
                entry.size = len(blob)
                entry.mode = 0o644
                package.addfile(entry, io.BytesIO(blob))
    manifest["archiveSHA256"] = DIGEST(archive.read_bytes())
    (output / "PackageConfig.json").write_bytes(encoded(manifest))
    print(f"Packaged {len(manifest['languages'])} languages in {archive.stat().st_size:,} bytes.")


if __name__ == "__main__":
    main()
