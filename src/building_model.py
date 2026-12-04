"""
building_model.py - an interactive 3D picture of the simulation model (Plotly).

Where the shape comes from:
  1. If data/building_model.xml exists (a gbXML file exported from DesignBuilder:
     File > Export > gbXML), its real walls, roofs and windows are drawn.
  2. Otherwise a simple box-shaped office is built from the geometry rows of
     data/model_inputs.csv (floor area, floors, floor height, aspect ratio, window %).

What changes when upgrades are selected (states come from upgrades.component_states):
  Walls / Roof / Windows  -> turn deep blue ("upgraded") and show old -> new values
  Heating                 -> rooftop boiler chimney is replaced by heat pumps or a new boiler vent
  Lighting                -> floors glow brighter (LED) - visible through the windows
  Fresh air               -> a heat-recovery unit appears on the roof
  Controls                -> a "smart controls" marker appears at the entrance

"Heat-loss view" colors each surface by how easily heat escapes through it
(its U-value: ivory = little heat lost, dark coral = a lot), like a thermal camera.
"""
import math
import xml.etree.ElementTree as ET

import plotly.graph_objects as go

import config
from src.quick_calc import model_value

# --- Colors (materials) - warm ivory scene, deep blue = upgraded, coral = heat ---------------
WALL = "#e9e1d3"          # warm stone
ROOF = "#a59c8d"          # warm gray membrane
GLASS = "#c3cfe0"         # pale gray-blue glass
SLAB_OLD = "#f2c46d"      # warm, dim fluorescent light
SLAB_LED = "#fff8e6"      # bright LED light
EQUIP = "#9a9285"         # rooftop machines
CHIMNEY = "#6b6458"
GROUND = "#f1ebde"
TREE = "#9db59a"
TRUNK = "#8b6f4e"
# Upgraded parts are drawn in shades of DEEP BLUE (the site's "better / upgraded" color)
UP_WALL = "#a9bbd9"
UP_ROOF = "#3f6aa8"
UP_GLASS = "#1f3a68"
UP_EQUIP = "#1f3a68"
TEXT = "#1c2433"
TEXT_UP = "#1f3a68"
# Heat-loss view: ivory (little heat lost) -> deep coral (a lot), like a thermal camera.
HEAT_SCALE = ["#fbf3e6", "#f9cdb9", "#f2694b", "#c4452b", "#7f2414"]
HEAT_MAX_U = 0.6  # Btu/h-ft2-F at the dark end of the scale


# --------------------------------------------------------------------------------
# Small geometry helpers
# --------------------------------------------------------------------------------
def _normal(pts):
    """Newell's method: the direction a flat polygon faces (not normalised)."""
    nx = ny = nz = 0.0
    for (x1, y1, z1), (x2, y2, z2) in zip(pts, pts[1:] + pts[:1]):
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return nx, ny, nz


def _triangulate(p2):
    """Ear-clipping: split a flat polygon (also L-shapes) into triangles. Returns index triples."""
    n = len(p2)
    if n < 3:
        return []
    area = sum(p2[i][0] * p2[(i + 1) % n][1] - p2[(i + 1) % n][0] * p2[i][1] for i in range(n))
    sign = 1 if area > 0 else -1
    cross = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])  # noqa: E731

    def inside(p, a, b, c):
        d1, d2, d3 = cross(a, b, p) * sign, cross(b, c, p) * sign, cross(c, a, p) * sign
        return d1 > 1e-9 and d2 > 1e-9 and d3 > 1e-9

    idx, tris = list(range(n)), []
    while len(idx) > 3:
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            if cross(p2[i0], p2[i1], p2[i2]) * sign <= 1e-12:
                continue  # not a convex corner
            if any(inside(p2[j], p2[i0], p2[i1], p2[i2]) for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append((i0, i1, i2))
            idx.pop(k)
            break
        else:  # odd polygon: fall back to a simple fan
            tris += [(idx[0], idx[m], idx[m + 1]) for m in range(1, len(idx) - 1)]
            return tris
    tris.append(tuple(idx))
    return tris


class Mesh:
    """Collects triangles for one Plotly Mesh3d trace (one color)."""

    def __init__(self):
        self.x, self.y, self.z, self.i, self.j, self.k = [], [], [], [], [], []

    def poly(self, pts):
        nx, ny, nz = _normal(pts)
        drop = max(range(3), key=lambda a: abs((nx, ny, nz)[a]))  # flatten onto the best plane
        p2 = [tuple(c for a, c in enumerate(p) if a != drop) for p in pts]
        base = len(self.x)
        for x, y, z in pts:
            self.x.append(x), self.y.append(y), self.z.append(z)
        for a, b, c in _triangulate(p2):
            self.i.append(base + a), self.j.append(base + b), self.k.append(base + c)

    def box(self, x0, y0, z0, x1, y1, z1):
        c = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        for f in [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
            self.poly([c[n] for n in f])

    def empty(self):
        return not self.i

    def trace(self, color, name, opacity=1.0):
        return go.Mesh3d(x=self.x, y=self.y, z=self.z, i=self.i, j=self.j, k=self.k,
                         color=color, opacity=opacity, flatshading=True, name=name,
                         lighting=dict(ambient=0.6, diffuse=0.75, specular=0.1, roughness=0.7),
                         lightposition=dict(x=-2000, y=-3000, z=5000),
                         hovertemplate=f"{name}<extra></extra>")


def heat_color(u):
    """Color on the heat-loss scale for a U-value."""
    t = max(0.0, min(1.0, u / HEAT_MAX_U)) * (len(HEAT_SCALE) - 1)
    lo = int(math.floor(t))
    hi = min(lo + 1, len(HEAT_SCALE) - 1)
    f = t - lo
    a, b = HEAT_SCALE[lo], HEAT_SCALE[hi]
    rgb = [round(int(a[i:i + 2], 16) * (1 - f) + int(b[i:i + 2], 16) * f) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(rgb)


# --------------------------------------------------------------------------------
# Geometry sources
# --------------------------------------------------------------------------------
def box_dimensions(inputs, tool=None):
    """Length, width, floors, floor height and window % of the simple box model."""
    v = lambda k, d: _safe(inputs, k, d, tool)  # noqa: E731
    floors = max(1, int(round(v("floors", 5))))
    footprint = v("gross_floor_area", 100_000) / floors
    width = math.sqrt(footprint / v("aspect_ratio", 1.5))
    return {"L": width * v("aspect_ratio", 1.5), "W": width, "floors": floors,
            "h": v("floor_to_floor_ft", 13), "wwr": v("wwr", 40)}


def _safe(inputs, key, default, tool=None):
    try:
        value = model_value(inputs, key, tool)
        return float(value)
    except (KeyError, TypeError, ValueError):
        return default


def load_gbxml(path=None):
    """
    Read surfaces from a gbXML file. Returns a list of
    {"type": "ExteriorWall"/"Roof"/..., "points": [(x,y,z)...], "openings": [[(x,y,z)...]]}
    in feet, moved so the building starts at (0, 0, 0). Returns None if there is no file.
    """
    path = path or config.GBXML_FILE
    if not path.exists():
        return None
    root = ET.parse(path).getroot()
    local = lambda el: el.tag.split("}")[-1]  # noqa: E731 - ignore the XML namespace
    unit = root.attrib.get("lengthUnit", "Feet").lower()
    scale = {"meters": 3.28084, "millimeters": 0.00328084, "centimeters": 0.0328084,
             "inches": 1 / 12}.get(unit, 1.0)

    def loop(geom_parent):
        for child in geom_parent:
            if local(child) == "PlanarGeometry":
                for pl in child.iter():
                    if local(pl) == "PolyLoop":
                        pts = []
                        for cp in pl:
                            coords = [float(c.text) * scale for c in cp if local(c) == "Coordinate"]
                            if len(coords) == 3:
                                pts.append(tuple(coords))
                        return pts
        return []

    surfaces = []
    for el in root.iter():
        if local(el) != "Surface":
            continue
        pts = loop(el)
        if len(pts) < 3:
            continue
        openings = [loop(op) for op in el if local(op) == "Opening"]
        surfaces.append({"type": el.attrib.get("surfaceType", ""), "points": pts,
                         "openings": [o for o in openings if len(o) >= 3]})
    if not surfaces:
        return None
    allp = [p for s in surfaces for p in s["points"]]
    mx, my, mz = (min(p[i] for p in allp) for i in range(3))
    for s in surfaces:
        s["points"] = [(x - mx, y - my, z - mz) for x, y, z in s["points"]]
        s["openings"] = [[(x - mx, y - my, z - mz) for x, y, z in o] for o in s["openings"]]
    return surfaces


# --------------------------------------------------------------------------------
# The figure
# --------------------------------------------------------------------------------
def build_figure(inputs, states=None, view="normal", show_labels=True, height=560, tool=None):
    """
    Draw the model. states: {component: {"values": {calc_type: new_value}}} (see upgrades.py).
    view: "normal" (materials; deep blue = upgraded) or "heat" (heat-loss colors).
    Returns (plotly Figure, source_text).
    """
    states = states or {}
    up = lambda comp: comp in states  # noqa: E731
    val = lambda comp, key: states.get(comp, {}).get("values", {}).get(key)  # noqa: E731
    heat = view == "heat"

    # U-values before / after (lower = less heat lost)
    wall_r0, roof_r0 = _safe(inputs, "wall_r", 11, tool), _safe(inputs, "roof_r", 15, tool)
    win_u0 = _safe(inputs, "window_u", 0.55, tool)
    wall_r = val("Walls", "wall_r") or wall_r0
    roof_r = val("Roof", "roof_r") or roof_r0
    win_u = val("Windows", "window_u") or win_u0

    if heat:
        wall_c, roof_c, glass_c, glass_op = heat_color(1 / wall_r), heat_color(1 / roof_r), heat_color(win_u), 1.0
    else:
        wall_c = UP_WALL if up("Walls") else WALL
        roof_c = UP_ROOF if up("Roof") else ROOF
        glass_c, glass_op = (UP_GLASS, 0.7) if up("Windows") else (GLASS, 0.55)

    walls, glass, roof, slabs, ground = Mesh(), Mesh(), Mesh(), Mesh(), Mesh()
    surfaces = load_gbxml()
    if surfaces:
        source = f"Real geometry from {config.GBXML_FILE.name} (gbXML export)"
        for s in surfaces:
            t = s["type"]
            if t in ("ExteriorWall", "UndergroundWall"):
                walls.poly(s["points"])
            elif t == "Roof":
                roof.poly(s["points"])
            elif t == "Shade":
                walls.poly(s["points"])
            else:
                continue
            nx, ny, nz = _normal(s["points"])
            n = math.sqrt(nx * nx + ny * ny + nz * nz) or 1
            off = (nx / n * 0.15, ny / n * 0.15, nz / n * 0.15)  # windows sit just in front of the wall
            for o in s["openings"]:
                glass.poly([(x + off[0], y + off[1], z + off[2]) for x, y, z in o])
        allp = [p for s in surfaces for p in s["points"]]
        L, W, H = (max(p[i] for p in allp) for i in range(3))
        floors, h = None, None
    else:
        d = box_dimensions(inputs, tool)
        L, W, floors, h, wwr = d["L"], d["W"], d["floors"], d["h"], d["wwr"]
        H = floors * h
        source = "Simple box built from model_inputs.csv (add a gbXML export to show your real model)"
        _box_facades(walls, glass, L, W, floors, h, wwr)
        for f in range(floors):  # floor plates, seen through the glass
            z = f * h + 0.3
            slabs.poly([(1, 1, z), (L - 1, 1, z), (L - 1, W - 1, z), (1, W - 1, z)])
        # roof: thicker and raised when insulated
        t = 2.4 if up("Roof") else 1.0
        roof.box(-0.5, -0.5, H, L + 0.5, W + 0.5, H + t)
        H += t

    m = max(L, W) * 0.45
    ground.poly([(-m, -m, -0.2), (L + m, -m, -0.2), (L + m, W + m, -0.2), (-m, W + m, -0.2)])

    traces = [ground.trace(GROUND, "Site")]
    traces += _trees(L, W, m)
    if not slabs.empty() and not heat:
        lit = SLAB_LED if up("Lighting") else SLAB_OLD
        traces.append(slabs.trace(lit, "Floors (lighting: LED)" if up("Lighting") else "Floors (lighting)", 0.9))
    traces.append(walls.trace(wall_c, f"Walls · R-{wall_r:.0f}"))
    if not roof.empty():
        traces.append(roof.trace(roof_c, f"Roof · R-{roof_r:.0f}"))
    if not glass.empty():
        traces.append(glass.trace(glass_c, f"Windows · U-{win_u:.2f}", glass_op))

    eq_traces, eq_labels = _rooftop(L, W, H, states, heat)
    traces += eq_traces

    # --- Labels: every main part, upgraded ones in blue with old -> new values -------
    labels = []
    if show_labels:
        def lab(comp, pos, base_text, new_text=None):
            labels.append((pos, f"{_icon(comp)} {new_text or base_text}", up(comp)))
        lab("Walls", (L * 0.15, -W * 0.05, H * 0.3), f"Walls R-{wall_r0:.0f}",
            f"Walls R-{wall_r0:.0f} → R-{wall_r:.0f}" if up("Walls") else None)
        lab("Windows", (L * 0.72, -W * 0.05, H * 0.66), f"Windows U-{win_u0:.2f}",
            f"Windows U-{win_u0:.2f} → U-{win_u:.2f}" if up("Windows") else None)
        lab("Roof", (L * 0.03, W * 0.08, H + 2), f"Roof R-{roof_r0:.0f}",
            f"Roof R-{roof_r0:.0f} → R-{roof_r:.0f}" if up("Roof") else None)
        if floors and not heat:
            lpd0 = _safe(inputs, "lpd", 1.0, tool)
            lpd = val("Lighting", "lpd")
            text = f"Lighting {lpd0:.1f} → {lpd:.1f} W/sf (LED)" if lpd else (
                "Lighting + daylight dimming" if up("Lighting") else f"Lighting {lpd0:.1f} W/sf")
            labels.append(((L * 1.02, W * 0.65, H * 0.15), f"{_icon('Lighting')} {text}", up("Lighting")))
        labels += eq_labels
        if up("Controls"):
            labels.append(((L * 0.5, -W * 0.22, 3), f"{_icon('Controls')} Smart controls & setbacks", True))
    for flag in (False, True):
        pts = [l for l in labels if l[2] == flag]
        if pts:
            traces.append(go.Scatter3d(
                x=[p[0][0] for p in pts], y=[p[0][1] for p in pts], z=[p[0][2] for p in pts],
                mode="markers+text", text=[p[1] for p in pts], textposition="top center",
                textfont=dict(size=12, color=TEXT_UP if flag else TEXT, family="Inter, sans-serif"),
                marker=dict(size=7 if flag else 5, color=UP_EQUIP if flag else "#b9b0a2",
                            line=dict(width=2, color="white")),
                hoverinfo="text", name="Upgraded" if flag else "Current"))

    if heat:  # invisible point that only carries the color legend
        traces.append(go.Scatter3d(
            x=[0], y=[0], z=[0], mode="markers", hoverinfo="skip",
            marker=dict(size=0.1, color=[0], cmin=0, cmax=HEAT_MAX_U, opacity=0,
                        colorscale=[[i / (len(HEAT_SCALE) - 1), c] for i, c in enumerate(HEAT_SCALE)],
                        showscale=True, colorbar=dict(
                            title=dict(text="Heat lost", side="right"), thickness=12, len=0.6,
                            tickvals=[0.03, HEAT_MAX_U - 0.03], ticktext=["little", "a lot"]))))

    fig = go.Figure(traces)
    fig.update_layout(
        height=height, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)",
        scene=dict(aspectmode="data", dragmode="turntable",
                   xaxis=dict(visible=False), yaxis=dict(visible=False), zaxis=dict(visible=False),
                   camera=dict(eye=dict(x=1.25, y=-1.55, z=0.75), center=dict(x=0, y=0, z=-0.12))),
    )
    return fig, source


def _icon(component):
    """Marker before a 3D label. (Emoji don't render inside the 3D view, so a simple symbol is used.)"""
    return "▸"


def _box_facades(walls, glass, L, W, floors, h, wwr):
    """Four facades with ribbon windows, split into panes by mullions."""
    sides = [((0, 0), (L, 0)), ((L, 0), (L, W)), ((L, W), (0, W)), ((0, W), (0, 0))]
    mull = 1.2  # ft of frame between panes
    for (ax, ay), (bx, by) in sides:
        length = math.hypot(bx - ax, by - ay)
        n = max(1, round(length / 12))
        module = length / n
        pane = module - mull
        p = lambda t, z: (ax + (bx - ax) * t / length, ay + (by - ay) * t / length, z)  # noqa: E731
        band = min(wwr / 100 * h * module / pane, 0.88 * h)  # window height giving the right window %
        for f in range(floors):
            z0 = f * h
            sill = z0 + (h - band) * 0.45
            head = sill + band
            walls.poly([p(0, z0), p(length, z0), p(length, sill), p(0, sill)])
            walls.poly([p(0, head), p(length, head), p(length, z0 + h), p(0, z0 + h)])
            for k in range(n + 1):  # mullions
                s, e = max(0, k * module - mull / 2), min(length, k * module + mull / 2)
                walls.poly([p(s, sill), p(e, sill), p(e, head), p(s, head)])
            for k in range(n):  # glass panes
                s, e = k * module + mull / 2, (k + 1) * module - mull / 2
                glass.poly([p(s, sill), p(e, sill), p(e, head), p(s, head)])


def _rooftop(L, W, H, states, heat):
    """Machines on the roof. They change with Heating and Fresh-air upgrades."""
    traces, labels = [], []
    old, new = Mesh(), Mesh()
    cx, cy = L * 0.55, W * 0.5
    old.box(cx - 12, cy - 6, H, cx + 12, cy + 6, H + 8)  # air handler (always there)
    heating = states.get("Heating", {}).get("values", {})
    if "heat_pump" in heating:
        for dx in (-30, -18):
            for dy in (-9, 3):
                new.box(cx + dx, cy + dy, H, cx + dx + 9, cy + dy + 7, H + 5)
        labels.append(((cx - 24, cy - 6, H + 30), f"{_icon('Heating')} Heat pumps (gas boiler removed)", True))
    elif "boiler_eff" in heating:
        new.box(cx - 24, cy - 1, H, cx - 22.5, cy + 0.5, H + 7)  # slim condensing-boiler vent
        labels.append(((cx - 23, cy, H + 11),
                       f"{_icon('Heating')} New boiler {heating['boiler_eff']:.0f}% efficient", True))
    else:
        chim = Mesh()
        chim.box(cx - 25, cy - 2, H, cx - 21, cy + 2, H + 16)  # boiler chimney
        traces.append(chim.trace(CHIMNEY, "Boiler chimney (gas heating)"))
        old.box(cx + 16, cy - 8, H, cx + 30, cy + 8, H + 6)  # chiller
        labels.append(((cx - 23, cy, H + 20), f"{_icon('Heating')} Gas boiler", False))
    fresh = states.get("Fresh air", {}).get("values", {})
    if fresh:
        new.box(cx - 4, cy + 8, H, cx + 10, cy + 16, H + 6)
        what = []
        if "erv" in fresh:
            what.append(f"heat recovery {fresh['erv']:.0f}%")
        if "dcv" in fresh:
            what.append("CO₂ sensors")
        labels.append(((L * 0.97, W * 0.92, H + 6), f"{_icon('Fresh air')} Fresh air: " + " + ".join(what), True))
    traces.append(old.trace(EQUIP, "Rooftop air handler"))
    if not new.empty():
        traces.append(new.trace(UP_EQUIP if not heat else "#5d6478", "New equipment"))
    return traces, labels


def _trees(L, W, m):
    """A few simple trees around the building (decoration only)."""
    import numpy as np
    traces = []
    rng = np.random.default_rng(3)
    spots = [(-m * 0.5, W * 0.2), (-m * 0.55, W * 0.8), (L + m * 0.5, W * 0.3), (L + m * 0.5, W * 0.85),
             (L * 0.25, -m * 0.6), (L * 0.75, -m * 0.6), (L * 0.5, W + m * 0.6)]
    phi, theta = np.meshgrid(np.linspace(0, np.pi, 7), np.linspace(0, 2 * np.pi, 10))
    for x, y in spots:
        r = 8 + rng.uniform(-1.5, 2)
        trunk = Mesh()
        trunk.box(x - 0.8, y - 0.8, 0, x + 0.8, y + 0.8, 8)
        traces.append(trunk.trace(TRUNK, "Tree"))
        traces.append(go.Mesh3d(
            x=(x + r * np.sin(phi) * np.cos(theta)).ravel(), y=(y + r * np.sin(phi) * np.sin(theta)).ravel(),
            z=(8 + r + r * 0.9 * np.cos(phi)).ravel(), alphahull=0, color=TREE, opacity=1, flatshading=True,
            hoverinfo="skip", lighting=dict(ambient=0.6, diffuse=0.7)))
    return traces


# --------------------------------------------------------------------------------
# Where the heat escapes (for a simple before/after bar chart)
# --------------------------------------------------------------------------------
def heat_loss_breakdown(inputs, states=None, tool=None):
    """
    How much heat escapes through each part in winter (steady-state U x Area, plus air),
    before and after the selected upgrades. Returns list of (part, before, after) in Btu/h per F.
    """
    from src.quick_calc import geometry
    states = states or {}
    val = lambda comp, key: states.get(comp, {}).get("values", {}).get(key)  # noqa: E731
    g = geometry(inputs, tool)
    v = lambda k, d: _safe(inputs, k, d, tool)  # noqa: E731
    volume = v("gross_floor_area", 1e5) * v("floor_to_floor_ft", 13)
    occ = v("occupied_hours_week", 60) / 168
    oa = 1.08 * v("oa_cfm_per_sf", 0.15) * v("gross_floor_area", 1e5) * occ
    fresh = states.get("Fresh air", {}).get("values", {})
    oa_after = oa * (1 - (fresh.get("erv") or 0) / 100) * (1 - (fresh.get("dcv") or 0) / 100)
    rows = [
        ("Walls", g["opaque_wall_sf"] / v("wall_r", 11), g["opaque_wall_sf"] / (val("Walls", "wall_r") or v("wall_r", 11))),
        ("Roof", g["roof_sf"] / v("roof_r", 15), g["roof_sf"] / (val("Roof", "roof_r") or v("roof_r", 15))),
        ("Windows", g["window_sf"] * v("window_u", 0.55), g["window_sf"] * (val("Windows", "window_u") or v("window_u", 0.55))),
        ("Air leaks", 0.018 * volume * v("infiltration_ach", 0.4), 0.018 * volume * v("infiltration_ach", 0.4)),
        ("Fresh air", oa, oa_after),
    ]
    return rows
