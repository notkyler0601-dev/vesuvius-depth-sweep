#!/bin/bash
# Read a traced sheet, or a part of one, at several depths, with one command: one picture per depth, all of them on the
# grid of the sheet's published flat picture, and one that shows them all together.
#
#   bash tools/read_sheet.sh <sheet> <scan> <out dir> [key=value ...]
#
#   <sheet>      the traced sheet: a tifxyz folder (x.tif, y.tif, z.tif, meta.json), or its web address
#   <scan>       the scan the sheet was traced on: the web address of the zarr, or a folder
#   <out dir>    gets everything that is made
#
#   rows=<first>-<last>  cols=<first>-<last>     read only this part, in pixels of the flat picture (default: all of it)
#   centres=-16,-12,-8,-4,0,4,8,12,16            the depths, in voxels from the traced surface
#   core=<json>          the scroll's centre line ("control_points": x, y, z).  With it a minus always means "toward the
#                        core"; without it a minus means "against the grid's own normal", whichever way that points
#   order=rev            the layer order the pictures are drawn from.  Both orders are always read, and real ink shows in one
#                        of them only.  The same command with order=fwd draws the other one: nothing is read again, and the
#                        pictures are called <name>_fwd_...  With core=, ink on the side that faces the core shows in rev;
#                        without it that depends on which way the sheet's grid faces, so look at both
#   published=<tif>      the sheet's published ink picture, to stand above the new ones
#   model=reader-v3      or prize0211;  weights=<file>  another checkpoint of the organisers' 17-layer network
#   smooth=24            how far the surface is smoothed first, in voxels; 0 reads it exactly as published
#   known=<tsv> known_dir=<folder>               places where the ink is known, to score every depth there
#   cache=<folder>       where pieces of the scan are kept (default: <out dir>/chunks, emptied as it passes cache_gb=20;
#                        a folder you name yourself is emptied only if you give cache_gb as well).  One scan, one folder
#   min_data=15          squares with traced surface on less than this many percent of them are not read
#   name=<text>          first part of the names of the pictures (default: the model's name, and the part of the sheet)
#
# How it works: the sheet is cut into squares of about a centimetre (1,157 pixels, neighbours overlap by 133), each is
# read by tools/depth_sweep.sh at every depth in both layer orders, and tools/sheet_compose.py puts them together.
# Stopped or failed runs can be started again with the same command; finished squares are not read twice.
#
# Writes <out dir>/<name>_part1.jpg (every depth in one overview; a very wide sheet gets several parts), and in full size
# <name>_centre0.tif (at the traced surface), <name>_c<depth>.tif (one per depth), <name>_pixmax.tif and _region.tif (the
# depths put into one); <name>_summary.json, and sq/r<row>_c<column>/ for every square.  tools/sheet_compose.py says what
# each file holds.
#
# Needs docs/SETUP.md, steps 1 to 3.  Environment: PY, PYINK and INKROOT as in tools/depth_sweep.sh.
# examples/pherc0814/sheet.sh is the script of the published case; it is kept as it was run.
cd "$(cd "$(dirname "$0")/.." && pwd)" || exit 1
P=$(pwd)
stop() { echo "read_sheet: $*" >&2; exit 1; }
abs() { case "$1" in /*|http://*|https://*) echo "$1";; *) echo "$P/$1";; esac; }
[ $# -ge 3 ] || { sed -n '2,38p' "$0"; exit 1; }
SHEET=$(abs "${1%/}"); SCAN=$(abs "${2%/}"); O=$(abs "${3%/}"); shift 3
rows=; cols=; centres=-16,-12,-8,-4,0,4,8,12,16; model=reader-v3; weights=; smooth=24; core=; published=; known=; known_dir=
cache=; cache_gb=; min_data=15; name=; order=rev
for a in "$@"; do
  v=${a#*=}
  case "$a" in
    rows=*) rows=$v;; cols=*) cols=$v;; centres=*) centres=$v;; model=*) model=$v;; smooth=*) smooth=$v;; name=*) name=$v;;
    cache_gb=*) cache_gb=$v;; min_data=*) min_data=$v;; order=*) order=$v;; weights=*) weights=$(abs "$v");; core=*) core=$(abs "$v");;
    published=*) published=$(abs "$v");; known=*) known=$(abs "$v");; known_dir=*) known_dir=$(abs "$v");; cache=*) cache=$(abs "$v");;
    *) stop "unknown option $a";;
  esac
done
PY=${PY:-$P/.venv/bin/python}; PYINK=${PYINK:-$P/.venv-ink/bin/python}; R=${INKROOT:-$P}

# what has to be there before anything is downloaded
[ -x "$PY" ] && [ -x "$PYINK" ] || stop "the Python environments are missing: docs/SETUP.md, step 1"
case "$model" in
  prize0211) m=prize0211; ck=${weights:-$R/models/prize0211/studio-softloss-20261023-ema.safetensors};;
  reader-v3) ck=${weights:-$R/models/reader-v3/reader-v3.pth}; m=$(basename "$ck" .pth)
             case "$m" in step-*) m=$(basename "$(dirname "$ck")")_$m;; esac;;       # as tools/window_ink.py names it
  *) stop "model= is reader-v3 or prize0211 (weights=<file> for another checkpoint of the 17-layer network)";;
esac
[ -s "$ck" ] || stop "the model's weights are missing ($ck): docs/SETUP.md, step 3"
for f in "$core" "$published" "$known"; do [ -z "$f" ] || [ -s "$f" ] || stop "there is no file $f"; done
[ -z "$known" ] || [ -d "$known_dir" ] || stop "known= needs known_dir=<folder with <name>_ink.png and <name>_valid.png>"
for v in "$cache_gb" "$min_data"; do case "$v" in *[!0-9]*) stop "cache_gb= and min_data= are whole numbers, not $v";; esac; done
centres=${centres//+/}
case "$centres" in *[!0-9,-]*) stop "centres= is a list of whole numbers such as -16,-12,-8,-4,0, not $centres";; esac
case ",$centres," in *,0,*) ;; *) centres=$centres,0;; esac              # the traced surface is always read, to compare with
centres=$(echo "$centres" | tr ',' '\n' | sort -n -u | paste -s -d, -)
reach=0; for c in ${centres//,/ }; do [ "${c#[-+]}" -gt "$reach" ] && reach=${c#[-+]}; done
half=$((reach + 8))                                                      # half of the model's window has to fit beside the outermost depth
name=${name:-$m${rows:+_rows$rows}${cols:+_cols$cols}}
case "$order" in rev) other=fwd;; fwd) other=rev; name=${name}_fwd;; *) stop "order= is rev or fwd";; esac
if [ -z "$cache" ]; then cache=$O/chunks; cache_gb=${cache_gb:-20}; fi
mkdir -p "$O/sq" "$cache" || exit 1

# one folder, one kind of run: squares made with other settings must not be mixed with these
now=$(printf 'sheet %s\nscan %s\nmodel %s\nweights %s\ncentres %s\nsmooth %s\ncore %s\n' "$SHEET" "$SCAN" "$model" "$ck" "$centres" "$smooth" "$core")
if [ -f "$O/settings.txt" ] && [ "$now" != "$(cat "$O/settings.txt")" ]; then
  stop "$O was made with other settings ($O/settings.txt); give another folder"
fi

# the sheet: fetched if it is a web address, checked against the scan, smoothed
case "$SHEET" in http*)
  mkdir -p "$O/sheet"
  if [ "$(cat "$O/sheet/address.txt" 2>/dev/null)" != "$SHEET" ]; then           # not the files of an address tried before
    rm -f "$O/sheet/meta.json" "$O/sheet/x.tif" "$O/sheet/y.tif" "$O/sheet/z.tif"; echo "$SHEET" > "$O/sheet/address.txt"
  fi
  for f in meta.json x.tif y.tif z.tif; do
    [ -s "$O/sheet/$f" ] || { curl -sfL --max-time 900 -o "$O/sheet/$f.part" "$SHEET/$f" && mv "$O/sheet/$f.part" "$O/sheet/$f"; } || stop "could not fetch $SHEET/$f"
  done
  SHEET=$O/sheet;;
esac
info=$("$PY" -I tools/sheet_info.py "$SHEET" "scan=$SCAN" ${published:+"published=$published"}) || exit 1
read -r H W _ <<< "$info"
echo "$now" > "$O/settings.txt"                                          # only now: a mistyped address can be corrected
SURF=$SHEET
if [ "$smooth" != 0 ]; then
  SURF=$O/surface
  [ -s "$SURF/meta.json" ] || "$PY" -I tools/tifxyz_smooth.py "$SHEET" "$SURF" sigma="$smooth" || stop "the surface was not smoothed"
fi

# the squares
S=1157; [ "$H" -lt $S ] && S=$H; [ "$W" -lt $S ] && S=$W
[ $S -ge 400 ] || stop "the sheet is only $H x $W pixels; at least 400 each way are needed"
L=$((S - 133))
corners() {                                                              # <range or nothing> <size of the sheet>: where the squares begin
  local a=0 b=$2
  if [ -n "$1" ]; then a=${1%-*}; b=${1#*-}; fi
  case "$a$b" in *[!0-9]*) return 1;; esac
  [ "$b" -gt "$2" ] && b=$2
  [ "$a" -lt "$b" ] || return 1
  b=$((b - S)); [ "$a" -gt $(($2 - S)) ] && a=$(($2 - S))
  [ "$b" -lt "$a" ] && b=$a
  { seq "$a" $L "$b"; echo "$b"; } | sort -n -u
}
R0=$(corners "$rows" "$H") && C0=$(corners "$cols" "$W") || stop "rows= and cols= are ranges such as 1500-3500, inside $H rows and $W columns"
total=$(($(echo "$R0" | wc -l) * $(echo "$C0" | wc -l))); n=0; made=0; empty=0; failed=0
echo "$total squares of $S pixels, at the depths $centres"
for col in $C0; do
  for row in $R0; do
    n=$((n + 1)); Q=$O/sq/r${row}_c${col}
    was=$(cat "$Q/done" 2>/dev/null)
    case "$was" in
      ok*) made=$((made + 1)); continue;;
      "surface on "*) share=${was#surface on }; [ "${share%\%}" -lt "$min_data" ] && { empty=$((empty + 1)); continue; };;   # read now if min_data= is lower than it was
      "no surface") empty=$((empty + 1)); continue;;
    esac
    mkdir -p "$Q"
    if ! "$PY" -I -u tools/tifxyz_direct.py "$SURF" "$row" "$col" $S "$Q/square" ${core:+"umbilicus=$core"} > "$Q/cut.log" 2>&1; then
      grep -q "no surface in that piece" "$Q/cut.log" || stop "square r$row c$col was not cut: $(tail -n 1 "$Q/cut.log")"
      echo "no surface" > "$Q/done"; rm -rf "$Q/square"; empty=$((empty + 1)); continue
    fi
    share=$("$PY" -I -c "import numpy as np, sys; print(int(100 * (np.load(sys.argv[1]) > 0).mean()))" "$Q/square/mask.npy")
    if [ "$share" -lt "$min_data" ]; then echo "surface on $share%" > "$Q/done"; rm -rf "$Q/square"; empty=$((empty + 1)); continue; fi
    if bash tools/depth_sweep.sh "$Q/square" "$SCAN" "$cache" "$Q/sweep" model="$model" weights="$ck" half=$half centres="$centres" max_gb=8 > "$Q/sweep.log" 2>&1 < /dev/null \
        && [ -f "$Q/sweep/$m/depth.tsv" ]; then
      gone=$(sed -n 's/.*"absent_on_server": \([0-9]*\).*/\1/p' "$Q/sweep/restack.json"); all=$(sed -n 's/.*"chunks": \([0-9][0-9]*\).*/\1/p' "$Q/sweep/restack.json")
      rm -rf "$Q/sweep/layers.npy" "$Q/square/xyz.npz" "$Q/square/published_rc.npz" "$Q/sweep/$m"/shift_*
      echo "ok $share%" > "$Q/done"; made=$((made + 1))
      echo "$(date +%H:%M:%S)  $n of $total: row $row, column $col, surface on $share%$([ "${gone:-0}" -gt 0 ] && echo "; $gone of the $all pieces of the scan are not there, read as empty")"
    else
      echo "$(date +%H:%M:%S)  $n of $total: row $row, column $col FAILED: $(tail -n 1 "$Q/sweep.log" | cut -c1-200)"; failed=$((failed + 1))
      [ "$made" = 0 ] && stop "the first square failed, so the others would too; the whole message is in $Q/sweep.log"
    fi
    if [ -n "$cache_gb" ] && [ "$(du -sk "$cache" | cut -f1)" -gt $((cache_gb * 1000000)) ]; then
      find "$cache" -maxdepth 1 -type f -name '*_*_*.bin' -mmin +15 -delete
    fi
  done
done
[ "$made" -gt 0 ] || stop "there is no traced surface in that part of the sheet"

# the pictures
first() { echo "$1" | head -n 1; }; last() { echo "$1" | tail -n 1; }
window=$(first "$R0"),$(($(last "$R0") + S)),$(first "$C0"),$(($(last "$C0") + S))
wide=$(($(last "$C0") + S - $(first "$C0")))
strips=$(((wide + 12999) / 13000)); across=$((5000 / wide))               # a small piece: up to four depths side by side
[ $across -lt 1 ] && across=1; [ $across -gt 4 ] && across=4
down=$(((across * wide / strips + 2499) / 2500))
others=$(echo ",$centres," | sed 's/,0,/,/; s/^,//; s/,$//')
"$PY" -I tools/sheet_compose.py "$O/sq" "$O/$name" shape="$H,$W" size=$S model="$m" order=$order centres="$centres" write="$others" window="$window" table=1 \
    strips=$strips across=$across down=$down minus=$([ -n "$core" ] && echo core || echo grid) ${published:+"published=$published"} ${known:+"known=$known"} ${known_dir:+"known_dir=$known_dir"} || exit 1
echo "$made squares read, $empty without enough surface, $failed failed.  Look at $O/${name}_part1.jpg first."
echo "These pictures are drawn from the layer order $order; the same command with order=$other draws the other one without reading anything again."
[ "$failed" = 0 ]
