"""PHerc0139: does one trace show the writing of the turns on both sides of it, on turns the ink model was not trained on?

  turns.py <data/pherc0139> <out/pherc0139> <results dir>

37 neighbouring turns of this scroll are traced.  Reader V3's published training file names 26 of them, so the ink to be
found lies on turns that are not in that file: w036 and w038 beside the trace of w037, w051 and w053 beside that of w052.
Of all traces with such a turn on both sides these two have the most area with both 10 to 18 voxels away in a window of 3 by
3 squares; the windows were chosen by that area alone.  Known ink: the organisers' pictures of the scroll's 2.399 um scan.
No 9 um picture of these turns is published, so the reading at the trace stands where the published picture stood for
PHerc0841; the rest is as in examples/pherc0841/neighbours.py.  Left out: places where the known turn passes within 6 voxels
of any of the 26 turns that are in the training file (the same papyrus, traced twice).

The mark, written before any of these pictures was opened: for a pair, the score at the turn's depth 0.70 or more, 0.10 or
more above the reading at the trace, and both controls under 0.60; for the scroll, the same on the pixels of all four pairs
together, and on three of the four pairs.  Check of the chain: on w037 the best depth within 4 voxels of the trace shows the
trace's own ink with a median of 0.70 or more.  w052 is in the training file, so the score of its own ink shows only that the
chain works; no mark uses it.

Not part of the mark: "chance", as in neighbours.py, and turns_by_depth.tsv, every single depth in the same places and, for
the trace's own ink, in the whole window.
Writes turns.tsv, turns_by_depth.tsv and turns_own.tsv.
Run as  .venv/bin/python -I examples/pherc0139/turns.py ...
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "pherc0841"), os.path.join(HERE, "..", "..", "tools")]
from common import BARE, INK, auc, maps, write                         # noqa: E402
from neighbours import MOVES, chance                                   # noqa: E402
from beside_check import CELL, beside, counts, finer, on_flat, readings, sample, score, sheet_maps, squares, surface  # noqa: E402

UM, STEP, NEAR, FAR = 9.362, 2, 10, 18
TURNS = [line.split() for line in open(f"{HERE}/turns.txt") if line.strip() and line[0] != "#"]
IDS = {turn: folder.split("-")[0] for turn, folder, _ in TURNS}
TRAINED = [turn for turn, _, seen in TURNS if seen == "trained"]
PAIRS = {"w037": ("w036", "w038"), "w052": ("w051", "w053")}
NAMES = ("at the trace", "at its depth", "other order", "other side")


def known(data, turn):
    """The organisers' picture of the sharper scan on the flat grid of the turn, and where it has data."""
    k = on_flat(f"{data}/{IDS[turn]}/published/sharp.tif", surface(f"{data}/{IDS[turn]}/sheet_t2")[1].shape, copy=True)
    return k, k >= 20


def trained_near(data, turn):
    """At every grid point of a turn: does a turn of the training file pass within 6 voxels?"""
    me = surface(f"{data}/{IDS[turn]}/sheet_t2")
    near, points = np.zeros(me[1].shape, bool), cKDTree(me[0][me[1]])
    for t in TRAINED:
        it = surface(f"{data}/{IDS[t]}/sheet_t2")
        if np.isfinite(points.query(it[0][it[1]], distance_upper_bound=30)[0]).any():         # else it comes nowhere near
            d = beside(me, it)[0]
            near |= np.isfinite(d) & (np.abs(d) < 6)
    return near


def pixel_cm2(run):
    """The area of a pixel of the flat picture: the grid of these surfaces steps 20.6 voxels, not 20."""
    a, ok = surface(f"{run}/surface")
    step = np.linalg.norm(np.diff(a, axis=0), axis=-1)[ok[1:] & ok[:-1]]
    return (float(np.median(step)) / CELL * UM * 1e-4) ** 2


def laid(data, out, trace, turn, shape, step=STEP):
    """A turn on the grid of a trace: its distance along the trace's normal, its known ink, where both are there, where it counts,
    and its known ink taken from the places MOVES away."""
    d, r, c = (finer(g, shape, step) for g in beside(surface(f"{out}/{IDS[trace]}/surface"), surface(f"{out}/{IDS[turn]}_smooth")))
    ok = np.isfinite(d) & np.isfinite(r) & np.isfinite(c)
    d, r, c = (np.where(ok, g, 0) for g in (d, r, c))
    ink, there = known(data, turn)
    clean = sample(trained_near(data, turn), r, c) < 0.02
    moved = (np.where(sample(there, CELL * r + y, CELL * c + x) > 0.98, sample(ink, CELL * r + y, CELL * c + x), 100).astype(np.uint8) for y, x in MOVES)
    return d, sample(ink, CELL * r, CELL * c), ok & (sample(there, CELL * r, CELL * c) > 0.98), clean, moved


def one_trace(job):
    data, out, trace = job
    run = f"{out}/{IDS[trace]}"
    own, own_there = known(data, trace)
    area = pixel_cm2(run)
    squares_, by_depth, found = [], [], []
    for r, c, q in squares(run):
        m = np.load(f"{q}/square/mask.npy") > 0
        w = np.s_[r:r + m.shape[0], c:c + m.shape[1]]
        ok = m & own_there[w]
        ink, bare = ok & (own[w] > INK), ok & (own[w] < BARE)
        x = dict(trace=trace, row=r, column=c, surface_share=float(m.mean()), known_ink=float(ink.sum() / max(ok.sum(), 1)))
        for order in ("rev", "fwd"):
            for z, v in sorted(maps(q, order).items()):
                x[f"{order}_{z:+d}"] = auc(v, ink, bare)
                x[f"lit_{order}_{z:+d}"] = float((v[m] > 127).mean())
        squares_.append(x)
    shape = own.shape
    (rev, seen), (fwd, _) = (sheet_maps(run, "reader-v3", o, shape, STEP) for o in ("rev", "fwd"))
    own, own_there = own[::STEP, ::STEP], own_there[::STEP, ::STEP]
    clear = own_there & (own < BARE)
    here = seen & own_there
    by_depth.append(dict(trace=trace, beside="", area_cm2=float(here.sum() * STEP ** 2 * area), scored_against=f"the ink of {trace}", **{f"{z:+d}": score(counts(rev[z], here & (own > INK), here & clear)) for z in sorted(rev)}))
    for turn, side in zip(PAIRS[trace], (-1, 1)):
        d, k, ok, clean, moved = laid(data, out, trace, turn, shape)
        shown, hit, opposite = readings(rev, fwd, d)
        at = ok & seen & hit & opposite & (side * d >= NEAR) & (side * d < FAR)
        zone = at & clean
        ink, bare = zone & (k > INK), zone & (k < BARE)
        found.append(dict(trace=trace, turn=turn, area_cm2=float(zone.sum() * STEP ** 2 * area), left_out_cm2=float((at & ~clean).sum() * STEP ** 2 * area), median_distance=float(np.median(d[zone])),
                          known_ink=float(ink.sum() / zone.sum()), all={n: counts(v, ink, bare) for n, v in shown.items()}, new={n: counts(v, ink & clear, bare & clear) for n, v in shown.items()},
                          chance=[counts(shown["at its depth"], zone & (v > INK), zone & (v < BARE)) for v in moved]))
        for what, i1, b1 in ((f"the ink of {turn}", ink, bare), (f"the ink of {trace}", zone & own_there & (own > INK), zone & clear)):
            by_depth.append(dict(trace=trace, beside=turn, area_cm2=found[-1]["area_cm2"], scored_against=what, **{f"{z:+d}": score(counts(rev[z], i1, b1)) for z in sorted(rev)}))
    return squares_, found, by_depth


def met(s):
    return s["at its depth"] >= 0.70 and s["at its depth"] - s["at the trace"] >= 0.10 and max(s["other order"], s["other side"]) < 0.60


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    data, out, results = (a.rstrip("/") for a in sys.argv[1:])
    with ProcessPoolExecutor(2) as pool:
        done = list(pool.map(one_trace, [(data, out, t) for t in PAIRS if squares(f"{out}/{IDS[t]}")]))
    own, found, by_depth = ([x for d in done for x in d[n]] for n in range(3))
    print("The trace's own ink, median score over its squares with 2% or more of it")
    for trace in dict.fromkeys(x["trace"] for x in own):
        use = [x for x in own if x["trace"] == trace and x["known_ink"] >= 0.02 and x["surface_share"] >= 0.5]
        med = {k: float(np.median([x[k] for x in use])) for k in use[0] if k[:4] in ("rev_", "fwd_")}
        print(f"  {trace}, {len(use)} squares: " + "  ".join(f"{k[4:]} {v:.2f}" for k, v in med.items() if k[:3] == "rev") + f"   (other order, best: {max(v for k, v in med.items() if k[:3] == 'fwd'):.2f})")
        if trace in TRAINED:
            print(f"  ({trace} is in the training file of the model: this shows that the chain works, not what the model can do)")
        if trace == "w037":
            best = max(med[f"rev_{z}"] for z in ("-4", "+0", "+4"))
            print(f"  check of the chain: {best:.2f} within 4 voxels of the trace: {'passed' if best >= 0.70 else 'NOT passed'}")
    rows = []
    for part, label in (("all", "all ink"), ("new", "new ink only")):
        marks = []
        for x in found:
            s = {n: score(x[part][n]) for n in NAMES}
            marks.append(met(s))
            rows.append(dict(trace=x["trace"], turn=x["turn"], pixels=label, area_cm2=x["area_cm2"], left_out_cm2=x["left_out_cm2"], median_distance=x["median_distance"], known_ink=x["known_ink"], **s, mark="met" if marks[-1] else "not met", **(chance([x["chance"]]) if part == "all" else {})))
        s = {n: score(sum(x[part][n] for x in found)) for n in NAMES}
        rows.append(dict(trace="all pairs", turn="together", pixels=label, area_cm2=sum(x["area_cm2"] for x in found), left_out_cm2=sum(x["left_out_cm2"] for x in found), **s,
                         mark=f"{'met' if met(s) and sum(marks) >= 3 else 'not met'} ({sum(marks)} of {len(marks)} pairs)", **(chance([x["chance"] for x in found]) if part == "all" else {})))
    print("The turns beside it")
    for x in rows:
        print(f"  {x['trace']:9s} -> {x['turn']:8s} {x['area_cm2']:5.2f} cm2 (+{x['left_out_cm2']:.2f} left out)  {x['pixels']:12s} " + "  ".join(f"{n} {x[n]:.2f}" for n in NAMES) + f"  {x['mark']}" + (f"  chance {x['chance_low']:.2f} to {x['chance_high']:.2f}" if x.get("chance_low") else ""))
    print("One depth for the whole window, in the same places")
    for x in by_depth:
        print(f"  {x['trace']} {'beside ' + x['beside'] if x['beside'] else 'everywhere'} against {x['scored_against']}: " + " ".join(f"{n}:{v:.2f}" for n, v in x.items() if n[0] in "+-"))
    write(f"{results}/turns.tsv", rows)
    write(f"{results}/turns_by_depth.tsv", by_depth)
    write(f"{results}/turns_own.tsv", own)


if __name__ == "__main__":
    main()
