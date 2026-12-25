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
| `releases/` | Ready-to-share copies: the single-file web page, the Windows program and the Blender add-on zip. |

The files in `releases/` are built copies. They do not change when you edit the source.

## Mouse controls (3D)

- Left click selects an emitter, and left-drag draws a selection box.
- Right-drag orbits.
- Middle-drag pans. Shift+right-drag also pans.
- Scroll zooms.

## License

CC0 1.0 (public domain), see `LICENSE`. Two parts keep their own licenses: the Blender add-on is GPL-3.0-or-later, and three.js is MIT.
