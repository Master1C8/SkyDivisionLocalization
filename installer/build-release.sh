#!/bin/zsh
set -euo pipefail

platform=macos
if [[ "${1:-}" == --windows ]]; then
  platform=windows
  shift
fi
if (( $# != 1 )); then
  print -u2 'Usage: installer/build-release.sh [--windows] original-game-path'
  exit 2
fi
source_game="${1:A}"
project="${0:A:h:h}"
cd "$project"

if [[ -n "$(git status --porcelain=v1)" ]]; then
  print -u2 'The release must be built from a clean committed checkout.'
  exit 1
fi
commit="$(git rev-parse HEAD)"
remote="$(git remote get-url origin)"
gh auth status --hostname github.com >&2
if [[ "$(gh api user --jq .login)" != Master1C8 ]]; then
  print -u2 'Select the canonical Master1C8 GitHub account before packaging.'
  exit 1
fi
repository="$(gh repo view "$remote" --json url,nameWithOwner,visibility,defaultBranchRef)"
if [[ "$(jq -r .visibility <<< "$repository")" != PUBLIC || "$(jq -r .nameWithOwner <<< "$repository")" != Master1C8/* ]]; then
  print -u2 'The canonical game checkout must point to a public Master1C8 repository.'
  exit 1
fi
repo_name="$(jq -r .nameWithOwner <<< "$repository")"
repo_url="$(jq -r .url <<< "$repository")"
branch="$(jq -r .defaultBranchRef.name <<< "$repository")"
relation="$(gh api "repos/$repo_name/compare/$commit...$branch" --jq .status)"
if [[ "$relation" != identical && "$relation" != ahead ]]; then
  print -u2 'The build commit is not on the public default branch.'
  exit 1
fi

version="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' installer/Info.plist)"
[[ "$version" == <->.<-> || "$version" == <->.<->.<-> ]]
destination="$project/dist"
archive_platform=macOS
[[ "$platform" == windows ]] && archive_platform=Windows
archive_name="Sky Division Language Installer $version $archive_platform.zip"
archive="$destination/$archive_name"
mkdir -p "$destination"
staging="$(mktemp -d "$destination/.skydivision-release.XXXXXXXX")"
trap 'rm -rf -- "$staging"' EXIT
if [[ "$platform" == windows ]]; then
  "$project/installer/build-windows.sh" "$source_game" "$staging"
  archive_entries=('Sky Division Language Installer.exe' Resources README.txt)
else
  "$project/installer/build-app.sh" "$source_game" "$staging"
  archive_entries=('Sky Division Language Installer.app')
fi
if [[ "$(git rev-parse HEAD)" != "$commit" || -n "$(git status --porcelain=v1)" ]]; then
  print -u2 'The checkout changed during the release build.'
  exit 1
fi
jq -n --arg platform "$platform" --arg version "$version" --arg repositoryUrl "$repo_url" --arg sourceCommit "$commit" \
  '{schemaVersion:1,gameSlug:"sky-division",$platform,$version,$repositoryUrl,$sourceCommit,sourceTreeClean:true}' \
  > "$staging/vnrevival-release.json"
(
  cd "$staging"
  /usr/bin/zip -qry "$archive_name" "${archive_entries[@]}" vnrevival-release.json
  /usr/bin/unzip -tq "$archive_name"
  /usr/bin/unzip -p "$archive_name" vnrevival-release.json | cmp - vnrevival-release.json
)
if (( $(stat -f '%z' "$staging/$archive_name") > 100000000 )); then
  print -u2 'The release ZIP exceeds 100 MB.'
  exit 1
fi
if [[ -e "$archive" || -L "$archive" ]]; then
  print -u2 "The release ZIP already exists: $archive"
  exit 1
fi
ln -h "$staging/$archive_name" "$archive"
shasum -a 256 "$archive"
stat -f '%z bytes' "$archive"
