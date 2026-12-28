"""What the scripts of this folder share: the three sheets and their pictures."""
import glob
import os
import re
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
from beside_check import CELL, counts, on_flat, score                  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
SHEETS = ("20260220213127", "20260220214732", "20260221022814")
PUBLISHED = ("reader-v3", "reader-v4", "argus-v3", "ink9um")
UM = 9.366                                                             # a voxel of the scan, and a pixel of the flat pictures
INK, BARE = 127, 64                                                    # known ink above, bare sheet under (as for PHerc0814)


def gray(path):
    return np.asarray(Image.open(path).convert("L"))


def published(data, sheet, model):
    return gray(f"{data}/{sheet}/published/{model}.tif")


def known(data, sheet):
    """The organisers' picture of the 2.403 um scan on the grid of the sheet's 9.366 um pictures, and where it has data.
    It is drawn on a copy of that grid 3.9 times finer.  Bare sheet is about 31 of 255 in it; 0 means that the sharper scan
    does not reach there."""
    h, w = published(data, sheet, "reader-v3").shape
    k = on_flat(f"{data}/{sheet}/published/sharp.tif", (h // CELL, w // CELL), copy=True)
    return k, k >= 20


def maps(square, order):
    """{depth: 8-bit map} of one square."""
    return {int(re.search(r"_c([+-]?\d+)_", f).group(1)): gray(f) for f in glob.glob(f"{square}/sweep/reader-v3/pred/reader-v3_c*_{order}.png")}


def auc(v, ink, bare):
    return score(counts(v, ink, bare))


def cm2(pixels):
    return float(pixels * (UM * 1e-4) ** 2)


def write(path, rows):
    keys = []
    for x in rows:
        keys += [k for k in x if k not in keys]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as f:
        f.write("\t".join(keys) + "\n")
        for x in rows:
            f.write("\t".join("" if x.get(k) is None else f"{x[k]:.4f}" if isinstance(x[k], float) else str(x[k]) for k in keys) + "\n")
