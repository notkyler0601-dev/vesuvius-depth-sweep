#!/bin/bash
# Checks the whole chain on a tiny made-up scroll with letters hidden one papyrus layer under the traced sheet.
# No graphics card, no model, no internet; under a minute.
#
#   bash tests/run.sh
#
# Needs only .venv (docs/SETUP.md, step 1).  A stand-in takes the place of the ink model (tests/stand_in/), so this
# checks the cutting, the depths, the layer orders and the places, not a model.  Everything goes to out/tests/, which is
# made anew each time; out/tests/read/tiny_part1.jpg shows what was found at each depth.
cd "$(cd "$(dirname "$0")/.." && pwd)" || exit 1
P=$(pwd); T=out/tests
export PY=${PY:-$P/.venv/bin/python}
[ -x "$PY" ] || { echo "no Python environment at $PY: docs/SETUP.md, step 1"; exit 1; }
export PYINK=$PY INKROOT=$P/tests/stand_in
rm -rf $T; mkdir -p $T
echo "a stand-in, not a model" > $T/stand-in.pth; mkdir "$T/a run"; cp $T/stand-in.pth "$T/a run/step-10.pth"
"$PY" -I tests/tiny_scroll.py $T/scroll || exit 1
"$PY" -I tests/check.py prepare $T || exit 1

run() {                                          # <name> <arguments of tools/read_sheet.sh ...>: its output goes to a file
  local name=$1 sheet=$2 scan=$3 out=$4; shift 4
  bash tools/read_sheet.sh "$sheet" "$scan" "$out" "weights=$P/$T/stand-in.pth" "$@" > $T/$name.log 2>&1
  echo $? > $T/$name.exit
}
beside() {                                       # <name> <run> <picture> <options of tools/beside_check.py ...>: the second sheet beside a run
  local name=$1 read=$2 picture=$3; shift 3
  "$PY" -I tools/beside_check.py "$T/$read" $S/sheet_below $S/$picture $T/$name "$@" > $T/$name.log 2>&1
  echo $? > $T/$name.exit
}
by_hand() {                                      # <name> <folder for pieces of the scan> <scan>: one square, step by step, as tools/README.md shows it
  ( "$PY" -I tools/tifxyz_smooth.py $S/sheet $T/$1/surface sigma=24 &&
    "$PY" -I -u tools/tifxyz_direct.py $T/$1/surface 0 0 460 $T/$1/square umbilicus=$S/centre_line.json &&
    bash tools/depth_sweep.sh $T/$1/square $3 $2 $T/$1/sweep model=reader-v3 centres=-12,0 "weights=$P/$T/stand-in.pth" \
      truth=$T/known/left_ink.png valid=$T/known/left_valid.png ) > $T/$1.log 2>&1
  echo $? > $T/$1.exit
}
over_the_web() {                                 # the sheet and the scan behind web addresses: a small server on this computer
  "$PY" -I tests/serve.py $S $T/port > $T/server.log 2>&1 & local server=$! i
  for i in $(seq 100); do [ -s $T/port ] && break; sleep 0.1; done
  local at; at=http://127.0.0.1:$(cat $T/port); export no_proxy=127.0.0.1
  run no_sheet $at/nothing        $at/scan.zarr $T/web                      # a mistyped address first, then the right one,
  run web      $at/sheet          $at/scan.zarr $T/web      centres=-12 cols=0-460           # in the same folder
  kill $server
}
S=$T/scroll
# at once: the sheet; its mirror image with and without the centre line; a window of the sheet, with spaces in the names
# and a checkpoint called step-<n>; the other model; the sheet on a finer grid; a square by hand; the sheet through web addresses
run read      $S/sheet          $S/scan.zarr $T/read      name=tiny centres=-16,-12,-8,0,+12 published=$T/published.tif known=$T/known.tsv known_dir=$T/known &
run mirror    $S/sheet_mirrored $S/scan.zarr $T/mirror    name=tiny centres=-12,0,12 cols=0-460 core=$S/centre_line.json &
run mirror_nc $S/sheet_mirrored $S/scan.zarr $T/mirror_nc name=tiny centres=-12,12 cols=0-460 &
run window    $S/sheet          $S/scan.zarr "$T/a window" name=tiny centres=-12 cols=300-760 smooth=0 "weights=$P/$T/a run/step-10.pth" &
run prize     $S/sheet          $S/scan.zarr $T/prize     name=tiny centres=-12 cols=0-460 model=prize0211 published=$T/published_16bit.tif &
run fine      $S/sheet_fine     $S/scan.zarr $T/fine      name=tiny centres=-12 cols=0-460 &
by_hand hand $T/pieces $S/scan.zarr &
over_the_web &
wait
# at once: the other layer order of the mirrored sheet, which is only drawn; a scan with a third of its pieces missing
run mirror_fwd $S/sheet_mirrored $S/scan.zarr $T/mirror_nc name=tiny centres=-12,12 cols=0-460 order=fwd &
{ run gaps     $S/sheet          $T/gaps.zarr $T/gaps     name=tiny centres=-8 cols=0-460
  beside beside_unread gaps below.png; } &                                 # the second sheet lies at a depth that was not read
# and seven that have to stop with a sentence
run no_scan   $S/sheet          $S/nothing   $T/no_scan &
run elsewhere $T/elsewhere      $S/scan.zarr $T/elsewhere_read &
run mixed     $S/sheet          $S/scan.zarr "$T/a window" name=tiny centres=-8 cols=300-760 smooth=0 "weights=$P/$T/a run/step-10.pth" &
run bad_range $S/sheet          $S/scan.zarr $T/bad_range rows=500-900 &
run fraction  $S/sheet          $S/scan.zarr $T/fraction  cache_gb=0.5 &
cp -R $T/pieces $T/pieces_damaged; one=$(ls -S $T/pieces_damaged/*.bin | head -1); head -c 1000 "$one" > "$one.cut"; mv "$one.cut" "$one"
by_hand damaged   $T/pieces_damaged $S/scan.zarr &
by_hand two_scans $T/pieces         $T/gaps.zarr &
# at once too: the sheet beside a second one, traced in the next layer, for every kind of run and picture; asked for at a
# distance where there is none; and with three pictures that cannot be used
beside beside          read   below.png published=$T/published.tif &
beside beside_none     read   below.png near=30 far=40 &
beside beside_copy     read   below_copy.png drawn_on=copy &
beside beside_uncopied read   below_copy.png &
beside beside_mirror   mirror below.png &
beside beside_16bit    read   below_16bit.tif published=$T/published_16bit.tif &
beside beside_fine     fine   below.png &
beside beside_prize    prize  below.png &
beside beside_window   "a window" below.png near=10.5 &
beside beside_cut      read   below_cut.png &
beside beside_mask     read   below_mask.png &
beside beside_none_there read nothing.png &
wait
"$PY" -I tests/check.py judge $T
