#!/bin/bash
# The whole traced sheet 20250926051122 of PHerc0814 read at five depths (docs/REPORT.md, section 2).
#
#   bash examples/pherc0814/sheet.sh [first column] [last column]      (default: the whole sheet, columns 0 to 50623)
#
# Run examples/pherc0814/run.sh first: it fetches the sheet and the organisers' published pictures.  The sheet's flat
# picture is 5,400 by 51,780 pixels; it is read in squares of 1,157 pixels on a lattice of 1,024 (161 squares have
# traced surface on 15% or more of them), each at the centres -16, -12, -8, -4 and 0 in both layer orders.  Our run
# took 48 minutes on one RTX 5080, most of it download.  The chunk cache is kept under 20 GB; the layer stacks are
# removed as they are read.
# Writes out/pherc0814_sheet/sq/r<row>_c<col>/ and, with tools/sheet_compose.py, one picture per depth and the
# composites on the grid of the published picture (TIFFs in out/pherc0814_sheet/; tables in results/pherc0814_sheet/).
# For the whole sheet it also draws the figures, asks where the sheet passes beneath itself (tools/sheet_turns.py) and
# checks there that the read 12 voxels deeper shows what the published picture shows one turn further on
# (tools/sheet_turn_check.py).
cd "$(cd "$(dirname "$0")/../.." && pwd)" || exit 1
PY=${PY:-.venv/bin/python}
B=https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com
VOL=$B/PHerc0814/volumes/20250804134230-9.362um-1.2m-113keV-masked.zarr
D=data/pherc0814; O=out/pherc0814_sheet; C=$D/sheet_chunks; S=1157; H=5400; W=51780
[ -s $D/sheet_s24/x.tif ] || { echo "run examples/pherc0814/run.sh first"; exit 1; }
FIRST=${1:-0}; LAST=${2:-$((W - S))}
mkdir -p $O/sq $C
for col in $(seq 0 1024 $((W - S))) $((W - S)); do
  [ "$col" -ge "$FIRST" ] && [ "$col" -le "$LAST" ] || continue
  for row in $(seq 0 1024 $((H - S))) $((H - S)); do
    Q=$O/sq/r${row}_c${col}
    [ -f $Q/done ] && continue
    mkdir -p $Q
    if ! $PY -I -u tools/tifxyz_direct.py $D/sheet_s24 $row $col $S $Q/square > $Q/cut.log 2>&1; then
      echo "nopiece" > $Q/done; rm -rf $Q/square; continue
    fi
    frac=$($PY -I -c "import numpy as np, sys; print(int(100 * (np.load(sys.argv[1]) > 0).mean()))" $Q/square/mask.npy)
    if [ "$frac" -lt 15 ]; then echo "skip $frac" > $Q/done; rm -rf $Q/square; continue; fi
    bash tools/depth_sweep.sh $Q/square $VOL $C $Q/sweep model=reader-v3 half=24 centres=-16,-12,-8,-4,0 max_gb=6 > $Q/sweep.log 2>&1 < /dev/null
    if [ -f $Q/sweep/reader-v3/depth.tsv ]; then
      rm -f $Q/sweep/layers.npy $Q/square/xyz.npz $Q/square/published_rc.npz
      echo "ok $frac" > $Q/done
      echo "$(date +%H:%M:%S) r$row c$col data $frac% $(grep 'rev: lit' $Q/sweep.log | cut -c15-110)"
    else
      echo "$(date +%H:%M:%S) r$row c$col FAILED: $(tail -n 1 $Q/sweep.log | cut -c1-140)"
    fi
    kb=$(du -sk $C | cut -f1)
    [ "$kb" -gt 20000000 ] && find $C -type f -mmin +15 -delete
  done
done
# the pictures on the published picture's grid (TIFFs stay in out/; tables go to results/)
N=pherc0814_20250926051122_reader-v3
$PY -I tools/sheet_compose.py $O/sq $O/$N shape=$H,$W published=$D/published/reader-v3.tif \
    known=examples/pherc0814/squares.tsv known_dir=examples/pherc0814/known | tee $O/marks.txt
mkdir -p results/pherc0814_sheet
cp $O/marks.txt $O/${N}_summary.json $O/${N}_*_squares.tsv results/pherc0814_sheet/
if [ "$FIRST" = 0 ] && [ "$LAST" = $((W - S)) ]; then
  $PY -I examples/pherc0814/sheet_figures.py $O/$N $D/published/reader-v3.tif docs/figures
  $PY -I tools/sheet_coverage.py $D/sheet $D/published/reader-v3.tif | tee results/pherc0814_sheet/coverage.txt
  $PY -I tools/sheet_turns.py $D/sheet examples/pherc0814/centre_line.json blocks=$O/${N}_blocks.npz \
      squares=examples/pherc0814/squares.tsv,examples/pherc0814/sharp_places.txt | tee results/pherc0814_sheet/turns.txt
  $PY -I tools/sheet_turn_check.py $D/sheet_s24 $D/sheet $O/${N}_c-12.tif $O/${N}_centre0.tif $D/published/reader-v3.tif \
      $O/${N}_pixmax_centre.tif centre=examples/pherc0814/centre_line.json out=results/pherc0814_sheet/turn_check.json \
      | tee results/pherc0814_sheet/turn_check.txt
fi
