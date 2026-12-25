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

## Gravity in Godot

**Export for Godot** bakes the field around a ship into one grid of gravity vectors, so a game looks gravity up instead of calculating it. The zip is a Godot 4 project with a test scene to walk around in. Its `ship_gravity` folder is the part to copy into a game, and its `README.txt` says how.

- Set the ship's length, height and width first. The grid covers that box plus up to 25 m around it.
- The outer edge is trimmed from the outside in, up to where gravity reaches 0.15 g, and fades to zero there. Weak spots inside the ship, or enclosed by stronger gravity, stay in. Both limits can be changed.
- One strength value from 0 to 1 scales the whole field for off, charging up and on.

## License

CC0 1.0 (public domain), see `LICENSE`. Two parts keep their own licenses: the Blender add-on is GPL-3.0-or-later, and three.js is MIT.
