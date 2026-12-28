#!/bin/bash
# The second scroll: PHerc0841, from public data only (docs/REPORT.md, section 6).
#
#   bash examples/pherc0841/run.sh [<folder for data and results>]        (default: this repository)
#
# Fetches the three sheets the organisers traced on the 9.366 um scan, with their published ink pictures (0.2 GB), reads
# every sheet at nine depths with Reader V3 (tools/read_sheet.sh, as it comes), then
#   1. asks at which depth each sheet's OWN writing is read best              (own_layer.py)
#   2. reads six more depths, 20 to 28 voxels to either side, and asks whether the writing of a NEIGHBOURING sheet can be
#      read from a trace that does not run in it                              (neighbours.py)
#   3. repeats 1 on the sheets exactly as published, not smoothed
# and draws the pictures (figure.py).  Known ink is the organisers' own picture of the scroll's 2.403 um scan.  What counts
# as a gain was written down before the first picture was opened (docs/FIXED_BEFOREHAND.md, December 27).
#
# Needs docs/SETUP.md, steps 1, 2 and the first download of 3.  Fetches about 5 GB of the scan.
set -e
cd "$(cd "$(dirname "$0")/../.." && pwd)"
ROOT=${1:-$PWD}; case "$ROOT" in /*) ;; *) ROOT=$PWD/$ROOT;; esac
PY=${PY:-$PWD/.venv/bin/python}
B=https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHerc0841
VOL=$B/volumes/20250821151531-9.366um-1.2m-113keV-masked.zarr
D=$ROOT/data/pherc0841; O=$ROOT/out/pherc0841; mkdir -p "$D" "$O"
get() { [ -s "$2" ] || { curl -sfL --retry 3 --max-time 900 -o "$2.part" "$1" && mv "$2.part" "$2"; } || { echo "could not fetch $1" >&2; exit 1; }; }
SHEETS="20260220213127-w00 20260220214732-auto_grown_20260220144552896 20260221022814-auto_grown_20260220174252405"
for s in $SHEETS; do
  id=${s%%-*}; mkdir -p "$D/$id/sheet" "$D/$id/published"
  for f in meta.json x.tif y.tif z.tif; do get "$B/segments/$s/mesh/$id-on-20250821151531-9.366um.tifxyz/$f" "$D/$id/sheet/$f"; done
  P=$B/segments/$s/ink-detection/PHerc0841-$id
  for m in reader-v3:20261019111505-reader-v3-tile384-stride192 reader-v4:20261128161652-reader-v4-tile384-stride192 \
           argus-v3:20261117205746-argus-v3-tile384-stride192 ink9um:20260814010243-ink9um-hybrid3d2d-s43-20k-tile128-stride64; do
    get "$P-9.366um-1.2m-113keV-volume-20250821151531-${m#*:}.tif" "$D/$id/published/${m%%:*}.tif"
  done
  get "$P-2.403um-0.22m-77keV-volume-20260319124803-20260417190342-new_canon_autoresearch_recipe-tile256-stride128.tif" "$D/$id/published/sharp.tif"
done
for s in $SHEETS; do
  id=${s%%-*}
  read_it() { bash tools/read_sheet.sh "$D/$id/sheet" "$VOL" "$O/$1" cache="$D/chunks" published="$D/$id/published/reader-v3.tif" "${@:2}"; }
  read_it "$id"
  read_it "${id}_far" centres=-28,-24,-20,0,20,24,28
  read_it "${id}_raw" smooth=0
done
"$PY" -I examples/pherc0841/own_layer.py "$D" "$O" results/pherc0841
"$PY" -I examples/pherc0841/neighbours.py "$D" "$O" results/pherc0841
"$PY" -I examples/pherc0841/figure.py "$D" "$O" results/pherc0841 docs/figures
"$PY" -I examples/pherc0841/tables.py results/pherc0841
