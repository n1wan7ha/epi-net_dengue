"""Draw the icon: Sri Lanka cut into the three bars of an E, with a drop of water.

One drawing makes the site's SVG files and the public Android app's drawables.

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

# A drop of standing water on the lowest bar, and its ripples across the sun.
DROP = "M262 346C286 379 302 397 302 418A40 40 0 0 1 222 418C222 397 238 379 262 346Z"
SHINE = "M240 420A22 22 0 0 0 256 441"
CREAM = "#fff6dc"
RIPPLES = ((190, 0.34), (285, 0.27), (385, 0.2))
SUN = ((150, 90, 520), ((0, "#ffe07a"), (0.45, "#ffc02e"), (1, "#f39a12")))
LEAF = ((130, 40, 380, 320), ((0, "#2f7d5c"), (1, "#10302a")))
RED = ((150, 340, 330, 470), ((0, "#f0563a"), (1, "#b8260f")))
SHADOW = ("#8a4a00", 0.28)


def ring(r):
    return f"M{262 - r} 404a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 {-2 * r} 0"


def stops(gradient):
    return "".join(f'<stop offset="{at}" stop-color="{c}"/>' for at, c in gradient[1])


def svg(scale, corner=0):
    (cx, cy, r), _ = SUN
    line = 'x1="{}" y1="{}" x2="{}" y2="{}"'
    ripples = "".join(
        f'\n    <path d="{ring(r)}" stroke-opacity="{a}"/>' for r, a in RIPPLES
    )
    shadow = "".join(f'<path d="{p}"/>' for p in bars)
    body = "".join(
        f'\n    <path d="{p}" fill="url(#{f})"/>' for p, f in zip(bars, ("leaf", "leaf", "red"))
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <radialGradient id="sun" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{r}">{stops(SUN)}</radialGradient>
    <linearGradient id="leaf" gradientUnits="userSpaceOnUse" {line.format(*LEAF[0])}>{stops(LEAF)}</linearGradient>
    <linearGradient id="red" gradientUnits="userSpaceOnUse" {line.format(*RED[0])}>{stops(RED)}</linearGradient>
    <clipPath id="tile"><rect width="512" height="512" rx="{corner}"/></clipPath>
  </defs>
  <g clip-path="url(#tile)"><rect width="512" height="512" fill="url(#sun)"/>
  <g transform="translate(256 256) scale({scale}) translate(-262 -254)">
    <g fill="none" stroke="#fff" stroke-width="34">{ripples}
    </g>
    <g transform="translate(9 12)" fill="{SHADOW[0]}" fill-opacity="{SHADOW[1]}">{shadow}</g>{body}
    <path d="{DROP}" fill="{CREAM}"/>
    <path d="{SHINE}" fill="none" stroke="#f0a08c" stroke-width="7" stroke-linecap="round"/>
  </g></g>
</svg>
"""


def save(file, text):
    file.write_text(text, encoding="utf-8", newline="\n")


save(HERE.parent / "src/app/icon.svg", svg(0.94, 116))  # rounded, for browser tabs
save(HERE / "icon.svg", svg(0.78))  # full square, for phones that cut their own shape

# --- The public Android app. An adaptive icon shows only the middle 72 of 108 dp.
RES = HERE.parents[1] / "android/dengue/src/main/res/drawable"
NOTE = "<!-- Drawn by web/brand/icon.py: change it there. -->"


def fill(kind, gradient):
    at, colours = gradient
    names = ("centerX", "centerY", "gradientRadius") if kind == "radial" else (
        "startX", "startY", "endX", "endY")
    where = " ".join(f'android:{n}="{v}"' for n, v in zip(names, at))
    items = "".join(
        f'<item android:offset="{o}" android:color="#FF{c[1:].upper()}" />' for o, c in colours
    )
    return (
        f'<aapt:attr name="android:fillColor"><gradient android:type="{kind}" {where}>'
        f"{items}</gradient></aapt:attr>"
    )


def plain(d, colour, more=""):
    return f'        <path android:pathData="{d}" android:fillColor="{colour}"{more} />\n'


def vector(name, dp, scale, inside, behind=""):
    save(
        RES / f"{name}.xml",
        f"""{NOTE}
<vector xmlns:android="http://schemas.android.com/apk/res/android" xmlns:aapt="http://schemas.android.com/aapt" android:width="{dp}dp" android:height="{dp}dp" android:viewportWidth="512" android:viewportHeight="512">
{behind}    <group android:pivotX="262" android:pivotY="254" android:scaleX="{scale}" android:scaleY="{scale}" android:translateX="-6" android:translateY="2">
{inside}    </group>
</vector>
""",
    )


ripples = "".join(
    f'        <path android:pathData="{ring(r)}" android:strokeColor="#FFFFFF" '
    f'android:strokeAlpha="{a}" android:strokeWidth="34" />\n'
    for r, a in RIPPLES
)
tile = f'    <path android:pathData="M0 0H512V512H0Z">{fill("radial", SUN)}</path>\n'
island = (
    '        <group android:translateX="9" android:translateY="12">\n'
    + "".join(plain(p, SHADOW[0], f' android:fillAlpha="{SHADOW[1]}"') for p in bars)
    + "        </group>\n"
    + "".join(
        f'        <path android:pathData="{p}">{fill("linear", f)}</path>\n'
        for p, f in zip(bars, (LEAF, LEAF, RED))
    )
    + plain(DROP, CREAM)
    + f'        <path android:pathData="{SHINE}" android:strokeColor="#F0A08C" '
    'android:strokeWidth="7" android:strokeLineCap="round" />\n'
)


def one_colour(colour):
    """For themed icons and the status bar: the drop is a hole."""
    hole = plain(bars[2] + DROP, colour, ' android:fillType="evenOdd"')
    return plain(bars[0], colour) + plain(bars[1], colour) + hole


vector("ic_launcher_background", 108, 0.58, ripples, tile)
vector("ic_launcher_foreground", 108, 0.58, island)
vector("ic_launcher_mono", 108, 0.58, one_colour("#000000"))
vector("ic_logo", 48, 0.94, ripples + island, tile)
vector("ic_note", 24, 1.1, one_colour("#FFFFFF"))

# --- The PHI demo app: the same island on teal, with a tick for a finished inspection, so that
# the two apps cannot be mixed up on one phone.
RES = HERE.parents[1] / "android/app/src/main/res/drawable"
TEAL = ((150, 90, 520), ((0, "#2b7f79"), (0.5, "#175753"), (1, "#0a2f2e")))
PAPER = ((130, 40, 380, 320), ((0, "#ffffff"), (1, "#d3e9e4")))
AMBER = ((150, 340, 330, 470), ((0, "#ffcf55"), (1, "#f0a01a")))
TICK = "M206 392L244 428L318 352"
teal = f'    <path android:pathData="M0 0H512V512H0Z">{fill("radial", TEAL)}</path>\n'


def tick(colour, width=30):
    return (
        f'        <path android:pathData="{TICK}" android:strokeColor="{colour}" android:strokeWidth="{width}" '
        'android:strokeLineCap="round" android:strokeLineJoin="round" />\n'
    )


phi = (
    '        <group android:translateX="9" android:translateY="12">\n'
    + "".join(plain(p, "#021a19", ' android:fillAlpha="0.35"') for p in bars)
    + "        </group>\n"
    + "".join(
        f'        <path android:pathData="{p}">{fill("linear", f)}</path>\n'
        for p, f in zip(bars, (PAPER, PAPER, AMBER))
    )
    + tick("#0A2F2E")
)
vector("ic_launcher_background", 108, 0.58, ripples, teal)
vector("ic_launcher_foreground", 108, 0.58, phi)
# Themed icons have one colour, so the lowest bar becomes the tick alone.
vector("ic_launcher_mono", 108, 0.58, plain(bars[0], "#000000") + plain(bars[1], "#000000") + tick("#000000", 40))
vector("ic_logo", 48, 0.94, ripples + phi, teal)
