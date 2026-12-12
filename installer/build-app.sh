#!/bin/zsh
set -euo pipefail

if (( $# < 1 || $# > 2 )); then
  print -u2 'Usage: installer/build-app.sh /path/to/original/skydivision.app [output-directory]'
  exit 2
fi
source_game="${1:A}"
project="${0:A:h:h}"
destination="${2:-$project/dist}"
mkdir -p "$destination"
destination="${destination:A}"
app_name='Sky Division Language Installer.app'
app="$destination/$app_name"
if [[ -e "$app" || -L "$app" ]]; then
  print -u2 "Choose a new output directory. Already exists: $app"
  exit 1
fi
staging="$(mktemp -d "$destination/.skydivision-build.XXXXXXXX")"
trap 'rm -rf -- "$staging"' EXIT
bundle="$staging/$app_name/Contents"
mkdir -p "$bundle/MacOS" "$bundle/Resources"
python3 -B "$project/installer/build-payload.py" "$source_game" "$bundle/Resources"

for architecture in arm64 x86_64; do
  swiftc -O -target "$architecture-apple-macosx14.0" "$project"/installer/*.swift \
    -o "$staging/installer-$architecture"
done
lipo -create "$staging/installer-arm64" "$staging/installer-x86_64" \
  -output "$bundle/MacOS/SkyDivisionLanguageInstaller"
cp "$project/installer/Info.plist" "$bundle/Info.plist"
codesign --force --sign - "$staging/$app_name"
codesign --verify --strict "$staging/$app_name"
bytes="$(du -sk "$staging/$app_name" | awk '{print $1 * 1024}')"
if (( bytes > 100000000 )); then
  print -u2 "Installer exceeds 100 MB: $bytes bytes"
  exit 1
fi
mv -n "$staging/$app_name" "$app"
[[ ! -e "$staging/$app_name" ]]
print "$app"
