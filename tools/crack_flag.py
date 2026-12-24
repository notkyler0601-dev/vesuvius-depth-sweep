"""Do the marks an ink model draws on a square sit on the gaps of the sheet's surface?  (A flag, not a verdict.)

  crack_flag.py <model> <square dir>[:fwd|rev|both] [...] [dark=0.10] [thr=0.5] [list=<file>] [tsv=<out.tsv>]
                [pool_min=0.02]

The test is the one another participant described in a public write-up; the code here is
this project's own, written from that description.  For a square:

  surface picture   the middle three layers of layers.npy, averaged
  dark pixels       the darkest <dark> share of the pixels on the piece (cracks, gaps and pores of the surface layer)
  ink shown         the model's map (<square>/<model>/mean_<order>.npy) above <thr>
  printed           the share of ink shown among the pixels on dark, 1-5, 6-10, 11-20, 21-40 and over 40 pixels from
                    the nearest dark pixel, and  near / far = the share within 5 pixels (dark ones included) over the
                    share more than 20 pixels away

On known text the write-up finds near / far between 0.5 and 1.5; on rows drawn by cracks 2.1 to 2.9; accepted text has
reached 2.0 where letters lie across a gap.  So: under 1.5 is consistent with text and proves nothing; 2 or more says
the marks sit on gaps.  A square with under 1% ink shown, or with under 2,000 pixels far from any dark pixel, gets no
ratio.  list= takes lines "<class> <name> <order> <square dir>" as the blind tests use.

Measured on known letters: on single square centimetres the ratio swings from 0.6 to 6.5, because the far
pixels are a few per cent of a piece and lie in one or two spots.  So a pooled ratio per class is printed as well
(pixels of all the class's faces with <pool_min> or more ink shown added up before the ratio is taken).
Run as  .venv/bin/python -I tools/crack_flag.py ...
"""
import os
import sys

import numpy as np
from scipy import ndimage

BINS = [(0, 0, "dark"), (1, 5, "1-5"), (6, 10, "6-10"), (11, 20, "11-20"), (21, 40, "21-40"), (41, 10 ** 9, "41+")]


def one(d, order, model, dark, thr):
    L = np.load(d + "/layers.npy", mmap_mode="r")
    mid = L.shape[0] // 2
    s = np.asarray(L[mid - 1:mid + 2]).astype(np.float32).mean(0)
    m = np.load(d + "/mask.npy") == 1
    a = np.load(f"{d}/{model}/mean_{order}.npy").astype(np.float32)
    if m.sum() < 5000:
        return None
    cut = np.quantile(s[m], dark)
    dk = m & (s <= cut)
    dist = np.rint(ndimage.distance_transform_edt(~dk)).astype(np.int64)
    ink = a > thr
    out = dict(pixels=int(m.sum()), ink=float(ink[m].mean()))
    for lo, hi, name in BINS:
        w = m & (dist >= lo) & (dist <= hi)
        out[name] = float(ink[w].mean()) if w.sum() >= 200 else float("nan")
    near, far = m & (dist <= 5), m & (dist > 20)
    out["far_px"] = int(far.sum())
    out["counts"] = (int(ink[near].sum()), int(near.sum()), int(ink[far].sum()), int(far.sum()))
    ok = out["ink"] >= 0.01 and far.sum() >= 2000 and ink[far].mean() > 0
    out["ratio"] = float(ink[near].mean() / ink[far].mean()) if ok else float("nan")
    return out


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if not a:
        raise SystemExit(__doc__)
    model, dark, thr = a[0], float(opt.get("dark", 0.10)), float(opt.get("thr", 0.5))
    lowest = float(opt.get("pool_min", 0.02))
    jobs = []
    for v in a[1:]:
        d, _, o = v.partition(":")
        jobs += [("-", d, x, d) for x in (("fwd", "rev") if o in ("", "both") else (o,))]
    if opt.get("list"):
        for l in open(opt["list"]):
            p = l.split()
            if len(p) >= 4 and not l.startswith("#"):
                jobs.append((p[0], p[1], p[2], p[3]))
    rows = []
    for cls, name, order, d in jobs:
        if not (os.path.exists(d + "/layers.npy") and os.path.exists(f"{d}/{model}/mean_{order}.npy")):
            continue
        r = one(d, order, model, dark, thr)
        if r is None:
            continue
        rows.append((cls, name, order, r))
        b = " ".join(f"{100 * r[n]:5.1f}" for _, _, n in BINS)
        print(f"{cls:8s} {name[-44:]:44s} {order}  ink {100 * r['ink']:5.1f}%  by distance [{b}]  near/far {r['ratio']:5.2f}")
    if opt.get("tsv"):
        with open(opt["tsv"], "w") as f:
            f.write("class\tname\torder\tpixels\tink\t" + "\t".join(n for _, _, n in BINS) + "\tfar_px\tratio\n")
            for cls, name, order, r in rows:
                f.write(f"{cls}\t{name}\t{order}\t{r['pixels']}\t{r['ink']:.4f}\t" + "\t".join(f"{r[n]:.4f}" for _, _, n in BINS) + f"\t{r['far_px']}\t{r['ratio']:.3f}\n")
    for cls in sorted({r[0] for r in rows}):
        v = np.array([r[3]["ratio"] for r in rows if r[0] == cls])
        v = v[np.isfinite(v)]
        if len(v):
            print(f"class {cls}: {len(v)} with a ratio; median {np.median(v):.2f}; under 1.5: {int((v < 1.5).sum())}; 1.5 to 2: {int(((v >= 1.5) & (v < 2)).sum())}; 2 or more: {int((v >= 2).sum())}")
        c = np.array([r[3]["counts"] for r in rows if r[0] == cls and r[3]["ink"] >= lowest], np.float64).sum(0) if any(r[0] == cls and r[3]["ink"] >= lowest for r in rows) else None
        if c is not None and c[1] > 0 and c[3] > 0 and c[2] > 0:
            print(f"class {cls}: pooled over {sum(1 for r in rows if r[0] == cls and r[3]['ink'] >= lowest)} faces with {lowest:.0%} or more ink shown: near {100 * c[0] / c[1]:.1f}% of {int(c[1])} px, far {100 * c[2] / c[3]:.1f}% of {int(c[3])} px, pooled near/far {(c[0] / c[1]) / (c[2] / c[3]):.2f}")


main()
