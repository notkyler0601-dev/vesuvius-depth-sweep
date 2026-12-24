"""Patches of ATLAS-15k against one of this project's own squares, pixel for pixel through the scan positions
(does a picture hang on our tracing of the sheet?).

  atlas_on_square.py <our square dir> <model> <order> <patch square dir> [<patch square dir> ...] [near=4] [save=<folder>]
                     [swap=1]   (our square was made with SCROLL_SWAP=xy: its x holds scan y and its y scan x)
                     [patch_model=<folder of the patch's maps, default <model>>] [patch_shift=<voxels>]
                     (patch_shift: compare at the patch's layer that many voxels along its own normal, as for
                      the readings v3neg (-12) and v3pos (+12) of docs/ATLAS_SCREEN.md)

<our square dir>     xyz.npz (scan position of every pixel), mask.npy, <model>/mean_<order>.npy
<patch square dir>   the same files for a drawn patch (both orders are compared)

For every patch: the share of its area that lies within <near> voxels of our square's surface, and over that part the
correlation of each of the patch's two maps with our map, and the lit shares (above one half) of the three maps
there.  With save= one picture per patch that touches the square: our map resampled onto the patch, the patch's
fwd map, the patch's rev map.

Run as  .venv/bin/python -I tools/atlas_on_square.py ...
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) < 4:
        raise SystemExit(__doc__)
    sq, model, order, patches = a[0].rstrip("/"), a[1], a[2], [p.rstrip("/") for p in a[3:]]
    near, save, swap = float(opt.get("near", 4)), opt.get("save"), opt.get("swap", "0") == "1"
    pmodel, pshift = opt.get("patch_model", model), float(opt.get("patch_shift", 0))
    X = np.load(f"{sq}/xyz.npz"); m = np.load(f"{sq}/mask.npy") == 1
    ours = np.load(f"{sq}/{model}/mean_{order}.npy").astype(np.float32)
    st = 2
    kx, ky = ("y", "x") if swap else ("x", "y")          # a square made with SCROLL_SWAP=xy holds scan y in x and scan x in y
    P = np.stack([X[kx][::st, ::st], X[ky][::st, ::st], X["z"][::st, ::st]], -1)[m[::st, ::st]]
    val = ours[::st, ::st][m[::st, ::st]]
    tree = cKDTree(P)
    print(f"our square {'/'.join(sq.split('/')[-4:])} ({model} {order}): {len(P)} points, lit {float((ours[m] > 0.5).mean()):.1%}; near = {near} voxels")
    for d in patches:
        if not os.path.exists(f"{d}/xyz.npz"):
            continue
        Y = np.load(f"{d}/xyz.npz"); pm = (np.load(f"{d}/mask.npy") == 1)[::3, ::3]
        Q = np.stack([Y["x"][::3, ::3], Y["y"][::3, ::3], Y["z"][::3, ::3]], -1)
        if pshift:                                           # the patch's layer that many voxels along its own normal
            Q = Q + pshift * np.stack([Y["nx"][::3, ::3], Y["ny"][::3, ::3], Y["nz"][::3, ::3]], -1)
        dist, j = tree.query(Q[pm], distance_upper_bound=near)
        hit = np.isfinite(dist)
        name = d.split("/")[-2]
        share = hit.sum() / max(pm.sum(), 1)
        if hit.sum() < 1500:
            if share > 0:
                print(f"{name}: on our square {share:.0%} of the patch")
            continue
        theirs = val[j[hit]]
        line = f"{name}: on our square {share:.0%} of the patch; our map lit there {float((theirs > 0.5).mean()):.1%}"
        maps = {}
        for o in ("fwd", "rev"):
            f = f"{d}/{pmodel}/mean_{o}.npy"
            if os.path.exists(f):
                b = np.load(f)[::3, ::3].astype(np.float32); maps[o] = b
                line += f"; patch {o} lit {float((b[pm][hit] > 0.5).mean()):.1%}, r {np.corrcoef(b[pm][hit], theirs)[0, 1]:+.2f}"
        print(line)
        if save and maps:
            os.makedirs(save, exist_ok=True)
            T = np.zeros(pm.shape, np.float32); idx = np.nonzero(pm); T[idx[0][hit], idx[1][hit]] = theirs
            show = lambda p: np.clip((p - 0.25) / 0.5, 0, 1)
            tiles = [show(T)] + [np.where(pm, show(b), 0) for b in maps.values()]
            Image.fromarray((np.concatenate(tiles, 1) * 255).astype(np.uint8)).resize((3 * 3 * pm.shape[1], 3 * pm.shape[0]), Image.LANCZOS).save(os.path.join(save, name + ".jpg"), quality=88)


if __name__ == "__main__":
    main()
