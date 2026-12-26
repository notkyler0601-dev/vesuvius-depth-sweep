#!/bin/bash
# The depth test on PHerc0814, from public data only (README.md, "Reproduce the measurements").
#
#   bash examples/pherc0814/run.sh [reader-v3] [prize0211]        (default: both models)
#
# Fetches the organisers' traced sheet 20250926051122 as they publish it on the 9.362 um scan, smooths it, cuts the
# four squares (a centimetre a side, overlapping) where their own 2.4 um scan shows letters, and reads each at thirteen depths in both layer
# orders.  Needs the set-up of docs/SETUP.md (two Python environments, the weights, the organisers' code).
# Downloads about 0.9 GB of scan chunks into data/pherc0814/chunks and 0.2 GB of published pictures.  Writes out/pherc0814/<square>/sweep/<model>/
# depth.tsv and depth.jpg, then the tables and figures of docs/REPORT.md, section 1 (examples/pherc0814/figures.py).
set -e
cd "$(cd "$(dirname "$0")/../.." && pwd)"
PY=${PY:-.venv/bin/python}
B=https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com
SEG=$B/PHerc0814/segments/20250926051122-auto_grown_20250926051122829
VOL=$B/PHerc0814/volumes/20250804134230-9.362um-1.2m-113keV-masked.zarr
D=data/pherc0814; K=examples/pherc0814/known
MODELS=${*:-reader-v3 prize0211}
mkdir -p $D/sheet $D/chunks out/pherc0814
for f in meta.json x.tif y.tif z.tif; do
  [ -s $D/sheet/$f ] || { curl -sfL --max-time 600 -o $D/sheet/$f.part "$SEG/mesh/20250926051122-on-20250804134230-9.362um.tifxyz/$f" && mv $D/sheet/$f.part $D/sheet/$f; }
done
[ -s $D/sheet_s24/x.tif ] || $PY -I tools/tifxyz_smooth.py $D/sheet $D/sheet_s24 sigma=24
grep -v "^#" examples/pherc0814/squares.tsv | while read -r name row col; do
  Q=out/pherc0814/$name
  [ -f $Q/square/xyz.npz ] || $PY -I -u tools/tifxyz_direct.py $D/sheet_s24 $row $col 1157 $Q/square > $Q.cut.log 2>&1
  for m in $MODELS; do
    bash tools/depth_sweep.sh $Q/square $VOL $D/chunks $Q/sweep model=$m truth=$K/${name}_ink.png valid=$K/${name}_valid.png \
      "title=PHerc0814, 9.362 um scan, sheet 20250926051122, $name, $m: offset from the traced surface in voxels (negative = toward the core)" | tail -n 5
  done
done
# the organisers' own published pictures of the sheet on this scan, for the side-by-side (233 MB)
P=$SEG/ink-detection/PHerc0814-20250926051122-9.362um-1.2m-113keV-volume-20250804134230
mkdir -p $D/published
for pair in reader-v3:20261019111505-reader-v3-tile384-stride192 reader-v4:20261128161652-reader-v4-tile384-stride192 argus-v3:20261117205746-argus-v3-tile384-stride192 ink9um:20260814010243-ink9um-hybrid3d2d-s43-20k-tile128-stride64; do
  [ -s $D/published/${pair%%:*}.tif ] || { curl -sfL --max-time 900 -o $D/published/${pair%%:*}.tif.part "$P-${pair#*:}.tif" && mv $D/published/${pair%%:*}.tif.part $D/published/${pair%%:*}.tif; }
done
$PY -I examples/pherc0814/figures.py out/pherc0814 $D/published $K results/pherc0814 docs/figures
