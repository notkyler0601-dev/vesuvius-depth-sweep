"""The square of a grown patch that is centred on a given scan position: one line,
<name> <row> <col>  (the square's centre in pixels of the patch's own flat picture).

  atlas_centre_tile.py <grown patch dir> <x> <y> <z> [swap=0] [name=t0]

<x> <y> <z> in real scan coordinates.  swap=1: the patch was made with SCROLL_SWAP=xy (its x.tif holds scan y and
its y.tif scan x).  The distance from the position to the patch's nearest grid point goes to standard error.
Run as  .venv/bin/python -I tools/atlas_centre_tile.py ...
"""
import json
import sys

import numpy as np
from PIL import Image


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) < 4:
        raise SystemExit(__doc__)
    d, x, y, z = a[0].rstrip("/"), float(a[1]), float(a[2]), float(a[3])
    swap = opt.get("swap", "0") == "1"
    X, Y, Z = [np.asarray(Image.open(f"{d}/{c}.tif"), np.float64) for c in "xyz"]
    if swap:
        X, Y = Y, X
    ok = (X > 0) & (Y > 0) & (Z > 0)
    step = int(round(1.0 / float(json.load(open(f"{d}/meta.json"))["scale"][0])))
    dist = np.where(ok, np.sqrt((X - x) ** 2 + (Y - y) ** 2 + (Z - z) ** 2), 1e9)
    r, c = np.unravel_index(dist.argmin(), dist.shape)
    print(f"{opt.get('name', 't0')} {r * step} {c * step}")
    print(f"nearest grid point is {dist[r, c]:.1f} voxels from the position; grid {X.shape}, step {step}", file=sys.stderr)


if __name__ == "__main__":
    main()
