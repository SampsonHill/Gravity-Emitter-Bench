# Gravity Emitter Bench

A simulator for designing spaceships around artificial gravity fields. Place emitters of positive or negative mass-energy, see the field they make, and get decks placed wherever gravity is livable.

## Run it

Open `index.html` in a browser. There is nothing to install or build.

## What is here

| Path | What it is |
| --- | --- |
| `index.html` | The 3D simulator, the main version. All of its code is in this file. |
| `lib/three.min.js` | The three.js r128 graphics library that the 3D simulator uses. |
| `2d/index.html` | The earlier 2D simulator. |
| `blender/gravity_emitter_bench/` | Source of the Blender add-on (Blender 4.2 or later). |
| `mac/` | Source of the Mac app, a small window around `index.html`, and the script that builds it. |
| `releases/` | Ready-to-share copies: the single-file web page, the Windows program, the Mac app and the Blender add-on zip. |

The files in `releases/` are built copies. Apart from the Mac app, they do not change when you edit the source.

## Mac app

`releases/Gravity Emitter Bench Mac.zip` runs on macOS 12 or later, on Apple silicon and Intel Macs. It is not signed with an Apple developer certificate, so macOS blocks the first launch. The `README.txt` in the zip says how to allow it.

GitHub builds and tests the app on Macs each time `index.html`, `lib/` or `mac/` changes. On any branch other than `main` it then commits the new zip to `releases/`, so merging the branch brings it along. To build it yourself on a Mac with Xcode's command line tools, run `mac/build.sh`.

## Mouse controls (3D)

- Left click selects an emitter, and left-drag draws a selection box.
- Right-drag orbits.
- Middle-drag pans. Shift+right-drag also pans.
- Scroll zooms.

## License

CC0 1.0 (public domain), see `LICENSE`. Two parts keep their own licenses: the Blender add-on is GPL-3.0-or-later, and three.js is MIT.
