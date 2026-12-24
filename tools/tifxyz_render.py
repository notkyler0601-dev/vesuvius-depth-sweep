"""Render a tile of a PUBLISHED surface (a "tifxyz" grid of a segment in the public bucket) with this project's own
renderer, so that the renderer can be tested on a scroll where the ink is known.

  tifxyz_render.py <tifxyz_dir> <volume_zarr_url> <row> <col> <out_dir> <chunk_cache_dir> [size_cm=1.0] [key=value ...]

<tifxyz_dir>      x.tif, y.tif, z.tif (scan coordinates of the traced surface, one grid point every 1/scale pixels of
                  the published flat picture; -1 where there is no surface) and meta.json with "scale"
<volume_zarr_url> the full-resolution scan of that scroll (zarr v2, level 0, 128^3 chunks of raw 8-bit values)
<row> <col>       centre of the tile, in pixels of the published flat picture (the picture the grid belongs to)
<chunk_cache_dir> where downloaded chunks of that scan are kept (a folder of its own, not the PHerc1218 cache)
key=value         passed on to window_render.py unchanged (snap=5, max_gb=..., pictures=0, ...)
codec=blosc       the volume's chunks are blosc frames (the reconstructions published in December 2026); not passed on

What this file does itself is only the translation of the surface:
 1. The published grid is read with PIL as plain numbers (nothing in the files is executed).
 2. window_render.py wants a surface as a height map in level-1 scan coordinates: the scan y of the sheet for every
    (slice z, column x), as the layer files of along_assemble.py give it.  So the tile must lie where the sheet is the
    lower side of the roll (its normal mostly along +y); the tool stops if it is not.  The grid is made finer between
    its points (cubic spline, every <fine> published pixels, default 4).  Points where the y part of the sheet's unit
    normal is below <steep> (default 0.25; 0.6 means a slope of 1.33) are dropped, and of the rest only the connected
    part that holds the tile centre is kept: a traced sheet can have creases that are cliffs in a height map, and those
    then become edges of the piece, as holes are on our own layers.  The y of the kept points is interpolated onto the
    regular level-1 (z, x) grid (linear, on triangles).  A level-1 pixel counts as "verified" where a kept surface
    point lies within <near> level-1 pixels (default 3).
    The result is saved as <out_dir>/layer_from_tifxyz.npz with the keys window_render.py reads (y, verified, z0, x0).
 3. window_render.main() is then called exactly as from the command line.  Smoothing, the snap, the true-length grid,
    the 3D normals, the sampling of the scan and every file it writes are its own code, unchanged.  The only thing
    replaced is the address the chunks come from (sheet_fullres.VOL) and the cache folder.
 4. Afterwards every pixel of the render is given its place in the published flat picture: the published surface
    point nearest to it in the scan (3D), refined with the local tangents.  Saved as <out_dir>/published_rc.npz
    (row, col, and the distance between our surface point and the published surface along our normal), which is how
    render_control_compare.py lines our pictures up with the published ones.  <out_dir>/tifxyz_render.json keeps the
    numbers printed here.

Run as  .venv/bin/python -I -u tools/tifxyz_render.py ...
"""
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)                       # our own tools folder (the -I flag leaves it out)
import sheet_fullres  # noqa: E402
import window_render  # noqa: E402

L1_PER_CM = 1e4 / window_render.L1_UM


def say(*a):
    print(*a, flush=True)


def read_grid(d):
    """The published surface grid: (z, y, x) arrays in scan voxels, where it is valid, and pixels per grid step."""
    from PIL import Image
    X, Y, Z = [np.asarray(Image.open(f"{d}/{c}.tif"), np.float64) for c in "xyz"]
    step = int(round(1.0 / float(json.load(open(f"{d}/meta.json"))["scale"][0])))
    ok = (X > 0) & (Y > 0) & (Z > 0)
    near = ndi.distance_transform_edt(~ok, return_distances=False, return_indices=True)
    G = [A[tuple(near)] for A in (Z, Y, X)]                    # holes filled with the nearest value, for the spline only
    return G, ok, step


def surface_at(G, ok, step, r, c):
    """Scan (z, y, x) of published pixels (r, c): cubic spline through the grid.  Also whether all four grid points
    around the pixel exist."""
    u, v = np.asarray(r, np.float64) / step, np.asarray(c, np.float64) / step
    P = np.stack([ndi.map_coordinates(A, [u, v], order=3, mode="nearest") for A in G])
    good = ndi.map_coordinates(ok.astype(np.float32), [u, v], order=1, mode="constant", cval=0.0) > 0.999
    return P, good


def lattice(G, ok, step, R0, C0, half, fine):
    """A fine lattice of published surface points around (R0, C0): rows, cols, points (3, a, b), validity, unit normals."""
    rr = np.arange(R0 - half, R0 + half + 1, fine, dtype=np.float64)
    cc = np.arange(C0 - half, C0 + half + 1, fine, dtype=np.float64)
    r, c = np.meshgrid(rr, cc, indexing="ij")
    P, good = surface_at(G, ok, step, r, c)
    Tr = np.gradient(P, fine, axis=1); Tc = np.gradient(P, fine, axis=2)          # tangents per published pixel
    N = np.cross(Tr, Tc, axis=0); N /= np.maximum(np.linalg.norm(N, axis=0), 1e-9)
    return r, c, P, good, N, Tr, Tc


def main():
    a = sys.argv
    if len(a) < 7:
        raise SystemExit(__doc__)
    tdir, vol, R0, C0, out, cache = a[1].rstrip("/"), a[2].rstrip("/"), float(a[3]), float(a[4]), a[5].rstrip("/"), a[6].rstrip("/")
    rest = a[7:]
    size_cm = float(rest[0]) if rest and "=" not in rest[0] else 1.0
    own = dict(fine=4, near=3.0, margin=48, steep=0.25, codec="")
    passed = []
    for kv in rest:
        if "=" in kv:
            k, v = kv.split("=", 1)
            if k in ("fine", "near", "steep", "codec"):
                own[k] = type(own[k])(v)
            else:
                if k == "margin":
                    own[k] = int(v)
                passed.append(kv)
    os.makedirs(out, exist_ok=True); os.makedirs(cache, exist_ok=True)
    G, ok, step = read_grid(tdir)
    say(f"published grid: {ok.shape[0]} x {ok.shape[1]} points, one every {step} px of the flat picture; {ok.mean():.1%} of them hold a surface point")

    # 1. where the tile sits
    p0, good0 = surface_at(G, ok, step, np.array([R0]), np.array([C0]))
    if not good0[0]:
        raise SystemExit("tifxyz_render.py: the published grid has no surface at that pixel; nothing was written.")
    z0f, y0f, x0f = (float(v) for v in p0[:, 0])
    cz, cx = int(round((z0f - 0.5) / 2)), int(round((x0f - 0.5) / 2))               # level-1 centre (full = 2 * level-1 + 0.5)
    n = int(round(size_cm * L1_PER_CM)); margin = own["margin"]; pad = 8
    side = n + 2 * (margin + pad)
    za, xa = cz - n // 2 - margin - pad, cx - n // 2 - margin - pad
    half = own["fine"] * int(np.ceil(1.6 * (n + 2 * margin + 2 * pad) / own["fine"]))   # published pixels to each side: enough for a steep patch
    r, c, P, good, N, Tr, Tc = lattice(G, ok, step, R0, C0, half, own["fine"])
    ic, jc = r.shape[0] // 2, r.shape[1] // 2
    n0 = N[:, ic, jc]
    sgn = 1.0 if n0[1] >= 0 else -1.0
    say(f"tile centre: published pixel ({R0:g}, {C0:g}) = scan z {z0f:.0f}, y {y0f:.0f}, x {x0f:.0f} (full resolution); "
        f"surface normal there (z, y, x) = {sgn * n0[0]:+.2f}, {sgn * n0[1]:+.2f}, {sgn * n0[2]:+.2f}")
    if abs(n0[1]) < min(0.8, max(own["steep"], 0.5)):      # 0.8 with the default steep; as steep as the caller allows otherwise
        raise SystemExit("tifxyz_render.py: at this pixel the sheet's normal is not mostly along scan y, so the sheet is not a height map "
                         "over (slice, column) there, which is what window_render.py needs.  Pick a pixel on the lower or upper side of the roll.")
    use = good & (sgn * N[1] > own["steep"])                                        # one side of the roll only, not too steep
    lab, k = ndi.label(use)
    use = lab == lab[ic, jc]                                                         # the connected part that holds the centre
    zs, ys, xs = [(P[i][use] - 0.5) / 2 for i in range(3)]                           # level-1 coordinates
    say(f"surface points used: {use.sum()} (every {own['fine']} published px), slices {zs.min():.0f}-{zs.max():.0f}, columns {xs.min():.0f}-{xs.max():.0f} (level 1)")
    zz, xx = np.mgrid[za:za + side, xa:xa + side].astype(np.float64)
    y = LinearNDInterpolator(np.stack([zs, xs], 1), ys)(zz, xx)
    dist = cKDTree(np.stack([zs, xs], 1)).query(np.stack([zz.ravel(), xx.ravel()], 1))[0].reshape(zz.shape)
    verified = np.isfinite(y) & (dist <= own["near"])
    y = np.where(np.isfinite(y), y, float(np.nanmedian(y)))
    layer = f"{out}/layer_from_tifxyz.npz"
    np.savez_compressed(layer, y=y.astype(np.float32), verified=verified, z0=za, x0=xa)
    gz, gx = np.gradient(np.where(verified, y, np.nan))
    win = (slice(margin + pad, margin + pad + n), slice(margin + pad, margin + pad + n))
    slope = dict(across_p5_p95=[float(v) for v in np.nanpercentile(gx[win], (5, 95))], along_p5_p95=[float(v) for v in np.nanpercentile(gz[win], (5, 95))])
    say(f"height map: {side} x {side} level-1 px from slice {za}, column {xa}; verified {verified.mean():.1%} of it, {verified[win].mean():.1%} of the window; "
        f"slope of the sheet across (5th to 95th percentile) {slope['across_p5_p95'][0]:+.2f} to {slope['across_p5_p95'][1]:+.2f}, along {slope['along_p5_p95'][0]:+.2f} to {slope['along_p5_p95'][1]:+.2f}")

    # 2. our renderer, unchanged, on the other scroll's scan
    sheet_fullres.VOL = vol
    sheet_fullres.VOL_CODEC = own["codec"]
    sys.argv = ["window_render.py", layer, str(cz), str(cx), out, f"{size_cm:g}", f"cache={cache}"] + passed
    say("calling window_render.py " + " ".join(sys.argv[1:]))
    window_render.main()

    # 3. where every pixel of the render lies in the published flat picture
    d = np.load(f"{out}/xyz.npz")
    Q = np.stack([d["z"], d["y"], d["x"]], -1).astype(np.float64)                    # (N, N, 3)
    nrm = np.stack([d["nz"], d["ny"], d["nx"]], -1).astype(np.float64)
    pts = np.moveaxis(P, 0, -1)[good]
    idx = np.flatnonzero(good.ravel())
    dd, j = cKDTree(pts).query(Q.reshape(-1, 3))
    j = idx[j]
    p = np.moveaxis(P, 0, -1).reshape(-1, 3)[j]; tr = np.moveaxis(Tr, 0, -1).reshape(-1, 3)[j]; tc = np.moveaxis(Tc, 0, -1).reshape(-1, 3)[j]
    delta = Q.reshape(-1, 3) - p
    a11, a12, a22 = (tr * tr).sum(1), (tr * tc).sum(1), (tc * tc).sum(1)
    b1, b2 = (tr * delta).sum(1), (tc * delta).sum(1)
    det = a11 * a22 - a12 ** 2
    dr, dc = (a22 * b1 - a12 * b2) / det, (a11 * b2 - a12 * b1) / det
    lim = 1.5 * own["fine"]
    dr, dc = np.clip(dr, -lim, lim), np.clip(dc, -lim, lim)
    off = delta - dr[:, None] * tr - dc[:, None] * tc                                 # what is left: off the published surface
    along = (off * nrm.reshape(-1, 3)).sum(1)                                         # along OUR normal (+ = toward larger layer numbers)
    shape = Q.shape[:2]
    row, col = (r.ravel()[j] + dr).reshape(shape), (c.ravel()[j] + dc).reshape(shape)
    m = d["mask"] == 1
    np.savez_compressed(f"{out}/published_rc.npz", row=row.astype(np.float32), col=col.astype(np.float32),
                        our_surface_minus_published_along_our_normal=along.reshape(shape).astype(np.float32), nearest_distance=dd.reshape(shape).astype(np.float32))
    ours_minus = along.reshape(shape)[m]
    # which way is out: the roll's middle taken as the middle of the whole traced sheet (x, y)
    mid = np.array([np.mean(G[1][ok]), np.mean(G[2][ok])])
    c0 = np.array([y0f, x0f]) - mid
    outward = float((nrm[shape[0] // 2, shape[1] // 2][1:] * c0).sum() / np.linalg.norm(c0))
    # is the render mirrored against the published picture?  (sign of the map from our (row, col) to theirs)
    Jr = np.gradient(row, axis=0)[m].mean(), np.gradient(row, axis=1)[m].mean()
    Jc = np.gradient(col, axis=0)[m].mean(), np.gradient(col, axis=1)[m].mean()
    jdet = float(Jr[0] * Jc[1] - Jr[1] * Jc[0])
    turn = float(np.degrees(np.arctan2(Jc[0] - Jr[1], Jr[0] + Jc[1]))) if jdet > 0 else float(np.degrees(np.arctan2(Jc[0] + Jr[1], Jr[0] - Jc[1])))
    info = dict(tifxyz=os.path.basename(tdir), volume=vol, centre_published_px=[R0, C0], centre_scan_full=[z0f, y0f, x0f], centre_l1=[cz, cx], size_cm=size_cm,
                grid_step_px=step, fine_px=own["fine"], near_l1=own["near"], steep=own["steep"], slope=slope, verified_share_of_window=float(verified[win].mean()),
                normal_at_centre_zyx=[float(sgn * v) for v in n0], our_layer_axis_dot_outward_at_centre=outward,
                published_px_per_our_px=float(np.sqrt(abs(jdet))), mirrored_against_published=bool(jdet < 0), turned_against_published_deg=turn,
                our_surface_minus_published_voxels=dict(median=float(np.median(ours_minus)), p5=float(np.percentile(ours_minus, 5)), p95=float(np.percentile(ours_minus, 95)),
                                                        mean_abs=float(np.abs(ours_minus).mean())),
                published_rows=[float(row[m].min()), float(row[m].max())], published_cols=[float(col[m].min()), float(col[m].max())])
    json.dump(info, open(f"{out}/tifxyz_render.json", "w"), indent=1)
    say(f"placed in the published picture: rows {info['published_rows'][0]:.0f}-{info['published_rows'][1]:.0f}, columns {info['published_cols'][0]:.0f}-{info['published_cols'][1]:.0f}; "
        f"one of our pixels = {info['published_px_per_our_px']:.3f} published px; {'MIRRORED' if jdet < 0 else 'not mirrored'} against the published picture, turned by {turn:+.0f} degrees")
    say(f"our surface against the published one, along our normal (+ = our larger layer numbers): median {info['our_surface_minus_published_voxels']['median']:+.2f} voxels "
        f"(5th to 95th percentile {info['our_surface_minus_published_voxels']['p5']:+.2f} to {info['our_surface_minus_published_voxels']['p95']:+.2f})")
    say(f"our layer axis at the centre points {'OUTWARD' if outward > 0 else 'INWARD'} (dot product with 'away from the middle of the traced sheet' {outward:+.2f})")


if __name__ == "__main__":
    main()
