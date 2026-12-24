"""Where to grow square centimetres on a scroll, from its table of read ATLAS-15k patches (by the rule
fixed at 07:55 on December 23, 2026).

  atlas_pick.py <screen table.tsv> <audit.tsv or -> [n=3] [apart=600] [min=0.20] [half=1000] [root=out/atlas/p]
                [max=1.0] [avoid=<file with lines "x y z">]

The scroll's most lit patches (share above one half on the inner part, the more lit order) at <min> or more, taken
in that order, leaving out a patch that lies on a square of ours (a tenth or more of it within 20 voxels of one: any
pair in the audit table of tools/atlas_audit.py whose "on" plus "beside" reaches 0.10) and a patch closer than <apart>
voxels to one already taken, until <n> are taken.  For each, one line in the form our sheet-growing script took (it is not part of this repository):

  <FACE> <name> <seed x> <seed y> <seed z> <z0> <z1> <real y0> <real y1> <real x0> <real x1>   # patch id, lit share

FACE is y where the patch's normal lies more along scan y than along scan x, else x; for FACE=x the seed's x and y
are given exchanged, as that tool wants them.  The box is the patch's centre plus and minus <half> voxels.
max=     patches lit on more than this are not candidates (0.35: "of ink-like level", the rule of 09:58)
avoid=   scan positions (x y z per line) that count as already taken, so nothing within <apart> voxels of them is picked
Run as  .venv/bin/python -I tools/atlas_pick.py ...
"""
import sys

import numpy as np


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) < 2:
        raise SystemExit(__doc__)
    n, apart, least, half = int(opt.get("n", 3)), float(opt.get("apart", 600)), float(opt.get("min", 0.20)), int(opt.get("half", 1000))
    root = opt.get("root", "out/atlas/p").rstrip("/")
    most = float(opt.get("max", 1.0))
    avoid = [np.array([float(v) for v in l.split()[:3]]) for l in open(opt["avoid"]) if l.strip() and not l.startswith("#")] if opt.get("avoid") else []
    rows = [l.rstrip("\n").split("\t") for l in open(a[0])]
    c = {k: i for i, k in enumerate(rows[0])}
    ours = set()
    if a[1] != "-":
        for l in list(open(a[1]))[1:]:
            r = l.rstrip("\n").split("\t")
            if float(r[2]) + float(r[3]) >= 0.10:
                ours.add(r[1])
    cand = []
    for r in rows[1:]:
        f, v = float(r[c["fwd_inner"]]), float(r[c["rev_inner"]])
        if f == f and v == v and least <= max(f, v) <= most:
            cand.append((max(f, v), r))
    cand.sort(key=lambda t: -t[0])
    print(f"# {len(cand)} patches at {least:.0%} or more" + (f" and {most:.0%} or less" if most < 1 else "") + f"; {sum(1 for _, r in cand if r[c['id']] in ours)} of them on a square of ours")
    taken = list(avoid)
    n += len(avoid)
    for lit, r in cand:
        if len(taken) >= n:
            break
        if r[c["id"]] in ours:
            continue
        p = np.array([float(r[c[k]]) for k in ("cx", "cy", "cz")])
        if any(np.linalg.norm(p - q) < apart for q in taken):
            continue
        taken.append(p)
        d = np.load(f"{root}/{r[c['scroll']]}/{r[c['id']]}/sq/xyz.npz"); g = d["mask"] == 1
        nx, ny = abs(float(d["nx"][g].mean())), abs(float(d["ny"][g].mean()))
        face = "y" if ny >= nx else "x"
        x, y, z = (int(round(v)) for v in p)
        sx, sy = (x, y) if face == "y" else (y, x)
        name = "p" + r[c["id"]].split("-", 1)[1].replace("-", "")
        print(f"{face} {name} {sx} {sy} {z} {max(z - half, 0)} {z + half} {max(y - half, 0)} {y + half} {max(x - half, 0)} {x + half}   # {r[c['id']]}, lit {lit:.1%}, normal |x| {nx:.2f} |y| {ny:.2f}")


if __name__ == "__main__":
    main()
