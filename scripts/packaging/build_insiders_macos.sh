#!/usr/bin/env bash
# Local: bash scripts/packaging/build_insiders_macos.sh [Dev_Plugin]
# CI uses --assemble with two prebuilt bundles from the same pinned source.
set -euo pipefail
cd "$(dirname "$0")/../.."
tools=scripts/packaging
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [[ ${1:-} == --assemble ]]; then
    : "${SOURCE_BRANCH:?}" "${SOURCE_SHA:?}" "${BUILD_DATE:?}" "${SNAPMAKER_APP_VARIANT:?}" "${REVISION:?}"
    [[ $(git rev-parse HEAD) == "$SOURCE_SHA" ]]
else
    if [[ $# -gt 1 ]]; then echo "Usage: $0 [temporary_variant]" >&2; exit 2; fi
    SOURCE_BRANCH=$(git symbolic-ref --short HEAD)
    SOURCE_SHA=$(git rev-parse HEAD)
    BUILD_DATE=$(TZ=Asia/Shanghai date +%Y%m%d)
    git tag --list > "$work/tags"
    python3 "$tools/experiment_plan.py" --branch="$SOURCE_BRANCH" --sha "$SOURCE_SHA" \
        --date "$BUILD_DATE" --tags "$work/tags" --temporary="${1:-}" > "$work/plan"
    SNAPMAKER_APP_VARIANT=$(sed -n 's/^variant=//p' "$work/plan")
    REVISION=$(sed -n 's/^revision=//p' "$work/plan")
    export SNAPMAKER_APP_VARIANT
    [[ $(uname -s) == Darwin ]] || { echo 'A Mac with Xcode is required.' >&2; exit 1; }
fi

python3 "$tools/prepare_packages.py" --github-env --branch="$SOURCE_BRANCH" --sha "$SOURCE_SHA" \
    --date "$BUILD_DATE" --app-variant "$SNAPMAKER_APP_VARIANT" --revision "$REVISION" > "$work/packages"
version=$(sed -n 's/^ver=//p' "$work/packages")
dmg=$(sed -n 's/^MAC_DMG=//p' "$work/packages").dmg
if [[ ${1:-} != --assemble ]]; then
    for tool in cmake ninja xcodebuild lipo hdiutil msgfmt; do command -v "$tool" >/dev/null; done
    export CMAKE_BUILD_PARALLEL_LEVEL=${CMAKE_BUILD_PARALLEL_LEVEL:-2}
    # Use the same targets as CI, without changing local Xcode or Homebrew settings.
    bash build_release_macos.sh -dx -a universal -t 10.15
    SLIC3R_APP_NAME_OVERRIDE=$(sed -n 's/^SLIC3R_APP_NAME_OVERRIDE=//p' "$work/packages")
    export SLIC3R_APP_NAME_OVERRIDE
    for arch in arm64 x86_64; do
        bash build_release_macos.sh -snx -a "$arch" -t 10.15
    done
fi

for arch in arm64 x86_64; do
    python3 "$tools/check_identity.py" "build/$arch" --app-variant "$SNAPMAKER_APP_VARIANT" --version "$version"
done
bash build_release_macos.sh -m -a universal
# Both generated environment files were validated against the full CMake identity above.
# shellcheck disable=SC1091
source build/arm64/app_identity.env
bundle="build/universal/Snapmaker_Orca/$SLIC3R_APP_NAME.app"
[[ $(/usr/libexec/PlistBuddy -c 'Print :CFBundleName' "$bundle/Contents/Info.plist") == "$SLIC3R_APP_NAME" ]]
[[ $(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$bundle/Contents/Info.plist") == "$SNAPMAKER_MACOS_BUNDLE_ID" ]]
for path in MacOS/Snapmaker_Orca "MacOS/$SNAPMAKER_WATCHER_NAME" Frameworks/lib3mf_engine.dylib; do
    lipo "$bundle/Contents/$path" -verify_arch arm64 x86_64
done
for path in MacOS/crashpad_handler Frameworks/libsentry.dylib; do
    if [[ -f "$bundle/Contents/$path" ]]; then lipo "$bundle/Contents/$path" -verify_arch arm64 x86_64; fi
done
mkdir "$work/image"
ditto "$bundle" "$work/image/$SLIC3R_APP_NAME.app"
ln -s /Applications "$work/image/Applications"
hdiutil create -volname "$SLIC3R_APP_NAME" -srcfolder "$work/image" -format UDZO "$work/$dmg"
hdiutil verify "$work/$dmg"
mkdir -p build/universal
mv "$work/$dmg" "build/universal/$dmg"
echo "Built build/universal/$dmg from $SOURCE_SHA"
