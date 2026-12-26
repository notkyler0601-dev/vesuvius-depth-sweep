#!/bin/bash
# Squares of the sheet looked at in the scroll's 2.4 um scan (docs/REPORT.md, "Both layers on the sharper scan").
#
#   bash examples/pherc0814/sharp_check.sh [places file]        (default: examples/pherc0814/sharp_places.txt)
#
# A line of the places file names one square of the sheet: <id> <row0> <col0> [how it was chosen], the corner in the
# published flat picture (side 1,157 px).  The square's surface, traced on the 9.362 um scan, is carried into the
# 2.399 um scan of the same scroll with the organisers' registration of the two scans; 176 layers are drawn there; the papyrus layer the
# surface sits in and the next layer toward the core are cut out by brightness alone; the organisers' sharp-scan
# model (Hecate 2.4 um) reads both.  tools/sharp_confirm.py then sets that beside the 9.362 um pictures of the square.
#
# Needs examples/pherc0814/run.sh (the sheet and the published pictures) and step 5 of docs/SETUP.md (the sharp-scan
# model).  A square's sweep is taken from examples/pherc0814/sheet.sh if that was run, and made here if not.
# A square: about 7.5 GB of download (deleted afterwards), five minutes of drawing and two of reading on one RTX 5080.
# Writes out/pherc0814_sharp/ and results/pherc0814_sharp/<id>.jpg, .json and .txt, and <id>_layer.json (where the
# two layers were found in the sharp scan: the record of tools/sharp_layer.py).
cd "$(cd "$(dirname "$0")/../.." && pwd)" || exit 1
PY=${PY:-.venv/bin/python}; PYINK=${PYINK:-.venv-ink/bin/python}
B=https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com
VOL9=$B/PHerc0814/volumes/20250804134230-9.362um-1.2m-113keV-masked.zarr
VOL2=$B/PHerc0814/volumes/20260309142202-2.399um-0.2m-78keV-masked.zarr
E=examples/pherc0814; REG=$E/registration_2p399_to_9p362.json; UMB=$E/centre_line.json
D=data/pherc0814; O=out/pherc0814_sharp; R=results/pherc0814_sharp; N=pherc0814_20250926051122_reader-v3
HEC=${HEC:-models/hecate/hecate_2.4um.pth}; RUNTIME=${RUNTIME:-vendor/hecate/hecate.py}
[ -s $D/sheet_s24/x.tif ] && [ -s $D/published/reader-v3.tif ] || { echo "run examples/pherc0814/run.sh first"; exit 1; }
[ -s $HEC ] && [ -s $RUNTIME ] || { echo "the sharp-scan model is missing: see step 5 of docs/SETUP.md"; exit 1; }
mkdir -p $O/chunks $R $D/sheet_chunks
grep -v "^#" "${1:-$E/sharp_places.txt}" | while read -r id row col why; do
  [ -n "$id" ] || continue
  U=$O/$id; Q=out/pherc0814_sheet/sq/r${row}_c${col}
  [ -f $Q/sweep/reader-v3/depth.tsv ] || Q=$U          # not a square of the whole-sheet run: its sweep is kept here
  mkdir -p $U
  # 1. the square on the 9.362 um scan, and its sweep if the whole-sheet run has not made it
  [ -f $U/s9/xyz.npz ] || $PY -I -u tools/tifxyz_direct.py $D/sheet_s24 $row $col 1157 $U/s9 > $U/cut.log 2>&1 || { echo "$id: no surface there"; continue; }
  if [ ! -f $Q/sweep/reader-v3/depth.tsv ]; then
    bash tools/depth_sweep.sh $U/s9 $VOL9 $D/sheet_chunks $Q/sweep model=reader-v3 half=24 centres=-16,-12,-8,-4,0 max_gb=6 > $U/sweep.log 2>&1 < /dev/null
    rm -f $Q/sweep/layers.npy
  fi
  # 2. carried into the sharp scan (normal turned outward, moved 40 voxels toward the core), drawn 176 layers deep
  if [ ! -f $U/lay/own/layers.npy ] && [ ! -f $U/h/${id}__own/prob_rev_s0.npy ]; then
    $PY -I tools/sharp_from9.py $U/s9 $REG $U/surf outward=$UMB shift=-40 > $U/from9.log 2>&1 || { echo "$id: not carried"; continue; }
    $PY -I -u tools/sharp_render.py $U/surf $U/deep volume=$VOL2 cache=$O/chunks ledger=$O/ledger.json layers=176 workers=6 threads=6 limit_gb=260 > $U/render.log 2>&1 < /dev/null
    find $O/chunks -name '*.bin' -delete
    [ -f $U/deep/layers.npy ] || { echo "$id: not drawn, see $U/render.log"; continue; }
    # 3. the layer the surface sits in and the next one toward the core (the carried surface is in layer 88 + 40 = 128)
    $PY -I -u tools/sharp_layer.py $U/deep $U/lay zero=128 > $U/layer.log 2>&1
    rm -f $U/deep/layers.npy $U/surf/xyz.npz
  fi
  # 4. the sharp-scan model on both stacks, layer order rev (the stacks' layer numbers grow outward)
  if [ ! -f $U/h/${id}__next/prob_rev_s0.npy ]; then
    $PYINK -I -u tools/sharp_hecate.py $HEC $U/h ${id}__own=$U/lay/own ${id}__next=$U/lay/next shifts=0 orders=rev batch=4 threads=8 runtime=$RUNTIME > $U/read.log 2>&1
    [ -f $U/h/${id}__next/prob_rev_s0.npy ] && rm -f $U/lay/own/layers.npy $U/lay/next/layers.npy
  fi
  # 5. beside the 9.362 um pictures of the same square (and the whole-sheet composites, if sheet.sh has made them;
  #    and the known ink, for the squares of examples/pherc0814/known)
  SHEET=""; [ -f out/pherc0814_sheet/${N}_pixmax.tif ] && SHEET="sheet=out/pherc0814_sheet/$N"
  TRUTH=""; [ -f $E/known/${id}_ink.png ] && TRUTH="truth=$E/known/${id}_ink.png valid=$E/known/${id}_valid.png"
  $PY -I tools/sharp_confirm.py $U $id $row $col $Q/sweep $D/published/reader-v3.tif $R/$id $SHEET $TRUTH | tee $R/$id.txt
  [ -f $U/lay/layer.json ] && cp $U/lay/layer.json $R/${id}_layer.json
done
