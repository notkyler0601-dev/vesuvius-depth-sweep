"""A square piece of a PUBLISHED surface (a "tifxyz" grid of a segment in the public bucket) taken exactly as it was
published: one surface point and one normal for every pixel of the published flat picture, nothing smoothed, snapped
or re-flattened.  The result is a folder that tools/restack.py turns into a layer stack with this project's sampler.

  tifxyz_direct.py <tifxyz_dir> <row0> <col0> <size_px> <out_dir> [umbilicus=<json>] [flip=0]

<tifxyz_dir>   x.tif, y.tif, z.tif and meta.json ("scale"); the grid the published flat picture belongs to
<row0> <col0>  upper left corner of the piece in pixels of the published flat picture; <size_px> its side
umbilicus      the scroll's centre line (json with "control_points": x, y, z).  With it the normal of every pixel is
               turned so that it points AWAY from the core, so that layer numbers grow outward as in every stack of
               this project.  Without it the grid's own normal (rows x columns) is kept.
flip=1         turns the normal the other way after that.

Why this exists beside tifxyz_render.py: that tool hands the surface to window_render.py as a height map over (slice,
column), which only works where the sheet's normal is mostly along scan y.  A sheet that leans, or lies on the flank of
the roll, cannot be rendered that way.  Here pixel (r, c) of the published picture is the grid point (r / step,
c / step), read with a cubic spline through the grid (the same reading as tifxyz_render.surface_at), and the normal is
the cross product of the two tangents there.  A pixel counts as on the piece when all four grid points around it exist.

Writes <out_dir>/xyz.npz (z, y, x, nz, ny, nx, mask, pixel_um, step_um, snap_offset: the keys restack.py reads),
mask.npy (1 on the piece, 0 blank), published_rc.npz (row and column of every pixel in the published picture: its own)
and direct.json.  Then:
    .venv/bin/python -I -u tools/restack.py <out_dir> <out_dir>/s1.0 1.0 cache=<chunks> volume=<zarr url> max_gb=...

Run as  .venv/bin/python -I -u tools/tifxyz_direct.py ...
"""
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi

VOXEL_UM = 8.64


def say(*a):
    print(*a, flush=True)


def main():
    a = sys.argv
    if len(a) < 6:
        raise SystemExit(__doc__)
    tdir, r0, c0, n, out = a[1].rstrip("/"), int(a[2]), int(a[3]), int(a[4]), a[5].rstrip("/")
    opt = dict(umbilicus="", flip=0)
    for kv in a[6:]:
        k, v = kv.split("=", 1)
        if k not in opt:
            raise SystemExit(f"tifxyz_direct.py: unknown setting {k!r}")
        opt[k] = type(opt[k])(v)
    from PIL import Image
    X, Y, Z = [np.asarray(Image.open(f"{tdir}/{c}.tif"), np.float64) for c in "xyz"]
    step = int(round(1.0 / float(json.load(open(f"{tdir}/meta.json"))["scale"][0])))
    ok = (X > 0) & (Y > 0) & (Z > 0)
    near = ndi.distance_transform_edt(~ok, return_distances=False, return_indices=True)
    G = [A[tuple(near)] for A in (Z, Y, X)]                       # holes filled with the nearest value, for the spline only
    pad = 2                                                       # two more pixels all round, for the tangents at the edge
    rr = np.arange(r0 - pad, r0 + n + pad, dtype=np.float64); cc = np.arange(c0 - pad, c0 + n + pad, dtype=np.float64)
    R, C = np.meshgrid(rr, cc, indexing="ij")
    P = np.stack([ndi.map_coordinates(A, [R / step, C / step], order=3, mode="nearest") for A in G], -1)       # (.., 3) = z, y, x
    good = ndi.map_coordinates(ok.astype(np.float32), [R / step, C / step], order=1, mode="constant", cval=0.0) > 0.999
    Tr, Tc = np.gradient(P, axis=0), np.gradient(P, axis=1)
    N = np.cross(Tr, Tc)
    N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-12
    sl = (slice(pad, pad + n), slice(pad, pad + n))
    P, N, good, Tr, Tc = P[sl], N[sl], good[sl], Tr[sl], Tc[sl]
    if not good.any():
        raise SystemExit("tifxyz_direct.py: no surface in that piece; nothing was written.")
    info = dict(tifxyz=os.path.basename(tdir), row0=r0, col0=c0, size_px=n, grid_step_px=step, on_piece=float(good.mean()))
    if opt["umbilicus"]:
        um = json.load(open(opt["umbilicus"]))["control_points"]
        uz = np.array([p["z"] for p in um], float); o = np.argsort(uz)
        uz, ux, uy = uz[o], np.array([p["x"] for p in um], float)[o], np.array([p["y"] for p in um], float)[o]
        oy, ox = P[..., 1] - np.interp(P[..., 0], uz, uy), P[..., 2] - np.interp(P[..., 0], uz, ux)
        dot = (N[..., 1] * oy + N[..., 2] * ox) / (np.hypot(oy, ox) + 1e-12)
        sign = 1.0 if np.median(dot[good]) >= 0 else -1.0         # one sign for the whole piece: the sheet is one side of one winding
        N = N * sign
        info.update(grid_normal_points="outward" if sign > 0 else "inward", normal_dot_outward_median=float(np.median(sign * dot[good])),
                    normal_dot_outward_p5=float(np.percentile(sign * dot[good], 5)), distance_from_core_mm=[float(v) for v in np.percentile(np.hypot(oy, ox)[good] * VOXEL_UM / 1e3, (5, 50, 95))])
    if int(opt["flip"]):
        N = -N
    info["layer_numbers_grow"] = ("outward" if not int(opt["flip"]) else "inward") if opt["umbilicus"] else "along the grid's own normal"
    lr, lc = np.linalg.norm(Tr, axis=-1)[good], np.linalg.norm(Tc, axis=-1)[good]
    info.update(pixel_size_voxels=dict(along_rows_median=float(np.median(lr)), along_columns_median=float(np.median(lc)),
                                       p5=float(np.percentile(np.concatenate([lr, lc]), 5)), p95=float(np.percentile(np.concatenate([lr, lc]), 95))),
                scan_box_full=dict(z=[float(P[..., 0][good].min()), float(P[..., 0][good].max())], y=[float(P[..., 1][good].min()), float(P[..., 1][good].max())],
                                   x=[float(P[..., 2][good].min()), float(P[..., 2][good].max())]))
    mid = P[good].mean(0)
    P = np.where(good[..., None], P, mid)                         # blank pixels: parked at the piece's middle, so that the scan box stays tight
    N = np.where(good[..., None], N, np.array([0.0, 1.0, 0.0]))
    os.makedirs(out, exist_ok=True)
    mask = good.astype(np.uint8)
    np.savez_compressed(f"{out}/xyz.npz", z=P[..., 0].astype(np.float32), y=P[..., 1].astype(np.float32), x=P[..., 2].astype(np.float32),
                        nz=N[..., 0].astype(np.float32), ny=N[..., 1].astype(np.float32), nx=N[..., 2].astype(np.float32), mask=mask,
                        pixel_um=VOXEL_UM, step_um=VOXEL_UM, snap_offset=np.zeros((n, n), np.float32))
    np.save(f"{out}/mask.npy", mask)
    Rs, Cs = R[sl], C[sl]
    np.savez_compressed(f"{out}/published_rc.npz", row=Rs.astype(np.float32), col=Cs.astype(np.float32),
                        our_surface_minus_published_along_our_normal=np.zeros((n, n), np.float32), nearest_distance=np.zeros((n, n), np.float32))
    json.dump(info, open(f"{out}/direct.json", "w"), indent=1)
    b = info["scan_box_full"]
    say(f"{out}: {n} x {n} px from published pixel ({r0}, {c0}); on the piece {good.mean():.1%}; scan z {b['z'][0]:.0f}-{b['z'][1]:.0f}, y {b['y'][0]:.0f}-{b['y'][1]:.0f}, "
        f"x {b['x'][0]:.0f}-{b['x'][1]:.0f}; one pixel = {info['pixel_size_voxels']['along_rows_median']:.3f} x {info['pixel_size_voxels']['along_columns_median']:.3f} voxels; "
        f"layer numbers grow {info['layer_numbers_grow']}" + (f" (the grid's own normal points {info['grid_normal_points']})" if opt["umbilicus"] else ""))


if __name__ == "__main__":
    main()
