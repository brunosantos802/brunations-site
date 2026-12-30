#!/usr/bin/env python3
"""Composite Gerber layers into a realistic board-surface texture (one side).
usage: gerber_texture.py GERBER_DIR SIDE(top|bottom) OUT.png [--ppm 20] [--mask green]"""
import argparse, glob, io, os, re, warnings
import numpy as np, resvg_py
from PIL import Image, ImageDraw, ImageFilter
from gerbonara import GerberFile, ExcellonFile
from gerbonara.utils import MM

warnings.filterwarnings("ignore")
ap = argparse.ArgumentParser()
ap.add_argument("dir"); ap.add_argument("side", choices=["top", "bottom"]); ap.add_argument("out")
ap.add_argument("--ppm", type=float, default=20)          # pixels per mm
ap.add_argument("--mask", default="green")
ap.add_argument("--base", default="PCB_VACU_10")
a = ap.parse_args()

MASKS = {  # (mask over substrate, mask over copper)
    "green": ((22, 92, 38), (40, 130, 52)),
    "black": ((18, 18, 20), (38, 38, 42)),
    "blue":  ((24, 52, 140), (44, 84, 186)),
    "red":   ((140, 22, 24), (186, 44, 40)),
}
mask_sub, mask_cu = [np.array(c, float) for c in MASKS[a.mask]]
SUBSTRATE = np.array((150, 130, 80), float)   # bare FR4
GOLD = np.array((214, 176, 92), float)        # ENIG pads
SILK = np.array((240, 240, 236), float)
HOLE = np.array((24, 24, 24), float)

p = lambda ext: os.path.join(a.dir, f"{a.base}.{ext}")
ext = {"top": ("GTL", "GTS", "GTO"), "bottom": ("GBL", "GBS", "GBO")}[a.side]
outline = GerberFile.open(p("GM1"))
(bx0, by0), (bx1, by1) = outline.bounding_box(MM)
# board edge lines are drawn with a width; the board itself is 0..150 x 0..120 here
lw = 0.254
X0, Y0, X1, Y1 = bx0 + lw / 2, by0 + lw / 2, bx1 - lw / 2, by1 - lw / 2
W, H = round((X1 - X0) * a.ppm), round((Y1 - Y0) * a.ppm)
print(f"board {X1-X0:.2f} x {Y1-Y0:.2f} mm -> {W} x {H} px")

def raster(layer):
    svg = str(layer.to_svg(force_bounds=((X0, Y0), (X1, Y1)), fg="white", bg="black", arg_unit=MM))
    svg = re.sub(r'width="[^"]*mm" height="[^"]*mm"', f'width="{W}" height="{H}"', svg, count=1)
    png = resvg_py.svg_to_bytes(svg_string=svg)
    return np.asarray(Image.open(io.BytesIO(bytes(png))).convert("L"), float) / 255

cu = raster(GerberFile.open(p(ext[0])))
opening = raster(GerberFile.open(p(ext[1])))
silk = raster(GerberFile.open(p(ext[2])))
edge = raster(outline)
holes = np.zeros_like(cu)
for f in glob.glob(os.path.join(a.dir, "NC Drill", "*.TXT")):
    holes = np.maximum(holes, raster(ExcellonFile.open(f)))
if a.side == "bottom":  # seen from below: mirror left-right
    cu, opening, silk, edge, holes = (np.fliplr(x) for x in (cu, opening, silk, edge, holes))

# inside of the board = not reachable from the image border without crossing the edge lines
em = Image.fromarray(((edge > 0.3) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
fill = Image.new("L", (W + 2, H + 2), 0); fill.paste(em, (1, 1))
ImageDraw.floodfill(fill, (0, 0), 128)
inside = (np.asarray(fill)[1:-1, 1:-1] != 128).astype(float)
inside = np.asarray(Image.fromarray((inside * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6)), float) / 255

c = cu[..., None]; o = opening[..., None]; s = silk[..., None]; h = holes[..., None]
masked = mask_sub * (1 - c) + mask_cu * c                     # under solder mask
bare = SUBSTRATE * (1 - c) + GOLD * c                         # in mask openings
img = masked * (1 - o) + bare * o
img = img * (1 - s * (1 - o)) + SILK * (s * (1 - o))          # silkscreen is clipped by openings
img = img * (1 - h) + HOLE * h
rgba = np.dstack([img, inside * 255]).clip(0, 255).astype(np.uint8)
Image.fromarray(rgba, "RGBA").save(a.out)
print("saved", a.out)
