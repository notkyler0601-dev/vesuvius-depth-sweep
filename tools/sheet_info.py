"""A look at a traced sheet, and at the scan it is to be read on, before anything is cut or downloaded: a wrong address
or a sheet of another scan should stop with a sentence, not end in an empty picture.  tools/read_sheet.sh starts with it.

  sheet_info.py <tifxyz dir> [scan=<zarr: web address or folder>] [published=<tif>]

It checks that the surface's files are there and fit together; that the scan is stored the way tools/sheet_fullres.py
reads it (zarr v2, one byte a voxel, chunks of 128 voxels, plain or packed with blosc); that the sheet's points lie
inside that scan; and that the published picture, if one is given, has the size of the sheet's flat grid.

Says what it found on the error output, and prints one line for a script:
    <rows> <columns> <pixels per grid step>

Run as  .venv/bin/python -I tools/sheet_info.py ...
"""
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # our own tools folder (the -I flag leaves it out)
from fetch_level import get  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
CHUNK = [128, 128, 128]


def stop(why):
    raise SystemExit(f"sheet_info: {why}")


def read_surface(d):
    """(which grid points exist, (z, y, x) of every grid point, pixels of the flat picture per grid step)"""
    for f in ("x.tif", "y.tif", "z.tif", "meta.json"):
        if not os.path.isfile(f"{d}/{f}"):
            stop(f"there is no {f} in {d}; a traced sheet is a folder with x.tif, y.tif, z.tif and meta.json (tifxyz)")
    x, y, z = [np.asarray(Image.open(f"{d}/{c}.tif"), np.float64) for c in "xyz"]
    if not x.shape == y.shape == z.shape:
        stop(f"x.tif, y.tif and z.tif in {d} differ in size: {x.shape}, {y.shape}, {z.shape}")
    scale = json.load(open(f"{d}/meta.json")).get("scale")
    if not scale or float(scale[0]) <= 0:
        stop(f"{d}/meta.json has no \"scale\" (grid steps per pixel of the flat picture)")
    if abs(float(scale[0]) - float(scale[-1])) > 1e-6:
        stop(f"the grid of {d} has another step along the rows than along the columns ({scale}); that is not supported")
    ok = (x > 0) & (y > 0) & (z > 0)
    if not ok.any():
        stop(f"the surface in {d} has no points")
    return ok, (z, y, x), int(round(1.0 / float(scale[0])))


def read_scan(url):
    """The size of the scan in voxels: z, y, x."""
    raw = get(f"{url}/0/.zarray")
    if raw is None:
        stop(f"no scan found at {url} (it should hold 0/.zarray)")
    a = json.loads(raw)
    packed = a.get("compressor")
    wrong = []
    if np.dtype(a["dtype"]) != np.uint8:
        wrong.append(f"values of type {a['dtype']} (needed: one byte)")
    if list(a["chunks"]) != CHUNK:
        wrong.append(f"chunks of {a['chunks']} voxels (needed: {CHUNK})")
    if a.get("dimension_separator", ".") != "/":
        wrong.append("chunk names joined with dots (needed: 0/z/y/x)")
    if packed is not None and packed.get("id") != "blosc":
        wrong.append(f"chunks packed with {packed.get('id')} (needed: none, or blosc)")
    if a.get("filters"):
        wrong.append("filters on the chunks (needed: none)")
    if wrong:
        stop(f"the scan at {url} is stored in a way these tools do not read: " + "; ".join(wrong))
    return a["shape"]


def main():
    known = ("scan", "published")
    opt = dict(v.split("=", 1) for v in sys.argv[1:] if v.split("=", 1)[0] in known)
    a = [v for v in sys.argv[1:] if v.split("=", 1)[0] not in known]
    if len(a) != 1:
        raise SystemExit(__doc__)
    ok, zyx, step = read_surface(a[0].rstrip("/"))
    rows, cols = ok.shape[0] * step, ok.shape[1] * step
    print(f"the sheet's flat picture: {rows:,} x {cols:,} pixels; {ok.mean():.0%} of its grid points exist", file=sys.stderr)
    if opt.get("scan"):
        shape = read_scan(opt["scan"].rstrip("/"))
        inside = np.logical_and.reduce([c[ok] < n for c, n in zip(zyx, shape)]).mean()
        if inside < 0.9:
            reach = ", ".join(f"{n} up to {c[ok].max():,.0f} of {s:,}" for n, c, s in zip("zyx", zyx, shape))
            stop(f"only {inside:.0%} of the sheet's points lie inside this scan ({reach}); is it the scan the sheet was traced on?")
        print("the scan: {:,} x {:,} x {:,} voxels; the sheet lies inside it".format(*shape), file=sys.stderr)
    if opt.get("published"):
        w, h = Image.open(opt["published"]).size
        if (h, w) != (rows, cols):
            stop(f"the published picture is {h:,} x {w:,} pixels and the sheet's flat grid {rows:,} x {cols:,}: they do not belong together")
    print(rows, cols, step)


if __name__ == "__main__":
    main()
