#!/bin/zsh
set -euo pipefail

if (( $# != 2 )); then
  print -u2 'Usage: installer/build-windows.sh /path/to/original/skydivision-18-pc output-directory'
  exit 2
fi
source_game="${1:A}"
destination="${2:A}"
project="${0:A:h:h}"
windows="$project/installer/windows"
font_cache="${SKY_WINDOWS_FONT_CACHE:-$project/work/windows-font-cache}"
compiler="${WINDOWS_CC:-x86_64-w64-mingw32-gcc}"
resource_compiler="${WINDOWS_WINDRES:-x86_64-w64-mingw32-windres}"

mkdir -p "$destination"
if [[ -n "$(find "$destination" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
  print -u2 'Choose an empty output directory.'
  exit 1
fi
resources="$destination/Resources"
mkdir "$resources"
stage="$(mktemp -d "${TMPDIR:-/tmp}/skydivision-winbuild.XXXXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
(
  cd "$windows"
  "$resource_compiler" Installer.rc -O coff -o "$stage/InstallerResources.o"
)
"$compiler" -std=c11 -O2 -Wall -Wextra -Werror -municode -mwindows \
  "$windows/Installer.c" "$stage/InstallerResources.o" \
  -o "$destination/Sky Division Language Installer.exe" -lcomctl32 -lshell32 -lole32 -luuid
file "$destination/Sky Division Language Installer.exe" | rg -q 'PE32\+ executable.*x86-64'
cp "$windows/install.ps1" "$resources/"
cp "$windows/README.txt" "$destination/"
python3 -B "$windows/build-payload.py" "$source_game" "$resources" "$font_cache"
