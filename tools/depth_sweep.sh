#!/bin/bash
# Depth sweep of one rendered square: draw it deeper, read it with an ink model at many depths in both layer orders,
# and tabulate where the model sees ink.  Made after the finding that two public 9 um ink models see the known
# letters of PHerc0814 only 12 to 16 voxels toward the core of the organisers' traced surface (docs/REPORT.md, section 1).
#
#   tools/depth_sweep.sh <square dir> <volume zarr url> <chunk cache dir> <out dir> [key=value ...]
#
#   <square dir>   a square cut from a surface by tools/tifxyz_direct.py, tools/tifxyz_render.py or
#                  tools/window_render.py (xyz.npz with the scan position and unit normal of every pixel, mask.npy)
#   <volume url>   the full-resolution scan the surface belongs to (zarr v2, level 0)
#   <chunk cache>  folder for downloaded scan chunks (shared between squares, so nothing is fetched twice)
#   <out dir>      gets layers.npy (the deep stack), mask.npy, <model>/pred/ with every single prediction,
#                  <model>/depth.tsv and <model>/depth.jpg
#   model=reader-v3 | prize0211
#                  reader-v3: any checkpoint of the organisers' 17-layer network (tools/train_predict.py)
#                  prize0211: the 16-layer network of the PHerc0211 prize (tools/prize0211_ink.py)
#   weights=...    the checkpoint, relative to INKROOT (default models/reader-v3/reader-v3.pth, or
#                  models/prize0211/studio-softloss-20261023-ema.safetensors)
#   half=32        layers to each side of the rendered surface in the deep stack (32 gives 65 layers, one voxel apart)
#   centres=...    window centres to read, in layers from the rendered surface (default -24 to 24 in steps of 4;
#                  the largest centre plus half the model's window has to fit inside the stack)
#   stride=96      prize0211 only: step between its windows in pixels
#   truth=<file> valid=<file> title=<text>   passed on to tools/depth_table.py (a picture of known ink to score against)
#   max_gb=8       how much of the scan may be downloaded for the deep stack
#
# Environment: PY (a python with numpy, scipy, pillow, tifffile, requests, numcodecs; default .venv/bin/python),
#   PYINK (a python with torch; default .venv-ink/bin/python), INKROOT (the folder that holds tools/, models/ and
#   vendor/villa; default this repository).  About 30 s a square for reader-v3 and 2.5 min for prize0211 on one
#   RTX 5080 once the chunks are local.
cd "$(cd "$(dirname "$0")/.." && pwd)" || exit 1
P=$(pwd)
[ $# -ge 4 ] || { sed -n '2,29p' "$0"; exit 1; }
Q=$1; V=$2; C=$3; O=$4; shift 4
half=32; centres=-24,-20,-16,-12,-8,-4,0,4,8,12,16,20,24; model=reader-v3; ck=; max_gb=8; stride=96; extra=()
for a in "$@"; do
  case "$a" in
    half=*) half=${a#*=};; centres=*) centres=${a#*=};; model=*) model=${a#*=};; weights=*|checkpoint=*) ck=${a#*=};;
    max_gb=*) max_gb=${a#*=};; stride=*) stride=${a#*=};;
    truth=*|valid=*|title=*|ink=*|bare=*|tile=*) extra+=("$a");;
    *) echo "depth_sweep: unknown option $a"; exit 1;;
  esac
done
PY=${PY:-$P/.venv/bin/python}; PYINK=${PYINK:-$P/.venv-ink/bin/python}; R=${INKROOT:-$P}
abs() { case "$1" in /*) echo "$1";; *) echo "$P/$1";; esac; }
Q=$(abs "$Q"); C=$(abs "$C"); O=$(abs "$O"); mkdir -p "$O" "$C"
for i in "${!extra[@]}"; do                                   # file options may be given relative to the repository
  case "${extra[$i]}" in truth=*|valid=*) k=${extra[$i]%%=*}; extra[$i]="$k=$(abs "${extra[$i]#*=}")";; esac
done
if [ ! -f "$O/layers.npy" ]; then
  OMP_NUM_THREADS=${OMP_NUM_THREADS:-8} FETCH_THREADS=${FETCH_THREADS:-16} "$PY" -I -u tools/restack.py "$Q" "$O" 1.0 half=$half cache="$C" volume="$V" max_gb=$max_gb > "$O/restack.log" 2>&1 < /dev/null
fi
[ -f "$O/layers.npy" ] || { echo "depth_sweep: the deep stack was not drawn: $(tail -n 1 "$O/restack.log")"; exit 1; }

if [ "$model" = prize0211 ]; then
  ck=${ck:-models/prize0211/studio-softloss-20261023-ema.safetensors}
  M=$O/prize0211; mkdir -p "$M/pred"
  # one run gives both orders: with shift s, "fwd" has the window's sheet layer at stored offset s, "rev" at -s.
  # summary.json is written last, so it says that a run came to its end
  for c in ${centres//,/ }; do
    for s in $c $((-c)); do
      [ -f "$M/shift_$s/summary.json" ] || ( cd "$R" && "$PYINK" -I -u tools/prize0211_ink.py "$O/layers.npy" "$O/mask.npy" "$M/shift_$s" "$ck" stride=$stride shift=$s ) > "$M/shift_$s.log" 2>&1 < /dev/null
      [ -f "$M/shift_$s/summary.json" ] || { echo "depth_sweep: the model did not finish at shift $s: $(tail -n 2 "$M/shift_$s.log")"; exit 1; }
    done
    cp -f "$M/shift_$c/mean_fwd.npy" "$M/pred/prize0211_c$(printf '%+d' $c)_fwd.npy" &&
      cp -f "$M/shift_$((-c))/mean_rev.npy" "$M/pred/prize0211_c$(printf '%+d' $c)_rev.npy" || { echo "depth_sweep: the maps of depth $c were not copied"; exit 1; }
  done
  name=prize0211
else
  ck=${ck:-models/reader-v3/reader-v3.pth}
  name=$(basename "$ck" .pth)
  case "$name" in step-*) name=$(basename "$(dirname "$ck")")_$name;; esac    # as tools/window_ink.py names the maps of such a checkpoint
  mkdir -p "$O/$name"
  all_read() { local c; for c in ${centres//,/ }; do [ -f "$O/$name/pred/${name}_c$(printf '%+d' $c)_rev.png" ] || return 1; done; }
  if [ ! -f "$O/$name/summary.json" ] || ! all_read; then
    ( cd "$R" && "$PYINK" -I -u tools/train_predict.py "$O/layers.npy" "$O/mask.npy" "$O/$name" "$ck" "$centres" 192 2 ) 2>&1 < /dev/null | grep -v -i warn > "$O/$name/log.txt"
  fi
  [ -f "$O/$name/summary.json" ] || { echo "depth_sweep: the model did not finish: $(tail -n 2 "$O/$name/log.txt")"; exit 1; }
  all_read || { echo "depth_sweep: not every depth of $centres was read; half= (now $half) has to be 8 more than the largest of them"; exit 1; }
fi
"$PY" -I tools/depth_table.py "$O" "model=$name" "${extra[@]}"
