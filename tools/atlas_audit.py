"""Our own squares checked against the traced sheets of ATLAS-15k: is a square of this
project on one sheet, where somebody else's tracing knows the sheets?

  atlas_audit.py <file with our square dirs> <file with patch square dirs> <out.tsv> [near=4] [far=20]

Both kinds of folder hold xyz.npz (scan position of every pixel) and mask.npy.  For every pair of a square and a
patch whose boxes touch: of the patch's points, the share within <near> voxels of our surface (on our sheet) and the
share between <near> and <far> (beside our surface: a neighbouring sheet, or our surface leaving the sheet).  Pairs
are written when a fifth or more of the patch lies within <far>.  Reading it: a square that keeps to one sheet meets
patches that are either almost all "on" (the same sheet) or almost all "beside" (the next sheet); a square that slips
from sheet to sheet meets patches that are part on, part beside.  Columns: square, patch, on, beside, median distance
of the points within <far>, and where they exist the lit shares of both (more lit order) for the same model.

Run as  .venv/bin/python -I tools/atlas_audit.py ...
"""
import json
import os
import sys

import numpy as np
from scipy.spatial import cKDTree


def lit_of(d, model="reader-v3"):
    out = []
    for o in ("fwd", "rev"):
        f = f"{d}/{model}/mean_{o}.npy"
        if not os.path.exists(f):
            return float("nan")
        a = np.load(f); m = np.load(f"{d}/mask.npy") == 1
        out.append(float((a[m] > 0.5).mean()) if m.any() else 0.0)
    return max(out)


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) < 3:
        raise SystemExit(__doc__)
    near, far = float(opt.get("near", 4)), float(opt.get("far", 20))
    squares = [l.strip().rstrip("/") for l in open(a[0]) if l.strip()]
    patches = [l.strip().rstrip("/") for l in open(a[1]) if l.strip()]
    PQ = []
    for d in patches:
        if not os.path.exists(f"{d}/xyz.npz"):
            continue
        Y = np.load(f"{d}/xyz.npz"); m = (Y["mask"] == 1)[::4, ::4]
        Q = np.stack([Y["x"][::4, ::4], Y["y"][::4, ::4], Y["z"][::4, ::4]], -1)[m]
        if len(Q) >= 500:
            PQ.append((d, Q, Q.min(0), Q.max(0)))
    print(f"{len(PQ)} patches, {len(squares)} squares")
    n = 0
    with open(a[2] + ".new", "w") as f:
        f.write("square\tpatch\ton\tbeside\tmedian_distance\tsquare_lit\tpatch_lit\n")
        for sq in squares:
            if not os.path.exists(f"{sq}/xyz.npz"):
                continue
            X = np.load(f"{sq}/xyz.npz"); m = (np.load(f"{sq}/mask.npy") == 1)[::3, ::3]
            P = np.stack([X["x"][::3, ::3], X["y"][::3, ::3], X["z"][::3, ::3]], -1)[m]
            if len(P) < 1000:
                continue
            lo, hi = P.min(0) - far, P.max(0) + far
            tree = None
            for d, Q, qlo, qhi in PQ:
                if (qhi < lo).any() or (qlo > hi).any():
                    continue
                if tree is None:
                    tree = cKDTree(P)
                dist, _ = tree.query(Q, distance_upper_bound=far)
                ok = np.isfinite(dist)
                if ok.mean() < 0.2:
                    continue
                name = "/".join(sq.split("/")[-4:]).replace("/sq/", "/")
                f.write(f"{name}\t{d.split('/')[-2]}\t{(dist <= near).mean():.3f}\t{(ok & (dist > near)).mean():.3f}\t{np.median(dist[ok]):.1f}\t{lit_of(sq):.4f}\t{lit_of(d):.4f}\n")
                n += 1
    os.replace(a[2] + ".new", a[2])
    print(f"{n} pairs -> {a[2]}")


if __name__ == "__main__":
    main()
