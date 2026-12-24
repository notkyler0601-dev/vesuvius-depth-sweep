"""Scores a blind test made with tools/blind_sheets.py for the two ink models together, under the two-model rule
of docs/BLIND_PROTOCOL.md.

  blind_score2.py <dir> <tag>

Reads, for model in reader-v3 and prize0211:
  <dir>/key_<tag>_<model>.json      the answer key blind_sheets.py wrote ("squares": picture id -> name and class)
  <dir>/scores_<tag>_<model>.json   {"<reader>": {"<picture id>": score 0..10, ...}, ...}; the second letter of a
                                    reader's name is the letter of its set (pA read set A of Reader V3, qB set B of
                                    the prize model)
Classes: "known" = known ink; "test" = pictures under test; anything else is shown but counted neither way.

Per reader: the scores of the known pictures, how well they separate from the others (1 = every known picture above
every other one, 0.5 = chance), and the reader's line: the lowest known score, but at least 6.
The rule (fixed in the notes before the first test that used it): a picture under test is OF INTEREST when it reaches
its reader's line in BOTH models.  Pictures that reach it in one model are listed.  Then highest and median score per
scroll and run.
"""
import json
import os
import statistics as st
import sys

if len(sys.argv) < 3:
    sys.exit(__doc__)
d, tag = sys.argv[1], sys.argv[2]
out = {}
for model in ("reader-v3", "prize0211"):
    if not os.path.exists(f"{d}/key_{tag}_{model}.json"):
        print(f"== {model}: no pictures were shown (tools/pass_sheets2.sh: no face reached the line in Reader V3)"); continue
    K = json.load(open(f"{d}/key_{tag}_{model}.json"))["squares"]
    S = json.load(open(f"{d}/scores_{tag}_{model}.json"))
    print(f"== {model}")
    for r, sc in sorted(S.items()):
        # a key made with one set has ids without a set letter: that one reader read all of it
        want = {k for k in K if k[0] == r[1]} if any(k[0].isalpha() for k in K) else set(K)
        if set(sc) != want:
            print(f"reader {r}: scores do not cover the set (missing {sorted(want - set(sc))[:8]}, extra {sorted(set(sc) - want)[:8]})")
            sc = {k: v for k, v in sc.items() if k in want}
        kn = sorted([(v, K[k]["name"]) for k, v in sc.items() if K[k]["cls"] == "known"], reverse=True)
        oth = [(v, k, K[k]["cls"], K[k]["name"]) for k, v in sc.items() if K[k]["cls"] != "known"]
        pos = [v for v, _ in kn]; neg = [v for v, *_ in oth]; negt = [v for v, k, c, n in oth if c == "test"]
        if not pos or not negt:
            print(f"reader {r}: no known or no test pictures scored"); continue
        auc = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))
        auct = sum((p > n) + 0.5 * (p == n) for p in pos for n in negt) / (len(pos) * len(negt))
        lim = max(6, min(pos))
        print(f"reader {r}: known {pos}")
        print(f"   separation of the known from all other pictures {auc:.3f}, from the pictures under test {auct:.3f}; line for 'of interest' {lim}")
        for cls in sorted({c for _, _, c, _ in oth}):
            vals = sorted([v for v, k, c, n in oth if c == cls], reverse=True)
            print(f"   {cls:<8} {len(vals):3d} pictures: highest {vals[:6]}, median {vals[len(vals) // 2]}")
        for v, k, c, n in sorted(oth, reverse=True):
            if c == "test":
                out.setdefault(n, {})[model] = (v, r, k, v >= lim)
            if v >= 5:
                print(f"      {k} {v:2d}  {c:<8} {n}" + ("   <- at or above the line" if v >= lim and c == "test" else ""))
print("== pictures under test at or above the line in at least one model:")
for n, x in sorted(out.items()):
    if any(v[3] for v in x.values()):
        print("  ", n, {m: (v[0], v[1] + ":" + v[2], "above" if v[3] else "below") for m, v in x.items()},
              "  OF INTEREST (both models)" if len(x) == 2 and all(v[3] for v in x.values()) else "")
both = [n for n, x in out.items() if len(x) == 2 and all(v[3] for v in x.values())]
print("of interest by the rule (both models):", both if both else "none")
groups = sorted({"/".join(n.split("/")[:2]) for n in out})
for g in groups:
    v = [x[0] for n, xs in out.items() if n.startswith(g + "/") for x in xs.values()]
    print(f"   {g:<22} {len(v):3d} scores: highest {max(v)}, median {st.median(v)}, mean {st.mean(v):.1f}")
