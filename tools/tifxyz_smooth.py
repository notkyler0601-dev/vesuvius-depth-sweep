"""A smoothed copy of a "tifxyz" surface: the grid of a traced patch can be rough at the
scale of its own step (the ATLAS-15k patches step 2 voxels and wobble about one voxel in height and 5 to 6 degrees in
their normals), and a surface rendered straight from it carries that roughness into every layer.

  tifxyz_smooth.py <in tifxyz dir> <out tifxyz dir> [sigma=8]      sigma in voxels (Gaussian, each coordinate by itself)

Missing points stay missing; near them and at the border the average is taken over the points that exist.
meta.json is copied with a note.  Run as  .venv/bin/python -I tools/tifxyz_smooth.py ...
"""
import json
import os
import sys

import numpy as np
import tifffile
from scipy import ndimage as ndi


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) < 2:
        raise SystemExit(__doc__)
    src, dst, sigma = a[0].rstrip("/"), a[1].rstrip("/"), float(opt.get("sigma", 8))
    X, Y, Z = [tifffile.imread(f"{src}/{c}.tif").astype(np.float64) for c in "xyz"]
    ok = (X > 0) & (Y > 0) & (Z > 0)
    meta = json.load(open(f"{src}/meta.json"))
    P = np.stack([X, Y, Z], -1)
    step = float(np.median(np.linalg.norm(P[1:] - P[:-1], axis=-1)[ok[1:] & ok[:-1]]))        # voxels per grid step
    s = sigma / step
    w = ndi.gaussian_filter(ok.astype(np.float64), s, mode="constant", cval=0.0)
    os.makedirs(dst, exist_ok=True)
    out = []
    for A in (X, Y, Z):
        v = ndi.gaussian_filter(np.where(ok, A, 0.0), s, mode="constant", cval=0.0) / np.maximum(w, 1e-9)
        out.append(np.where(ok, v, A).astype(np.float32))
    for c, A in zip("xyz", out):
        tifffile.imwrite(f"{dst}/{c}.tif", A)
    moved = np.sqrt(sum((o - A) ** 2 for o, A in zip(out, (X, Y, Z))))[ok]
    meta["smoothed"] = dict(sigma_voxels=sigma, grid_step_voxels=step, source=os.path.basename(src), moved_median=float(np.median(moved)), moved_p95=float(np.percentile(moved, 95)))
    json.dump(meta, open(f"{dst}/meta.json", "w"), indent=1)
    print(f"{os.path.basename(src)}: grid {X.shape}, step {step:.2f} voxels, sigma {sigma:g} voxels = {s:.1f} grid steps; points moved by {np.median(moved):.2f} voxels (median), {np.percentile(moved, 95):.2f} (95th percentile)")


if __name__ == "__main__":
    main()
