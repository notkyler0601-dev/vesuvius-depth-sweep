"""Depth sweep of one square, as a table and a picture: at which depth, and in which layer order, does an ink model
see ink?

  depth_table.py <sweep dir> [model=reader-v3] [truth=<picture or .npy>] [valid=<picture or .npy>] [ink=127] [bare=64]
                 [tile=260] [title=<text>]

<sweep dir>  a deep stack read at many centres: mask.npy and <model>/pred/<model>_c<centre>_<fwd|rev>.png (8 bit,
             probability x 255) or .npy (probability 0 to 1).  tools/depth_sweep.sh makes one from a rendered square.
truth        optional: a picture of known ink on the same square (any size, it is scaled to the square; values 0 to
             255).  Then every map is scored against it: AUC between ink (above <ink>) and bare sheet (under <bare>).
valid        optional, on the grid of truth: where the truth is known (a picture: non-zero; a float .npy: finite)

A centre is the offset, in layers, of the layer the model takes for the sheet from the surface the square was
rendered on.  A stack made by tools/restack.py has one layer a voxel, numbered along the stored normal, so which sign
is "toward the core of the roll" depends on the surface (tools/tifxyz_direct.py umbilicus=... turns the normals
outward; then negative is toward the core).  "fwd" is the stack as stored, "rev" the same window with its layers in
the opposite order.  Real ink shows in one order only.

Writes <sweep dir>/<model>/depth.tsv (centre, order, share of the piece lit above one half, AUC) and depth.jpg (the
truth if given, then one tile a centre; upper row fwd, lower row rev; black = no data).
Run as  .venv/bin/python -I tools/depth_table.py ...
"""
import glob
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.stats import rankdata


def auc(score, pos, neg, rng=None, n=0):
    """Area under the ROC curve of <score> between the pixels <pos> and <neg>: the rank sum over all of them, equal
    values sharing their mean rank.  With n > 0 and a generator <rng>, a sample of that many of each is used."""
    a, b = score[pos], score[neg]
    if len(a) < 500 or len(b) < 500:
        return float("nan")
    if n and rng is not None:
        a = rng.choice(a, min(n, len(a)), replace=False)
        b = rng.choice(b, min(n, len(b)), replace=False)
    ranks = rankdata(np.concatenate([a, b]).astype(np.float64), method="average")
    return float((ranks[:len(a)].sum() - len(a) * (len(a) + 1) / 2) / (len(a) * len(b)))


def font(size):
    for p in ("/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def scaled(a, n):
    return np.asarray(Image.fromarray(np.asarray(a, np.float32)).resize((n, n), Image.BILINEAR))


def load_map(path):
    """A probability map as float32 in 0..1."""
    if path.endswith(".npy"):
        return np.load(path).astype(np.float32)
    return np.asarray(Image.open(path).convert("L"), np.float32) / 255.0


def load_truth(path, valid, mask, ink_at, bare_at):
    """(truth scaled to the square, ink pixels, bare pixels)."""
    n = mask.shape[0]
    t = np.load(path) if path.endswith(".npy") else np.asarray(Image.open(path).convert("L"))
    truth = scaled(np.nan_to_num(t.astype(np.float32)), n)
    ok = mask
    if valid:
        v = np.load(valid) if valid.endswith(".npy") else np.asarray(Image.open(valid).convert("L"))
        v = np.isfinite(v) if v.dtype.kind == "f" else v != 0
        ok = mask & (scaled(v, n) > 0.9)
    return truth, ok & (truth > ink_at), ok & (truth < bare_at)


def find_maps(d, model):
    maps = {}
    for f in sorted(glob.glob(f"{d}/{model}/pred/{model}_c*_*.png")) + sorted(glob.glob(f"{d}/{model}/pred/{model}_c*_*.npy")):
        m = re.search(r"_c([+-]\d+)_(fwd|rev)\.(?:png|npy)$", f)
        if m:
            maps[(int(m.group(1)), m.group(2))] = f                # an .npy beside a .png wins: it is not rounded
    return maps


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    d = sys.argv[1].rstrip("/")
    opt = dict(model="reader-v3", truth="", valid="", ink="127", bare="64", tile="260", title="")
    for a in sys.argv[2:]:
        k, _, v = a.partition("=")
        if k not in opt:
            raise SystemExit(f"depth_table: unknown option {a}")
        opt[k] = v
    model = opt["model"]
    mask = np.load(f"{d}/mask.npy") == 1
    n = mask.shape[0]
    maps = find_maps(d, model)
    if not maps:
        raise SystemExit(f"depth_table: no maps {d}/{model}/pred/{model}_c<centre>_<fwd|rev>.png or .npy")
    centres = sorted({c for c, _ in maps})
    truth = ink = bare = None
    if opt["truth"]:
        truth, ink, bare = load_truth(opt["truth"], opt["valid"], mask, float(opt["ink"]), float(opt["bare"]))
    rng = np.random.default_rng(2412)
    rows = []
    for c in centres:
        for o in ("fwd", "rev"):
            if (c, o) not in maps:
                continue
            p = load_map(maps[(c, o)])
            lit = float((p[mask] > 0.5).mean()) if mask.any() else float("nan")
            a = auc(p, ink, bare, rng) if truth is not None else float("nan")
            rows.append((c, o, lit, a))
    with open(f"{d}/{model}/depth.tsv", "w") as f:
        f.write("centre\torder\tlit\tauc\n")
        for c, o, lit, a in rows:
            f.write(f"{c:+d}\t{o}\t{lit:.4f}\t{'' if a != a else f'{a:.4f}'}\n")
    for o in ("fwd", "rev"):
        r = [x for x in rows if x[1] == o]
        print(f"{model} {o}: lit % by centre  " + "  ".join(f"{c:+d}:{100 * lit:.1f}" for c, _, lit, _ in r))
        if truth is not None:
            print(f"{model} {o}: AUC by centre    " + "  ".join(f"{c:+d}:{a:.2f}" for c, _, _, a in r))

    # the picture: one tile a centre, fwd above rev, the truth first
    T = int(opt["tile"]); gap = 6; left = 64; top = 78 if opt["title"] else 44; foot = 26
    cols = ([("truth", None)] if truth is not None else []) + [(f"{c:+d}", c) for c in centres]
    W = left + len(cols) * (T + gap) + gap
    H = top + 2 * (T + foot + gap) + gap
    img = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    big, small = font(20), font(15)
    dark = (17, 17, 17)
    if opt["title"]:
        dr.text((gap, 6), opt["title"], fill=dark, font=big)
    stat = {(c, o): (lit, a) for c, o, lit, a in rows}
    for k, (label, c) in enumerate(cols):
        x = left + k * (T + gap)
        dr.text((x + 4, top - 26), "known ink" if c is None else f"centre {label}", fill=dark, font=small)
        for r, o in enumerate(("fwd", "rev")):
            y = top + r * (T + foot + gap)
            if c is None:
                tile = np.where(mask, np.clip(truth, 0, 255), 0).astype(np.uint8)
                note = ""
            elif (c, o) in maps:
                tile = np.where(mask, np.clip(load_map(maps[(c, o)]) * 255, 0, 255), 0).astype(np.uint8)
                lit, a = stat[(c, o)]
                note = f"lit {100 * lit:.1f}%" + ("" if a != a else f"   AUC {a:.2f}")
            else:
                continue
            img.paste(Image.fromarray(tile).resize((T, T), Image.LANCZOS), (x, y))
            dr.text((x + 4, y + T + 4), note, fill=dark, font=small)
    for r, o in enumerate(("fwd", "rev")):
        dr.text((gap, top + r * (T + foot + gap) + T // 2 - 10), o, fill=dark, font=big)
    img.save(f"{d}/{model}/depth.jpg", quality=90)
    print(f"wrote {d}/{model}/depth.tsv and depth.jpg ({W} x {H})")


if __name__ == "__main__":
    main()
