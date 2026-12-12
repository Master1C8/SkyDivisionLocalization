# Sky Division 1.1 recovery

The editable translation corpora, editorial receipts, installer sources and
build recipes are on `main`. The accepted installers and selected original
acceptance captures are retained in the maintainer's GitHub draft release
`archive-v1.1`. The public installers and localized gallery are on
[VN Revival](https://vnrevival.fun/ru/games/sky-division).

## Restore the archived deliverables

From the canonical checkout, authenticate GitHub CLI as `Master1C8` and run:

```sh
gh release download archive-v1.1 --repo Master1C8/SkyDivisionLocalization \
  --pattern 'SkyDivision-*' --dir work/restore/deliverables
```

Compare each downloaded file's SHA-256 and size with
[`archive-manifest.json`](archive-manifest.json). Each installer ZIP includes
its original build commit in `vnrevival-release.json`. The acceptance ZIP's
`index.json` pins each retained image and report. It preserves the six selected
gallery PNGs, the Russian opening screenshot, and originals associated with the
Chinese and Thai visual observations. The observations retain their original
test scope and findings.

## Rebuild installers

Download `skydivision-18-mac.zip` and `skydivision-18-pc.zip` from the
[developer's itch.io release](https://mariusaxe.itch.io/sky-division). Match the
archive hashes and sizes in the manifest before extracting them. The Windows
builder uses the itch.io PC ZIP as its build input and carries the verified
Steam build fingerprints in `installer/windows/steam-pins.json`.

The normal builders require Python 3, Git and Fontconfig. Use macOS with the
system fonts referenced by `installer/build-payload.py` and the Xcode tools
for the universal Swift build. Use a MinGW-w64 x86-64 compiler and resource
compiler for Windows. The Windows builder restores the Noto fonts and licenses
from `installer/windows/font-pins.json`.

```sh
mkdir -p work/restore/{source-macos,source-windows}
ditto -x -k work/restore/skydivision-18-mac.zip work/restore/source-macos
ditto -x -k work/restore/skydivision-18-pc.zip work/restore/source-windows
installer/build-app.sh work/restore/source-macos/skydivision.app work/restore/built-macos
SKY_WINDOWS_FONT_CACHE="$PWD/work/restore/font-cache" \
  installer/build-windows.sh work/restore/source-windows/skydivision-18-pc work/restore/built-windows
```

The archival check used freshly downloaded original games and an empty Windows
font cache. Both builders reproduced the shipped payload files byte for byte.
The signed macOS executable was also byte-identical. The Windows executable
differed only in the PE timestamp and checksum fields. Use the retained ZIPs
when the original public archive bytes are required.

## Restore the hosted gallery

From SiteForMods, export the public gallery into a fresh ignored directory
under this game's `work/` using:

```sh
./vnrevival game screenshots export \
  /Users/antonkrutov/Desktop/SkyDivisionLocalization/work/restore/public-gallery \
  --game sky-division --all-locales
```

Compare the export with the hosted media IDs and SHA-256 values in the draft
release's gallery index. The export restores the published image bytes. The
selected originals in the evidence ZIP provide the six pre-upload PNGs.
