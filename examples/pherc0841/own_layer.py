"""PHerc0841, question 1: at which depth is each sheet's own writing read best?

  own_layer.py <data/pherc0841> <out/pherc0841> <results dir>

Every square with surface on 50% or more counts, and is scored if 2% or more of it is known ink.  AUC of the four published
pictures, of Reader V3 at every depth in both layer orders and of all depths in one picture (the largest value of each
pixel), against the organisers' picture of the sharper scan.  That picture was drawn at the traced surface, so it favours
depth 0: writing of a layer beside the trace counts as an error here (neighbours.py asks about that).

The verdict follows the rule written before the first picture was opened: the depth is chosen on the squares of the left
half of a sheet and scored on those of the right half.  "gain": the median beats the published Reader V3 picture's by
0.05 or more, and two thirds of the squares agree; "no gain": the medians are within 0.05; else "loss".

Writes own_layer.tsv (one row a square) and own_layer_verdict.tsv.
Run as  .venv/bin/python -I examples/pherc0841/own_layer.py ...
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BARE, INK, PUBLISHED, SHEETS, auc, known, maps, published, write  # noqa: E402
from beside_check import squares                                       # noqa: E402


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    data, out, results = (a.rstrip("/") for a in sys.argv[1:])
    rows, verdicts = [], []
    for arm, tail in (("smoothed over 24 voxels", ""), ("as published", "_raw")):
        for sheet in SHEETS:
            if not squares(f"{out}/{sheet}{tail}"):
                continue
            k, there = known(data, sheet)
            pub = {p: published(data, sheet, p) for p in PUBLISHED}
            mine = []
            for r, c, q in squares(f"{out}/{sheet}{tail}"):
                m = np.load(f"{q}/square/mask.npy") > 0
                n = m.shape[0]
                w = np.s_[r:r + n, c:c + n]
                ok = m & there[w]
                ink, bare = ok & (k[w] > INK), ok & (k[w] < BARE)
                x = dict(surface=arm, sheet=sheet, row=r, column=c, surface_share=float(m.mean()), known_ink=float(ink.sum() / max(ok.sum(), 1)),
                         half="left" if c + n / 2 < k.shape[1] / 2 else "right")
                x["counts"] = "yes" if x["surface_share"] >= 0.5 and x["known_ink"] >= 0.02 else "no"
                for p in PUBLISHED:
                    x[f"published_{p}"] = auc(pub[p][w], ink, bare)
                for order in ("rev", "fwd"):
                    a = maps(q, order)
                    for z in sorted(a):
                        x[f"{order}_{z:+d}"] = auc(a[z], ink, bare)
                        x[f"lit_{order}_{z:+d}"] = float((a[z][m] > 127).mean())
                    x[f"{order}_all_depths"] = auc(np.max(list(a.values()), 0), ink, bare)
                    x[f"alike_{order}"] = float(np.corrcoef(a[0][m].astype(float), pub["reader-v3"][w][m].astype(float))[0, 1])
                mine.append(x)
            rows += mine
            use = [x for x in mine if x["counts"] == "yes"]
            if {x["half"] for x in use} != {"left", "right"}:
                print(f"{sheet}, {arm}: too few squares")
                continue
            depths = [key for key in use[0] if key.startswith("rev_") and key != "rev_all_depths"]
            med = lambda key, half=None: float(np.median([x[key] for x in use if half in (None, x["half"])]))      # noqa: E731
            best = max(depths, key=lambda key: med(key, "left"))
            right = [x for x in use if x["half"] == "right"]
            gain = med(best, "right") - med("published_reader-v3", "right")
            agree = float(np.mean([x[best] - x["published_reader-v3"] >= 0.05 for x in right]))
            word = "gain" if gain >= 0.05 and agree >= 2 / 3 else "no gain" if abs(gain) <= 0.05 else "loss" if gain < 0 else "no clear gain"
            v = dict(surface=arm, sheet=sheet, squares=len(use), chosen_depth=int(best[4:]), right_half_squares=len(right),
                     published_right=med("published_reader-v3", "right"), chosen_right=med(best, "right"), verdict=word,
                     alike_at_0=med("alike_rev"), published_all=med("published_reader-v3"))
            v.update({f"median_{key[4:]}": med(key) for key in depths})
            v["median_all_depths"] = med("rev_all_depths")
            v["median_best_wrong_order"] = float(np.median([max(x[key.replace("rev", "fwd")] for key in depths) for x in use]))
            verdicts.append(v)
            print(f"{sheet}, {arm}: {len(use)} squares. Best on the left half: {best[4:]}. Right half: published {v['published_right']:.2f}, chosen depth {v['chosen_right']:.2f}: {word}")
            print("   medians: published", f"{v['published_all']:.2f} |", " ".join(f"{key[4:]}:{med(key):.2f}" for key in depths), "| all depths in one", f"{v['median_all_depths']:.2f}",
                  "| ours at 0 against the published picture (correlation)", f"{v['alike_at_0']:+.2f}")
    write(f"{results}/own_layer.tsv", rows)
    write(f"{results}/own_layer_verdict.tsv", verdicts)


main()
