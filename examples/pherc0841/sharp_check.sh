#!/bin/bash
# Four squares of PHerc0841 looked at in the scroll's 2.403 um scan: does the sharper scan show, in the layer beside the
# trace, the ink that the 9.366 um scan shows there?  (docs/REPORT.md, section 6)
#
#   bash examples/pherc0841/sharp_check.sh [<folder for data and results>]        (the folder given to run.sh)
#
# The squares are chosen by examples/pherc0841/sharp_places.py.  The steps and tools are those of
# examples/pherc0814/sharp_check.sh.  The published surface's own normal is kept: "next" is the next bright layer on the
# minus side of the trace, the side where the sweep's negative depths lie.
# Needs examples/pherc0841/run.sh first, and step 5 of docs/SETUP.md.  About 7.5 GB of download a square, deleted afterwards.
cd "$(cd "$(dirname "$0")/../.." && pwd)" || exit 1
ROOT=${1:-$PWD}; case "$ROOT" in /*) ;; *) ROOT=$PWD/$ROOT;; esac
PY=${PY:-$PWD/.venv/bin/python}; PYINK=${PYINK:-$PWD/.venv-ink/bin/python}; INKROOT=${INKROOT:-$PWD}
VOL2=https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHerc0841/volumes/20260319124803-2.403um-0.2m-77keV-masked.zarr
E=examples/pherc0841; REG=$E/registration_2p403_to_9p366.json
D=$ROOT/data/pherc0841; S=$ROOT/out/pherc0841; O=$ROOT/out/pherc0841_sharp; R=${RESULTS:-results/pherc0841_sharp}
HEC=${HEC:-$INKROOT/models/hecate/hecate_2.4um.pth}; RUNTIME=${RUNTIME:-$INKROOT/vendor/hecate/hecate.py}
[ -s "$HEC" ] && [ -s "$RUNTIME" ] || { echo "the sharp-scan model is missing: see step 5 of docs/SETUP.md"; exit 1; }
mkdir -p "$O" "$R"
[ -s $E/sharp_places.txt ] || "$PY" -I $E/sharp_places.py "$S" $E/sharp_places.txt
grep -v "^#" $E/sharp_places.txt | while read -r sheet row col depth why; do
  id=${sheet}_r${row}_c${col}; U=$O/$id; Q=$S/$sheet/sq/r${row}_c${col}; mkdir -p "$U"
  case "$depth" in -*) ;; *) echo "$id: its deep reading lies on the plus side; not handled here"; continue;; esac
  if [ ! -f "$U/lay/own/layers.npy" ] && [ ! -f "$U/h/${id}__own/prob_rev_s0.npy" ]; then
    [ -f "$U/s9/xyz.npz" ] || "$PY" -I -u tools/tifxyz_direct.py "$S/$sheet/surface" "$row" "$col" 1157 "$U/s9" > "$U/cut.log" 2>&1
    "$PY" -I tools/sharp_from9.py "$U/s9" $REG "$U/surf" shift=-40 > "$U/from9.log" 2>&1 || { echo "$id: not carried over"; continue; }
    "$PY" -I -u tools/sharp_render.py "$U/surf" "$U/deep" volume=$VOL2 cache="$U/chunks" ledger="$O/ledger.json" layers=176 workers=${WORKERS:-6} threads=6 limit_gb=60 > "$U/render.log" 2>&1 < /dev/null
    find "$U/chunks" -name '*.bin' -delete
    [ -f "$U/deep/layers.npy" ] || { echo "$id: not drawn, see $U/render.log"; continue; }
    "$PY" -I -u tools/sharp_layer.py "$U/deep" "$U/lay" zero=128 > "$U/layer.log" 2>&1
    rm -f "$U/deep/layers.npy" "$U/surf/xyz.npz"
  fi
  if [ ! -f "$U/h/${id}__next/prob_rev_s0.npy" ]; then
    "$PYINK" -I -u tools/sharp_hecate.py "$HEC" "$U/h" "${id}__own=$U/lay/own" "${id}__next=$U/lay/next" shifts=0 orders=rev batch=${BATCH:-4} threads=8 runtime="$RUNTIME" > "$U/read.log" 2>&1
    [ -f "$U/h/${id}__next/prob_rev_s0.npy" ] && rm -f "$U/lay/own/layers.npy" "$U/lay/next/layers.npy"
  fi
  "$PY" -I tools/sharp_confirm.py "$U" "$id" "$row" "$col" "$Q/sweep" "$D/$sheet/published/reader-v3.tif" "$R/$id" deeper="$depth" scan=9.366 next="on the minus side" | tee "$R/$id.txt"
  [ -f "$U/lay/layer.json" ] && sed "s#$ROOT/##" "$U/lay/layer.json" > "$R/${id}_layer.json"
done
"$PY" -I $E/sharp_figure.py "$S" "$O" "$R" "${FIGURES:-docs/figures}/pherc0841_sharp.png"
