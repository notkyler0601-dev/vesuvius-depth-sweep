"""Picks of the screen one layer to either side (docs/ATLAS_SCREEN.md): where to grow a square centimetre one layer
behind a dataset patch.

  atlas_deep_pick.py <table of tools/atlas_deep_table.py> <scroll> [n=3] [apart=600] [min=0.08] [max=0.25]
                     [partner=0.5] [own_max=9] [half=1000] [root=out/atlas/ps24h24] [facing=1]
                     [avoid=<file with lines "x y z">]

Candidates: patches whose facing is certain, whose reading toward the core in the fitting order (`in_right`) lies
between <min> and <max>, and whose reading on the same side in the other order (`in_wrong`) is at most <partner>
times it.  (The four known squares of PHerc0814 light 9.8 to 20.8% that way and 0.01 to 0.34 of it in the other
order; the rule of 17:33 that the own layer be under 5% would have left out two of them and is off by default:
own_max=0.05 turns it on.)  The most lit are taken first, leaving out any closer than <apart> voxels to one already
taken, until <n> are taken.

facing=0 (for a scroll whose centre line could not be trusted): the measure is the larger of the two readings that can
be `in_right` (below the layer in rev, above it in fwd; in the table these are `in_right` and `out_wrong`, and their
partners on the same side in the other order `in_wrong` and `out_right`), every patch is a candidate whatever its
facing, and the line says which of the two it was.

One line per pick, in the form our sheet-growing scripts took (they are not part of this repository):
  <FACE> <name> <seed x> <seed y> <seed z> <z0> <z1> <real y0> <real y1> <real x0> <real x1>   # <patch id>, side neg|pos, order fwd|rev, ...
`side` is the folder of the patch's reading that was picked (v3neg or v3pos), `order` its layer order.
Run as  .venv/bin/python -I tools/atlas_deep_pick.py ...
"""
import sys

import numpy as np


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(n="3", apart="600", min="0.08", max="0.25", partner="0.5", own_max="9", half="1000", root="out/atlas/ps24h24", facing="1", avoid="")
    opt.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 2:
        raise SystemExit(__doc__)
    table, scroll = a
    n, apart, half = int(opt["n"]), float(opt["apart"]), int(opt["half"])
    lo, hi, own_max, facing = float(opt["min"]), float(opt["max"]), float(opt["own_max"]), opt["facing"] == "1"
    partner = float(opt["partner"])
    rows = [l.rstrip("\n").split("\t") for l in open(table)]
    c = {k: i for i, k in enumerate(rows[0])}

    def num(r, k):
        v = r[c[k]] if c[k] < len(r) else ""
        return float(v) if v != "" else None

    cand, no_own = [], 0
    for r in rows[1:]:
        out = float(r[c["out"]])
        outward = out > 0
        # the two readings that can be in_right: (below the layer, rev) when the normal points outward, (above, fwd) when inward
        picks = [("in_right", ("neg", "rev") if outward else ("pos", "fwd"), "own_right", "in_wrong")]
        if not facing:
            picks.append(("out_wrong", ("pos", "fwd") if outward else ("neg", "rev"), "own_wrong", "out_right"))
        elif r[c["sure"]] != "1":
            continue
        best = None
        for col, (side, order), own_col, partner_col in picks:
            v, own, w = num(r, col), num(r, own_col), num(r, partner_col)
            if v is None or w is None:
                continue
            if own is None:
                if own_max < 1:
                    no_own += 1
                    continue
                own = float("nan")
            if lo <= v <= hi and w <= partner * v and not own >= own_max and (best is None or v > best[0]):
                best = (v, side, order, own, col, w)
        if best:
            cand.append((best, r))
    cand.sort(key=lambda t: -t[0][0])
    print(f"# {scroll}: {len(cand)} candidates ({lo:.0%} to {hi:.0%} toward the core in the fitting order, the other order on that side at most {partner:g} of it"
          + (f", own layer under {own_max:.0%}" if own_max < 1 else "") + ("" if facing else "; judged without facing") + ")"
          + (f"; {no_own} readings without the second screen's number left out" if no_own else ""))
    taken = [np.array([float(v) for v in l.split()[:3]]) for l in open(opt["avoid"]) if l.strip() and not l.startswith("#")] if opt["avoid"] else []
    n += len(taken)
    for (v, side, order, own, col, w), r in cand:
        if len(taken) >= n:
            break
        p = np.array([float(r[c[k]]) for k in ("cx", "cy", "cz")])
        if any(np.linalg.norm(p - q) < apart for q in taken):
            continue
        taken.append(p)
        d = np.load(f"{opt['root']}/{scroll}/{r[c['id']]}/sq/xyz.npz")
        g = d["mask"] == 1
        nx, ny = abs(float(d["nx"][g].mean())), abs(float(d["ny"][g].mean()))
        face = "y" if ny >= nx else "x"
        x, y, z = (int(round(t)) for t in p)
        sx, sy = (x, y) if face == "y" else (y, x)
        name = "p" + r[c["id"]].split("-", 1)[-1].replace("-", "")
        print(f"{face} {name} {sx} {sy} {z} {max(z - half, 0)} {z + half} {max(y - half, 0)} {y + half} {max(x - half, 0)} {x + half}"
              f"   # {r[c['id']]}, side {side}, order {order}, lit {v:.1%} ({col}), other order {w:.1%}, own layer {own:.1%}, out {float(r[c['out']]):+.2f}")


if __name__ == "__main__":
    main()
