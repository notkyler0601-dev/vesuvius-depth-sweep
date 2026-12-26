#!/bin/bash
# A control for section 1 of docs/REPORT.md: the four known squares cut from the surface exactly as published, without
# the smoothing that examples/pherc0814/run.sh applies first, and swept with Reader V3 at the same thirteen depths.
#
#   bash examples/pherc0814/unsmoothed.sh
#
# Run examples/pherc0814/run.sh first (it fetches the sheet and most of the chunks).  About five minutes.
# Writes out/pherc0814_unsmoothed/<square>/ and results/pherc0814/unsmoothed_by_offset.tsv.
set -e
cd "$(cd "$(dirname "$0")/../.." && pwd)"
PY=${PY:-.venv/bin/python}
B=https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com
VOL=$B/PHerc0814/volumes/20250804134230-9.362um-1.2m-113keV-masked.zarr
D=data/pherc0814; K=examples/pherc0814/known; O=out/pherc0814_unsmoothed
[ -s $D/sheet/x.tif ] || { echo "run examples/pherc0814/run.sh first"; exit 1; }
mkdir -p $O results/pherc0814
grep -v "^#" examples/pherc0814/squares.tsv | while read -r name row col; do
  Q=$O/$name
  [ -f $Q/square/xyz.npz ] || $PY -I -u tools/tifxyz_direct.py $D/sheet $row $col 1157 $Q/square > $Q.cut.log 2>&1
  bash tools/depth_sweep.sh $Q/square $VOL $D/chunks $Q/sweep model=reader-v3 truth=$K/${name}_ink.png valid=$K/${name}_valid.png \
    "title=PHerc0814, sheet 20250926051122 as published (not smoothed), $name, reader-v3: offset from the traced surface in voxels" | tail -n 3
done
$PY -I - $O results/pherc0814/unsmoothed_by_offset.tsv <<'PY'
import csv, glob, sys
rows = []                                       # the columns of results/pherc0814/depth_by_offset.tsv
for f in sorted(glob.glob(f"{sys.argv[1]}/*/sweep/reader-v3/depth.tsv")):
    for r in csv.DictReader(open(f), delimiter="\t"):
        rows.append(dict(square=f.split("/")[-4], model="reader-v3", offset=r["centre"], order=r["order"], lit=r["lit"], auc=r["auc"]))
with open(sys.argv[2], "w") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    w.writeheader(); w.writerows(rows)
print(f"wrote {sys.argv[2]} ({len(rows)} rows)")
PY
