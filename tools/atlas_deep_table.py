"""The dataset's patches read one layer to either side of the traced layer (docs/ATLAS_SCREEN.md).

  atlas_deep_table.py <root> <scroll> <ids file | -> <centre line json | fit | json,fit> <out.tsv>
                      [neg=v3neg] [pos=v3pos] [own=reader-v3] [sure=0.3] [facing_only=0]

<root>/<scroll>/<id>/sq holds xyz.npz (the scan position and the unit normal of every pixel; layer numbers grow along
that normal), mask.npy, and the readings <neg> (centres below the traced layer), <pos> (centres above it) and <own>
(the second screen's, centres -6 to +6), as tools/atlas_read.py writes them.  `-` takes every id that has both
readings.  facing_only=1: no readings are needed and no table is written; only the facing counts and, with
`json,fit`, the test of the fit are printed (<out.tsv> is ignored).

Facing: out = the median over the piece of  normal . (direction away from the roll's centre line, in the scan's x-y
plane).  Above zero the normal points outward: the side toward the core is <neg>, and writing on a face that looks at
the core is read in order rev (fwd when the layer axis points inward, rev when outward).  Below zero:
<pos> and fwd.  |out| under <sure> is marked uncertain (sure = 0).

Centre line: a json with "control_points" (x, y, z per point), or `fit`: a straight line through the roll fitted to
the patches themselves (each patch's normal, drawn through its centre, should pass through the centre line; robust
least squares in the x-y plane), or `json,fit`: the json is used and the fit is compared with it (distance of the two
lines and how many patches change their facing), which is the test of the fit on a scroll that has both.

Columns of <out.tsv>: id cx cy cz r_mm out sure in_right in_wrong out_right out_wrong own_right own_wrong
  in_/out_   the side toward the core / away from it;  _right/_wrong  the reading order that fits a face looking at
  the core / the other order;  own_  the second screen's best run of three.  All are shares above one half on the
  inner part of the piece.
Prints counts at 5% and the medians.  Run as  .venv/bin/python -I tools/atlas_deep_table.py ...
"""
import glob
import json
import os
import sys

import numpy as np


def centre_line(path):
    c = json.load(open(path))
    cp = c["control_points"] if isinstance(c, dict) else c
    z = np.array([p["z"] for p in cp], float)
    o = z.argsort()
    return z[o], np.array([p["x"] for p in cp], float)[o], np.array([p["y"] for p in cp], float)[o]


def fit_line(P, N):
    """P: patch centres (x, y, z); N: in-plane parts of the patch normals (x, y), not normalised.
    Returns (a, b, z0, misfit): the centre at height z is a + b * (z - z0)."""
    L = np.hypot(N[:, 0], N[:, 1])
    ok = L > 0.5                                            # a normal that mostly runs along the roll says nothing
    t = np.stack([-N[:, 1] / np.maximum(L, 1e-6), N[:, 0] / np.maximum(L, 1e-6)], 1)
    z0 = float(np.median(P[ok, 2]))
    dz = (P[:, 2] - z0) / 1000.0
    A = np.stack([t[:, 0], t[:, 1], t[:, 0] * dz, t[:, 1] * dz], 1)
    b = t[:, 0] * P[:, 0] + t[:, 1] * P[:, 1]
    w = ok.astype(float)
    sol = None
    for _ in range(8):
        sol = np.linalg.lstsq(A * w[:, None], b * w, rcond=None)[0]
        r = A @ sol - b
        s = max(1.5 * float(np.median(np.abs(r[ok]))), 1.0)
        w = ok / (1.0 + (r / s) ** 2)
    r = A @ sol - b
    return sol[:2], sol[2:] / 1000.0, z0, float(np.median(np.abs(r[ok])))


def share(sq, name, order, best=False):
    f = f"{sq}/{name}/summary.json"
    if not os.path.exists(f):
        return None
    s = json.load(open(f))
    if best and "best3" in s and order in s["best3"]:
        return float(s["best3"][order]["above_half"])
    v = s.get(order + "_inner") or s.get(order)
    return None if v is None else float(v["above_half"])


def main():
    a = [x for x in sys.argv[1:] if "=" not in x]
    opt = dict(neg="v3neg", pos="v3pos", own="reader-v3", sure="0.3", facing_only="0")
    opt.update(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
    if len(a) != 5:
        raise SystemExit(__doc__)
    root, scroll, idsf, cl, out = a
    sure = float(opt["sure"])
    fonly = opt["facing_only"] == "1"
    if idsf == "-":
        ids = sorted(os.path.basename(os.path.dirname(os.path.dirname(f if fonly else os.path.dirname(f))))
                     for f in glob.glob(f"{root}/{scroll}/*/sq/xyz.npz" if fonly else f"{root}/{scroll}/*/sq/{opt['neg']}/summary.json"))
    else:
        ids = [l.split()[0] for l in open(idsf) if l.strip() and not l.startswith("#")]
    rows = []
    for i in ids:
        sq = f"{root}/{scroll}/{i}/sq"
        if not os.path.exists(sq + "/xyz.npz") or not os.path.exists(sq + "/mask.npy"):
            continue
        if not fonly and not (os.path.exists(f"{sq}/{opt['neg']}/summary.json") and os.path.exists(f"{sq}/{opt['pos']}/summary.json")):
            continue
        X = np.load(sq + "/xyz.npz")
        m = np.load(sq + "/mask.npy") == 1
        if m.shape != X["x"].shape:
            m = np.asarray(X["mask"]).astype(bool)
        m = m & np.isfinite(X["x"]) & np.isfinite(X["nx"])
        if m.sum() < 100:
            continue
        rows.append(dict(id=i, sq=sq, x=X["x"][m].astype(np.float64), y=X["y"][m].astype(np.float64),
                         z=X["z"][m].astype(np.float64), nx=X["nx"][m].astype(np.float64), ny=X["ny"][m].astype(np.float64)))
    if not rows:
        raise SystemExit(f"atlas_deep_table: no patch of {scroll} under {root} has both readings")
    P = np.array([[np.median(r["x"]), np.median(r["y"]), np.median(r["z"])] for r in rows])
    N = np.array([[np.mean(r["nx"]), np.mean(r["ny"])] for r in rows])

    def outs(cx_of, cy_of):
        o = []
        for r in rows:
            rx, ry = r["x"] - cx_of(r["z"]), r["y"] - cy_of(r["z"])
            d = np.maximum(np.hypot(rx, ry), 1e-6)
            o.append((float(np.median((r["nx"] * rx + r["ny"] * ry) / d)), float(np.median(d))))
        return np.array(o)

    kinds = cl.split(",")
    res = {}
    for k in kinds:
        if k == "fit":
            c0, c1, z0, mis = fit_line(P, N)
            res[k] = outs(lambda z: c0[0] + c1[0] * (z - z0), lambda z: c0[1] + c1[1] * (z - z0))
            print(f"fitted centre line of {scroll}: x {c0[0]:.0f}, y {c0[1]:.0f} at z {z0:.0f}; per 1000 voxels of z it moves "
                  f"{1000 * c1[0]:+.0f} in x, {1000 * c1[1]:+.0f} in y; median misfit {mis:.0f} voxels over {len(rows)} patches")
            fitted = (c0, c1, z0)
        else:
            cz, cx, cy = centre_line(k)
            res[k] = outs(lambda z: np.interp(z, cz, cx), lambda z: np.interp(z, cz, cy))
            given = (cz, cx, cy)
    if len(kinds) == 2 and "fit" in kinds:
        j = [k for k in kinds if k != "fit"][0]
        c0, c1, z0 = fitted
        cz, cx, cy = given
        zz = np.percentile(P[:, 2], [10, 50, 90])
        d = [float(np.hypot(c0[0] + c1[0] * (z - z0) - np.interp(z, cz, cx), c0[1] + c1[1] * (z - z0) - np.interp(z, cz, cy))) for z in zz]
        a_, b_ = res[j][:, 0], res["fit"][:, 0]
        both = (np.abs(a_) >= sure) & (np.abs(b_) >= sure)
        print(f"fit against the given centre line: {d[0]:.0f}, {d[1]:.0f}, {d[2]:.0f} voxels apart at the 10th, 50th and 90th "
              f"percentile of the patches' z; facing agrees on {int((np.sign(a_[both]) == np.sign(b_[both])).sum())} of {int(both.sum())} "
              f"patches that are certain in both ({int((np.abs(a_) >= sure).sum())} certain with the given line, {int((np.abs(b_) >= sure).sum())} with the fit)")
    if fonly:                                                # only the facing and the test of the fit were asked for
        o = res[kinds[0]][:, 0]
        print(f"{scroll}: {len(rows)} patches, facing certain on {int((np.abs(o) >= sure).sum())} (normal outward on {int((o >= sure).sum())}, inward on {int((o <= -sure).sum())})")
        return
    use = res[kinds[0]]
    tab = []
    for r, (o, rad) in zip(rows, use):
        outward = o > 0
        inn, outn = (opt["neg"], opt["pos"]) if outward else (opt["pos"], opt["neg"])
        right, wrong = ("rev", "fwd") if outward else ("fwd", "rev")
        v = dict(in_right=share(r["sq"], inn, right), in_wrong=share(r["sq"], inn, wrong),
                 out_right=share(r["sq"], outn, right), out_wrong=share(r["sq"], outn, wrong),
                 own_right=share(r["sq"], opt["own"], right, True), own_wrong=share(r["sq"], opt["own"], wrong, True))
        tab.append((r["id"], np.median(r["x"]), np.median(r["y"]), np.median(r["z"]), rad * 0.001, o, int(abs(o) >= sure), v))
    cols = ["in_right", "in_wrong", "out_right", "out_wrong", "own_right", "own_wrong"]
    with open(out + ".new", "w") as f:
        f.write("id\tcx\tcy\tcz\tr_kvx\tout\tsure\t" + "\t".join(cols) + "\n")
        for i, x, y, z, rad, o, s, v in tab:
            f.write(f"{i}\t{x:.0f}\t{y:.0f}\t{z:.0f}\t{rad:.3f}\t{o:+.3f}\t{s}\t" + "\t".join("" if v[c] is None else f"{v[c]:.4f}" for c in cols) + "\n")
    os.replace(out + ".new", out)
    cert = [t for t in tab if t[6]]
    print(f"{scroll}: {len(tab)} patches with both readings, facing certain on {len(cert)} (normal outward on {sum(t[5] > 0 for t in cert)})")
    for c in cols:
        v = np.array([t[7][c] for t in cert if t[7][c] is not None])
        if len(v):
            print(f"   {c:10s} at 5% or more: {int((v >= 0.05).sum()):4d} of {len(v)} ({100 * float((v >= 0.05).mean()):.0f}%), at 10%: {int((v >= 0.10).sum()):4d}, "
                  f"median {100 * float(np.median(v)):.2f}%")


if __name__ == "__main__":
    main()
