"""PHerc0139: how far does the next turn of the roll lie from a trace?  Geometry only, no scan and no ink picture.

  spacing.py <data/pherc0139> <results dir>

For each of the 37 neighbouring turns in turns.txt: the distance to the next one along the trace's normal, in voxels of the
9.362 um scan, wherever both are traced (the sheets carried with the newer link; fetched if they are missing, 60 MB).  It
answers how much of the layer beside a trace a sweep of -16 to +16 voxels can reach: the ink model sees 8 voxels to either
side of the depth it is centred on, and turns.py scores neighbours up to 18 voxels away.  Writes spacing.tsv.
Run as  .venv/bin/python -I examples/pherc0139/spacing.py data/pherc0139 results/pherc0139
"""
import os
import sys
import urllib.request
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "pherc0841"), os.path.join(HERE, "..", "..", "tools")]
from common import write                                               # noqa: E402
from beside_check import CELL, beside, surface                         # noqa: E402

BUCKET = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHerc0139/segments"
UM, EDGES = 9.362, (0, 6, 10, 18, 30, 60)


def fetched(data, name):
    i = name.split("-")[0]
    folder = f"{data}/{i}/sheet_t2"
    os.makedirs(folder, exist_ok=True)
    for f in ("meta.json", "x.tif", "y.tif", "z.tif"):
        if not os.path.exists(f"{folder}/{f}"):
            with urllib.request.urlopen(f"{BUCKET}/{name}/mesh/{i}-on-20250728140407-9.362um-t2.tifxyz/{f}", timeout=120) as r, open(f"{folder}/{f}.part", "wb") as o:
                o.write(r.read())
            os.replace(f"{folder}/{f}.part", f"{folder}/{f}")
    return folder


def pair(job):
    """The area (cm2) at each distance from one turn to the next, over the points where the next one is traced too."""
    a, b = (surface(p) for p in job)
    d = np.abs(beside(a, b)[0])
    d = d[np.isfinite(d)]
    step = np.linalg.norm(np.diff(a[0], axis=0), axis=-1)[a[1][1:] & a[1][:-1]]
    cell = (float(np.median(step)) * UM * 1e-4) ** 2
    return float(np.median(d)), [float(((d >= lo) & (d < hi)).sum() * cell) for lo, hi in zip(EDGES, EDGES[1:])]


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    data, results = (a.rstrip("/") for a in sys.argv[1:])
    turns = [line.split()[:2] for line in open(f"{HERE}/turns.txt") if line.strip() and line[0] != "#"]
    with ProcessPoolExecutor(4) as pool:
        folders = list(pool.map(fetched, [data] * len(turns), [n for _, n in turns]))
        found = list(pool.map(pair, zip(folders, folders[1:])))
    names = [f"{lo} to {hi} voxels" for lo, hi in zip(EDGES, EDGES[1:])]
    rows = [dict(turn=t, next=n, median_distance=m, **dict(zip(names, h))) for (t, _), (n, _), (m, h) in zip(turns, turns[1:], found)]
    write(f"{results}/spacing.tsv", rows)
    twice = [x for x in rows if x[names[0]] > sum(x[n] for n in names) / 2]
    rest = [x for x in rows if x not in twice]
    total = sum(x[n] for x in rest for n in names)
    print("the same papyrus traced twice (left out below):", ", ".join(f"{x['turn']} and {x['next']}" for x in twice) or "none")
    print(f"{len(rest)} pairs of neighbouring turns, {total:.0f} cm2 where both are traced; median distance {np.median([x['median_distance'] for x in rest]):.1f} voxels"
          f" ({min(x['median_distance'] for x in rest):.1f} to {max(x['median_distance'] for x in rest):.1f} from pair to pair)")
    for n in names:
        print(f"  the next turn lies {n} away on {sum(x[n] for x in rest) / total:.0%} of that area")


if __name__ == "__main__":
    main()
