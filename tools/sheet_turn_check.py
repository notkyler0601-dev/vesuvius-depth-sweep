"""Where a traced sheet passes beneath itself: does the read at a depth show what the published picture shows one turn
further on?  A check of a deeper read that needs no sharper scan and no second model.

  sheet_turn_check.py <tifxyz dir that was read> <tifxyz dir as published> <our picture at the depth (tif)>
                      <our picture at the surface (tif)> <published picture (tif)> <data mask (tif, zero = no data)>
                      [centre=<centre line json>] [offset=-12] [step=20] [window=48] [tol=3] [shift=400]
                      [far_cols=3000] [far_rows=1200] [counts=0] [out=<json>]

For every grid point p of the surface that was read: q = p moved <offset> voxels along the grid's own normal (rows x
columns on coordinates in the order z, y, x: the layer axis of tools/tifxyz_direct.py without a centre line), which is
where the stack of the read at that offset is centred.  p' = the place on the published surface, on another turn of the sheet (more than <far_cols> pixels
along the sheet or <far_rows> across it from p, the rule of tools/sheet_turns.py), whose surface passes within <tol>
voxels of q.  The place is taken from the grid point nearest to q and the tangents there, and must lie within one grid
step of that point.  Pictures are on the grid of the published flat picture: grid point (i, j) is pixel (i, j) * step.

Compared, as means over a window of <window> pixels (only where both windows lie on the data mask, which is where the
sheet was read, on 90% or more):
  r1   our picture at the depth round p   against   the published picture round p'
  (a)  our picture at the depth round p   against   the published picture round p        (the same place)
  (b)  our picture at the surface round p against   the published picture round p'
  (c)  our picture at the depth round p   against   the published picture round p' moved <shift> columns, either way
and r1 by how far q lies from the other turn's surface along that turn's normal, in bins of one voxel.  With counts=1 only the matching is
done and counted; no picture is opened.

Run as  .venv/bin/python -I tools/sheet_turn_check.py ...
"""
import json
import sys

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

Image.MAX_IMAGE_PIXELS = None


def surface(d):
    X, Y, Z = [np.asarray(Image.open(f"{d}/{c}.tif"), np.float64) for c in "xyz"]
    ok = (X > 0) & (Y > 0) & (Z > 0)
    G = np.stack([X, Y, Z], -1)

    def diff(axis):                                   # tangent per grid step along one axis, from the neighbours that exist
        t = np.zeros_like(G); n = np.zeros(ok.shape)
        a_, b_ = [slice(None)] * 2, [slice(None)] * 2
        a_[axis], b_[axis] = slice(1, None), slice(None, -1)
        both = ok[tuple(a_)] & ok[tuple(b_)]
        dv = (G[tuple(a_)] - G[tuple(b_)]) * both[..., None]
        t[tuple(a_)] += dv; n[tuple(a_)] += both
        t[tuple(b_)] += dv; n[tuple(b_)] += both
        return t / np.maximum(n, 1)[..., None], n
    (ti, ni), (tj, nj) = diff(0), diff(1)
    nrm = np.cross(tj, ti)                            # = rows x columns on (z, y, x), the sign tools/tifxyz_direct.py uses
    ln = np.linalg.norm(nrm, axis=-1)
    good = ok & (ni > 0) & (nj > 0) & (ln > 0)
    nrm[good] /= ln[good][:, None]
    return G, good, ti, tj, nrm


def window_mean(a, m, r, c, w):
    """Mean of picture a over the w x w window round (r, c) where the mask m is set, and the share of the window set."""
    h = w // 2
    r0, c0 = int(round(r)) - h, int(round(c)) - h
    if r0 < 0 or c0 < 0 or r0 + w > a.shape[0] or c0 + w > a.shape[1]:
        return np.nan, 0.0
    mm = m[r0:r0 + w, c0:c0 + w]
    k = int(mm.sum())
    return (float(a[r0:r0 + w, c0:c0 + w][mm].mean()) if k else np.nan), k / float(w * w)


def corr(x, y):
    x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
    k = np.isfinite(x) & np.isfinite(y)
    if k.sum() < 10 or x[k].std() == 0 or y[k].std() == 0:
        return float("nan"), int(k.sum())
    return float(np.corrcoef(x[k], y[k])[0, 1]), int(k.sum())


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    o = dict(centre="", offset="-12", step="20", window="48", tol="3", shift="400", far_cols="3000", far_rows="1200", counts="0", out="")
    o.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 6:
        raise SystemExit(__doc__)
    read_dir, pub_dir, f_deep, f_surf, f_pub, f_mask = [v.rstrip("/") for v in a]
    off, step, w, tol, shift = float(o["offset"]), int(o["step"]), int(o["window"]), float(o["tol"]), int(o["shift"])
    Gr, goodr, _, _, nr = surface(read_dir)
    Gp, goodp, tpi, tpj, npn = surface(pub_dir)
    info = dict(offset=off, step=step, window=w, tol=tol, shift=shift, points_read=int(goodr.sum()), points_published=int(goodp.sum()))
    if o["centre"]:
        cp = json.load(open(o["centre"]))["control_points"]
        uz = np.array([p["z"] for p in cp]); k = np.argsort(uz)
        uz, ux, uy = uz[k], np.array([p["x"] for p in cp])[k], np.array([p["y"] for p in cp])[k]
        P = Gr[goodr]
        rad = np.stack([P[:, 0] - np.interp(P[:, 2], uz, ux), P[:, 1] - np.interp(P[:, 2], uz, uy)], 1)
        out_share = float(((nr[goodr][:, :2] * rad).sum(1) > 0).mean())
        info["grid_normal_points_outward_share"] = out_share
        print(f"the grid's own normal points away from the centre line at {100 * out_share:.1f}% of the points, so an offset of {off:+.0f} is "
              f"{'toward the core' if (off < 0) == (out_share > 0.5) else 'outward'} there")
    ii, jj = np.nonzero(goodr)
    Q = Gr[ii, jj] + off * nr[ii, jj]
    pi, pj = np.nonzero(goodp)
    tree = cKDTree(Gp[pi, pj])
    K = 16
    dist, idx = tree.query(Q, k=K, distance_upper_bound=40.0)
    far_j, far_i = int(o["far_cols"]) // step, int(o["far_rows"]) // step
    best = np.full(len(Q), -1)
    for k in range(K):                                # the nearest point that lies on another turn
        ok = (best < 0) & np.isfinite(dist[:, k])
        cand = np.where(ok, idx[:, k], 0)
        other = ok & ((np.abs(pj[cand] - jj) > far_j) | (np.abs(pi[cand] - ii) > far_i))
        best[other] = cand[other]
    has = best >= 0
    b = best[has]
    v = Q[has] - Gp[pi[b], pj[b]]
    n2 = npn[pi[b], pj[b]]
    s = (v * n2).sum(1)                               # q lies this far from the other turn's surface, along that turn's normal
    lat = v - s[:, None] * n2
    t1, t2 = tpi[pi[b], pj[b]], tpj[pi[b], pj[b]]
    a11, a12, a22 = (t1 * t1).sum(1), (t1 * t2).sum(1), (t2 * t2).sum(1)
    b1, b2 = (t1 * lat).sum(1), (t2 * lat).sum(1)
    det = a11 * a22 - a12 * a12
    di = (b1 * a22 - b2 * a12) / np.where(det == 0, np.nan, det)
    dj = (b2 * a11 - b1 * a12) / np.where(det == 0, np.nan, det)
    keep = np.isfinite(di) & (np.abs(di) <= 1) & (np.abs(dj) <= 1) & (np.abs(s) <= tol)
    info.update(points_with_another_turn_within_40=int(has.sum()), points_matched=int(keep.sum()),
                grid_steps_from_the_nearest_point_p95=[float(np.percentile(np.abs(di[keep]), 95)), float(np.percentile(np.abs(dj[keep]), 95))] if keep.any() else None)
    print(f"{int(goodr.sum())} points of the surface that was read; another turn within 40 voxels of q at {int(has.sum())}; "
          f"its surface within {tol:.0f} voxels of q, and the place within one grid step of a grid point, at {int(keep.sum())} "
          f"({100 * keep.sum() / max(1, goodr.sum()):.1f}% of the points)")
    if int(o["counts"]) or not keep.any():
        if o["out"]:
            json.dump(info, open(o["out"], "w"), indent=1)
        return
    r, c = (ii[has][keep] * step).astype(np.float64), (jj[has][keep] * step).astype(np.float64)
    r2, c2 = (pi[b][keep] + di[keep]) * step, (pj[b][keep] + dj[keep]) * step
    sk = s[keep]
    deep, surf, pub = [np.asarray(Image.open(f)) for f in (f_deep, f_surf, f_pub)]
    if pub.ndim == 3:
        pub = pub[..., 0]
    if pub.dtype != np.uint8:
        pub = (pub.astype(np.float32) / (257.0 if pub.max() > 255 else 1.0)).astype(np.uint8)
    data = np.asarray(Image.open(f_mask)) > 0
    pubok = data                                      # the published picture has values off the surface too: one mask for both
    n = len(r)
    val = {k: np.full(n, np.nan) for k in ("deep_p", "surf_p", "pub_p", "pub_p2", "pub_p2_plus", "pub_p2_minus", "surf_p2")}
    for k in range(n):
        d_, f1 = window_mean(deep, data, r[k], c[k], w)
        p2, f2_ = window_mean(pub, pubok, r2[k], c2[k], w)
        if f1 < 0.9 or f2_ < 0.9:
            continue
        val["deep_p"][k], val["pub_p2"][k] = d_, p2
        x, f = window_mean(surf, data, r[k], c[k], w)
        val["surf_p"][k] = x if f >= 0.9 else np.nan
        x, f = window_mean(pub, pubok, r[k], c[k], w)
        val["pub_p"][k] = x if f >= 0.9 else np.nan
        x, f = window_mean(surf, data, r2[k], c2[k], w)
        val["surf_p2"][k] = x if f >= 0.9 else np.nan
        for name, dc in (("pub_p2_plus", shift), ("pub_p2_minus", -shift)):
            x, f = window_mean(pub, pubok, r2[k], c2[k] + dc, w)
            val[name][k] = x if f >= 0.9 else np.nan
    r1, n1 = corr(val["deep_p"], val["pub_p2"])
    ca, na = corr(val["deep_p"], val["pub_p"])
    cb, nb = corr(val["surf_p"], val["pub_p2"])
    cc1, nc1 = corr(val["deep_p"], val["pub_p2_plus"])
    cc2, nc2 = corr(val["deep_p"], val["pub_p2_minus"])
    co, no = corr(val["deep_p"], val["surf_p2"])
    info.update(r1=r1, n_r1=n1, control_same_place=ca, n_same_place=na, control_surface_read=cb, n_surface_read=nb,
                control_shift_plus=cc1, n_shift_plus=nc1, control_shift_minus=cc2, n_shift_minus=nc2,
                ours_at_depth_against_ours_at_surface_one_turn_on=co, n_ours=no)
    print(f"r1, our picture at {off:+.0f} round p against the published picture round p': {r1:+.3f} over {n1} points")
    print(f"(a) the published picture round p itself: {ca:+.3f} ({na} points)")
    print(f"(b) our picture at the surface round p against the published picture round p': {cb:+.3f} ({nb})")
    print(f"(c) the published picture round p' moved {shift} columns: {cc1:+.3f} ({nc1}) and {cc2:+.3f} ({nc2}) the other way")
    print(f"also: our picture at {off:+.0f} round p against our own picture at the surface round p': {co:+.3f} ({no})")
    bins = []
    for lo in range(-int(tol), int(tol)):
        m = (sk >= lo) & (sk < lo + 1)
        x, k = corr(val["deep_p"][m], val["pub_p2"][m])
        bins.append(dict(from_voxels=lo, to_voxels=lo + 1, r1=x, points=k))
        print(f"  q {lo:+d} to {lo + 1:+d} voxels from the other turn's surface, along its normal: r1 {x:+.3f} ({k} points)")
    info["r1_by_distance"] = bins
    if o["out"]:
        json.dump(info, open(o["out"], "w"), indent=1)


if __name__ == "__main__":
    main()
