"""A square of ours cut at the depth of a dataset patch's deeper layer.

  deep_cut.py <square dir> <deep stack dir> <patch sq dir> <neg|pos> <out square dir> [centre=12] [swap=0]
              [near=40] [lateral=3]

<square dir>       a square of the regular chain: xyz.npz (scan position and unit normal of every pixel), mask.npy,
                   layers.npy (33 layers; layer k lies at position + (k - 16) * normal)
<deep stack dir>   the same square drawn deeper by tools/restack.py <square dir> <deep stack dir> 1.0 half=<H>
<patch sq dir>     the dataset patch that named the place (xyz.npz, mask.npy)
neg | pos          which reading of the patch was picked: centres -14,-12,-10 (neg) or +10,+12,+14 (pos); the layer
                   meant is the patch's surface moved by -<centre> or +<centre> voxels along the patch's own normal
swap=1             the square was made with SCROLL_SWAP=xy (its file x holds scan y and its file y scan x)

The depth is found by geometry alone, no ink map is used: for every point of the patch's deeper layer, the nearest
point of the square's surface and the distance from it along the square's normal (points more than <lateral> voxels to
the side of that normal are left out).  The median of those distances, rounded, is the offset c; the 33 layers
c-16 .. c+16 of the deep stack are written to <out square dir>/layers.npy with mask.npy and an xyz.npz whose positions
are moved by c along the normals (so tools that pair pixels by scan position work at the new depth).
Writes <out square dir>/deep_cut.json and prints one line.  Also checks that the deep stack's middle 33 layers are the
square's own layers.

Run as  .venv/bin/python -I tools/deep_cut.py ...
"""
import json
import os
import sys

import numpy as np
from scipy.spatial import cKDTree


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(centre="12", swap="0", near="40", lateral="3")
    opt.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 5 or a[3] not in ("neg", "pos"):
        raise SystemExit(__doc__)
    sq, deep, patch, side, out = (p.rstrip("/") for p in a)
    swap = opt["swap"] == "1"
    cp = (-1 if side == "neg" else 1) * float(opt["centre"])
    X = np.load(f"{sq}/xyz.npz")
    m = np.load(f"{sq}/mask.npy") == 1
    kx, ky = ("y", "x") if swap else ("x", "y")                      # scan x and scan y inside the square's file
    st = 2
    g = m[::st, ::st] & np.isfinite(X["x"][::st, ::st])
    S = np.stack([X[kx][::st, ::st], X[ky][::st, ::st], X["z"][::st, ::st]], -1)[g].astype(np.float64)
    N = np.stack([X["n" + kx][::st, ::st], X["n" + ky][::st, ::st], X["nz"][::st, ::st]], -1)[g].astype(np.float64)
    Y = np.load(f"{patch}/xyz.npz")
    pm = (np.load(f"{patch}/mask.npy") == 1)[::3, ::3] & np.isfinite(Y["x"][::3, ::3])
    Q = np.stack([Y["x"][::3, ::3], Y["y"][::3, ::3], Y["z"][::3, ::3]], -1)[pm].astype(np.float64)
    QN = np.stack([Y["nx"][::3, ::3], Y["ny"][::3, ::3], Y["nz"][::3, ::3]], -1)[pm].astype(np.float64)
    Qd = Q + cp * QN
    tree = cKDTree(S)
    res = {}
    for name, pts in (("own", Q), ("deep", Qd)):
        dist, j = tree.query(pts, distance_upper_bound=float(opt["near"]))
        hit = np.isfinite(dist)
        v = pts[hit] - S[j[hit]]
        d = (v * N[j[hit]]).sum(1)
        lat = np.linalg.norm(v - d[:, None] * N[j[hit]], axis=1)
        ok = lat <= float(opt["lateral"])
        res[name] = dict(n=int(ok.sum()), share=float(ok.sum() / max(len(pts), 1)),
                         median=float(np.median(d[ok])) if ok.any() else None,
                         p25=float(np.percentile(d[ok], 25)) if ok.any() else None, p75=float(np.percentile(d[ok], 75)) if ok.any() else None)
    # the patch's normal against the square's layer axis (do the two count layers the same way round?)
    dist, j = tree.query(Q, distance_upper_bound=float(opt["near"]))
    hit = np.isfinite(dist)
    same = float(np.median((QN[hit] * N[j[hit]]).sum(1))) if hit.any() else None
    if res["deep"]["median"] is None or res["deep"]["n"] < 500:
        raise SystemExit(f"deep_cut: the patch's layer does not lie over this square ({res['deep']['n']} points paired)")
    c = int(round(res["deep"]["median"]))
    L = np.load(f"{deep}/layers.npy", mmap_mode="r")
    H = L.shape[0] // 2
    if abs(c) + 16 > H:
        raise SystemExit(f"deep_cut: offset {c:+d} needs a deeper stack than {L.shape[0]} layers")
    own = np.load(f"{sq}/layers.npy", mmap_mode="r")
    mid = np.asarray(L[H - 16:H + 17])
    ident = float((mid == np.asarray(own)).mean()) if own.shape == mid.shape else None
    os.makedirs(out, exist_ok=True)
    np.save(f"{out}/layers.npy", np.ascontiguousarray(L[H + c - 16:H + c + 17]))
    np.save(f"{out}/mask.npy", np.load(f"{sq}/mask.npy"))
    Z = {k: X[k] for k in X.files}
    for k in ("x", "y", "z"):
        Z[k] = (X[k].astype(np.float64) + c * X["n" + k].astype(np.float64)).astype(X[k].dtype)
    Z["deep_offset"] = np.float64(c)
    np.savez(f"{out}/xyz.npz", **Z)
    info = dict(square=sq, deep_stack=deep, patch=patch, side=side, patch_layer_offset=cp, offset=c, own=res["own"], deep=res["deep"],
                patch_normal_dot_square_normal=same, deep_stack_middle_identical_to_square=ident)
    json.dump(info, open(f"{out}/deep_cut.json", "w"), indent=1)
    print(f"deep_cut: the patch's own layer lies {res['own']['median']:+.1f} voxels from the square's surface along its normal "
          f"({res['own']['share']:.0%} of the patch over the square), its layer at {cp:+.0f} lies at {res['deep']['median']:+.1f} "
          f"(quartiles {res['deep']['p25']:+.1f} to {res['deep']['p75']:+.1f}); cut at {c:+d}; normals agree {same:+.2f}; "
          f"deep stack's middle equal to the square's layers on {ident if ident is None else format(ident, '.4%')}")


if __name__ == "__main__":
    main()
