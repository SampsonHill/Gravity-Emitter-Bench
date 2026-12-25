#!/bin/bash
# Unpacks the built zip, then drives the app the way a user would: copies a share code,
# saves a 3D model, and checks that the layout survives a restart.
# The terminal that runs this needs macOS Accessibility and Screen Recording permission.
set -euo pipefail
cd "$(dirname "$0")/.."

shots="$PWD/dist/screenshots"
run=$(mktemp -d)
mkdir -p "$shots"
process=GravityEmitterBench
trap 'screencapture -x "$shots/last.png" || true; pkill -x $process || true; rm -rf "$run"' EXIT

ditto -x -k "dist/Gravity Emitter Bench Mac.zip" "$run"
app="$run/Gravity Emitter Bench Mac/Gravity Emitter Bench.app"
codesign --verify --strict "$app"
lipo "$app/Contents/MacOS/$process" -verify_arch arm64 x86_64

# Lists what the accessibility system can see in the window, to explain a failure.
describe() {
  osascript - "$process" <<'APPLESCRIPT' || true
on run {processName}
  set out to ""
  tell application "System Events" to tell process processName
    set found to entire contents of window 1
    set out to "elements: " & (count of found) & linefeed
    repeat with e in found
      try
        set r to role of e
        if r is in {"AXButton", "AXWebArea", "AXHeading"} then set out to out & r & " | " & (title of e as text) & " | " & (description of e as text) & linefeed
      end try
    end repeat
  end tell
  return out
end run
APPLESCRIPT
}

fail() { echo "FAIL: $1"; describe | head -80; exit 1; }

start() {
  open "$app"
  for _ in $(seq 30); do
    if osascript -e "tell application \"System Events\" to exists window 1 of process \"$process\"" 2>/dev/null | grep -q true; then
      sleep 6; return
    fi
    sleep 1
  done
  fail "no window opened"
}

# Presses the web page button whose label starts with $1. It tries a few times, because
# macOS fills in the page's list of controls only after something first asks for it.
press() {
  osascript - "$process" "$1" <<'APPLESCRIPT'
on run {processName, label}
  tell application "System Events" to tell process processName
    set frontmost to true
    set problem to "not found"
    repeat 5 times
      repeat with e in (entire contents of window 1)
        try
          if role of e is "AXButton" then
            set t to ""
            try
              set t to (title of e) as text
            end try
            if t is "" or t is "missing value" then set t to (description of e) as text
            if t starts with label then
              click (contents of e)
              return "pressed " & t
            end if
          end if
        on error message
          if message does not contain "Invalid index" then set problem to message
        end try
      end repeat
      delay 1
    end repeat
  end tell
  error "no button: " & label & " (" & problem & ")"
end run
APPLESCRIPT
}

keys() { osascript -e "tell application \"System Events\" to $1"; sleep 1; }

share_code() {
  printf '' | pbcopy
  press "Copy share code" >&2 || fail "cannot press Copy share code" >&2
  sleep 2
  # Where the page may not write to the clipboard it selects the code for copying by hand.
  if [ -z "$(pbpaste)" ]; then echo "(copied with Cmd+C)" >&2; keys 'keystroke "c" using command down'; fi
  pbpaste
}

start
screencapture -x "$shots/start.png"
sips -Z 1000 -s format jpeg -s formatOptions 45 "$shots/start.png" --out "$run/t.jpg" >/dev/null; echo "SHOT-BEGIN"; base64 -b 200 -i "$run/t.jpg"; echo "SHOT-END"

# The 3D view needs Metal. Without it the page only shows a message, as it would in Safari.
metal=$(swift -e 'import Metal; print(MTLCopyAllDevices().count)')
echo "Metal graphics devices: $metal"
swift mac/webgl-probe.swift || true
open -a Safari index.html; sleep 8; screencapture -x "$run/s.png"; pkill -x Safari || true
sips -Z 1000 -s format jpeg -s formatOptions 45 "$run/s.png" --out "$run/s.jpg" >/dev/null; echo "SAF-BEGIN"; base64 -b 200 -i "$run/s.jpg"; echo "SAF-END"
if [ "$metal" = 0 ]; then
  echo "SKIPPED: this Mac has no Metal graphics, so only opening the app was tested"
  exit 0
fi

first=$(share_code)
[[ "$first" == GEB1:* ]] || fail "no share code on the clipboard: '$first'"
echo "ok: share code copied"

press "Download 3D model"
sleep 4
screencapture -x "$shots/save.png"
keys 'keystroke "g" using {command down, shift down}'
keys "keystroke \"$run/\""
keys 'key code 36'
keys 'key code 36'
sleep 3
model=$(find "$run" -maxdepth 1 -name '*.zip' | head -1)
[ -n "$model" ] || fail "the 3D model was not saved"
unzip -t "$model"
echo "ok: 3D model saved"

# A layout with a single ring, which is not one the app starts with.
layout='{"n":"","e":[[2,10,5,0,1e14,6,60,0,0,30,0]],"z":[0,0,0,24,24,24,0],"x":190,"d":[1,0.7,1.2,4,4]}'
sent="GEB1:$(printf '%s' "$layout" | base64 | tr -d '\n=' | tr '+/' '-_')"
press "Paste share code"
printf '%s' "$sent" | pbcopy
keys 'keystroke "v" using command down'
press "Load this code"
sleep 2
screencapture -x "$shots/pasted.png"
loaded=$(share_code)
[[ "$loaded" == GEB1:* && "$loaded" != "$first" ]] || fail "the pasted share code did not load"
echo "ok: share code pasted and loaded"

keys 'keystroke "q" using command down'
sleep 2
if pgrep -x $process >/dev/null; then fail "Cmd+Q did not quit"; fi
start
screencapture -x "$shots/restarted.png"
[ "$(share_code)" = "$loaded" ] || fail "the layout was not remembered after a restart"
echo "ok: layout remembered after a restart"
