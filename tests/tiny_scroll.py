"""A tiny made-up scroll for tests/run.sh: papyrus layers 13 voxels apart round an axis, letters on two of them, and a
traced sheet that runs in the outer one of the two.  The true place of every stroke is known, so the tools can be
checked to the pixel, with no download and no graphics card.

  tiny_scroll.py <out dir>

Writes <out dir>/scan.zarr       the "scan": zarr v2, chunks of 128 voxels, packed with blosc, one resolution level
       <out dir>/sheet/          the traced sheet as tifxyz, one grid point every 20 pixels
       <out dir>/sheet_mirrored/ the same surface with its columns running the other way, so that its normal points inward
       <out dir>/sheet_fine/     the same surface with one grid point every 10 pixels
       <out dir>/sheet_below/    a smaller sheet traced in the next layer toward the core, with a grid of its own, and
       <out dir>/below.png       the letters on it, on that grid, two pixels a voxel
       <out dir>/below_copy.png  the same, drawn on a copy of that grid four times finer, which begins before its first point
       <out dir>/centre_line.json   the scroll's axis
       <out dir>/deeper.png, surface.png   the letters of the next layer toward the core, and of the traced layer, on
                                 the grid of the sheet's flat picture

The letters stand on the side of the papyrus that faces the core, as two voxels that are brighter than the rest.  That
is how this toy is made; what real ink looks like in a scan is not claimed here.
"""
import json
import os
import sys

import numcodecs
import numpy as np
import tifffile
from PIL import Image, ImageDraw

ROWS, COLS, STEP = 460, 920, 20                  # the flat picture and its grid step
R, SPACING, HALF = 700.0, 13.0, 3.0              # radius of the traced layer, distance and half thickness of the layers
Z0, YX0, T0 = 20.0, 20.0, 0.2                    # first slice, axis (y = x), angle of the first column
CH = 128

# letters as strokes, in a box of 100 by 100
GLYPHS = {
    "P": [(10, 0, 10, 100), (10, 5, 90, 5), (90, 0, 90, 100)],
    "A": [(0, 100, 50, 0), (50, 0, 100, 100), (22, 62, 78, 62)],
    "E": [(10, 0, 10, 100), (10, 5, 90, 5), (10, 50, 75, 50), (10, 95, 90, 95)],
    "T": [(0, 5, 100, 5), (50, 5, 50, 100)],
    "H": [(10, 0, 10, 100), (90, 0, 90, 100), (10, 50, 90, 50)],
}


def word(letters, row, col, size=110, gap=36, width=15):
    """A picture of the sheet's size with the letters drawn from (row, col) on: 1 on a stroke."""
    im = Image.new("L", (COLS, ROWS), 0)
    dr = ImageDraw.Draw(im)
    for i, g in enumerate(letters):
        x0 = col + i * (size + gap)
        for a, b, c, d in GLYPHS[g]:
            dr.line([x0 + a * size / 100, row + b * size / 100, x0 + c * size / 100, row + d * size / 100], fill=255, width=width)
    return np.asarray(im) > 127


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    out = sys.argv[1].rstrip("/")
    os.makedirs(f"{out}/scan.zarr/0", exist_ok=True)
    deeper = word("PATHE", 90, 80)               # on the next layer toward the core
    surface = word("HAT", 280, 420)              # on the traced layer itself
    for name, m in (("deeper", deeper), ("surface", surface)):
        Image.fromarray((m * 255).astype(np.uint8)).save(f"{out}/{name}.png")

    # the scan, chunk by chunk; only chunks the sheet comes near are written, the others count as empty
    shape = [5 * CH, 6 * CH, 6 * CH]
    codec = numcodecs.Blosc(cname="zstd", clevel=3, shuffle=1)
    json.dump(dict(zarr_format=2, shape=shape, chunks=[CH] * 3, dtype="|u1", compressor=codec.get_config(), fill_value=0,
                   order="C", filters=None, dimension_separator="/"), open(f"{out}/scan.zarr/0/.zarray", "w"))
    z = np.arange(CH)
    for cy in range(shape[1] // CH):
        for cx in range(shape[2] // CH):
            y, x = np.meshgrid(cy * CH + np.arange(CH) - YX0, cx * CH + np.arange(CH) - YX0, indexing="ij")
            r = np.hypot(y, x)
            col = (np.arctan2(y, x) - T0) * R    # column of the flat picture over every voxel of the slice
            if r.max() < R - 60 or r.min() > R + 60 or col.max() < -80 or col.min() > COLS + 80:
                continue
            k = np.rint((r - R) / SPACING)       # number of the nearest layer: 0 = traced, -1 = the next one inward
            off = r - R - k * SPACING            # distance from that layer's middle, outward
            slice_ = 60 + 90 * np.clip(HALF + 0.5 - np.abs(off), 0, 1) + 6 * np.sin(col / 17.0) * np.cos(r / 5.0)
            shell = (off > -HALF - 0.5) & (off < -HALF + 1.5)
            c = np.clip(np.rint(col).astype(int), 0, COLS - 1)
            on_sheet = (col > -0.5) & (col < COLS - 0.5)
            for cz in range(shape[0] // CH):
                v = np.repeat(slice_[None], CH, axis=0)
                row = np.rint(cz * CH + z - Z0).astype(int)
                for i in np.flatnonzero((row >= 0) & (row < ROWS)):
                    ink = shell & on_sheet & np.where(k == -1, deeper[row[i], c], np.where(k == 0, surface[row[i], c], False))
                    v[i][ink] += 80
                os.makedirs(f"{out}/scan.zarr/0/{cz}/{cy}", exist_ok=True)
                with open(f"{out}/scan.zarr/0/{cz}/{cy}/{cx}", "wb") as f:
                    f.write(codec.encode(np.clip(np.rint(v), 0, 255).astype(np.uint8).tobytes()))

    # the traced sheet: rows run along the axis, columns round it
    for name, flip, step in (("sheet", False, STEP), ("sheet_mirrored", True, STEP), ("sheet_fine", False, STEP // 2)):
        row, col = np.meshgrid(np.arange(0, ROWS, step), np.arange(0, COLS, step), indexing="ij")
        t = T0 + col / R
        os.makedirs(f"{out}/{name}", exist_ok=True)
        for c, v in dict(x=YX0 + R * np.cos(t), y=YX0 + R * np.sin(t), z=Z0 + row).items():
            tifffile.imwrite(f"{out}/{name}/{c}.tif", (v[:, ::-1] if flip else v).astype(np.float32))
        json.dump(dict(format="tifxyz", type="seg", uuid=name, scale=[1.0 / step, 1.0 / step]), open(f"{out}/{name}/meta.json", "w"))
    # a second trace, in the next layer toward the core
    rb, row0, col0, rows, cols = R - SPACING, 40, 60, 380, 780
    row, col = np.meshgrid(np.arange(0, rows, STEP), np.arange(0, cols, STEP), indexing="ij")
    t = T0 + col0 / R + col / rb
    os.makedirs(f"{out}/sheet_below", exist_ok=True)
    for c, v in dict(x=YX0 + rb * np.cos(t), y=YX0 + rb * np.sin(t), z=Z0 + row0 + row).items():
        tifffile.imwrite(f"{out}/sheet_below/{c}.tif", v.astype(np.float32))
    json.dump(dict(format="tifxyz", type="seg", uuid="sheet_below", scale=[1.0 / STEP, 1.0 / STEP]), open(f"{out}/sheet_below/meta.json", "w"))
    for name, fine, first in (("below", 2, 0.0), ("below_copy", 4, STEP / 2 * (1 / 4 - 1))):
        r, c = (np.arange(fine * v) / fine + first for v in (rows, cols))
        r, c = r + row0, col0 + c * R / rb
        below = deeper[np.clip(np.rint(r).astype(int), 0, ROWS - 1)][:, np.clip(np.rint(c).astype(int), 0, COLS - 1)]
        Image.fromarray((below * 254 + 1).astype(np.uint8)).save(f"{out}/{name}.png")

    json.dump(dict(control_points=[dict(x=YX0, y=YX0, z=0.0), dict(x=YX0, y=YX0, z=float(shape[0]))]), open(f"{out}/centre_line.json", "w"))
    print(f"made {out}: a scan of {shape[0]} x {shape[1]} x {shape[2]} voxels, a traced sheet of {ROWS} x {COLS} pixels")


if __name__ == "__main__":
    main()
