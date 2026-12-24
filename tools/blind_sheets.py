"""Blind sorting test: shuffled, unlabelled sheets of ink-model pictures, known ink mixed with squares under test.

Why.  "No letter shapes" was judged by eye, by someone who knew which square came from which scroll.  This makes the
same judgement testable: a fresh reader scores every square without knowing its source, and the scores of squares with
known ink show whether that reader can tell ink at all, and where a square under test falls among them.

Usage:
  blind_sheets.py <out_dir> <key.json> <seed> <model> <list.txt> [per=6] [panel=420] [sets=1] [map=mean] [flip=auto]

  out_dir    gets sheet_<set>_<n>.png; give ONLY this folder to the reader
  key.json   the answer key; keep it out of out_dir and out of the reader's sight
  seed       integer for the shuffle
  model      sub-folder with the maps, such as argus-v3 (reads <square>/<model>/mean_<order>.npy and <square>/mask.npy)
  list.txt   one square per line:  <class> <name> <fwd|rev> <square folder>
             class is "known" for known ink, anything else for squares under test; lines starting with # are skipped
  sets       split the squares under test into this many sets, one per reader; every set holds ALL known squares,
             so each reader is calibrated on the same known ink
  map        which map of the model's folder is shown: mean (mean_<order>.npy) or best (best_<order>.npy, the best
             run of three centres that tools/atlas_read.py keeps for dataset patches)
  flip       auto (the rule below for this chain's squares), or the order whose pictures are flipped left-right:
             flip=fwd for dataset patches drawn by tools/tifxyz_direct.py (measured against
             the organisers' own picture, a patch that reads in fwd comes out as a mirror image, one in rev does not)

A panel shows (p - 0.25) / 0.5 clipped to black..white, black off the piece.  Squares whose ink order is rev are
flipped left-right: our renders look along falling scan rows, so those come out as mirror images.
On patches made with the sideways switch (SWAPPED_XY.txt in the run folder) it is fwd that is flipped instead.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from facing import swapped_patch  # noqa: E402


def panel(d, order, model, P, kind="mean", flip="auto"):
    a = np.load(os.path.join(d, model, f"{kind}_{order}.npy")).astype(np.float32)
    m = np.load(os.path.join(d, "mask.npy")) == 1
    x = (np.clip((a - 0.25) / 0.5, 0, 1) * 255).astype(np.uint8)
    x[~m] = 0
    # which face comes out as a mirror image: rev on ordinary patches, fwd on patches made with the sideways switch
    # (their run folder carries SWAPPED_XY.txt; tools/true_view.py)
    swapped = swapped_patch(os.path.join(d, "../.."))
    if ((order == "rev") != swapped) if flip == "auto" else (order == flip):
        x = x[:, ::-1]
    return Image.fromarray(np.ascontiguousarray(x)).resize((P, P), Image.LANCZOS), float((a[m] > 0.5).mean()) if m.any() else 0.0, float(m.mean())


def main():
    out, keyf, seed, model, listf = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]
    opt = dict(a.split("=", 1) for a in sys.argv[6:])
    per, P, sets = int(opt.get("per", 6)), int(opt.get("panel", 420)), int(opt.get("sets", 1))
    kind, flip = opt.get("map", "mean"), opt.get("flip", "auto")
    if os.path.abspath(os.path.dirname(keyf)).startswith(os.path.abspath(out)):
        sys.exit("the key must not sit inside the folder the reader gets")
    items = []
    for line in open(listf):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cls, name, order, d = line.split(None, 3)
        if not (os.path.exists(os.path.join(d, model, f"{kind}_{order}.npy")) and os.path.exists(os.path.join(d, "mask.npy"))):
            print("skipped, no map:", name)
            continue
        items.append(dict(cls=cls, name=name, order=order, d=d))
    known = [i for i in items if i["cls"] == "known"]
    test = [i for i in items if i["cls"] != "known"]
    rng = np.random.default_rng(seed)
    test = [test[i] for i in rng.permutation(len(test))]
    os.makedirs(out, exist_ok=True)
    pad = 10
    key = {}
    for s in range(sets):
        mine = known + test[s::sets]
        mine = [mine[i] for i in rng.permutation(len(mine))]
        for s0 in range(0, len(mine), per):
            chunk = mine[s0:s0 + per]
            cols = 3
            rows = (len(chunk) + cols - 1) // cols
            im = Image.new("L", (cols * (P + pad) + pad, rows * (P + pad + 18) + pad), 70)
            dr = ImageDraw.Draw(im)
            for j, r in enumerate(chunk):
                sid = f"{chr(65 + s)}{s0 + j + 1:02d}" if sets > 1 else f"{s0 + j + 1:02d}"
                x0 = pad + (j % cols) * (P + pad)
                y0 = pad + (j // cols) * (P + pad + 18)
                pic, lit, piece = panel(r["d"], r["order"], model, P, kind, flip)
                dr.text((x0 + 2, y0), f"square {sid}", fill=255)
                im.paste(pic, (x0, y0 + 16))
                key[sid] = dict(cls=r["cls"], name=r["name"], order=r["order"], folder=r["d"], lit=lit, piece=piece, set=s)
            f = os.path.join(out, f"sheet_{chr(65 + s)}_{s0 // per + 1:02d}.png")
            im.save(f)
        print(f"set {chr(65 + s)}: {len(mine)} squares ({len(known)} known), {(len(mine) + per - 1) // per} sheets")
    json.dump(dict(model=model, seed=seed, squares=key), open(keyf, "w"), indent=1)
    print("key:", keyf)


if __name__ == "__main__":
    main()
