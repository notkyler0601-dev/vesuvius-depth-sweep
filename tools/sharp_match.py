"""Lay a published picture onto a patch of our own that covers the same place of the same scan.

  sharp_match.py <patch_dir> <tifxyz_dir> <published.tif> <out_dir> [max_dist=40]

<patch_dir>     xyz.npz of our patch (scan voxels)
<tifxyz_dir>    the published surface grid of a segment on the same scan (x.tif, y.tif, z.tif, meta.json)
<published.tif> the segment's published picture (one pixel = 1 / scale grid steps)
For every pixel of our patch the nearest point of the published grid is found, then its place between the grid points
from the two tangents there.  Written to <out_dir>:
  published_on_patch.npy  the published picture read at those places (uint8; 0 where our patch is more than max_dist
                          scan voxels from the published surface or beyond its edge)
  distance.npy            distance of our patch from the published surface along its normal (scan voxels, signed
                          along the published grid's own normal; nan where there is none)
  match.json              shares and percentiles

Run as  .venv/bin/python -I -u tools/sharp_match.py ...
"""
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


def main():
    a = sys.argv
    if len(a) < 5:
        raise SystemExit(__doc__)
    pdir, tdir, tif, out = a[1].rstrip("/"), a[2].rstrip("/"), a[3], a[4].rstrip("/")
    max_dist = float(a[5].split("=")[1]) if len(a) > 5 else 40.0
    import tifffile
    os.makedirs(out, exist_ok=True)
    G = np.stack([tifffile.imread(f"{tdir}/{c}.tif").astype(np.float64) for c in "zyx"])        # (3, rows, cols) scan voxels
    step = int(round(1.0 / float(json.load(open(f"{tdir}/meta.json"))["scale"][0])))
    ok = (G > 0).all(0)
    inner = ok.copy(); inner[1:-1, 1:-1] &= ok[:-2, 1:-1] & ok[2:, 1:-1] & ok[1:-1, :-2] & ok[1:-1, 2:]
    inner[0] = inner[-1] = False; inner[:, 0] = inner[:, -1] = False
    ii, jj = np.nonzero(inner)
    tree = cKDTree(G[:, ii, jj].T)
    Tr = (G[:, ii + 1, jj] - G[:, ii - 1, jj]) / 2; Tc = (G[:, ii, jj + 1] - G[:, ii, jj - 1]) / 2
    Nn = np.cross(Tr.T, Tc.T).T; Nn /= np.linalg.norm(Nn, axis=0)
    Z = np.load(f"{pdir}/xyz.npz")
    mask = np.asarray(Z["mask"]).astype(bool)
    H, W = mask.shape
    pub = tifffile.imread(tif)
    res = np.zeros((H, W), np.uint8); dist = np.full((H, W), np.nan, np.float32); rc = np.full((2, H, W), np.nan, np.float32)
    for r0 in range(0, H, 512):
        P = np.stack([np.asarray(Z[k][r0:r0 + 512], np.float64) for k in ("z", "y", "x")])      # (3, h, W)
        q = P.reshape(3, -1).T
        d, k = tree.query(q, workers=8)
        D = (q - G[:, ii[k], jj[k]].T).T                                                        # (3, n)
        tr, tc = Tr[:, k], Tc[:, k]
        a11 = (tr * tr).sum(0); a12 = (tr * tc).sum(0); a22 = (tc * tc).sum(0)
        b1 = (D * tr).sum(0); b2 = (D * tc).sum(0)
        det = a11 * a22 - a12 * a12
        ca = (b1 * a22 - b2 * a12) / det; cb = (b2 * a11 - b1 * a12) / det
        off = (D * Nn[:, k]).sum(0)
        rr = (ii[k] + ca) * step; cc = (jj[k] + cb) * step
        good = (np.abs(ca) <= 1.0) & (np.abs(cb) <= 1.0) & (np.abs(off) <= max_dist) & (d < 2.5 * step)
        v = ndi.map_coordinates(pub, [rr, cc], order=1, mode="constant", cval=0)
        h = P.shape[1]
        res[r0:r0 + h] = np.where(good, v, 0).reshape(h, W)
        dist[r0:r0 + h] = np.where(good, off, np.nan).reshape(h, W)
        rc[0, r0:r0 + h] = np.where(good, rr, np.nan).reshape(h, W); rc[1, r0:r0 + h] = np.where(good, cc, np.nan).reshape(h, W)
    res[~mask] = 0
    np.save(f"{out}/published_on_patch.npy", res); np.save(f"{out}/distance.npy", dist); np.save(f"{out}/published_rc.npy", rc)
    g = np.isfinite(dist) & mask
    info = dict(patch=pdir, tifxyz=tdir, matched_share=float(g.sum() / max(mask.sum(), 1)),
                distance_percentiles_5_25_50_75_95=[float(v) for v in np.percentile(dist[g], [5, 25, 50, 75, 95])] if g.any() else None,
                within_10_voxels=float((np.abs(dist[g]) <= 10).mean()) if g.any() else None,
                published_rows=[float(np.nanmin(rc[0])), float(np.nanmax(rc[0]))] if g.any() else None,
                published_cols=[float(np.nanmin(rc[1])), float(np.nanmax(rc[1]))] if g.any() else None)
    json.dump(info, open(f"{out}/match.json", "w"), indent=1)
    print("sharp_match.py:", info)


if __name__ == "__main__":
    main()
