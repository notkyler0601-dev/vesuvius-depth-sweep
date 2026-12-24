"""Layer stack of a surface on a sharp (2.4 um) scan: one voxel between layers, any number of layers, any patch size.

  sharp_render.py <surface_dir> <out_dir> volume=<zarr url> cache=<folder> ledger=<json> [layers=96] [tile=512]
                  [workers=6] [threads=8] [limit_gb=80] [fetch_only=0]

<surface_dir>  xyz.npz with z, y, x (the scan position of every pixel of the surface, in full-resolution voxels of the
               volume), nz, ny, nx (the unit normal there) and mask (1 = on the piece).  tools/tifxyz_direct.py writes
               this for a published surface, tools/sharp_from9.py for a surface carried over from a 9 um scan.
<out_dir>      layers.npy (uint8, layers x rows x columns), mask.npy, render.json
volume         address of the scan (the .zarr folder in the public bucket); level 0 is read
cache          folder for the scan's chunks (kept, so overlapping patches share them)
ledger         json file with the running total of downloaded bytes; limit_gb is checked BEFORE anything is fetched
layers         layer k lies (k - layers // 2) voxels along the normal from the surface, so layer layers // 2 is the
               surface itself and the 64 planes a model takes from the middle run from -32 to +31
fetch_only=1   download the chunks and stop

The sampler is trilinear, rounded to 8 bits, blank pixels 0: the same reading as tools/window_render.py, written again
here because that tool keeps one dense box for the whole patch, which does not fit in memory at 2.4 um.  Here the patch
is cut into tiles, each tile reads only the chunks its own sample points touch, and tiles run in separate processes.

Run as  .venv/bin/python -I -u tools/sharp_render.py ...
"""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sharp_common as sc  # noqa: E402

G = {}


def tile_points(S, r0, r1, c0, c1, offs):
    """Sample points (3, len(offs), rows, cols) of one tile."""
    P = np.stack([S[k][r0:r1, c0:c1] for k in ("z", "y", "x")]).astype(np.float64)
    N = np.stack([S[k][r0:r1, c0:c1] for k in ("nz", "ny", "nx")]).astype(np.float64)
    return P[:, None] + offs[None, :, None, None] * N[:, None]


def tile_chunks(S, mask, r0, r1, c0, c1, L, ch):
    m = mask[r0:r1, c0:c1]
    if not m.any():
        return set()
    need = set()
    for k in sorted(set(list(range(0, L, 24)) + [L - 1])):          # the slab is thin: a few layers find every chunk
        pts = tile_points(S, r0, r1, c0, c1, np.array([k - L // 2], float))[:, 0][:, m]
        need |= sc.chunks_touched(pts, ch, pad=1.5)
    return need


def do_tile(job):
    r0, r1, c0, c1 = job
    S, mask, L, out, vol = G["S"], G["mask"], G["L"], G["out"], G["vol"]
    m = mask[r0:r1, c0:c1]
    if not m.any():
        return job, 0
    a = np.lib.format.open_memmap(f"{out}/layers.npy", mode="r+")
    offs = np.arange(L, dtype=float) - L // 2
    allp = tile_points(S, r0, r1, c0, c1, offs[[0, L // 2, L - 1]])[:, :, m]
    lo = np.floor(allp.reshape(3, -1).min(1)).astype(int) - 3
    hi = np.ceil(allp.reshape(3, -1).max(1)).astype(int) + 4
    box = vol.box(lo, hi, G["need"])                               # only the chunks the samples touch are in the cache
    from scipy import ndimage as ndi
    for k0 in range(0, L, 16):
        pts = tile_points(S, r0, r1, c0, c1, offs[k0:k0 + 16])
        v = ndi.map_coordinates(box, [pts[i] - lo[i] for i in range(3)], order=1, mode="constant", cval=0.0, output=np.float32)
        v = np.rint(np.clip(v, 0, 255)).astype(np.uint8)
        v[:, ~m] = 0
        a[k0:k0 + 16, r0:r1, c0:c1] = v
    a.flush()
    return job, int(m.sum())


def main():
    a = sys.argv
    if len(a) < 3:
        raise SystemExit(__doc__)
    src, out = a[1].rstrip("/"), a[2].rstrip("/")
    opt = dict(volume="", cache="", ledger="", layers=96, tile=512, workers=6, threads=8, limit_gb=80.0, fetch_only=0)
    for kv in a[3:]:
        k, v = kv.split("=", 1)
        if k not in opt:
            raise SystemExit(f"sharp_render.py: unknown setting {k!r}")
        opt[k] = type(opt[k])(v)
    if not (opt["volume"] and opt["cache"] and opt["ledger"]):
        raise SystemExit("sharp_render.py: volume=, cache= and ledger= are needed")
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    Z = np.load(f"{src}/xyz.npz")
    S = {k: np.asarray(Z[k], np.float32) for k in ("z", "y", "x", "nz", "ny", "nx")}
    mask = np.asarray(Z["mask"]).astype(bool)
    H, W = mask.shape
    L, T = opt["layers"], opt["tile"]
    vol = sc.Volume(opt["volume"], 0, opt["cache"], sc.Ledger(opt["ledger"], opt["limit_gb"]))
    jobs = [(r, min(r + T, H), c, min(c + T, W)) for r in range(0, H, T) for c in range(0, W, T)]
    need = set()
    for j in jobs:
        need |= tile_chunks(S, mask, *j, L, vol.ch[0])
    sc.say(f"sharp_render.py: {H} x {W} px, {int(mask.sum())} on the piece, {L} layers, {len(jobs)} tiles, {len(need)} chunks ({len(need) * vol.raw_bytes / 1e9:.2f} GB if none were cached)")
    dl = vol.fetch(need, opt["threads"], what=f"scan chunks for {os.path.basename(out)}")
    sc.say(f"   fetched: {dl}")
    if opt["fetch_only"]:
        return
    arr = np.lib.format.open_memmap(f"{out}/layers.npy", mode="w+", dtype=np.uint8, shape=(L, H, W))
    del arr
    G.update(S=S, mask=mask, L=L, out=out, vol=vol, need=need)
    done = 0
    import multiprocessing
    with ProcessPoolExecutor(opt["workers"], mp_context=multiprocessing.get_context("fork")) as ex:   # forked workers see G
        for fut in as_completed([ex.submit(do_tile, j) for j in jobs]):
            fut.result(); done += 1
            if done % 16 == 0 or done == len(jobs):
                sc.say(f"   {done}/{len(jobs)} tiles ({time.time() - t0:.0f} s)")
    np.save(f"{out}/mask.npy", mask.astype(np.uint8))
    lay = np.load(f"{out}/layers.npy", mmap_mode="r")
    mid = np.asarray(lay[L // 2])
    info = dict(surface=src, volume=opt["volume"], layers=L, surface_layer=L // 2, shape=[H, W], on_piece=int(mask.sum()), chunks=dl,
                surface_layer_mean=float(mid[mask].mean()) if mask.any() else None, seconds=round(time.time() - t0, 1),
                profile_mean_by_layer=[round(float(np.asarray(lay[k])[mask][::97].mean()), 2) for k in range(L)] if mask.any() else None)
    json.dump(info, open(f"{out}/render.json", "w"), indent=1)
    sc.say(f"sharp_render.py: wrote {out}/layers.npy in {time.time() - t0:.0f} s; mean grey on the surface layer {info['surface_layer_mean']}")


if __name__ == "__main__":
    main()
