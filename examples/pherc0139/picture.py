"""PHerc0139, the picture of docs/REPORT.md, section 7: the whole window of the trace of w037, whose three turns are not in the
training file of the ink model.  What the model shows along this one trace 12 voxels toward the core, at the trace and 12
voxels outward, and under each the known ink of the turn that lies there.  Window and depths were fixed before any of these
pictures was opened.

  picture.py <data/pherc0139> <out/pherc0139> <picture to write>

Scores (AUC) are over the pixels that count in turns.py: the turn lies 10 to 18 voxels away, and no turn of the training file
passes within 6 voxels of it.  In the lower row the papyrus is darker there than elsewhere.
Run as  .venv/bin/python -I examples/pherc0139/picture.py ...
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "pherc0841")]
from turns import FAR, IDS, NEAR, PAIRS, STEP, UM, known, laid, pixel_cm2  # noqa: E402
from common import BARE, INK, auc                                     # noqa: E402
from beside_check import CELL, sheet_maps                             # noqa: E402
from figure import stacked                                            # noqa: E402

TRACE, DEPTH = "w037", 12


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    data, out, picture = (v.rstrip("/") for v in sys.argv[1:])
    run = f"{out}/{IDS[TRACE]}"
    own, own_there = known(data, TRACE)
    sweep, sheet = sheet_maps(run, "reader-v3", "rev", own.shape, STEP, {-DEPTH, 0, DEPTH})
    own, own_there = own[::STEP, ::STEP], own_there[::STEP, ::STEP] & sheet
    um = 1e4 * pixel_cm2(run) ** 0.5
    mm = f"{DEPTH * UM / 1000:.2f} mm"
    columns = []
    for turn, side, head in ((PAIRS[TRACE][0], -1, f"{mm} toward the core"), (TRACE, 0, "At the trace"), (PAIRS[TRACE][1], 1, f"{mm} outward")):
        if side:
            d, k, ok, clean, _ = laid(data, out, TRACE, turn, tuple(CELL * v for v in (own.shape[0] * STEP // CELL, own.shape[1] * STEP // CELL)))
            there = ok & sheet
            zone = there & clean & (side * d >= NEAR) & (side * d < FAR)
        else:
            k, there, zone = own, own_there, own_there
        ink, bare = zone & (k > INK), zone & (k < BARE)
        score, before = (auc(sweep[z], ink, bare) for z in (side * DEPTH, 0))
        print(f"{head}: {turn} counted on {zone.sum() * STEP ** 2 * pixel_cm2(run):.1f} cm2; score of the reading above {score:.2f}, of the reading at the trace {before:.2f}")
        columns.append((head, f"this tool, depth {side * DEPTH:+d}" if side else "as usual, depth 0", sweep[side * DEPTH], k, zone, there, score, f"({before:.2f} at the trace)" if side else "",
                        f"Known ink of the next turn, {turn}" if side else f"Known ink of the traced turn, {turn}", bool(side)))
    rows, cols = np.flatnonzero(sheet.any(1)), np.flatnonzero(sheet.any(0))
    stacked(columns, np.s_[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1], sheet, um * STEP, "pale papyrus: not scored; white: not traced", picture)


if __name__ == "__main__":
    main()
