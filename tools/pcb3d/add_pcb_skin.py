#!/usr/bin/env python3
"""Add Gerber-textured top/bottom surfaces to a PCB GLB.
usage: add_pcb_skin.py in.glb top.png bottom.png out.glb [--w 150 --h 120] [--ztop 0] [--zbot -0.0016065]
       [--tex 2400] [--q 85] [--cell 0.25]
Board coordinates: x 0..w mm, y 0..h mm, glTF units metres, Z up (as KiCad/Altium STEP -> GLB)."""
import argparse, io, json, struct
import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("glb"); ap.add_argument("top"); ap.add_argument("bottom"); ap.add_argument("out")
ap.add_argument("--w", type=float, default=150); ap.add_argument("--h", type=float, default=120)
ap.add_argument("--ztop", type=float, default=0.0); ap.add_argument("--zbot", type=float, default=-0.0016065)
ap.add_argument("--eps", type=float, default=0.00004)       # 0.04 mm above the board surface
ap.add_argument("--tex", type=int, default=2400)            # texture width in px
ap.add_argument("--q", type=int, default=85)
ap.add_argument("--cell", type=float, default=0.25)          # outline resolution in mm
a = ap.parse_args()

b = open(a.glb, "rb").read()
jl = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + jl])
bl = struct.unpack("<I", b[20 + jl:24 + jl])[0]; BIN = bytearray(b[28 + jl:28 + jl + bl])

def pad4(x, fill=b"\0"):
    return x + fill * (-len(x) % 4)

def add_view(data, target=None):
    global BIN
    BIN = bytearray(pad4(bytes(BIN)))
    v = {"buffer": 0, "byteOffset": len(BIN), "byteLength": len(data)}
    if target: v["target"] = target
    BIN += data; J["bufferViews"].append(v); return len(J["bufferViews"]) - 1

def add_acc(arr, typ, ctype, target):
    view = add_view(arr.tobytes(), target)
    acc = {"bufferView": view, "componentType": ctype, "count": len(arr), "type": typ}
    if typ == "VEC3": acc["min"] = arr.min(0).tolist(); acc["max"] = arr.max(0).tolist()
    J["accessors"].append(acc); return len(J["accessors"]) - 1

J.setdefault("samplers", []).append({"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071})
sampler = len(J["samplers"]) - 1

def side(png, z, bottom):
    im = Image.open(png).convert("RGBA")
    alpha = np.asarray(im.getchannel("A"), float) / 255
    # texture: JPEG, outside-the-board pixels don't matter (geometry follows the outline)
    th = round(a.tex * im.height / im.width)
    jpg = io.BytesIO(); im.convert("RGB").resize((a.tex, th), Image.LANCZOS).save(jpg, "JPEG", quality=a.q, optimize=True, progressive=False)
    J.setdefault("images", []).append({"bufferView": add_view(jpg.getvalue()), "mimeType": "image/jpeg"})
    J.setdefault("textures", []).append({"source": len(J["images"]) - 1, "sampler": sampler})
    J["materials"].append({"name": "pcb-" + ("bottom" if bottom else "top"),
                           "pbrMetallicRoughness": {"baseColorTexture": {"index": len(J["textures"]) - 1},
                                                    "metallicFactor": 0.0, "roughnessFactor": 0.55}})
    mat = len(J["materials"]) - 1
    # geometry: per row of cells, merge runs of cells fully inside the outline into rectangles
    nx, ny = round(a.w / a.cell), round(a.h / a.cell)
    H, W = alpha.shape
    ys = (np.arange(ny + 1) * H / ny).astype(int); xs = (np.arange(nx + 1) * W / nx).astype(int)
    cells = np.minimum.reduceat(np.minimum.reduceat(alpha, ys[:-1], 0), xs[:-1], 1) > 0.5   # row 0 = image top
    P, UV, I = [], [], []
    for r in range(ny):
        row = np.r_[False, cells[r], False].astype(int); d = np.diff(row)
        for c0, c1 in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
            u0, u1 = c0 / nx, c1 / nx; v0, v1 = r / ny, (r + 1) / ny        # image space
            # image -> board: top image x = board x; bottom image is mirrored (seen from below)
            X0, X1 = ((1 - u1) * a.w, (1 - u0) * a.w) if bottom else (u0 * a.w, u1 * a.w)
            Ytop, Ybot = (1 - v0) * a.h, (1 - v1) * a.h
            k = len(P)
            quad = [(X0, Ybot), (X1, Ybot), (X1, Ytop), (X0, Ytop)]
            for (x, y) in quad:
                P.append((x / 1000, y / 1000, z))
                u = (1 - x / a.w) if bottom else x / a.w
                UV.append((u, 1 - y / a.h))
            I += [k, k + 1, k + 2, k, k + 2, k + 3] if not bottom else [k, k + 2, k + 1, k, k + 3, k + 2]
    P = np.array(P, np.float32); UV = np.array(UV, np.float32); I = np.array(I, np.uint32)
    N = np.tile(np.array([0, 0, -1 if bottom else 1], np.float32), (len(P), 1))
    prim = {"attributes": {"POSITION": add_acc(P, "VEC3", 5126, 34962), "NORMAL": add_acc(N, "VEC3", 5126, 34962),
                           "TEXCOORD_0": add_acc(UV, "VEC2", 5126, 34962)},
            "indices": add_acc(I, "SCALAR", 5125, 34963), "material": mat, "mode": 4}
    J["meshes"].append({"name": "pcb-" + ("bottom" if bottom else "top"), "primitives": [prim]})
    J["nodes"].append({"name": "pcb-" + ("bottom" if bottom else "top"), "mesh": len(J["meshes"]) - 1})
    J["scenes"][J.get("scene", 0)]["nodes"].append(len(J["nodes"]) - 1)
    print(f"{'bottom' if bottom else 'top'}: {len(I)//3} triangles, texture {a.tex}x{th} jpeg {len(jpg.getvalue())//1024} KB")

side(a.top, a.ztop + a.eps, False)
side(a.bottom, a.zbot - a.eps, True)

BIN = pad4(bytes(BIN)); J["buffers"][0]["byteLength"] = len(BIN)
js = pad4(json.dumps(J, separators=(",", ":")).encode(), b" ")
out = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + 8 + len(BIN)) + struct.pack("<I", len(js)) + b"JSON" + js \
      + struct.pack("<I", len(BIN)) + b"BIN\0" + BIN
open(a.out, "wb").write(out)
print("saved", a.out, len(out) // 1024, "KB")
