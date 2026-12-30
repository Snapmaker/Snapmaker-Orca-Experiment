#!/usr/bin/env bash
# Prime the same download path used by CMake's OpenCV ExternalProject.
set -euo pipefail

recipe=deps/OpenCV/OpenCV.cmake
[[ -f "$recipe" ]] || exit 0
url=$(awk '$1 == "URL" { sub(/\r$/, "", $2); print $2; exit }' "$recipe")
# Other source layouts are handled by the branch's own CMake recipe.
[[ "$url" =~ ^https://github[.]com/opencv/opencv/archive/refs/tags/[0-9.]+[.]tar[.]gz$ ]] || exit 0
digest=$(awk '$1 == "URL_HASH" { sub(/^SHA256=/, "", $2); sub(/\r$/, "", $2); print tolower($2); exit }' "$recipe")
[[ "$digest" =~ ^[[:xdigit:]]{64}$ ]] || { echo "::error::Missing OpenCV SHA256 pin"; exit 1; }

verified() {
    [[ -f "$1" && "$(cmake -E sha256sum "$1" | cut -d ' ' -f1)" == "$digest" ]]
}

archive="deps/DL_CACHE/OpenCV/${url##*/}"
if verified "$archive"; then
    echo "Using verified OpenCV archive $archive"
    exit 0
fi

mkdir -p deps/DL_CACHE/OpenCV
tmp=$(mktemp "$archive.tmp.XXXXXX")
trap 'rm -f "$tmp"' EXIT
if ! curl --fail --location --retry 2 --retry-delay 30 --output "$tmp" "$url" || ! verified "$tmp"; then
    curl --fail --location --retry 3 --retry-delay 30 --output "$tmp" \
        "https://sources.buildroot.net/opencv4/opencv4-${url##*/}"
    verified "$tmp" || { echo "::error::OpenCV archive checksum mismatch"; exit 1; }
fi
mv -f "$tmp" "$archive"
