#!/bin/bash
# Blind-test sheets in two stages: the rule of docs/BLIND_PROTOCOL.md, fewer readers.
#   tools/pass_sheets2.sh <tag> <list of blocks> v3    [sets=auto] [seed=1700] [known list=results/blind_dec22/list_test16.txt]
#   tools/pass_sheets2.sh <tag> <list of blocks> prize [sets=auto] [seed=1700] [known list]     (after the Reader V3 scores are in)
#   <list of blocks>  "face scroll id run" per line (only scroll and run are used)
# Stage v3: every read square of the runs, both faces, in Reader V3's picture, EXCEPT pictures with under MINLIT_V3
#   (default 0.01) of the piece lit (above one half).  Of the 101 such pictures that blind readers had scored when this
#   was written none got more than 4, and the line is 6 at the lowest.  They go to leftout_<tag>_reader-v3.txt and
#   count as below the line.
# Stage prize (needs out/blind/<tag>/scores_<tag>_reader-v3.json): the prize model's picture of
#   - a face on an 8.64 um scan: only where its Reader V3 picture reached its reader's line.  A face is of interest
#     only with both models at the line, so no other face can become of interest whatever the prize model shows; and
#     on these scans the prize model lights a third of every piece, so what it sees alone is no lead.
#   - a face on a 9.362 um scan (the kind the prize model was trained on): every face with MINLIT_PRIZE (default
#     0.03) or more lit (of the 46 prize pictures under 3% scored so far none got more than 1), so that a lead the
#     prize model sees alone is still listed.
# Every set holds all known and uncounted pictures of the known list, as before.  Writes out/blind/<tag>/: the lists,
# the keys key_<tag>_<model>.json, the left-out lists, and one folder of sheets per reader: p<set letter> (Reader V3),
# q<set letter> (prize model).  Scored with tools/blind_score2.py <dir> <tag> (after both stages, or after the first
# if the second is empty).
cd "$(cd "$(dirname "$0")/.." && pwd)" || exit 1
tag=$1; list=$2; stage=$3; sets=${4:-auto}; seed=${5:-1700}; known=${6:-results/blind_dec22/list_test16.txt}
[ -f "$list" ] && [ -f "$known" ] && { [ "$stage" = v3 ] || [ "$stage" = prize ]; } || { echo "usage: see the head of tools/pass_sheets2.sh"; exit 1; }
B=out/blind/$tag; mkdir -p $B
if [ "$stage" = v3 ]; then model=reader-v3; pre=p; sd=$seed; else model=prize0211; pre=q; sd=$((seed + 1)); fi
.venv/bin/python -I - "$tag" "$list" "$stage" "$known" "$B" "${MINLIT_V3:-0.01}" "${MINLIT_PRIZE:-0.03}" <<'PY' || exit 1
import glob, json, os, sys
import numpy as np
tag, listf, stage, known, B, m3, mp = sys.argv[1:8]; m3 = float(m3); mp = float(mp)
NINE = {"PHerc0125", "PHerc0191", "PHerc0211", "PHerc0257", "PHerc0813", "PHerc0826", "PHerc1203", "PHerc1545"}   # the 9.362 um scans
model = "reader-v3" if stage == "v3" else "prize0211"
def lit(d, order, model):
    a = np.load(f"{d}/{model}/mean_{order}.npy", mmap_mode="r"); m = np.load(f"{d}/mask.npy") == 1
    return float((np.asarray(a)[m] > 0.5).mean()) if m.any() else 0.0
passed = None
if stage == "prize":
    K = json.load(open(f"{B}/key_{tag}_reader-v3.json"))["squares"]; S = json.load(open(f"{B}/scores_{tag}_reader-v3.json"))
    single = not any(k[0].isalpha() for k in K)
    passed = set()
    for r, sc in S.items():
        mine = {k: v for k, v in sc.items() if k in K and (single or k[0] == r[1])}
        kn = [v for k, v in mine.items() if K[k]["cls"] == "known"]
        line = max(6, min(kn))
        passed |= {K[k]["name"] for k, v in mine.items() if K[k]["cls"] == "test" and v >= line}
out, left, n8, n9 = [], [], 0, 0
for line in open(known):
    f = line.split()
    if f and not f[0].startswith("#") and f[0] != "test":
        out.append(line.rstrip("\n"))
for line in open(listf):
    f = line.split()
    if len(f) < 4 or f[0].startswith("#"):
        continue
    sc, run = f[1], f[3]
    for d in sorted(glob.glob(f"other/{sc}/growpatch/out/{run}/*/sq/t*")):
        if not all(os.path.exists(f"{d}/{x}") for x in ("prize0211/mean_fwd.npy", "reader-v3/mean_fwd.npy", "mask.npy")):
            continue
        p, t = d.split("/")[-3], d.split("/")[-1]
        for order in ("fwd", "rev"):
            name = f"{sc}/{run}/{p}/{t}/{order}"
            if stage == "v3":
                l = lit(d, order, "reader-v3")
                (out if l >= m3 else left).append(f"test {name} {order} {d}" if l >= m3 else f"{name} lit {l:.4f}")
            elif sc in NINE:
                l = lit(d, order, "prize0211"); n9 += 1
                (out if l >= mp else left).append(f"test {name} {order} {d}" if l >= mp else f"{name} lit {l:.4f}")
            else:
                n8 += 1
                (out if name in passed else left).append(f"test {name} {order} {d}" if name in passed else f"{name} reader-v3 under its line or not shown")
open(f"{B}/list_{tag}_{model}.txt", "w").write(f"# blind test {tag}, stage {stage}: class, name, face, folder\n" + "\n".join(out) + "\n")
open(f"{B}/leftout_{tag}_{model}.txt", "w").write("\n".join(left) + ("\n" if left else ""))
nt = sum(1 for o in out if o.startswith("test "))
print(f"stage {stage}: {nt} pictures under test, {len(left)} left out" + (f" (faces on 8.64 um scans {n8}, on 9.362 um scans {n9}; Reader V3 at its line on {len(passed)})" if stage == "prize" else f" (under {100 * m3:.0f}% lit)") + f"; {len(out) - nt} known and uncounted")
open(f"{B}/.ntest_{model}", "w").write(str(nt))
PY
nt=$(cat $B/.ntest_$model); rm -f $B/.ntest_$model
[ "$nt" -gt 0 ] || { echo "no pictures under test in this stage: nothing to show"; exit 0; }
[ "$sets" = auto ] && sets=$(( (nt + 35) / 36 ))
for r in $B/$pre?; do
  if [ -d "$r" ] && [ -z "$FORCE" ]; then echo "$r is there already: this stage was made before (FORCE=1 makes it again)"; exit 1; fi
  [ -d "$r" ] && rm -f "$r"/sheet_*.png && rmdir "$r" 2>/dev/null
done
rm -rf $B/$model
.venv/bin/python -I tools/blind_sheets.py $B/$model $B/key_${tag}_$model.json $sd $model $B/list_${tag}_$model.txt per=6 panel=420 sets=$sets 2>&1 | grep -v -i warn
for f in $B/$model/sheet_*_*.png; do
  [ -f "$f" ] || continue
  L=$(basename $f | sed -E 's/^sheet_([A-Z]+)_.*/\1/'); mkdir -p $B/$pre$L; mv $f $B/$pre$L/
done
rmdir $B/$model 2>/dev/null
for r in $B/$pre?; do [ -d $r ] && echo "$(basename $r): $(ls $r | wc -l | tr -d ' ') sheets"; done | tr '\n' ' '; echo
