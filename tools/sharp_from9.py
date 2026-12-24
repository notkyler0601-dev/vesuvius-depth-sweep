"""A surface drawn on a scroll's 9 um scan, carried into the same scroll's sharp (2.4 um) rescan.

  sharp_from9.py <surface dir of the 9 um scan> <registration.json> <out surface dir> [box=<r0>,<r1>,<c0>,<c1>]

<surface dir>      xyz.npz (x, y, z, nx, ny, nz per pixel, in voxels of the 9 um scan) and mask.npy, as written by
                   tools/tifxyz_direct.py or by this project's square renderer
<registration.json> the published registration of the two scans: "transformation_matrix" (3 x 4) takes a position in
                   the sharp scan (x, y, z, voxels) to the 9 um scan ("fixed_volume").  It is inverted here.
<out surface dir>  xyz.npz for tools/sharp_render.py: z, y, x, nz, ny, nx (voxels of the sharp scan) and mask, on a grid
                   made finer by the ratio of the voxel sizes (about 3.9), so that one pixel is again about one voxel
box                rows r0..r1 and columns c0..c1 of the 9 um surface only
outward=<json>     the scroll's centre line in the 9 um scan ("control_points" with x, y, z).  The surface's normal is
                   turned to point AWAY from it before anything else, so that every stack drawn from the result has
                   its layer numbers growing outward: the core side is the side of the lower layers and the reading
                   order of an inward-facing written side is "rev".  from9.json says if it was turned.
shift=<voxels>     move the carried surface that many voxels of the sharp scan along its normal (below zero: toward
                   the core once the normal points outward).  A stack of L layers drawn around it then has the
                   carried surface in layer L // 2 - shift.
from9.json also holds "handed": +1 if rows x columns (in the scan's x, y, z) points the way the normal does, -1 if
not.  With the normal outward, -1 is the way round the organisers publish their flat pictures and +1 is its mirror
image (measured on set k14 against the match with a published picture, December 23; the first note here had it
the wrong way round).

The positions are interpolated with cubic splines after holes are filled from the nearest valid pixel; the normals
are computed anew from the finer grid and turned to the side the 9 um surface's normals point to, so "fwd" and "rev"
keep their meaning.  Run as  .venv/bin/python -I tools/sharp_from9.py ...
"""
import json
import os
import sys

import numpy as np
from scipy import ndimage


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) < 3:
        raise SystemExit(__doc__)
    src, regf, out = a[:3]
    Z = np.load(src + "/xyz.npz")
    ok = (np.load(src + "/mask.npy") == 1) if os.path.exists(src + "/mask.npy") else (np.asarray(Z["mask"]) == 1)
    P = np.stack([Z["x"], Z["y"], Z["z"]], -1).astype(np.float64)
    N = np.stack([Z["nx"], Z["ny"], Z["nz"]], -1).astype(np.float64)
    if opt.get("box"):
        r0, r1, c0, c1 = [int(v) for v in opt["box"].split(",")]
        P, N, ok = P[r0:r1, c0:c1], N[r0:r1, c0:c1], ok[r0:r1, c0:c1]
    ok &= np.isfinite(P).all(-1)
    if ok.sum() < 100:
        raise SystemExit("sharp_from9.py: nothing on the piece")
    out_dot, turned = None, False
    if opt.get("outward"):
        cp = json.load(open(opt["outward"]))["control_points"]
        uz = np.array([c["z"] for c in cp], float); o = np.argsort(uz)
        ux, uy = np.array([c["x"] for c in cp], float)[o], np.array([c["y"] for c in cp], float)[o]
        pp = P[ok]
        rad = np.stack([pp[:, 0] - np.interp(pp[:, 2], uz[o], ux), pp[:, 1] - np.interp(pp[:, 2], uz[o], uy)], -1)
        rad /= np.maximum(np.linalg.norm(rad, axis=-1, keepdims=True), 1e-9)
        out_dot = float(np.median((np.nan_to_num(N[ok])[:, :2] * rad).sum(-1)))
        turned = out_dot < 0
        if turned:
            N = -N
    M = np.array(json.load(open(regf))["transformation_matrix"], np.float64)
    A, t = M[:3, :3], M[:3, 3]
    Ai = np.linalg.inv(A)
    s = 1.0 / abs(np.linalg.det(A)) ** (1.0 / 3.0)
    idx = ndimage.distance_transform_edt(~ok, return_distances=False, return_indices=True)
    Q = (P[idx[0], idx[1]] - t) @ Ai.T                              # positions in the sharp scan (x, y, z)
    H, W = ok.shape
    H2, W2 = int(round(H * s)), int(round(W * s))
    RR, CC = np.meshgrid((np.arange(H2) + 0.5) / s - 0.5, (np.arange(W2) + 0.5) / s - 0.5, indexing="ij")
    X = np.stack([ndimage.map_coordinates(Q[..., k], [RR, CC], order=3, mode="nearest") for k in range(3)], -1)
    mk = ndimage.map_coordinates(ok.astype(np.float32), [RR, CC], order=1, mode="constant", cval=0.0) > 0.999
    n = np.cross(np.gradient(X, axis=1), np.gradient(X, axis=0))
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
    n0 = np.nan_to_num(N[ok]).mean(0) @ A                           # the 9 um normal as a direction in the sharp scan
    if float(n[mk].mean(0) @ n0) < 0:
        n = -n
    g = np.cross(np.gradient(X, axis=0), np.gradient(X, axis=1))    # rows x columns
    handed = 1 if float((g[mk] * n[mk]).sum(-1).mean()) > 0 else -1
    shift = float(opt.get("shift", 0))
    if shift:
        X = X + shift * n
    os.makedirs(out, exist_ok=True)
    np.savez(out + "/xyz.npz", x=X[..., 0].astype(np.float32), y=X[..., 1].astype(np.float32), z=X[..., 2].astype(np.float32),
             nx=n[..., 0].astype(np.float32), ny=n[..., 1].astype(np.float32), nz=n[..., 2].astype(np.float32), mask=mk.astype(np.uint8))
    np.save(out + "/mask.npy", mk.astype(np.uint8))
    step = np.linalg.norm(np.diff(X, axis=1), axis=-1)[mk[:, 1:]]
    info = dict(source=os.path.abspath(src), registration=os.path.basename(regf), scale=s, shape=[H2, W2], on_piece=int(mk.sum()),
                step_median=float(np.median(step)), z=[float(X[..., 2][mk].min()), float(X[..., 2][mk].max())],
                y=[float(X[..., 1][mk].min()), float(X[..., 1][mk].max())], x=[float(X[..., 0][mk].min()), float(X[..., 0][mk].max())],
                box=opt.get("box"), outward=opt.get("outward") and os.path.basename(opt["outward"]), normal_against_outward=out_dot, turned=bool(turned),
                handed=handed, shift=shift)
    json.dump(info, open(out + "/from9.json", "w"), indent=1)
    print(f"sharp_from9.py: {H} x {W} -> {H2} x {W2} (scale {s:.4f}), on the piece {100 * mk.mean():.0f}%, step {info['step_median']:.3f} voxels; "
          f"sharp scan z {info['z'][0]:.0f}-{info['z'][1]:.0f}, y {info['y'][0]:.0f}-{info['y'][1]:.0f}, x {info['x'][0]:.0f}-{info['x'][1]:.0f}"
          + (f"; normal against outward {out_dot:+.2f}{', turned' if turned else ''}" if out_dot is not None else "") + f"; handed {handed:+d}; shift {shift:+.0f}")


main()
