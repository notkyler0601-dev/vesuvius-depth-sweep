#!/bin/bash
# The patches of the public dataset ATLAS-15k drawn and read with this project's chain.
# The dataset lies in data/atlas15k (18 parquet files), its index in out/atlas/index.tsv
# (tools/atlas_index.py).
#
#   bash tools/atlas_run.sh render <ids file> [jobs=6]
#       every patch named in <ids file> (one id per line) is written as a tifxyz folder out/atlas/p/<scroll>/<id>/
#       (tools/atlas_tifxyz.py) and drawn as it is: 33 layers one voxel apart along the grid's own normal
#       (tools/tifxyz_direct.py without a centre line, tools/restack.py), into .../<id>/sq/.  Uses the processor only.
#   bash tools/atlas_run.sh read <ids file> [model=reader-v3]
#       one model on every drawn patch of the list that it has not read (tools/atlas_read.py: loaded once).  Takes
#       the screen's lock on the graphics chip (out/own_screen/reader.lock).
#   bash tools/atlas_run.sh table <ids file> <out.tsv> [model=reader-v3]
#       one line per read patch: scroll, id, centre, the shares above one half in both layer orders, and so on.
P=$(cd "$(dirname "$0")/.." && pwd); cd "$P" || exit 1
STAGE=$1
[ -f "$2" ] || { echo "usage: see the head of tools/atlas_run.sh"; exit 1; }
IDS=$(readlink -f "$2")
BASE=https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com
A=$P/out/atlas; L=$A/atlas.log
# ATLAS_SMOOTH=<voxels> in the environment: every patch is drawn from its surface smoothed over that width
# (tools/tifxyz_smooth.py; the dataset's grids are rough at the scale of their own step, which dims the reading;
# docs/ATLAS_SCREEN.md).  The smoothed copy and its layers go to out/atlas/ps<voxels>/ instead of out/atlas/p/;
# give such a run its own ids file, because the lists written beside the ids file carry no width in their names.
# ATLAS_HALF=<layers to each side> (default 16, 33 layers): more layers let the reader look further from the surface.
# ATLAS_CENTRES=<list>: the centres the reader uses (default -6,-4,-2,0,2,4,6).  ATLAS_MEASURE=best3: the table's
# columns fwd_inner and rev_inner carry the best run of three neighbouring centres instead of the mean over all
# centres (the mean is always in fwd_meanmap, rev_meanmap, the best run always in fwd_best3, rev_best3).
R=$A/p${ATLAS_SMOOTH:+s$ATLAS_SMOOTH}${ATLAS_HALF:+h$ATLAS_HALF}
export ATLAS_SMOOTH ATLAS_HALF
say() { echo "$(date '+%m-%d %H:%M:%S') atlas $STAGE $(basename "$IDS"): $*" | tee -a $L; }

if [ "$STAGE" = render ]; then
  JOBS=${3:-6}
  .venv/bin/python -I tools/atlas_tifxyz.py $A/index.tsv data/atlas15k $A/p "$IDS" > "$IDS.todo.new" 2> "$IDS.todo.err" || { say "the patches could not be written: $(tail -1 "$IDS.todo.err" | cut -c1-160)"; exit 1; }
  mv "$IDS.todo.new" "$IDS.todo"
  one() {
    sc=$1; id=$2; size=$3; scan=$4; D=$R/$sc/$id; Q=$D/sq
    [ -f $Q/layers.npy ] && return 0
    mkdir -p $Q $P/other/$sc/data/l0chunks
    if [ -n "$ATLAS_SMOOTH" ]; then
      $P/.venv/bin/python -I $P/tools/tifxyz_smooth.py $A/p/$sc/$id $D sigma=$ATLAS_SMOOTH > $Q/smooth.log 2>&1 < /dev/null || { echo "$sc $id: could not be smoothed: $(tail -1 $Q/smooth.log | cut -c1-160)"; return 0; }
    fi
    nice -n 5 $P/.venv/bin/python -I -u $P/tools/tifxyz_direct.py $D 0 0 $size $Q > $Q/render.log 2>&1 < /dev/null \
      && FETCH_THREADS=8 nice -n 5 $P/.venv/bin/python -I -u $P/tools/restack.py $Q $Q/s1.0 1.0 ${ATLAS_HALF:+half=$ATLAS_HALF} cache=$P/other/$sc/data/l0chunks volume=$BASE/$sc/volumes/$scan max_gb=8 >> $Q/render.log 2>&1 < /dev/null \
      && mv $Q/s1.0/layers.npy $Q/layers.npy && mv $Q/s1.0/restack.json $Q/restack.json && rm -f $Q/s1.0/mask.npy $Q/s1.0/published_rc.npz $Q/published_rc.npz && rmdir $Q/s1.0
    [ -f $Q/layers.npy ] || echo "$sc $id: could not be drawn: $(tail -1 $Q/render.log | cut -c1-160)"
    return 0
  }
  export -f one; export A P BASE R
  n=$(wc -l < "$IDS.todo")
  say "$n patches, $JOBS at a time"
  xargs -P "$JOBS" -L 1 bash -c 'one "$@"' _ < "$IDS.todo" > "$IDS.render.out" 2>&1
  d=0; while read -r sc id size scan; do [ -f $R/$sc/$id/sq/layers.npy ] && d=$((d+1)); done < "$IDS.todo"
  say "drawn: $d of $n ($(df -BG --output=avail $P | tail -1 | tr -d ' ') free)"
  exit 0
fi

if [ "$STAGE" = read ]; then
  MODEL=${3:-reader-v3}
  [ -f "$IDS.todo" ] || { echo "render the list first"; exit 1; }
  while read -r sc id size scan; do [ -f $R/$sc/$id/sq/layers.npy ] && echo "$R/$sc/$id/sq"; done < "$IDS.todo" > "$IDS.sq"
  export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8
  exec 9> out/own_screen/reader.lock
  flock -n 9 || { say "waiting for its turn on the graphics chip"; flock 9; }
  say "the graphics chip is free, reading $(wc -l < "$IDS.sq") patches with $MODEL"
  ( cd $P/train && TRAIN_THREADS=8 $P/.venv-ink/bin/python -I -u tools/atlas_read.py "$IDS.sq" models/$MODEL/$MODEL.pth $MODEL ${ATLAS_CENTRES:+centres=$ATLAS_CENTRES} ) 2>&1 < /dev/null | grep -v -i warn > "$IDS.read_$MODEL.log"
  say "read: $(grep -c 'above 0.5' "$IDS.read_$MODEL.log") now, $(tail -1 "$IDS.read_$MODEL.log" | cut -c1-80)"
  exit 0
fi

if [ "$STAGE" = table ]; then
  OUT=$3; MODEL=${4:-reader-v3}
  .venv/bin/python -I - "$IDS.todo" "$R" "$MODEL" "$OUT" "${ATLAS_MEASURE:-mean}" <<'PY'
import json, os, sys
todo, A, model, out, measure = sys.argv[1:6]
n = 0
with open(out + ".new", "w") as f:
    f.write("scroll\tid\tsize_px\tcx\tcy\tcz\tarea_cm2\tfwd\trev\tfwd_inner\trev_inner\tfwd_p99\trev_p99\tfwd_mean\trev_mean\tpixels\tfwd_meanmap\trev_meanmap\tfwd_best3\trev_best3\tfwd_best3_c\trev_best3_c\tmeasure\n")
    for l in open(todo):
        sc, pid, size, scan = l.split()
        d = f"{A}/{sc}/{pid}"
        p = f"{d}/sq/{model}/summary.json"
        if not os.path.exists(p):
            continue
        s = json.load(open(p)); m = json.load(open(f"{d}/meta.json"))
        fi = s["fwd_inner"]["above_half"] if s.get("fwd_inner") else float("nan")
        ri = s["rev_inner"]["above_half"] if s.get("rev_inner") else float("nan")
        c = m["centre_xyz"]
        b3 = s.get("best3") or {}
        bf, br = (b3.get("fwd") or {}).get("above_half", float("nan")), (b3.get("rev") or {}).get("above_half", float("nan"))
        cf, cr = (b3.get("fwd") or {}).get("centre", ""), (b3.get("rev") or {}).get("centre", "")
        mf, mr = fi, ri
        if measure == "best3" and bf == bf and br == br:
            fi, ri = bf, br
        f.write(f"{sc}\t{pid}\t{size}\t{c[0]}\t{c[1]}\t{c[2]}\t{m['area_cm2']:.4f}\t{s['fwd']['above_half']:.5f}\t{s['rev']['above_half']:.5f}\t{fi:.5f}\t{ri:.5f}\t"
                f"{s['fwd']['p99']:.4f}\t{s['rev']['p99']:.4f}\t{s['fwd']['mean']:.5f}\t{s['rev']['mean']:.5f}\t{s['counted_pixels']}\t{mf:.5f}\t{mr:.5f}\t{bf:.5f}\t{br:.5f}\t{cf}\t{cr}\t{measure}\n")
        n += 1
os.replace(out + ".new", out)
print(f"{n} patches -> {out}")
PY
  exit 0
fi
echo "usage: see the head of tools/atlas_run.sh"; exit 1
