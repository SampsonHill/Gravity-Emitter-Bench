#!/bin/bash
# Builds "dist/Gravity Emitter Bench Mac.zip". Needs a Mac with Xcode's command line tools.
set -euo pipefail
cd "$(dirname "$0")/.."

name="Gravity Emitter Bench"
folder="dist/$name Mac"
app="$folder/$name.app"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

rm -rf dist
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources/web"

for arch in arm64 x86_64; do
  swiftc -O -swift-version 5 -target "$arch-apple-macos12.0" mac/main.swift -o "$work/$arch"
done
lipo -create "$work/arm64" "$work/x86_64" -output "$app/Contents/MacOS/GravityEmitterBench"

mkdir "$work/AppIcon.iconset"
for size in 16 32 128 256; do
  sips -z $size $size mac/icon.png --out "$work/AppIcon.iconset/icon_${size}x${size}.png" >/dev/null
  sips -z $((size * 2)) $((size * 2)) mac/icon.png --out "$work/AppIcon.iconset/icon_${size}x${size}@2x.png" >/dev/null
done
cp mac/icon.png "$work/AppIcon.iconset/icon_512x512.png"
iconutil -c icns "$work/AppIcon.iconset" -o "$app/Contents/Resources/AppIcon.icns"

cp mac/Info.plist "$app/Contents/Info.plist"
cp index.html "$app/Contents/Resources/web/"
cp -R lib "$app/Contents/Resources/web/"
cp mac/README.txt "$folder/README.txt"

# Ad-hoc signature: Apple silicon Macs refuse to run code that has no signature at all.
codesign --force --sign - "$app"
codesign --verify --strict --verbose=2 "$app"

ditto -c -k --norsrc --keepParent "$folder" "$folder.zip"
echo "Built $folder.zip"
