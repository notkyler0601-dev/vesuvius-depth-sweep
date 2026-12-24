"""Does a traced sheet pass beneath itself?  Where ink is found one layer deeper than the traced surface, is that layer
another turn of the same traced sheet (so that the sheet's own picture shows that ink too, one turn further on), or
a layer the sheet never follows?  Measured on the surface file alone.

  sheet_turns.py <tifxyz dir> <centre line json> [blocks=<..._blocks.npz of tools/sheet_compose.py>] [step=20]
                 [lo=6] [hi=22] [reach=60] [squares=<file>[,<file>...]] [size=1157]

For every point of the surface: its normal (from the grid, pointing away from the centre line), and the other points
of the same surface that lie within 15 voxels sideways of the line along that normal but far away along the grid (more
than 3,000 pixels along the sheet or 1,200 across it): another turn.  Their signed distance along the normal says how
far the sheet's own neighbouring turns are, toward the core and outward.  With blocks=, the blocks of the whole-sheet
read are counted by where they are lit (at the surface, deeper, both, neither; the same counts and deeper centres as
tools/sheet_compose.py prints) and, for each kind, beneath how many the sheet's own next turn lies <lo> to <hi> voxels
toward the core (beneath half or more of the block's points).  With squares= (lines "<id> <row0> <col0> ...", corners in
pixels of the flat picture), the same share is printed for every named square of <size> pixels.

Run as  .venv/bin/python -I tools/sheet_turns.py ...
"""
import json
import sys

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

Image.MAX_IMAGE_PIXELS = None


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    o = dict(step="20", lo="6", hi="22", reach="60", blocks="", squares="", size="1157")
    o.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 2:
        raise SystemExit(__doc__)
    d, step, lo, hi, reach = a[0].rstrip("/"), int(o["step"]), float(o["lo"]), float(o["hi"]), float(o["reach"])
    X, Y, Z = [np.asarray(Image.open(f"{d}/{c}.tif"), np.float64) for c in "xyz"]
    ok = (X > 0) & (Y > 0) & (Z > 0)
    G = np.stack([X, Y, Z], -1)
    cp = json.load(open(a[1]))["control_points"]
    uz = np.array([p["z"] for p in cp]); q = np.argsort(uz)
    uz, ux, uy = uz[q], np.array([p["x"] for p in cp])[q], np.array([p["y"] for p in cp])[q]
    ii, jj = np.nonzero(ok)
    P = G[ii, jj]
    rad = np.stack([P[:, 0] - np.interp(P[:, 2], uz, ux), P[:, 1] - np.interp(P[:, 2], uz, uy), np.zeros(len(P))], 1)
    rad /= np.linalg.norm(rad, axis=1)[:, None]

    def diff(axis):                                   # tangent along one grid axis, from whichever neighbours exist
        t = np.zeros_like(G); n = np.zeros(ok.shape)
        sl = [slice(None)] * 2
        a_, b_ = list(sl), list(sl)
        a_[axis], b_[axis] = slice(1, None), slice(None, -1)
        both = ok[tuple(a_)] & ok[tuple(b_)]
        dv = (G[tuple(a_)] - G[tuple(b_)]) * both[..., None]
        t[tuple(a_)] += dv; n[tuple(a_)] += both
        t[tuple(b_)] += dv; n[tuple(b_)] += both
        return t, n
    (ti, ni), (tj, nj) = diff(0), diff(1)
    nrm = np.cross(ti[ii, jj], tj[ii, jj])
    ln = np.linalg.norm(nrm, axis=1)
    good = (ni[ii, jj] > 0) & (nj[ii, jj] > 0) & (ln > 0)
    nrm[good] /= ln[good][:, None]
    nrm[~good] = rad[~good]
    nrm *= np.sign((nrm * rad).sum(1))[:, None]       # outward
    print(f"{len(P)} points of the surface; the normal is taken from the grid on {100 * good.mean():.0f}% of them, else the direction away from the centre line")

    tree = cKDTree(P)
    near_in, near_out = np.full(len(P), np.nan), np.full(len(P), np.nan)
    far_j, far_i = 3000 // step, 1200 // step
    for s0 in range(0, len(P), 20000):
        for k, nb in enumerate(tree.query_ball_point(P[s0:s0 + 20000], reach)):
            p = s0 + k
            nb = np.asarray(nb)
            nb = nb[(np.abs(jj[nb] - jj[p]) > far_j) | (np.abs(ii[nb] - ii[p]) > far_i)]
            if len(nb) == 0:
                continue
            v = P[nb] - P[p]
            s = v @ nrm[p]
            s = s[np.linalg.norm(v - s[:, None] * nrm[p], axis=1) < 15]
            if (s < -2).any():
                near_in[p] = -s[s < -2].max()
            if (s > 2).any():
                near_out[p] = s[s > 2].min()
    fin, fout = np.isfinite(near_in), np.isfinite(near_out)
    pc = lambda v: "/".join(f"{np.percentile(v, x):.1f}" for x in (5, 25, 50, 75, 95))  # noqa: E731
    print(f"another turn of the same surface lies within {reach:.0f} voxels toward the core of {100 * fin.mean():.1f}% of the points, outward of {100 * fout.mean():.1f}%")
    print(f"distance to it toward the core, voxels (5th/25th/50th/75th/95th percentile): {pc(near_in[fin])}; outward: {pc(near_out[fout])}")
    under = fin & (near_in >= lo) & (near_in <= hi)
    print(f"the surface's own next turn lies {lo:.0f} to {hi:.0f} voxels toward the core of {100 * under.mean():.1f}% of the points")
    if o["blocks"]:
        b = np.load(o["blocks"])
        cen, valid, lit, kb = [int(c) for c in b["centres"]], b["valid"], b["lit"], int(b["block"])
        full, T = valid >= 0.9, 0.10
        top = lit[cen.index(0)] >= T
        deep = [int(c) for c in b["deep"]] if "deep" in b.files else [-12]
        dl = " to ".join(str(v) for v in sorted(-c for c in deep))
        low = np.max([lit[cen.index(c)] for c in deep if c in cen], axis=0) >= T
        Hb, Wb = valid.shape
        own, cnt = np.zeros((Hb, Wb)), np.zeros((Hb, Wb))
        bi, bj = (ii * step) // kb, (jj * step) // kb
        m = (bi < Hb) & (bj < Wb)
        np.add.at(own, (bi[m], bj[m]), under[m]); np.add.at(cnt, (bi[m], bj[m]), 1)
        beneath = own >= 0.5 * np.maximum(cnt, 1)
        print(f"{int(full.sum())} blocks of {kb} pixels with data on 90% or more; the sheet's own next turn lies {lo:.0f} to {hi:.0f} voxels toward the core beneath {100 * beneath[full].mean():.1f}% of them")
        kinds = (("lit at the surface only", top & ~low), (f"lit {dl} voxels deeper only", ~top & low), ("lit at both", top & low), ("lit at neither", ~top & ~low))
        for name, k in kinds:
            k = k & full
            print(f"  {name}: {100 * k.sum() / full.sum():.1f}% of the blocks; the sheet's own next turn lies beneath {100 * beneath[k].mean():.1f}% of these")
        dk = full & low
        print(f"  all blocks lit {dl} voxels deeper: {100 * dk.sum() / full.sum():.1f}% of the blocks; the sheet's own next turn lies beneath {100 * beneath[dk].mean():.1f}% of these")
    seen = set()
    for f in [v for v in o["squares"].split(",") if v]:
        for ln_ in open(f):
            w = ln_.split()
            if len(w) < 3 or ln_.startswith("#") or w[0] in seen:
                continue
            seen.add(w[0])
            r0, c0, S = int(w[1]), int(w[2]), int(o["size"])
            m = (ii * step >= r0) & (ii * step < r0 + S) & (jj * step >= c0) & (jj * step < c0 + S)
            if m.any():
                print(f"square {w[0]}: the sheet's own next turn lies {lo:.0f} to {hi:.0f} voxels toward the core beneath {100 * under[m].mean():.0f}% of its points, "
                      f"within {reach:.0f} voxels beneath {100 * fin[m].mean():.0f}%")


if __name__ == "__main__":
    main()
