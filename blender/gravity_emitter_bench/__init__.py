# Gravity Emitter Bench for Blender
# Design ship decks around artificial gravity emitters.
# Companion to the Gravity emitter bench 3D simulator: the same weak-field
# (Newtonian) physics, the same pattern files and share codes.
#
# SPDX-License-Identifier: GPL-3.0-or-later

bl_info = {
    "name": "Gravity Emitter Bench",
    "author": "Gravity Emitter Bench project",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Sidebar (N) > Gravity",
    "description": "Place gravity emitters, read the field, and build level decks labelled with their gravity",
    "category": "Object",
}

import base64
import json
import math

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper
from mathutils import Matrix, Vector

G = 6.674e-11
G0 = 9.80665
EMITTER_COLL = "Gravity Emitters"
DECK_COLL = "Gravity Decks"
KINDS = ["point", "axis", "torus"]
WS = [0.0, 1.0 / 3.0, -1.0]
ENERGY = ["MATTER", "RADIATION", "VACUUM"]
DOWNS = ["down", "up", "left", "right"]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


# ---------------------------------------------------------------- coordinates
# The simulator uses x = aft to bow, y = up, z = across the beam.
# Blender is Z up, so bench (x, y, z) becomes Blender (x, -z, y).

def bench_to_blender(v):
    return Vector((v[0], -v[2], v[1]))


def blender_to_bench(v):
    return (v[0], v[2], -v[1])


# ---------------------------------------------------------------- emitter data

def _is_emitter(obj):
    return obj is not None and getattr(obj, "gravity_bench", None) is not None and obj.gravity_bench.is_emitter


def emitters(context):
    return [o for o in context.scene.objects if _is_emitter(o)]


def eff_mass(p):
    w = WS[ENERGY.index(p.energy)]
    return (-p.strength if p.negative else p.strength) * (1.0 + 3.0 * w)


def emitter_geometry(obj):
    """World position, unit axis, effective length and radius of an emitter object."""
    mw = obj.matrix_world
    pos = mw.translation.copy()
    d = (mw.to_3x3() @ Vector((0.0, 0.0, 1.0)))
    d = d.normalized() if d.length > 1e-9 else Vector((0.0, 0.0, 1.0))
    s = mw.to_scale()
    p = obj.gravity_bench
    length = max(0.01, p.length * abs(s.z))
    radius = max(0.01, p.radius * max(abs(s.x), abs(s.y)))
    return pos, d, length, radius


def _basis(n):
    """Two unit vectors square to n, with u x w = n. n is (M, 3)."""
    ref = np.zeros_like(n)
    ref[:, 2] = 1.0
    alt = np.abs(n[:, 2]) > 0.9
    ref[alt] = (0.0, 1.0, 0.0)
    u = np.cross(n, ref)
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    w = np.cross(n, u)
    return u, w


def build_samples(context):
    """Break every emitter into soft point elements: positions, softening^2, G*M."""
    pts, a2, gm = [], [], []
    for obj in emitters(context):
        p = obj.gravity_bench
        pos, d, length, radius = emitter_geometry(obj)
        a = max(0.01, p.spread)
        pos = np.array(pos)
        d = np.array(d)
        if p.kind == "POINT":
            e = pos[None, :]
        elif p.kind == "AXIS":
            n = int(clamp(math.ceil(length / (0.4 * a)), 2, 160))
            t = ((np.arange(n) + 0.5) / n - 0.5) * length
            e = pos[None, :] + t[:, None] * d[None, :]
        else:
            n = int(clamp(math.ceil(2 * math.pi * radius / (0.4 * a)), 12, 160))
            u, w = _basis(d[None, :])
            ph = 2 * math.pi * (np.arange(n) + 0.5) / n
            e = pos[None, :] + radius * (np.cos(ph)[:, None] * u + np.sin(ph)[:, None] * w)
        pts.append(e)
        a2.append(np.full(len(e), a * a))
        gm.append(np.full(len(e), G * eff_mass(p) / len(e)))
    if not pts:
        return np.zeros((0, 3)), np.zeros(0), np.zeros(0)
    return np.concatenate(pts), np.concatenate(a2), np.concatenate(gm)


def field(pts, S):
    """Gravity vectors (m/s^2) at pts (M, 3)."""
    P, a2, gm = S
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 3)
    out = np.zeros_like(pts)
    if not len(P):
        return out
    step = max(1, 400000 // len(P))
    for i in range(0, len(pts), step):
        d = pts[i:i + step, None, :] - P[None, :, :]
        r2 = (d * d).sum(-1) + a2[None, :]
        f = gm[None, :] / (r2 * np.sqrt(r2))
        out[i:i + step] = -(d * f[..., None]).sum(1)
    return out


def potential(pts, S):
    P, a2, gm = S
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 3)
    out = np.zeros(len(pts))
    if not len(P):
        return out
    step = max(1, 400000 // len(P))
    for i in range(0, len(pts), step):
        d = pts[i:i + step, None, :] - P[None, :, :]
        r2 = (d * d).sum(-1) + a2[None, :]
        out[i:i + step] = -(gm[None, :] / np.sqrt(r2)).sum(1)
    return out


def g_at(p, S):
    return field(np.array(p, dtype=np.float64)[None, :], S)[0]


# ---------------------------------------------------------------- emitter meshes

def _torus_mesh(R, r, seg=64, ring=10):
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for j in range(ring):
            b = 2 * math.pi * j / ring
            verts.append(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
    for i in range(seg):
        for j in range(ring):
            a, b = i * ring + j, i * ring + (j + 1) % ring
            c, d = ((i + 1) % seg) * ring + (j + 1) % ring, ((i + 1) % seg) * ring + j
            faces.append((a, d, c, b))
    return verts, faces


def _cyl_mesh(r, L, seg=16):
    verts, faces = [], []
    for z in (-L / 2, L / 2):
        for i in range(seg):
            a = 2 * math.pi * i / seg
            verts.append((r * math.cos(a), r * math.sin(a), z))
    for i in range(seg):
        j = (i + 1) % seg
        faces.append((i, j, seg + j, seg + i))
    faces.append(tuple(reversed(range(seg))))
    faces.append(tuple(range(seg, 2 * seg)))
    return verts, faces


def _sphere_mesh(r, seg=16, ring=10):
    verts, faces = [(0, 0, r)], []
    for j in range(1, ring):
        b = math.pi * j / ring
        for i in range(seg):
            a = 2 * math.pi * i / seg
            verts.append((r * math.sin(b) * math.cos(a), r * math.sin(b) * math.sin(a), r * math.cos(b)))
    verts.append((0, 0, -r))
    for i in range(seg):
        faces.append((0, 1 + i, 1 + (i + 1) % seg))
    for j in range(ring - 2):
        for i in range(seg):
            a, b = 1 + j * seg + i, 1 + j * seg + (i + 1) % seg
            faces.append((a, a + seg, b + seg, b))
    last = len(verts) - 1
    base = 1 + (ring - 2) * seg
    for i in range(seg):
        faces.append((last, base + (i + 1) % seg, base + i))
    return verts, faces


def _material(name, color, alpha=1.0, emit=0.0):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.diffuse_color = (color[0], color[1], color[2], alpha)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF") if nt else None
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
        if "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = alpha
        if emit and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (color[0], color[1], color[2], 1.0)
            bsdf.inputs["Emission Strength"].default_value = emit
    return mat


def refresh_emitter(obj):
    """Rebuild an emitter's display mesh and colour from its settings."""
    if not _is_emitter(obj) or obj.type != "MESH":
        return
    p = obj.gravity_bench
    tube = max(0.4, 0.035 * (p.radius if p.kind == "TORUS" else p.length if p.kind == "AXIS" else 30.0))
    if p.kind == "POINT":
        verts, faces = _sphere_mesh(max(1.0, p.spread * 0.4))
    elif p.kind == "AXIS":
        verts, faces = _cyl_mesh(tube, max(0.01, p.length))
    else:
        verts, faces = _torus_mesh(max(0.01, p.radius), min(tube, p.radius * 0.45))
    me = obj.data
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    me.update()
    pos = eff_mass(p) >= 0
    mat = _material("GB Emitter positive" if pos else "GB Emitter negative", (0.94, 0.65, 0.35) if pos else (0.37, 0.71, 0.94), emit=0.4)
    me.materials.clear()
    me.materials.append(mat)
    obj.color = (0.94, 0.65, 0.35, 1.0) if pos else (0.37, 0.71, 0.94, 1.0)


def _on_emitter_change(self, context):
    obj = self.id_data
    if isinstance(obj, bpy.types.Object):
        refresh_emitter(obj)


class GB_EmitterProps(bpy.types.PropertyGroup):
    is_emitter: BoolProperty(default=False)
    kind: EnumProperty(name="Shape", items=[("POINT", "Point", "A single concentration"), ("AXIS", "Axis", "A rod along the object's local Z"), ("TORUS", "Torus", "A ring around the object's local Z")], default="POINT", update=_on_emitter_change)
    strength: FloatProperty(name="Strength (kg)", description="Mass-energy held, in kilograms. 1 g at 10 m takes about 1.5e13 kg", default=1e14, min=1e4, max=1e26, soft_min=1e9, soft_max=1e18, precision=0, update=_on_emitter_change)
    negative: BoolProperty(name="Negative energy", description="Negative energy repels everything", default=False, update=_on_emitter_change)
    spread: FloatProperty(name="Spread radius", description="Core radius of the distortion around the emitter", default=6.0, min=0.1, soft_max=60.0, unit="LENGTH", update=_on_emitter_change)
    length: FloatProperty(name="Length", description="Rod length; the object's Z scale multiplies it", default=60.0, min=0.5, unit="LENGTH", update=_on_emitter_change)
    radius: FloatProperty(name="Ring radius", description="Ring radius; the object's X/Y scale multiplies it", default=30.0, min=0.5, unit="LENGTH", update=_on_emitter_change)
    energy: EnumProperty(name="Energy type", items=[("MATTER", "Matter-like (x1)", "No pressure"), ("RADIATION", "Radiation-like (x2)", "Pressure of one third of the energy density"), ("VACUUM", "Vacuum or dark-energy-like (x-2)", "Negative pressure equal to the energy density")], default="MATTER", update=_on_emitter_change)


class GB_Settings(bpy.types.PropertyGroup):
    gmin: FloatProperty(name="Lightest livable", default=0.7, min=0.01, max=5.0, precision=2)
    gmax: FloatProperty(name="Heaviest livable", default=1.2, min=0.05, max=10.0, precision=2)
    deck_height: FloatProperty(name="Deck-to-deck height", default=4.0, min=0.5, unit="LENGTH")
    panel: FloatProperty(name="Floor panel size", description="Small panels show the true curve; large panels show flat facets", default=4.0, min=0.5, unit="LENGTH")
    volume: FloatProperty(name="Mapped volume", description="Edge length of the cube that is searched for livable floor, centred on the world origin", default=190.0, min=20.0, unit="LENGTH")
    labels: IntProperty(name="Labels per deck", description="Text objects giving the local gravity, per deck level", default=4, min=0, max=24)
    name: StringProperty(name="Pattern name", default="", maxlen=60)
    report: StringProperty(default="")
    zone: StringProperty(default="")


def ensure_collection(context, name):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
    if coll.name not in context.scene.collection.children:
        try:
            context.scene.collection.children.link(coll)
        except RuntimeError:
            pass
    return coll


def new_emitter(context, kind, location, direction=None, **props):
    me = bpy.data.meshes.new("GravityEmitter")
    label = {"POINT": "Point", "AXIS": "Axis", "TORUS": "Torus"}[kind]
    obj = bpy.data.objects.new("Emitter " + label, me)
    ensure_collection(context, EMITTER_COLL).objects.link(obj)
    obj.location = location
    if direction is not None and Vector(direction).length > 1e-9:
        obj.rotation_euler = Vector((0.0, 0.0, 1.0)).rotation_difference(Vector(direction).normalized()).to_euler()
    p = obj.gravity_bench
    p.is_emitter = True
    p.kind = kind
    for k, v in props.items():
        setattr(p, k, v)
    refresh_emitter(obj)
    return obj


# ---------------------------------------------------------------- patterns

def _num(v, d, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return d
    return clamp(v, lo, hi) if math.isfinite(v) else d


def clean_pattern(p):
    if not isinstance(p, dict) or not isinstance(p.get("emitters"), list) or not p["emitters"]:
        raise ValueError("This is not a gravity bench pattern: it has no emitters.")
    ems = []
    for o in p["emitters"][:200]:
        o = o if isinstance(o, dict) else {}
        m = _num(o.get("m"), 1e14, -1e26, 1e26)
        if abs(m) < 1e4:
            m = -1e4 if m < 0 else 1e4
        w = _num(o.get("w"), 0.0, -1.0, 1.0)
        ems.append({"type": o.get("type") if o.get("type") in KINDS else "point",
                    "x": _num(o.get("x"), 0, -1e5, 1e5), "y": _num(o.get("y"), 0, -1e5, 1e5), "z": _num(o.get("z"), 0, -1e5, 1e5),
                    "m": m, "a": _num(o.get("a"), 6, 0.1, 1e5), "L": _num(o.get("L"), 60, 0.5, 1e5),
                    "pit": _num(o.get("pit"), 0, -90, 90), "yaw": _num(o.get("yaw"), 0, -360, 360), "R": _num(o.get("R"), 30, 0.5, 1e5),
                    "w": -1.0 if w < -0.5 else (1.0 / 3.0 if w > 0.2 else 0.0)})
    D = p.get("decks") if isinstance(p.get("decks"), dict) else {}
    z = p.get("zone") if isinstance(p.get("zone"), dict) else {}
    gmin = _num(D.get("gmin"), 0.7, 0.01, 5)
    name = p.get("name")
    return {"name": name[:60] if isinstance(name, str) else "", "emitters": ems, "ext": _num(p.get("ext"), 190, 20, 1e5),
            "decks": {"gmin": gmin, "gmax": max(gmin + 0.05, _num(D.get("gmax"), 1.2, 0.05, 10)), "H": _num(D.get("H"), 4, 0.5, 1e4), "panel": _num(D.get("panel"), 4, 0.5, 1e4)},
            "zone": {"x": _num(z.get("x"), 0, -1e5, 1e5), "y": _num(z.get("y"), 0, -1e5, 1e5), "z": _num(z.get("z"), 0, -1e5, 1e5),
                     "w": _num(z.get("w"), 24, 0.5, 1e5), "h": _num(z.get("h"), 24, 0.5, 1e5), "d": _num(z.get("d"), 24, 0.5, 1e5),
                     "down": z.get("down") if z.get("down") in DOWNS else "down"}}


def decode_share(code):
    code = str(code)
    if "GEB1:" not in code:
        raise ValueError("That is not a share code. A share code starts with GEB1:")
    import re
    o = None
    for c in (code, re.sub(r"\s+", "", code)):
        m = re.search(r"GEB1:([A-Za-z0-9_-]+)", c)
        if not m:
            continue
        try:
            raw = m.group(1)
            o = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8"))
            break
        except Exception:
            o = None
    if not isinstance(o, dict) or not isinstance(o.get("e"), list):
        raise ValueError("The share code is damaged or incomplete. Copy it again in full.")
    def at(a, i):
        return a[i] if isinstance(a, list) and len(a) > i else None
    ems = []
    for a in o["e"]:
        t, wi = at(a, 0), at(a, 10)
        ems.append({"type": KINDS[t] if isinstance(t, int) and 0 <= t < 3 else "point", "x": at(a, 1), "y": at(a, 2), "z": at(a, 3), "m": at(a, 4), "a": at(a, 5),
                    "L": at(a, 6), "pit": at(a, 7), "yaw": at(a, 8), "R": at(a, 9), "w": WS[wi] if isinstance(wi, int) and 0 <= wi < 3 else 0})
    z, d = o.get("z"), o.get("d")
    di = at(z, 6)
    return clean_pattern({"name": o.get("n"), "emitters": ems, "ext": o.get("x"),
                          "zone": {"x": at(z, 0), "y": at(z, 1), "z": at(z, 2), "w": at(z, 3), "h": at(z, 4), "d": at(z, 5), "down": DOWNS[di] if isinstance(di, int) and 0 <= di < 4 else "down"},
                          "decks": {"gmin": at(d, 1), "gmax": at(d, 2), "H": at(d, 3), "panel": at(d, 4)}})


def apply_pattern(context, p, replace=True):
    if replace:
        for o in emitters(context):
            bpy.data.objects.remove(o, do_unlink=True)
    st = context.scene.gravity_bench
    for e in p["emitters"]:
        pit, yaw = math.radians(e["pit"]), math.radians(e["yaw"])
        d = (math.cos(pit) * math.cos(yaw), math.sin(pit), math.cos(pit) * math.sin(yaw))
        w = e["w"]
        new_emitter(context, e["type"].upper(), bench_to_blender((e["x"], e["y"], e["z"])), bench_to_blender(d),
                    strength=abs(e["m"]), negative=e["m"] < 0, spread=e["a"], length=e["L"], radius=e["R"],
                    energy="VACUUM" if w < -0.5 else "RADIATION" if w > 0.2 else "MATTER")
    st.gmin, st.gmax = p["decks"]["gmin"], p["decks"]["gmax"]
    st.deck_height, st.panel, st.volume, st.name = p["decks"]["H"], p["decks"]["panel"], p["ext"], p["name"]
    st.zone = json.dumps(p["zone"])
    context.view_layer.update()
    return len(p["emitters"])


def make_pattern(context):
    context.view_layer.update()
    st = context.scene.gravity_bench
    ems = []
    for obj in emitters(context):
        p = obj.gravity_bench
        pos, d, length, radius = emitter_geometry(obj)
        bx, by, bz = blender_to_bench(pos)
        dx, dy, dz = blender_to_bench(d)
        pit = math.degrees(math.asin(clamp(dy, -1, 1)))
        yaw = math.degrees(math.atan2(dz, dx))
        if yaw < 0:
            yaw, pit = yaw + 180, -pit
        if yaw >= 180:
            yaw, pit = yaw - 180, -pit
        ems.append({"type": p.kind.lower(), "x": round(bx, 3) + 0.0, "y": round(by, 3) + 0.0, "z": round(bz, 3) + 0.0, "m": (-p.strength if p.negative else p.strength),
                    "a": round(p.spread, 3), "L": round(length, 3), "pit": round(pit, 2) + 0.0, "yaw": round(yaw, 2) + 0.0, "R": round(radius, 3), "w": WS[ENERGY.index(p.energy)]})
    try:
        zone = json.loads(st.zone) if st.zone else None
    except ValueError:
        zone = None
    zone = zone or {"x": 0, "y": 0, "z": 0, "w": 24, "h": 24, "d": 24, "down": "down"}
    return {"app": "gravity-emitter-bench", "version": 1, "name": st.name[:60],
            "units": "metres; x runs aft to bow, y is up, z is across the beam; m is mass-energy in kg (negative repels); a is spread radius; pit and yaw are degrees; w is pressure over energy density",
            "emitters": ems, "zone": zone, "ext": st.volume,
            "decks": {"on": True, "gmin": st.gmin, "gmax": st.gmax, "H": st.deck_height, "panel": st.panel, "op": 0.8}}


def encode_share(p):
    r = lambda v: round(float(v), 2) + 0.0
    z, D = p["zone"], p["decks"]
    o = {"n": p["name"], "e": [[KINDS.index(e["type"]), r(e["x"]), r(e["y"]), r(e["z"]), float("%.6g" % e["m"]), r(e["a"]), r(e["L"]), r(e["pit"]), r(e["yaw"]), r(e["R"]),
                               min(range(3), key=lambda i: abs(WS[i] - e["w"]))] for e in p["emitters"]],
         "z": [r(z["x"]), r(z["y"]), r(z["z"]), r(z["w"]), r(z["h"]), r(z["d"]), DOWNS.index(z["down"]) if z.get("down") in DOWNS else 0],
         "x": p["ext"], "d": [1, D["gmin"], D["gmax"], D["H"], D["panel"]]}
    return "GEB1:" + base64.urlsafe_b64encode(json.dumps(o, separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")


# ---------------------------------------------------------------- decks

def deck_levels(S, st, ref, lim):
    """Potentials of decks stacked every deck_height along the plumb line through ref."""
    def ok(q):
        m = np.linalg.norm(g_at(q, S)) / G0
        return st.gmin <= m <= st.gmax and all(abs(c) < lim for c in q)
    ref = np.array(ref, dtype=np.float64)
    if not ok(ref):
        return []
    lv = [float(potential(ref[None, :], S)[0])]
    H = st.deck_height
    ns = max(4, int(math.ceil(H)))
    h = H / ns
    for sg in (1.0, -1.0):
        q = ref.copy()
        for _ in range(30):
            alive = True
            for _ in range(ns):
                g = g_at(q, S)
                m = np.linalg.norm(g)
                if m == 0:
                    alive = False
                    break
                q = q + sg * g / m * h
            if not alive or not ok(q):
                break
            lv.append(float(potential(q[None, :], S)[0]))
    return sorted(lv)


def build_decks(S, st, ref):
    """Deck panels for every livable region. Returns per-panel arrays and a status."""
    ext = st.volume
    N = int(clamp(round(ext / st.panel), 10, 64))
    c = ext / N
    ax = (np.arange(N) + 0.5) * c - ext / 2
    X, Y, Z = np.meshgrid(ax, ax, ax, indexing="ij")
    grid = np.stack([X, Y, Z], -1)
    flat = grid.reshape(-1, 3)
    v = potential(flat, S).reshape(N, N, N)
    mg = (np.linalg.norm(field(flat, S), axis=1) / G0).reshape(N, N, N)
    live = (mg >= st.gmin) & (mg <= st.gmax)
    ref = np.array(ref, dtype=np.float64)
    lv = deck_levels(S, st, ref, ext / 2)
    moved = False
    if not lv:
        if not live.any():
            return None, 0, c, False
        cells = flat[live.reshape(-1)]
        best = cells[np.argmin(((cells - ref[None, :]) ** 2).sum(1))]
        lv = deck_levels(S, st, best, ext / 2) or [float(potential(best[None, :], S)[0])]
        moved = True
    for _ in range(5):
        if len(lv) >= 70:
            break
        lo, hi = lv[0], lv[-1]
        m = mg * G0 * st.deck_height
        d = np.where(v < lo, lo - v, np.where(v > hi, v - hi, 0.0)) / np.maximum(m, 1e-12)
        d = np.where(live, d, 0.0)
        if d.max() <= 1.0:
            break
        best = flat[int(np.argmax(d))]
        extra = [L for L in deck_levels(S, st, best, ext / 2) if L < lo or L > hi]
        if not extra:
            break
        lv = sorted(lv + extra)
    P, Nn, Gv, Lv, Ar = [], [], [], [], []
    for axis in range(3):
        sl_a = [slice(None)] * 3
        sl_b = [slice(None)] * 3
        sl_a[axis] = slice(0, N - 1)
        sl_b[axis] = slice(1, N)
        a, b = v[tuple(sl_a)], v[tuple(sl_b)]
        base = grid[tuple(sl_a)]
        for n, L in enumerate(lv):
            mask = (a - L) * (b - L) < 0
            if not mask.any():
                continue
            q = base[mask].copy()
            q[:, axis] += c * (L - a[mask]) / (b[mask] - a[mask])
            g = field(q, S)
            m = np.linalg.norm(g, axis=1)
            keep = (m / G0 >= st.gmin) & (m / G0 <= st.gmax) & (m > 0)
            if not keep.any():
                continue
            q, g, m = q[keep], g[keep], m[keep]
            nrm = -g / m[:, None]
            P.append(q)
            Nn.append(nrm)
            Gv.append(m / G0)
            Lv.append(np.full(len(q), n))
            Ar.append(c * c * np.abs(nrm[:, axis]))
    if not P:
        return None, len(lv), c, moved
    return (np.concatenate(P), np.concatenate(Nn), np.concatenate(Gv), np.concatenate(Lv), np.concatenate(Ar)), len(lv), c, moved


def deck_color(g, gmin, gmax):
    t = np.clip((g - gmin) / max(1e-6, gmax - gmin), 0, 1)
    A, B, C = np.array([0.37, 0.71, 0.94]), np.array([0.5, 0.84, 0.64]), np.array([0.91, 0.77, 0.36])
    u = np.where(t < 0.5, t * 2, (t - 0.5) * 2)[:, None]
    lo = np.where((t < 0.5)[:, None], A[None, :], B[None, :])
    hi = np.where((t < 0.5)[:, None], B[None, :], C[None, :])
    return lo + (hi - lo) * u


def _deck_material():
    mat = bpy.data.materials.get("GB Deck")
    if mat is None:
        mat = _material("GB Deck", (0.5, 0.84, 0.64), alpha=0.85)
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF") if nt else None
        if bsdf is not None:
            attr = nt.nodes.new("ShaderNodeAttribute")
            attr.attribute_name = "gravity_color"
            attr.location = (bsdf.location.x - 260, bsdf.location.y)
            nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
        for k, val in (("blend_method", "BLEND"), ("surface_render_method", "BLENDED")):
            try:
                setattr(mat, k, val)
            except Exception:
                pass
    return mat


def clear_decks(context):
    coll = bpy.data.collections.get(DECK_COLL)
    if coll is None:
        return
    for o in list(coll.objects):
        data = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if data is not None and data.users == 0:
            (bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.curves).remove(data)


def make_deck_objects(context, result, c, st):
    P, Nn, Gv, Lv, Ar = result
    coll = ensure_collection(context, DECK_COLL)
    mat, label_mat = _deck_material(), _material("GB Deck label", (1.0, 1.0, 1.0), emit=1.0)
    u, w = _basis(Nn)
    h = c * 0.47
    total = 0.0
    for n in sorted(set(int(x) for x in Lv)):
        idx = np.nonzero(Lv == n)[0]
        p, uu, ww, g = P[idx], u[idx], w[idx], Gv[idx]
        corners = np.stack([p + h * (-uu - ww), p + h * (uu - ww), p + h * (uu + ww), p + h * (-uu + ww)], 1).reshape(-1, 3)
        faces = np.arange(len(idx) * 4).reshape(-1, 4)
        me = bpy.data.meshes.new("GravityDeck")
        me.from_pydata(corners.tolist(), [], faces.tolist())
        me.update()
        attr = me.attributes.new(name="gravity_g", type="FLOAT", domain="FACE")
        attr.data.foreach_set("value", g.astype(np.float32))
        col = me.color_attributes.new(name="gravity_color", type="FLOAT_COLOR", domain="POINT")
        rgba = np.concatenate([np.repeat(deck_color(g, st.gmin, st.gmax), 4, axis=0), np.ones((len(idx) * 4, 1))], 1)
        col.data.foreach_set("color", rgba.astype(np.float32).reshape(-1))
        try:
            me.color_attributes.active_color = col
        except Exception:
            pass
        me.materials.append(mat)
        area = float(Ar[idx].sum())
        total += area
        obj = bpy.data.objects.new("Deck %02d (%.2f-%.2f g)" % (n + 1, g.min(), g.max()), me)
        obj["gravity_min_g"], obj["gravity_max_g"], obj["gravity_mean_g"], obj["floor_area_m2"] = float(g.min()), float(g.max()), float(g.mean()), area
        coll.objects.link(obj)
        for j in range(min(st.labels, len(idx))):
            k = int((j + 0.5) * len(idx) / min(st.labels, len(idx)))
            cu = bpy.data.curves.new("GravityLabel", "FONT")
            cu.body = "%.2f g" % g[k]
            cu.size = c * 0.42
            cu.align_x, cu.align_y = "CENTER", "CENTER"
            cu.materials.append(label_mat)
            t = bpy.data.objects.new("Deck %02d label %.2f g" % (n + 1, g[k]), cu)
            nn = Nn[idx[k]]
            m = Matrix((tuple(uu[k]), tuple(ww[k]), tuple(nn))).transposed().to_4x4()
            m.translation = Vector(p[k] + nn * c * 0.05)
            t.matrix_world = m
            coll.objects.link(t)
            t.parent = obj
    return total


# ---------------------------------------------------------------- operators

class GB_OT_add_emitter(bpy.types.Operator):
    bl_idname = "gravity_bench.add_emitter"
    bl_label = "Add gravity emitter"
    bl_description = "Add an emitter at the 3D cursor. Move, rotate and scale it like any object"
    bl_options = {"REGISTER", "UNDO"}
    kind: EnumProperty(items=[("POINT", "Point", ""), ("AXIS", "Axis", ""), ("TORUS", "Torus", "")], default="POINT")

    def execute(self, context):
        obj = new_emitter(context, self.kind, context.scene.cursor.location.copy())
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {"FINISHED"}


class GB_OT_import_pattern(bpy.types.Operator, ImportHelper):
    bl_idname = "gravity_bench.import_pattern"
    bl_label = "Open pattern file"
    bl_description = "Load a pattern saved from the Gravity emitter bench. Replaces the emitters in this scene"
    bl_options = {"REGISTER", "UNDO"}
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                raw = f.read(2_000_000)
            try:
                data = json.loads(raw)
            except ValueError:
                raise ValueError("The file is not valid JSON, so it is not a pattern file.")
            n = apply_pattern(context, clean_pattern(data))
        except (OSError, ValueError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, "Loaded %d emitters" % n)
        return {"FINISHED"}


class GB_OT_paste_code(bpy.types.Operator):
    bl_idname = "gravity_bench.paste_code"
    bl_label = "Paste share code"
    bl_description = "Load the share code that is on the clipboard. Replaces the emitters in this scene"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            n = apply_pattern(context, decode_share(context.window_manager.clipboard))
        except ValueError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, "Loaded %d emitters from the share code" % n)
        return {"FINISHED"}


class GB_OT_export_pattern(bpy.types.Operator, ExportHelper):
    bl_idname = "gravity_bench.export_pattern"
    bl_label = "Save pattern file"
    bl_description = "Save the emitters as a pattern file that the Gravity emitter bench can open"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        if not emitters(context):
            self.report({"ERROR"}, "There are no emitters to save. Add one first.")
            return {"CANCELLED"}
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(make_pattern(context), f, indent=1)
        except OSError as e:
            self.report({"ERROR"}, "The file could not be saved: %s" % e)
            return {"CANCELLED"}
        self.report({"INFO"}, "Pattern saved")
        return {"FINISHED"}


class GB_OT_copy_code(bpy.types.Operator):
    bl_idname = "gravity_bench.copy_code"
    bl_label = "Copy share code"
    bl_description = "Put a share code for these emitters on the clipboard"

    def execute(self, context):
        if not emitters(context):
            self.report({"ERROR"}, "There are no emitters to share. Add one first.")
            return {"CANCELLED"}
        context.window_manager.clipboard = encode_share(make_pattern(context))
        self.report({"INFO"}, "Share code copied")
        return {"FINISHED"}


class GB_OT_probe(bpy.types.Operator):
    bl_idname = "gravity_bench.probe"
    bl_label = "Read gravity at 3D cursor"
    bl_description = "Report the strength and direction of gravity at the 3D cursor"

    def execute(self, context):
        context.view_layer.update()
        S = build_samples(context)
        if not len(S[0]):
            self.report({"ERROR"}, "There are no emitters. Add one first.")
            return {"CANCELLED"}
        g = g_at(context.scene.cursor.location, S)
        m = float(np.linalg.norm(g))
        pos = sum(eff_mass(o.gravity_bench) for o in emitters(context) if eff_mass(o.gravity_bench) >= 0)
        neg = sum(eff_mass(o.gravity_bench) for o in emitters(context) if eff_mass(o.gravity_bench) < 0)
        d = g / m if m else g
        context.scene.gravity_bench.report = "%.3f g at cursor, pulling toward (%.2f, %.2f, %.2f). Net %.3g kg (attracting %.3g, repelling %.3g)" % (m / G0, d[0], d[1], d[2], pos + neg, pos, neg)
        self.report({"INFO"}, context.scene.gravity_bench.report)
        return {"FINISHED"}


class GB_OT_normalise(bpy.types.Operator):
    bl_idname = "gravity_bench.normalise"
    bl_label = "Scale strengths to 1 g at cursor"
    bl_description = "Multiply every emitter's strength by the same factor so gravity at the 3D cursor is exactly 1 g"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        context.view_layer.update()
        m = float(np.linalg.norm(g_at(context.scene.cursor.location, build_samples(context)))) / G0
        if m < 1e-9:
            self.report({"ERROR"}, "Gravity at the 3D cursor is zero, so there is nothing to scale. Move the cursor off the null point.")
            return {"CANCELLED"}
        for o in emitters(context):
            o.gravity_bench.strength = clamp(o.gravity_bench.strength / m, 1e4, 1e26)
        self.report({"INFO"}, "Strengths multiplied by %.4g" % (1 / m))
        return {"FINISHED"}


class GB_OT_balance(bpy.types.Operator):
    bl_idname = "gravity_bench.balance"
    bl_label = "Balance to net zero"
    bl_description = "Rescale the attracting and repelling emitters until they cancel, then restore gravity at the 3D cursor"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        context.view_layer.update()
        ems = emitters(context)
        P = sum(eff_mass(o.gravity_bench) for o in ems if eff_mass(o.gravity_bench) >= 0)
        Nn = -sum(eff_mass(o.gravity_bench) for o in ems if eff_mass(o.gravity_bench) < 0)
        if not (P > 0 and Nn > 0):
            self.report({"ERROR"}, "Balancing needs at least one attracting and one repelling emitter.")
            return {"CANCELLED"}
        cur = context.scene.cursor.location
        before = float(np.linalg.norm(g_at(cur, build_samples(context))))
        fp, fn = math.sqrt(Nn / P), math.sqrt(P / Nn)
        for o in ems:
            o.gravity_bench.strength *= fp if eff_mass(o.gravity_bench) >= 0 else fn
        after = float(np.linalg.norm(g_at(cur, build_samples(context))))
        if before > 1e-9 and after > 1e-12:
            for o in ems:
                o.gravity_bench.strength = clamp(o.gravity_bench.strength * before / after, 1e4, 1e26)
        self.report({"INFO"}, "Balanced to net zero")
        return {"FINISHED"}


class GB_OT_build_decks(bpy.types.Operator):
    bl_idname = "gravity_bench.build_decks"
    bl_label = "Build decks"
    bl_description = "Lay level floors wherever gravity is in the livable range, stacked along the plumb line through the 3D cursor"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        context.view_layer.update()
        st = context.scene.gravity_bench
        S = build_samples(context)
        if not len(S[0]):
            self.report({"ERROR"}, "There are no emitters. Add one or open a pattern first.")
            return {"CANCELLED"}
        if st.gmax <= st.gmin:
            self.report({"ERROR"}, "Heaviest livable gravity must be above the lightest.")
            return {"CANCELLED"}
        result, levels, c, moved = build_decks(S, st, context.scene.cursor.location)
        clear_decks(context)
        if result is None:
            st.report = "Nowhere in the mapped volume has gravity between %.2f and %.2f g. Change strengths, widen the range, or enlarge the mapped volume." % (st.gmin, st.gmax)
            self.report({"WARNING"}, st.report)
            return {"CANCELLED"}
        area = make_deck_objects(context, result, c, st)
        st.report = "%d deck levels, about %s m2 of level floor. Panels are %.1f m across.%s" % (
            levels, format(int(round(area)), ","), c, " Gravity at the 3D cursor is out of range, so the stack starts from the nearest livable spot." if moved else "")
        self.report({"INFO"}, st.report)
        return {"FINISHED"}


class GB_OT_clear_decks(bpy.types.Operator):
    bl_idname = "gravity_bench.clear_decks"
    bl_label = "Remove decks"
    bl_description = "Delete the generated deck and label objects. Emitters are kept"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        clear_decks(context)
        return {"FINISHED"}


class GB_PT_panel(bpy.types.Panel):
    bl_label = "Gravity Emitter Bench"
    bl_idname = "GB_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gravity"

    def draw(self, context):
        layout = self.layout
        st = context.scene.gravity_bench
        box = layout.box()
        box.label(text="Pattern", icon="FILE")
        box.prop(st, "name", text="Name")
        row = box.row(align=True)
        row.operator("gravity_bench.import_pattern", text="Open file", icon="FILEBROWSER")
        row.operator("gravity_bench.export_pattern", text="Save file", icon="EXPORT")
        row = box.row(align=True)
        row.operator("gravity_bench.paste_code", text="Paste code", icon="PASTEDOWN")
        row.operator("gravity_bench.copy_code", text="Copy code", icon="COPYDOWN")

        box = layout.box()
        box.label(text="Emitters (%d)" % len(emitters(context)), icon="FORCE_FORCE")
        row = box.row(align=True)
        row.operator("gravity_bench.add_emitter", text="Point").kind = "POINT"
        row.operator("gravity_bench.add_emitter", text="Axis").kind = "AXIS"
        row.operator("gravity_bench.add_emitter", text="Torus").kind = "TORUS"
        obj = context.active_object
        if _is_emitter(obj):
            p = obj.gravity_bench
            col = box.column(align=True)
            col.label(text=obj.name)
            col.prop(p, "kind")
            col.prop(p, "strength")
            col.prop(p, "negative")
            col.prop(p, "spread")
            if p.kind == "AXIS":
                col.prop(p, "length")
            if p.kind == "TORUS":
                col.prop(p, "radius")
            col.prop(p, "energy")
        else:
            box.label(text="Select an emitter to edit it")

        box = layout.box()
        box.label(text="Gravity at the 3D cursor", icon="CURSOR")
        box.operator("gravity_bench.probe")
        box.operator("gravity_bench.normalise")
        box.operator("gravity_bench.balance")

        box = layout.box()
        box.label(text="Auto decks", icon="MESH_GRID")
        col = box.column(align=True)
        col.prop(st, "gmin")
        col.prop(st, "gmax")
        col.prop(st, "deck_height")
        col.prop(st, "panel")
        col.prop(st, "volume")
        col.prop(st, "labels")
        row = box.row(align=True)
        row.operator("gravity_bench.build_decks", icon="FILE_REFRESH")
        row.operator("gravity_bench.clear_decks", text="", icon="TRASH")
        if st.report:
            col = box.column(align=True)
            words, line = st.report.split(" "), ""
            for wd in words:
                if len(line) + len(wd) > 38:
                    col.label(text=line)
                    line = ""
                line += wd + " "
            if line.strip():
                col.label(text=line)


CLASSES = (GB_EmitterProps, GB_Settings, GB_OT_add_emitter, GB_OT_import_pattern, GB_OT_paste_code, GB_OT_export_pattern, GB_OT_copy_code,
           GB_OT_probe, GB_OT_normalise, GB_OT_balance, GB_OT_build_decks, GB_OT_clear_decks, GB_PT_panel)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Object.gravity_bench = PointerProperty(type=GB_EmitterProps)
    bpy.types.Scene.gravity_bench = PointerProperty(type=GB_Settings)


def unregister():
    del bpy.types.Scene.gravity_bench
    del bpy.types.Object.gravity_bench
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
