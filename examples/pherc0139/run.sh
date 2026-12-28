#!/bin/bash
# The third scroll: PHerc0139, from public data only (docs/REPORT.md, section 7).
#
#   bash examples/pherc0139/run.sh [<folder for data and results>]        (default: this repository)
#
# Fetches the neighbouring turns the organisers traced (surfaces, 60 MB) and their pictures of the 2.399 um scan for six of
# them (0.4 GB), measures how far each turn lies from the next (spacing.py), reads one window of 3 by 3 squares along the
# traces of w037 and of w052 at nine depths with Reader V3 (tools/read_sheet.sh, as it comes), and asks whether each trace
# shows the writing of the turns on both sides of it (turns.py), which are turns the model was not trained on (turns.txt).
# Then it draws the picture and the chart (picture.py, chart.py).  Turns, windows and marks were written down before the
# first ink picture was opened (docs/FIXED_BEFOREHAND.md, December 27).
#
# Needs docs/SETUP.md, steps 1, 2 and the first download of 3.  Fetches about 5 GB of the scan.
set -e
cd "$(cd "$(dirname "$0")/../.." && pwd)"
ROOT=${1:-$PWD}; case "$ROOT" in /*) ;; *) ROOT=$PWD/$ROOT;; esac
PY=${PY:-$PWD/.venv/bin/python}
B=https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHerc0139
VOL=$B/volumes/20250728140407-9.362um-1.2m-113keV-masked.zarr
D=$ROOT/data/pherc0139; O=$ROOT/out/pherc0139; mkdir -p "$D" "$O"
get() { [ -s "$2" ] || { curl -sfL --retry 3 --max-time 900 -o "$2.part" "$1" && mv "$2.part" "$2"; } || { echo "could not fetch $1" >&2; exit 1; }; }
"$PY" -I examples/pherc0139/spacing.py "$D" results/pherc0139
# the traces that are read, and the turns beside them
READ="20260310000000-w037_2026031015 20260227000000-w052_2026022705"
BESIDE="20260316000000-w036_2026031607 20260306000000-w038_2026030608 20260306000001-w051_2026030600 20260220000000-w053_2026022021"
for s in $READ $BESIDE; do
  id=${s%%-*}; mkdir -p "$D/$id/published"
  get "$B/segments/$s/ink-detection/PHerc0139-$id-2.399um-0.22m-78keV-volume-20260102150214-20260417190342-new_canon_autoresearch_recipe-tile256-stride128.tif" "$D/$id/published/sharp.tif"
done
for s in $BESIDE; do
  id=${s%%-*}
  [ -s "$O/${id}_smooth/meta.json" ] || "$PY" -I tools/tifxyz_smooth.py "$D/$id/sheet_t2" "$O/${id}_smooth" sigma=24
done
bash tools/read_sheet.sh "$D/20260310000000/sheet_t2" "$VOL" "$O/20260310000000" rows=440-3645 cols=3340-6545 cache="$D/chunks"
bash tools/read_sheet.sh "$D/20260227000000/sheet_t2" "$VOL" "$O/20260227000000" rows=540-3745 cols=2680-5885 cache="$D/chunks"
"$PY" -I examples/pherc0139/turns.py "$D" "$O" results/pherc0139
"$PY" -I examples/pherc0139/picture.py "$D" "$O" docs/figures/pherc0139_turns.png
"$PY" -I examples/pherc0139/chart.py results/pherc0139 docs/figures/pherc0139_by_depth.png
