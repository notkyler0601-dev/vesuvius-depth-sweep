"""PHerc0841: which squares are looked at in the sharper scan, by the rule of December 27, 17:49 (before sheet 3 was read).

  sharp_places.py <out/pherc0841> <places file to write>

Asked for only if three squares or more light, at a depth 8 or more voxels from the trace, at least twice what they light
at the trace and at least three times what the other layer order lights at that depth.  Then, of the squares with surface
on 90% or more: the one whose lit share rises most from the trace to such a depth; the next one that lies on another
sheet or 1,024 px or more away; and two drawn from the rest with random.Random(2412).
A line of the file: <sheet> <row> <column> <the depth where it lights most> <how it was chosen>
Run as  .venv/bin/python -I examples/pherc0841/sharp_places.py ...
"""
import os
import random
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SHEETS, maps                                        # noqa: E402
from beside_check import squares                                       # noqa: E402


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    out, places = sys.argv[1].rstrip("/"), sys.argv[2]
    all_squares, asking = [], []
    for sheet in SHEETS:
        for r, c, q in squares(f"{out}/{sheet}"):
            m = np.load(f"{q}/square/mask.npy") > 0
            lit = {o: {z: float((a[m] > 127).mean()) for z, a in maps(q, o).items()} for o in ("rev", "fwd")}
            far = [z for z in lit["rev"] if abs(z) >= 8]
            z = max(far, key=lambda z: lit["rev"][z])
            if m.mean() >= 0.5 and any(lit["rev"][y] >= 2 * lit["rev"][0] and lit["rev"][y] >= 3 * lit["fwd"][y] for y in far):
                asking.append(f"{sheet} r{r} c{c}")
            if m.mean() >= 0.9:
                all_squares.append(dict(sheet=sheet, row=r, column=c, depth=z, rise=lit["rev"][z] - lit["rev"][0]))
    print(f"{len(asking)} squares ask for the check: " + "; ".join(asking))
    if len(asking) < 3:
        return
    order = sorted(all_squares, key=lambda s: -s["rise"])
    first = order[0]
    apart = lambda s: s["sheet"] != first["sheet"] or np.hypot(s["row"] - first["row"], s["column"] - first["column"]) >= 1024     # noqa: E731
    second = next(s for s in order[1:] if apart(s))
    rest = [s for s in all_squares if s is not first and s is not second]
    random.Random(2412).shuffle(rest)
    chosen = [(first, "rises most"), (second, "rises next most"), (rest[0], "drawn at random"), (rest[1], "drawn at random")]
    with open(places, "w") as f:
        f.write("# sheet, row, column, depth where it lights most, how it was chosen (sharp_places.py)\n")
        for s, why in chosen:
            f.write(f"{s['sheet']} {s['row']} {s['column']} {s['depth']} {why}, lit share {100 * s['rise']:+.1f} points\n")
    print(f"{len(all_squares)} squares with surface on 90% or more")
    print(open(places).read())


main()
