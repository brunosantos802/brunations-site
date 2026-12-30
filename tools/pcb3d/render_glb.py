#!/usr/bin/env python3
"""Software-render a (Draco, GPU-instanced) GLB to a transparent WebP poster.
usage: render_glb.py in.glb out.webp [--az DEG] [--el DEG] [--w 1568 --h 1176] [--ss 2]"""
import argparse, io, json, struct
import numpy as np, DracoPy
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("glb"); ap.add_argument("out")
ap.add_argument("--az", type=float, default=-35.0)   # camera azimuth around board normal
ap.add_argument("--el", type=float, default=48.0)    # elevation above board plane
ap.add_argument("--fov", type=float, default=28.0)
ap.add_argument("--w", type=int, default=1568); ap.add_argument("--h", type=int, default=1176)
ap.add_argument("--ss", type=int, default=2); ap.add_argument("--margin", type=float, default=0.06)
a = ap.parse_args()

b = open(a.glb, "rb").read()
jl = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + jl])
bin_off = 20 + jl + 8
BIN = b[bin_off:bin_off + struct.unpack("<I", b[20 + jl:24 + jl])[0]]
CT = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8, 5122: np.int16, 5120: np.int8}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

def bview(i):
    v = J["bufferViews"][i]; o = v.get("byteOffset", 0); return BIN[o:o + v["byteLength"]]

def accessor(i):
    acc = J["accessors"][i]; dt = CT[acc["componentType"]]; n = NC[acc["type"]]
    v = J["bufferViews"][acc["bufferView"]]
    stride = v.get("byteStride") or np.dtype(dt).itemsize * n
    raw = bview(acc["bufferView"])[acc.get("byteOffset", 0):]
    arr = np.ndarray((acc["count"], n), dt, raw, strides=(stride, np.dtype(dt).itemsize)).astype(np.float64)
    if acc.get("normalized"):
        arr /= {np.int8: 127, np.uint8: 255, np.int16: 32767, np.uint16: 65535}[dt]
    return arr

def quat_mat(q):
    x, y, z, w = q[..., 0], q[..., 1], q[..., 2], q[..., 3]
    m = np.zeros(q.shape[:-1] + (4, 4)); m[..., 3, 3] = 1
    m[..., 0, 0] = 1 - 2*(y*y + z*z); m[..., 0, 1] = 2*(x*y - z*w); m[..., 0, 2] = 2*(x*z + y*w)
    m[..., 1, 0] = 2*(x*y + z*w); m[..., 1, 1] = 1 - 2*(x*x + z*z); m[..., 1, 2] = 2*(y*z - x*w)
    m[..., 2, 0] = 2*(x*z - y*w); m[..., 2, 1] = 2*(y*z + x*w); m[..., 2, 2] = 1 - 2*(x*x + y*y)
    return m

def trs(t=None, r=None, s=None, n=None):
    shape = (n,) if n else ()
    M = np.broadcast_to(np.eye(4), shape + (4, 4)).copy()
    if s is not None: M = M @ (np.eye(4) * np.append(s, 1) if n is None else np.einsum("ij,ni->nij", np.eye(4), np.c_[s, np.ones(n)]))
    if r is not None: M = quat_mat(np.asarray(r)) @ M
    if t is not None: M[..., :3, 3] += t
    return M

def node_local(nd):
    if "matrix" in nd: return np.array(nd["matrix"]).reshape(4, 4).T
    return trs(nd.get("translation"), nd.get("rotation"), nd.get("scale"))

# palette texture
IMGS = [np.asarray(Image.open(io.BytesIO(bview(im["bufferView"]))).convert("RGBA")).astype(np.float32) / 255
        for im in J.get("images", [])]
TEXIMG = [t["source"] for t in J.get("textures", [])]
BIG = []                                     # large textures: sampled per pixel

def mat_color(mi, uv):
    m = J["materials"][mi] if mi is not None else {}
    pbr = m.get("pbrMetallicRoughness", {})
    f = np.array(pbr.get("baseColorFactor", [1, 1, 1, 1]))
    tid = -1
    if "baseColorTexture" in pbr and uv is not None:
        tex = IMGS[TEXIMG[pbr["baseColorTexture"]["index"]]]
        if tex.shape[1] > 64:
            tid = TEXIMG[pbr["baseColorTexture"]["index"]]
        h, w = tex.shape[:2]
        px = np.clip((np.mod(uv[:, 0], 1) * w).astype(int), 0, w - 1)
        py = np.clip((np.mod(uv[:, 1], 1) * h).astype(int), 0, h - 1)
        c = tex[py, px] * f
    else:
        c = np.broadcast_to(f, (len(uv) if uv is not None else 1, 4))
    metal = pbr.get("metallicFactor", 1.0)
    blend = m.get("alphaMode") == "BLEND"
    return c, metal, blend, tid

mesh_cache = {}
def mesh_tris(mi):
    if mi in mesh_cache: return mesh_cache[mi]
    out = []
    for p in J["meshes"][mi]["primitives"]:
        ext = p.get("extensions", {}).get("KHR_draco_mesh_compression")
        if ext:
            d = DracoPy.decode(bview(ext["bufferView"]))
            pos = np.asarray(d.points, np.float64).reshape(-1, 3)
            fac = np.asarray(d.faces, np.int64).reshape(-1, 3)
            uv = np.asarray(d.tex_coord, np.float64).reshape(-1, 2) if getattr(d, "tex_coord", None) is not None and len(d.tex_coord) else None
        else:
            pos = accessor(p["attributes"]["POSITION"])
            fac = accessor(p["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in p else np.arange(len(pos)).reshape(-1, 3)
            uv = accessor(p["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in p["attributes"] else None
        col, metal, blend, tid = mat_color(p.get("material"), uv)
        fcol = col[fac].mean(1) if len(col) == len(pos) else np.broadcast_to(col[0], (len(fac), 4))
        fuv = uv[fac] if uv is not None else np.zeros((len(fac), 3, 2))
        out.append((pos[fac], fcol, metal, blend, fuv, tid))
    mesh_cache[mi] = out
    return out

# collect world-space triangles
T, C, MET, BL, FUV, TID = [], [], [], [], [], []
def walk(ni, parent):
    nd = J["nodes"][ni]; M = parent @ node_local(nd)
    if "mesh" in nd:
        inst = nd.get("extensions", {}).get("EXT_mesh_gpu_instancing")
        if inst:
            at = inst["attributes"]; n = J["accessors"][next(iter(at.values()))]["count"]
            IM = trs(accessor(at["TRANSLATION"]) if "TRANSLATION" in at else None,
                     accessor(at["ROTATION"]) if "ROTATION" in at else None,
                     accessor(at["SCALE"]) if "SCALE" in at else None, n=n)
            Ms = M @ IM
        else:
            Ms = M[None]
        for tri, fcol, metal, blend, fuv, tid in mesh_tris(nd["mesh"]):
            h = np.concatenate([tri, np.ones(tri.shape[:2] + (1,))], -1)        # F,3,4
            w = np.einsum("nij,fvj->nfvi", Ms, h)[..., :3].reshape(-1, 3, 3)
            T.append(w); C.append(np.tile(fcol, (len(Ms), 1)))
            MET.append(np.full(len(w), metal)); BL.append(np.full(len(w), blend))
            FUV.append(np.tile(fuv, (len(Ms), 1, 1))); TID.append(np.full(len(w), tid))
    for c in nd.get("children", []): walk(c, M)
for ni in J["scenes"][J.get("scene", 0)]["nodes"]: walk(ni, np.eye(4))
T = np.concatenate(T); C = np.concatenate(C); MET = np.concatenate(MET); BL = np.concatenate(BL)
FUV = np.concatenate(FUV); TID = np.concatenate(TID)
print(f"{len(T)} triangles")

# camera: board lies in XY with Z up (KiCad export)
lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0); ctr = (lo + hi) / 2
az, el = np.radians(a.az), np.radians(a.el)
fwd = -np.array([np.cos(el) * np.sin(az), -np.cos(el) * np.cos(az), np.sin(el)])  # camera looks along fwd
up0 = np.array([0, 0, 1.0]); right = np.cross(fwd, up0); right /= np.linalg.norm(right); up = np.cross(right, fwd)
W, H = a.w * a.ss, a.h * a.ss
fy = 1 / np.tan(np.radians(a.fov) / 2); fx = fy * H / W
# distance: fit the bbox corners into the frame
corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - ctr
def proj_extent(dist):
    rel = corners - (-fwd * dist)
    z = rel @ fwd; return max(np.abs(rel @ right * fx / z).max(), np.abs(rel @ up * fy / z).max())
dist = np.linalg.norm(hi - lo)
for _ in range(60): dist *= proj_extent(dist) / (1 - a.margin)
eye = ctr - fwd * dist

rel = T - eye
cz = rel @ fwd; cx = rel @ right; cy = rel @ up
sx = (cx * fx / cz * 0.5 + 0.5) * W; sy = (0.5 - cy * fy / cz * 0.5) * H

# shading (flat, two lights + ambient, spec for metals)
n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); ln = np.linalg.norm(n, axis=1); n /= np.where(ln > 0, ln, 1)[:, None]
view = -(T.mean(1) - eye); view /= np.linalg.norm(view, axis=1)[:, None]
n *= np.sign((n * view).sum(1))[:, None]                     # double-sided
L1 = np.array([-0.4, 0.5, 0.9]); L1 /= np.linalg.norm(L1)
L2 = np.array([0.6, -0.3, 0.5]); L2 /= np.linalg.norm(L2)
d1 = np.clip(n @ L1, 0, 1); d2 = np.clip(n @ L2, 0, 1)
hv = (L1 + view); hv /= np.linalg.norm(hv, axis=1)[:, None]
spec = np.clip((n * hv).sum(1), 0, 1) ** 40
base = C[:, :3]
shade = base * (0.28 + 0.62 * d1 + 0.22 * d2)[:, None] + (spec * (0.15 + 0.6 * MET))[:, None] * (0.4 + 0.6 * base)
rgb = np.clip(shade, 0, 1); alpha = C[:, 3]
LF = (0.28 + 0.62 * d1 + 0.22 * d2); SPEC = spec * 0.15

# rasterise: fragments for all triangles, vectorised by bbox size buckets
def fragments(idx):
    PX, D, F, BW = [], [], [], []
    x0 = np.floor(sx[idx].min(1)).astype(int); x1 = np.ceil(sx[idx].max(1)).astype(int)
    y0 = np.floor(sy[idx].min(1)).astype(int); y1 = np.ceil(sy[idx].max(1)).astype(int)
    bw = x1 - x0 + 1; bh = y1 - y0 + 1; size = np.maximum(bw, bh)
    ok = (cz[idx].min(1) > 0) & (x1 >= 0) & (y1 >= 0) & (x0 < W) & (y0 < H)
    # clip bboxes to the screen, then split anything bigger than MAXS into MAXS x MAXS tiles
    x0 = np.clip(x0, 0, W - 1); x1 = np.clip(x1, 0, W - 1); y0 = np.clip(y0, 0, H - 1); y1 = np.clip(y1, 0, H - 1)
    size = np.maximum(x1 - x0 + 1, y1 - y0 + 1)
    MAXS = 256
    tk, tx, ty, ts = [], [], [], []                 # tile: index into idx, origin, bucket size
    small = np.nonzero(ok & (size <= MAXS))[0]
    tk.append(small); tx.append(x0[small]); ty.append(y0[small])
    ts.append(2 ** np.ceil(np.log2(np.maximum(size[small], 2))).astype(int))
    for k in np.nonzero(ok & (size > MAXS))[0]:
        ox, oy = np.meshgrid(np.arange(x0[k], x1[k] + 1, MAXS), np.arange(y0[k], y1[k] + 1, MAXS))
        tk.append(np.full(ox.size, k)); tx.append(ox.ravel()); ty.append(oy.ravel()); ts.append(np.full(ox.size, MAXS))
    tk, tx, ty, ts = map(np.concatenate, (tk, tx, ty, ts))
    for S in np.unique(ts):
        bsel = np.nonzero(ts == S)[0]
        for part in np.array_split(bsel, max(1, len(bsel) * S * S // 3_000_000 + 1)):
            k = tk[part]; chunk = idx[k]
            gx, gy = np.meshgrid(np.arange(S), np.arange(S)); gx = gx.ravel(); gy = gy.ravel()
            X = tx[part][:, None] + gx; Y = ty[part][:, None] + gy
            px = X + 0.5; py = Y + 0.5
            ax, ay = sx[chunk, 0][:, None], sy[chunk, 0][:, None]
            bx, by = sx[chunk, 1][:, None], sy[chunk, 1][:, None]
            qx, qy = sx[chunk, 2][:, None], sy[chunk, 2][:, None]
            den = (by - qy) * (ax - qx) + (qx - bx) * (ay - qy)
            den = np.where(np.abs(den) < 1e-12, np.nan, den)
            w0 = ((by - qy) * (px - qx) + (qx - bx) * (py - qy)) / den
            w1 = ((qy - ay) * (px - qx) + (ax - qx) * (py - qy)) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0) & (X >= 0) & (X < W) & (Y >= 0) & (Y < H)
            # perspective-correct depth: interpolate 1/z
            iz = w0 / cz[chunk, 0][:, None] + w1 / cz[chunk, 1][:, None] + w2 / cz[chunk, 2][:, None]
            r, c = np.nonzero(inside)
            PX.append(Y[r, c] * W + X[r, c]); D.append(1 / iz[r, c]); F.append(chunk[r])
            zz = 1 / iz[r, c]
            BW.append(np.stack([w0[r, c] / cz[chunk[r], 0] * zz, w1[r, c] / cz[chunk[r], 1] * zz,
                                w2[r, c] / cz[chunk[r], 2] * zz], 1).astype(np.float32))
    if not PX: return np.array([], int), np.array([]), np.array([], int), np.zeros((0, 3), np.float32)
    return np.concatenate(PX), np.concatenate(D), np.concatenate(F), np.concatenate(BW)

order = np.arange(len(T))
op = order[~BL]; tr = order[BL]
px, d, f, bw = fragments(op)
img = np.zeros((W * H, 4)); zbuf = np.full(W * H, np.inf)
s = np.lexsort((d, px)); px, d, f, bw = px[s], d[s], f[s], bw[s]
first = np.r_[True, px[1:] != px[:-1]]
img[px[first], :3] = rgb[f[first]]; img[px[first], 3] = 1; zbuf[px[first]] = d[first]
pf, ff, bf = px[first], f[first], bw[first]
for tid in np.unique(TID[ff]):
    if tid < 0: continue
    m = TID[ff] == tid; tex = IMGS[tid]; th, tw = tex.shape[:2]
    uv = (bf[m][:, :, None] * FUV[ff[m]]).sum(1)
    u = np.clip(uv[:, 0] * tw - 0.5, 0, tw - 1.001); v = np.clip(uv[:, 1] * th - 0.5, 0, th - 1.001)
    u0 = u.astype(int); v0 = v.astype(int); du = (u - u0)[:, None]; dv = (v - v0)[:, None]
    col = (tex[v0, u0, :3] * (1 - du) * (1 - dv) + tex[v0, u0 + 1, :3] * du * (1 - dv)
           + tex[v0 + 1, u0, :3] * (1 - du) * dv + tex[v0 + 1, u0 + 1, :3] * du * dv)
    img[pf[m], :3] = np.clip(col * LF[ff[m]][:, None] + SPEC[ff[m]][:, None], 0, 1)
del bw, bf
print(f"opaque: {len(px)} fragments")
if len(tr):
    px, d, f, _ = fragments(tr)
    keep = d < zbuf[px] - 1e-7; px, d, f = px[keep], d[keep], f[keep]
    s = np.lexsort((-d, px)); px, d, f = px[s], d[s], f[s]         # back to front per pixel
    for lyr in range(8):                                            # composite up to 8 layers
        first = np.r_[True, px[1:] != px[:-1]] if len(px) else np.array([], bool)
        if not first.any(): break
        p, ff = px[first], f[first]; al = alpha[ff][:, None]
        img[p, :3] = rgb[ff] * al + img[p, :3] * (1 - al)
        img[p, 3] = al[:, 0] + img[p, 3] * (1 - al[:, 0])
        px, d, f = px[~first], d[~first], f[~first]
    print("transparent layer done")

out = (img.reshape(H, W, 4) * 255).clip(0, 255).astype(np.uint8)
im = Image.fromarray(out, "RGBA")
if a.ss > 1: im = im.resize((a.w, a.h), Image.LANCZOS)
im.save(a.out, "WEBP", quality=88, method=6)
im.save(a.out.rsplit(".", 1)[0] + "-preview.png")
print("saved", a.out)
