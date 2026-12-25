Gravity Emitter Bench 3D for Mac
================================

Drag "Gravity Emitter Bench" into your Applications folder and open it. It needs no internet connection.

Requirements
- macOS 12 or later, on an Apple silicon or Intel Mac.

First launch
- The app is not signed with an Apple developer certificate, so macOS blocks it the first time.
  1. Open the app once and close the warning. Do not choose "Move to Trash".
  2. Open System Settings > Privacy & Security and scroll down to Security.
  3. Click "Open Anyway" next to Gravity Emitter Bench, then confirm.
- On macOS 14 or earlier you can instead Control-click the app, choose Open, then Open again.

Mouse in the 3D view (a mouse with a wheel works best)
  Left click      select an emitter (Shift+click adds or removes), or probe the slice
  Left-drag       box select (Shift adds)
  Right-drag      orbit
  Middle-drag     pan (Shift+right-drag also pans)
  Scroll          zoom

Keys in the 3D view
  G / R / S       move / rotate / scale the selection
  X / Y / Z       lock to an axis while moving or rotating (X hull, Y up, Z beam)
  0-9 . -         type an exact distance, angle or factor
  Return or click confirm        Esc or right-click  cancel
  B               box select     A  select all     Option+A  select none
  Shift+D         duplicate      Delete or X  remove  Cmd+Z / Cmd+Shift+Z  undo / redo
Scale changes a ring's radius or a rod's length; it does nothing to point emitters.

Files it writes
- Pattern files (.json): your emitters and settings. Share them, or use "Copy share code" for a short text code.
- Model export (.zip): OBJ for Blender with labelled decks.
- Godot export (.zip): a Godot 4 scene of gravity volumes.

Your last layout is remembered between runs.
