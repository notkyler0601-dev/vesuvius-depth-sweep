"""The same render again with the layers closer together (or further apart): the surface points, the normals and the
mask of an existing render are kept exactly, only the distance between the layers changes.

  restack.py <render_dir> <out_dir> <spacing_voxels> [half=16] [cache=<folder>] [volume=<zarr url>] [max_gb=0.05]

<render_dir>      a folder written by window_render.py (xyz.npz with the scan position and the unit normal of every pixel
                  of the surface, mask.npy)
<spacing_voxels>  distance between neighbouring layers in full-resolution voxels (the renders use 1.0)
half              layers to each side of the surface (16 gives 33 layers)
cache             folder with the scan chunks of that scroll (default: the project's PHerc1218 cache)
volume            address of the full-resolution scan, only needed when a chunk is missing from the cache
                  (default: the PHerc1218 scan of sheet_fullres.py); max_gb limits what may be downloaded

Why a wrapper and not window_render.py with step_um=: window_render.py would smooth, snap and lay the grid again, and
its layer file may have changed since the render was made.  Here layer k is sampled at
    position + (k - half) * spacing * normal
with the stored positions and normals, through the same code (window_render.Box: trilinear, rounded to 8 bits, blank
pixels set to 0), so the grid in the surface, the snap and the mask are the old ones by construction.
With spacing 1.0 this must give the old stack back; when <render_dir>/layers.npy exists and the spacing equals the
render's own, the two are compared and the result is printed and kept in restack.json.

Writes <out_dir>/layers.npy, mask.npy (a copy), restack.json, and copies published_rc.npz if the render has one.

Run as  .venv/bin/python -I -u tools/restack.py ...
"""
import json
import os
import shutil
import sys

import numpy as np

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)                       # our own tools folder (the -I flag leaves it out)
import sheet_fullres  # noqa: E402
import window_render  # noqa: E402
from window_render import Box, chunks_touched, say  # noqa: E402


def main():
    a = sys.argv
    if len(a) < 4:
        raise SystemExit(__doc__)
    src, out, step = a[1].rstrip("/"), a[2].rstrip("/"), float(a[3])
    opt = dict(half=16, cache=os.path.join(os.path.dirname(TOOLS), "data", "l0chunks"), volume="", max_gb=0.05)
    for kv in a[4:]:
        k, v = kv.split("=", 1)
        if k not in opt:
            raise SystemExit(f"restack.py: unknown setting {k!r}")
        opt[k] = type(opt[k])(v)
    half = int(opt["half"])
    if opt["volume"]:
        sheet_fullres.VOL = opt["volume"].rstrip("/")
    os.makedirs(out, exist_ok=True)
    d = np.load(f"{src}/xyz.npz")
    mask = np.load(f"{src}/mask.npy")
    centre = np.stack([d["z"], d["y"], d["x"]]).astype(np.float64)
    normal = np.stack([d["nz"], d["ny"], d["nx"]]).astype(np.float64)
    own_step = float(d["step_um"]) / window_render.VOXEL_UM
    N = mask.shape[0]
    reach = half * step
    ends = centre - reach * normal, centre + reach * normal
    lo = np.floor(np.minimum(*ends).reshape(3, -1).min(1)).astype(int) - 2
    hi = np.ceil(np.maximum(*ends).reshape(3, -1).max(1)).astype(int) + 3
    box = Box(lo, hi)
    say(f"{src}: spacing {step:g} voxels, {2 * half + 1} layers, reach +-{reach:g} voxels; scan box {box.a.nbytes / 1e9:.2f} GB")
    dl = box.fill(chunks_touched(*ends) & box.chunks(), opt["cache"], float(opt["max_gb"]), int(os.environ.get("FETCH_THREADS", "16")))
    part = f"{out}/layers.part.npy"                 # gets its name at the very end: a layers.npy is always a finished one
    layers = np.lib.format.open_memmap(part, "w+", np.uint8, (2 * half + 1, N, N))
    blank = mask == 0
    for k in range(2 * half + 1):
        v = box.sample(centre + (k - half) * step * normal)
        v = np.clip(np.rint(v), 0, 255).astype(np.uint8)
        v[blank] = 0
        layers[k] = v
    layers.flush()
    np.save(f"{out}/mask.npy", mask)
    if os.path.exists(f"{src}/published_rc.npz"):
        shutil.copyfile(f"{src}/published_rc.npz", f"{out}/published_rc.npz")
    prof = [float(layers[k][mask == 1].mean()) for k in range(2 * half + 1)]
    info = dict(render=src, spacing_voxels=step, layers=2 * half + 1, layer_offsets_voxels=[(k - half) * step for k in range(2 * half + 1)],
                chunks=dl, layer_mean_on_piece=prof, same_as_render=None)
    if abs(step - own_step) < 1e-9 and os.path.exists(f"{src}/layers.npy"):
        old = np.load(f"{src}/layers.npy", mmap_mode="r")
        if old.shape == layers.shape:
            diff = np.abs(np.asarray(old, np.int16) - np.asarray(layers, np.int16))
            info["same_as_render"] = dict(identical_values=float((diff == 0).mean()), largest_difference=int(diff.max()), differing_by_more_than_1=float((diff > 1).mean()))
            say(f"   against the render's own stack: {info['same_as_render']['identical_values']:.4%} of the values identical, largest difference {info['same_as_render']['largest_difference']}")
    json.dump(info, open(f"{out}/restack.json", "w"), indent=1)
    os.replace(part, f"{out}/layers.npy")
    say(f"   saved {out}/layers.npy; mean brightness on the piece, every 4th layer: " + " ".join(f"{v:.0f}" for v in prof[::4]))


if __name__ == "__main__":
    main()
