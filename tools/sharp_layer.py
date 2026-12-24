"""The layer a surface sits in, and the next layer toward the roll's core, found from brightness alone in a deep stack
of a sharp (2.4 um) scan; a 96-layer stack is cut out around each.

Why: a sheet traced on the 9 um scan can run in one bright layer while the writing is in the next bright layer,
30 to 60 voxels of the sharp scan nearer the core (a neighbouring wrap or a part split off: this tool does not say).  The 9 um ink models read far enough to either side to see both;
Hecate 2.4 um reads 32 voxels to either side and does not.

  sharp_layer.py <deep stack dir> <out dir> [zero=<layer of the traced surface>] [layers=96] [block=128] [reach=100]
                 [gap=3] [min_run=6]

<deep stack dir>  layers.npy (uint8, layers x rows x columns, one voxel between layers) and mask.npy, as written by
                  tools/sharp_render.py, WITH THE LAYER NUMBERS GROWING OUTWARD (away from the core), so that the core
                  side is the side of the lower layer numbers
zero              the layer the traced surface is in (default: layers // 2)
<out dir>         own/layers.npy, own/mask.npy     the stack centred on the middle of the bright layer the surface is in
                  next/layers.npy, next/mask.npy   the same for the next bright layer toward the core
                  own_offset.npy, next_offset.npy  where those middles lie, in layers from the traced surface (float32,
                                                   one value a pixel; the smoothed field the stacks were cut along)
                  layer.json                       counts and medians

How.  Brightness is averaged over blocks of `block` pixels and smoothed a little along depth.  In a block a layer is a
run of at least `min_run` layers above the half level between the block's 10th and 90th percentile.  The surface's own
layer is the run that holds layer `zero` (4 layers of slack), else the nearest run within 24 layers.  The next layer is
the nearest run that ends at least `gap` layers below the own run and whose middle is within `reach` layers of `zero`.
Blocks without a value take the nearest block's; the field of middles is median-filtered over 3 x 3 blocks, smoothed
and read off for every pixel.  A pixel whose 96 layers would leave the deep stack is filled from its edge and counted.

Nothing here looks at an ink map: the choice of depth cannot be bent toward pictures that light up.

Run as  .venv/bin/python -I -u tools/sharp_layer.py ...
"""
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi


def runs_of(q, min_run):
    lo, hi = np.percentile(q, [10, 90])
    if hi - lo < 10:
        return []
    up = q > (lo + hi) / 2
    out, k, n = [], 0, len(q)
    while k < n:
        if up[k]:
            e = k
            while e + 1 < n and up[e + 1]:
                e += 1
            if e - k + 1 >= min_run:
                out.append((k, e))
            k = e + 1
        else:
            k += 1
    return out


def fill_smooth(f):
    """nan blocks take the nearest block's value; then a 3 x 3 median and a light blur"""
    bad = ~np.isfinite(f)
    if bad.all():
        return None
    if bad.any():
        idx = ndi.distance_transform_edt(bad, return_distances=False, return_indices=True)
        f = f[tuple(idx)]
    return ndi.gaussian_filter(ndi.median_filter(f, size=3, mode="nearest"), 0.8, mode="nearest")


def main():
    a = sys.argv
    if len(a) < 3:
        sys.exit(__doc__)
    src, out = a[1], a[2]
    opt = dict(zero=-1, layers=96, block=128, reach=100, gap=3, min_run=6)
    for kv in a[3:]:
        k, v = kv.split("=", 1)
        opt[k] = int(v)
    deep = np.load(f"{src}/layers.npy", mmap_mode="r")
    mask = np.load(f"{src}/mask.npy") == 1
    L, H, W = deep.shape
    zero = L // 2 if opt["zero"] < 0 else opt["zero"]
    n, half, B, S = opt["layers"], opt["layers"] // 2, opt["block"], 4
    K = B // S
    s = np.asarray(deep[:, ::S, ::S]).astype(np.float32)
    ms = mask[::S, ::S]
    nby, nbx = int(np.ceil(ms.shape[0] / K)), int(np.ceil(ms.shape[1] / K))
    own = np.full((nby, nbx), np.nan, np.float32)
    nxt = np.full((nby, nbx), np.nan, np.float32)
    used = 0
    for i in range(nby):
        for j in range(nbx):
            mm = ms[i * K:(i + 1) * K, j * K:(j + 1) * K]
            if mm.sum() < 0.5 * K * K:
                continue
            used += 1
            q = ndi.gaussian_filter1d(s[:, i * K:(i + 1) * K, j * K:(j + 1) * K][:, mm].mean(1), 2.0)
            rs = runs_of(q, opt["min_run"])
            if not rs:
                continue
            d = [0 if r[0] - 4 <= zero <= r[1] + 4 else min(abs(r[0] - zero), abs(r[1] - zero)) for r in rs]
            o = int(np.argmin(d))
            if d[o] > 24:
                continue
            own[i, j] = (rs[o][0] + rs[o][1]) / 2 - zero
            below = [r for r in rs if r[1] <= rs[o][0] - opt["gap"] and abs((r[0] + r[1]) / 2 - zero) <= opt["reach"]]
            if below:
                r = max(below, key=lambda r: r[1])
                nxt[i, j] = (r[0] + r[1]) / 2 - zero
    info = dict(stack=src, layers=L, zero=zero, blocks=used, own_found=int(np.isfinite(own).sum()), next_found=int(np.isfinite(nxt).sum()))
    os.makedirs(out, exist_ok=True)
    yy = (np.arange(H) + 0.5) / B - 0.5
    xx = (np.arange(W) + 0.5) / B - 0.5
    for name, f in (("own", own), ("next", nxt)):
        v = f[np.isfinite(f)]
        info[name + "_middle"] = [round(float(x), 1) for x in np.percentile(v, [25, 50, 75])] if len(v) else None
        g = fill_smooth(f.copy()) if np.isfinite(f).sum() >= max(4, 0.3 * used) else None
        if g is None:
            info[name + "_stack"] = False
            continue
        off = ndi.map_coordinates(g, np.meshgrid(yy, xx, indexing="ij"), order=1, mode="nearest").astype(np.float32)
        np.save(f"{out}/{name}_offset.npy", off)
        os.makedirs(f"{out}/{name}", exist_ok=True)
        res = np.lib.format.open_memmap(f"{out}/{name}/layers.npy", mode="w+", dtype=np.uint8, shape=(n, H, W))
        outside = 0
        ks = (np.arange(n) - half)[:, None, None]
        for r0 in range(0, H, 256):
            r1 = min(H, r0 + 256)
            src_t = np.asarray(deep[:, r0:r1])
            pos = zero + off[None, r0:r1] + ks
            outside += int(((pos < 0) | (pos > L - 1)).sum())
            pos = np.clip(pos, 0, L - 1)
            i0 = np.floor(pos).astype(np.int32)
            i1 = np.minimum(i0 + 1, L - 1)
            w = (pos - i0).astype(np.float32)
            res[:, r0:r1] = np.round(np.take_along_axis(src_t, i0, 0) * (1 - w) + np.take_along_axis(src_t, i1, 0) * w).astype(np.uint8)
        res.flush()
        del res
        np.save(f"{out}/{name}/mask.npy", mask.astype(np.uint8))
        info[name + "_stack"] = True
        info[name + "_outside_share"] = round(outside / float(n * H * W), 4)
        info[name + "_offset_on_piece"] = [round(float(x), 1) for x in np.percentile(off[mask], [5, 50, 95])]
    json.dump(info, open(f"{out}/layer.json", "w"), indent=1)
    print("sharp_layer.py:", json.dumps(info))


if __name__ == "__main__":
    main()
