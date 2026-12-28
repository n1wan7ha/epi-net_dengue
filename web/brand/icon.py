"""Draw the icon: Sri Lanka cut into the three bars of an E.

Run from any folder: uv run --no-project --with shapely python web/brand/icon.py
"""

import json
import math
from pathlib import Path

from shapely import affinity
from shapely.geometry import Polygon, box, shape
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent

# The coast: join the districts, then drop small islands, lagoons and tiny bumps.
g = json.load(open(HERE.parent / "public/data/districts.geojson", encoding="utf-8"))
u = unary_union([shape(f["geometry"]).buffer(0) for f in g["features"]])
u = affinity.affine_transform(
    u, [math.cos(math.radians(7.8)) * 108 * 1.12, 0, 0, -108, 0, 0]
)
u = u.buffer(9)
u = max(getattr(u, "geoms", [u]), key=lambda p: p.area)
u = Polygon(u.exterior)
u = u.buffer(12).buffer(-34).buffer(20)
u = max(getattr(u, "geoms", [u]), key=lambda p: p.area)
b = u.bounds
k = 428 / (b[3] - b[1])
u = affinity.scale(u, k, k, origin=(0, 0))
b = u.bounds
isl = affinity.translate(u, 256 - (b[0] + b[2]) / 2 + 4, 256 - (b[1] + b[3]) / 2)
P = list(isl.simplify(7).exterior.coords)[:-1]
for _ in range(5):
    P = [
        q
        for a, b in zip(P, P[1:] + P[:1])
        for q in (
            (0.8 * a[0] + 0.2 * b[0], 0.8 * a[1] + 0.2 * b[1]),
            (0.2 * a[0] + 0.8 * b[0], 0.2 * a[1] + 0.8 * b[1]),
        )
    ]
isl = Polygon(P).buffer(0)
b = isl.bounds
isl = affinity.scale(isl, 1.06, 432 / (b[3] - b[1]))
# The three bars of the E, with a gap of 26 between them.
G = 26
cuts = [(0, 168), (168 + G, 314), (314 + G, 512)]


def rnd(s, r=11):
    return s.buffer(-r).buffer(r, quad_segs=12)


def path(s):
    c = list(s.simplify(0.35).exterior.coords)[:-1]
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in c) + "Z"


bars = [path(rnd(isl.intersection(box(0, a, 512, b)))) for a, b in cuts]
cols = ["#16302b", "#16302b", "#d63a24"]
body = "".join(f'\n  <path d="{p}" fill="{c}"/>' for p, c in zip(bars, cols))


def svg(bg, extra=""):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">\n  {bg}{extra}\n</svg>\n'


open(HERE.parent / "src/app/icon.svg", "w", newline="\n").write(
    svg('<rect width="512" height="512" rx="116" fill="#ffc02e"/>', body)
)
# maskable and Android: full square, drawing kept inside the safe circle
open(HERE / "icon.svg", "w", newline="\n").write(
    svg(
        '<rect width="512" height="512" fill="#ffc02e"/>',
        f'\n  <g transform="translate(256 256) scale(.78) translate(-256 -256)">{body}\n  </g>',
    )
)
