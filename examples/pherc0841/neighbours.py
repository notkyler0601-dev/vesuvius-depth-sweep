"""PHerc0841, question 2: can the writing of a neighbouring sheet be read from a trace that does not run in it?

  neighbours.py <data/pherc0841> <out/pherc0841> <results dir>

The three sheets run beside each other, so each one's known ink says what stands in the layer beside another one's trace.
tools/beside_check.py explains how two sheets are compared; here it is done for every ordered pair, A read and B known, with
the organisers' picture of the sharper scan as B's known ink.  The depth comes from the two traced surfaces alone.  Next to
the scores of that tool stands the "ceiling": B's own published Reader V3 picture, laid on A's grid the same way.

Two ranges of distance: 10 to 18 voxels, and 18 to 30.  "new ink only": the pixels where A's own known picture is bare, so
that nothing A's trace shows by itself counts.  The mark, written before the first of these scores was computed: for a
pair with 0.5 cm2 or more, the score at its depth 0.70 or more, 0.10 or more above the published picture's, and both
controls under 0.60; for the scroll, the same on all pixels together and on two thirds of the pairs.

Made after the first scores, so not part of the mark: the same scores of A's other three published pictures; "chance", the
lowest and the highest score of the reading at its depth when B's known ink is taken from eight places 500 pixels (4.7 mm)
or more away; and neighbours_by_depth.tsv: in the same places, each single depth of A against A's own known ink and
against B's, and the same over all places where B lies less than 30 voxels away on that side, which is what a single
depth shows if nobody knows the distance.
Writes neighbours.tsv and neighbours_by_depth.tsv.
Run as  .venv/bin/python -I examples/pherc0841/neighbours.py ...
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BARE, INK, PUBLISHED, SHEETS, cm2, known, published, write  # noqa: E402
from beside_check import beside, counts, finer, readings, sample, score, sheet_maps, squares, surface  # noqa: E402

STEP, CELL = 2, 20
RANGES, WIDE = ((10, 18), (18, 30)), (0, 30)
NAMES = ("published", "at the trace", "at its depth", "other order", "other side", "ceiling")
OTHERS = tuple(f"published {p}" for p in PUBLISHED if p != "reader-v3")
MOVES = [(y, x) for y in (-500, 0, 500) for x in (-500, 0, 500) if y or x]


def sweep_of(out, sheet, order, shape, step=STEP, only=None):
    """The sweep of a sheet and where it was read; the six deeper readings are added once all of its squares have them."""
    maps, seen = sheet_maps(f"{out}/{sheet}", "reader-v3", order, shape, step, only)
    near, far = ({(r, c) for r, c, _ in squares(f"{out}/{sheet}{tail}")} for tail in ("", "_far"))
    if near and near <= far:
        maps = {**sheet_maps(f"{out}/{sheet}_far", "reader-v3", order, shape, step, only)[0], **maps}
    return maps, seen


def laid(data, out, me, other, shape, step=STEP):
    """Sheet <other> on the grid of sheet <me>: distance, its known ink, its published picture, where all of it is there; and
    its known ink taken from the places MOVES away, with where that is there."""
    d, r, c = (finer(g, shape, step) for g in beside(surface(f"{out}/{me}/surface"), surface(f"{out}/{other}/surface")))
    ok = np.isfinite(d) & np.isfinite(r) & np.isfinite(c)
    d, r, c = (np.where(ok, g, 0) for g in (d, r, c))
    ink, there = known(data, other)
    ok &= sample(there, CELL * r, CELL * c) > 0.98
    moved = ((sample(ink, CELL * r + y, CELL * c + x), sample(there, CELL * r + y, CELL * c + x) > 0.98) for y, x in MOVES)
    return d, sample(ink, CELL * r, CELL * c), sample(published(data, other, "reader-v3"), CELL * r, CELL * c), ok, moved


def one_reader(job):
    """Everything about one sheet as the reader."""
    data, out, me = job
    pub = published(data, me, "reader-v3")
    shape, pub = pub.shape, pub[::STEP, ::STEP]
    (rev, seen), (fwd, _) = (sweep_of(out, me, o, shape) for o in ("rev", "fwd"))
    own, own_there = (a[::STEP, ::STEP] for a in known(data, me))
    clear = own_there & (own < BARE)
    found, by_depth = [], []
    for other in SHEETS:
        if other == me:
            continue
        d, k, ceiling, ok, moved = laid(data, out, me, other, shape)
        moved = [(np.where(there, v, 100).astype(np.uint8), there) for v, there in moved]                    # 100: neither ink nor bare
        shown, hit, opposite = readings(rev, fwd, d)
        shown.update(published=pub, ceiling=ceiling, **{n: published(data, me, n.split()[1])[::STEP, ::STEP] for n in OTHERS})
        for lo, hi in RANGES + (WIDE,):
            zone = ok & seen & hit & opposite & (np.abs(d) >= lo) & (np.abs(d) < hi)
            area = cm2(zone.sum() * STEP ** 2)
            if area < 0.05:
                continue
            ink, bare = zone & (k > INK), zone & (k < BARE)
            if (lo, hi) != WIDE:
                found.append(dict(reader=me, known=other, voxels=f"{lo} to {hi}", area_cm2=area, median_distance=float(np.median(d[zone])), known_ink=float(ink.sum() / zone.sum()),
                                  all={n: counts(v, ink, bare) for n, v in shown.items()}, new={n: counts(v, ink & clear, bare & clear) for n, v in shown.items()},
                                  chance=[counts(shown["at its depth"], zone & (v > INK), zone & (v < BARE)) for v, _ in moved]))
            for side in (-1, 1):
                z1 = zone & (side * d > 0)
                if cm2(z1.sum() * STEP ** 2) < 0.5:
                    continue
                for what, i1, b1 in (("the neighbour's ink", ink & z1, bare & z1), ("the sheet's own ink", z1 & own_there & (own > INK), z1 & clear)):
                    x = dict(reader=me, known=other, voxels=f"{side * lo:+d} to {side * hi:+d}" if lo else f"0 to {side * hi:+d}", area_cm2=cm2(z1.sum() * STEP ** 2), scored_against=what, published=score(counts(pub, i1, b1)),
                             **{"at its depth": score(counts(shown["at its depth"], i1, b1))})
                    x.update({f"{z:+d}": score(counts(rev[z], i1, b1)) for z in sorted(rev)})
                    by_depth.append(x)
    return found, by_depth


def chance(tables):
    """The lowest and the highest score over the eight places, from one list of counts or several added up."""
    s = [score(sum(t[n] for t in tables)) for n in range(len(MOVES))]
    s = [v for v in s if np.isfinite(v)]
    return dict(chance_low=min(s), chance_high=max(s)) if s else {}


def met(s):
    return s["at its depth"] >= 0.70 and s["at its depth"] - s["published"] >= 0.10 and max(s["other order"], s["other side"]) < 0.60


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    data, out, results = (a.rstrip("/") for a in sys.argv[1:])
    with ProcessPoolExecutor(3) as pool:
        done = list(pool.map(one_reader, [(data, out, s) for s in SHEETS if squares(f"{out}/{s}")]))
    found, by_depth = [x for f, _ in done for x in f], [x for _, b in done for x in b]
    rows = []
    for lo, hi in RANGES:
        here = [x for x in found if x["voxels"] == f"{lo} to {hi}"]
        for part, label in (("all", "all ink"), ("new", "new ink only")):
            marks = []
            for x in here:
                s = {n: score(x[part][n]) for n in NAMES + OTHERS}
                if x["area_cm2"] >= 0.5:
                    marks.append(met(s))
                rows.append({**{n: x[n] for n in ("reader", "known", "voxels", "area_cm2", "median_distance", "known_ink")}, "pixels": label, **s,
                             "mark": ("met" if marks[-1] else "not met") if x["area_cm2"] >= 0.5 else "under 0.5 cm2", **(chance([x["chance"]]) if part == "all" else {})})
            if here:
                s = {n: score(sum(x[part][n] for x in here)) for n in NAMES + OTHERS}
                rows.append(dict(reader="all pairs", known="together", voxels=f"{lo} to {hi}", area_cm2=sum(x["area_cm2"] for x in here), pixels=label, **s,
                                 mark=f"{'met' if met(s) and 3 * sum(marks) >= 2 * len(marks) else 'not met'} ({sum(marks)} of {len(marks)} pairs)", **(chance([x["chance"] for x in here]) if part == "all" else {})))
    for x in rows:
        print(f"{x['reader'][-9:]} -> {x['known'][-8:]}  {x['voxels']:9s} {x['area_cm2']:5.2f} cm2  {x['pixels']:12s} " + "  ".join(f"{n} {x[n]:.2f}" for n in NAMES + OTHERS) + f"  {x['mark']}" + (f"  chance {x['chance_low']:.2f} to {x['chance_high']:.2f}" if x.get("chance_low") else ""))
    print()
    for x in by_depth:
        z = [n for n in x if n[0] in "+-"]
        print(f"{x['reader'][-6:]} beside {x['known'][-6:]} ({x['voxels']}, {x['area_cm2']:.1f} cm2) against {x['scored_against']:20s} published {x['published']:.2f}, at its depth {x['at its depth']:.2f} | " + " ".join(f"{n}:{x[n]:.2f}" for n in z))
    write(f"{results}/neighbours.tsv", rows)
    write(f"{results}/neighbours_by_depth.tsv", by_depth)


if __name__ == "__main__":
    main()
