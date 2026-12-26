"""Figures of the whole-sheet read (docs/REPORT.md, section 2), from what tools/sheet_compose.py wrote.

  sheet_figures.py <out prefix of sheet_compose.py> <published picture, tif> <figure dir> [deeper=-12] [halves=2]
                   [crops=known:1500,28000,2000,2800;checked:1500,19700,2000,2800]

Writes  sheet_overview_<k>.jpg   the sheet in <halves> pieces at 1/12 scale, three rows each: the organisers' published
                                 picture (made at the traced surface), the same model on the same surface read
                                 <deeper> voxels from it, and a map of where the model lights a block
        sheet_crop_<name>.jpg    a window at half scale: the published picture above, the deeper read below
The map: a block of 128 pixels counts as lit at a depth when the model lights 10% or more of the block's data there;
"deeper" is the centres tools/sheet_compose.py counted (its deep=).  Blocks with data on less than half of them are
left white.

Run as  .venv/bin/python -I examples/pherc0814/sheet_figures.py ...
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
from depth_table import font  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
INK = (25, 25, 25)                      # text
# three classes, three hues that stay apart for colour-blind readers; the key names each of them
TOP, DEEP, BOTH = (0x25, 0x7d, 0xe0), (0xf4, 0x72, 0x30), (0x00, 0xb8, 0x94)
NONE, NODATA = (0xdd, 0xdd, 0xdd), (255, 255, 255)


def layer_map(blocks, floor=0.10):
    """(rows, cols, 3) colours of the block map, the block size and the deeper centres."""
    b = np.load(blocks)
    centres, valid, lit = [int(c) for c in b["centres"]], b["valid"], b["lit"]
    deep = [int(c) for c in b["deep"]] if "deep" in b.files else [-12]
    v = np.maximum(valid, 1e-6)
    top = lit[centres.index(0)] / v >= floor
    low = np.max([lit[centres.index(c)] for c in deep if c in centres], axis=0) / v >= floor
    rgb = np.zeros(valid.shape + (3,), np.uint8)
    rgb[:] = NODATA
    on = valid >= 0.5
    rgb[on] = NONE
    rgb[on & top & ~low] = TOP
    rgb[on & ~top & low] = DEEP
    rgb[on & top & low] = BOTH
    return rgb, int(b["block"]), deep


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    o = dict(deeper="-12", halves="2", crops="known:1500,28000,2000,2800;checked:1500,19700,2000,2800")
    o.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 3:
        raise SystemExit(__doc__)
    pre, pubf, out = a
    d = int(o["deeper"])
    os.makedirs(out, exist_ok=True)
    pub = np.asarray(Image.open(pubf))
    pub = pub[..., 0] if pub.ndim == 3 else pub
    low = np.asarray(Image.open(f"{pre}_c{d:+d}.tif"))
    H, W = low.shape
    rgb, kb, deep = layer_map(f"{pre}_blocks.npz")
    dl = " to ".join(str(v) for v in sorted(-c for c in deep))
    name_pub = "published by the organisers (Reader V3, at the traced surface)"
    name_low = f"this repository: the same model on the same surface, read {-d} voxels deeper (toward the core)"

    # overview: the sheet in pieces, three rows each
    k, n = 12, int(o["halves"])
    h, w = H // k * k, W // k * k
    small = lambda x: x[:h, :w].reshape(h // k, k, w // k, k).mean(axis=(1, 3)).astype(np.uint8)  # noqa: E731
    ps, ls = small(pub), small(low)
    dm = np.asarray(Image.fromarray(rgb).resize((rgb.shape[1] * kb // k, rgb.shape[0] * kb // k), Image.NEAREST))
    step, f, fs = (w // k) // n, font(24), font(20)
    rows = [(name_pub, ps), (name_low, ls), ("where the model lights a tenth or more of a block (1.2 mm)", dm)]
    key = [("at the traced surface only", TOP), (f"{dl} voxels deeper only", DEEP), ("at both depths", BOTH), ("at neither", NONE), ("no traced surface", NODATA)]
    for j in range(n):
        im = Image.new("RGB", (step + 16, len(rows) * (h // k + 40) + 64), (255, 255, 255))
        dr = ImageDraw.Draw(im)
        for i, (name, p) in enumerate(rows):
            y = i * (h // k + 40)
            dr.text((8, y + 6), f"{name}; columns {j * step * k:,} to {(j + 1) * step * k:,}", fill=INK, font=f)
            im.paste(Image.fromarray(p[:, j * step:(j + 1) * step]).convert("RGB"), (8, y + 38))
        y, x = len(rows) * (h // k + 40) + 14, 8                 # the key of the map, names beside the colours
        for label, col in key:
            dr.rectangle([x, y, x + 34, y + 26], fill=col, outline=(120, 120, 120))
            dr.text((x + 42, y + 2), label, fill=INK, font=fs)
            x += 42 + int(dr.textlength(label, font=fs)) + 30
        im.save(f"{out}/sheet_overview_{j + 1}.jpg", quality=88)

    # windows at half scale: published above, the deeper read below
    for spec in o["crops"].split(";"):
        name, v = spec.split(":")
        r0, c0, hh, ww = [int(x) for x in v.split(",")]
        half = lambda x: x[r0:r0 + hh // 2 * 2, c0:c0 + ww // 2 * 2].reshape(hh // 2, 2, ww // 2, 2).mean(axis=(1, 3)).astype(np.uint8)  # noqa: E731
        im = Image.new("L", (ww // 2 + 16, 2 * (hh // 2 + 40) + 42), 255)
        dr = ImageDraw.Draw(im)
        dr.text((8, 6), f"rows {r0:,} to {r0 + hh:,}, columns {c0:,} to {c0 + ww:,} of the sheet's flat picture", fill=0, font=fs)
        for i, (label, x) in enumerate(((name_pub, pub), (name_low, low))):
            y = 34 + i * (hh // 2 + 40)
            dr.text((8, y + 6), label, fill=0, font=fs)
            im.paste(Image.fromarray(half(x)), (8, y + 38))
        bar = int(round(5000.0 / 9.362 / 2))                     # 5 mm on the 9.362 um scan, at half scale
        y = 34 + 2 * (hh // 2 + 40) - 22
        dr.rectangle([ww // 2 - bar - 8, y, ww // 2 - 8, y + 6], fill=255)
        dr.text((ww // 2 - bar - 8, y - 26), "5 mm", fill=255, font=fs)
        im.save(f"{out}/sheet_crop_{name}.jpg", quality=88)


if __name__ == "__main__":
    main()
