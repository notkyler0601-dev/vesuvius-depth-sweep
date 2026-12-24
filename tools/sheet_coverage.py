"""Where the published ink picture of a sheet has data, and where the published surface file has points.

  sheet_coverage.py <tifxyz dir> <published picture, tif>

A pixel has surface under it when all four grid points round it exist (the rule of tools/tifxyz_direct.py).  A published
picture can be wider than its surface file: it is then flat grey where the file has no points, and a picture read from
the file has holes there.

Run as  .venv/bin/python -I tools/sheet_coverage.py ...
"""
import json
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

Image.MAX_IMAGE_PIXELS = None
d, pubf = sys.argv[1].rstrip("/"), sys.argv[2]
X, Y, Z = [np.asarray(Image.open(f"{d}/{c}.tif"), np.float64) for c in "xyz"]
ok = (X > 0) & (Y > 0) & (Z > 0)
step = int(round(1.0 / float(json.load(open(f"{d}/meta.json"))["scale"][0])))
pub = np.asarray(Image.open(pubf))
pub = pub[..., 0] if pub.ndim == 3 else pub
H, W = pub.shape
c4 = ok[:-1, :-1] & ok[1:, :-1] & ok[:-1, 1:] & ok[1:, 1:]
cell = np.zeros((H // step, W // step), bool)
cell[:min(cell.shape[0], c4.shape[0]), :min(cell.shape[1], c4.shape[1])] = c4[:cell.shape[0], :cell.shape[1]]
pb = pub[:cell.shape[0] * step, :cell.shape[1] * step].reshape(cell.shape[0], step, cell.shape[1], step)
has, lit, mean = (pb > 0).mean(axis=(1, 3)) > 0.5, (pb > 127).mean(axis=(1, 3)), pb.mean(axis=(1, 3))
print(f"grid {ok.shape[0]} x {ok.shape[1]} points, one every {step} pixels; {100 * ok.mean():.1f}% of the points exist; cells with all four points: {int(cell.sum())}")
print(f"published picture {H} x {W}: {100 * (pub > 0).mean():.1f}% of its pixels are not zero; cells with data: {int(has.sum())}; with data and surface: {int((has & cell).sum())}; "
      f"with data and no surface: {int((has & ~cell).sum())}; with surface and no data: {int((cell & ~has).sum())}")
for name, m in (("cells with surface", has & cell), ("cells with data and no surface", has & ~cell)):
    print(f"  {name}: mean value {mean[m].mean():.1f}, {100 * lit[m].mean():.2f}% of their pixels lit (above 127); cells lit on 10% or more: {int((m & (lit >= 0.10)).sum())} ({100 * (m & (lit >= 0.10)).sum() / m.sum():.2f}%)")
dist = ndi.distance_transform_edt(~cell) * step
for lo, hi in ((0, 40), (40, 100), (100, 200), (200, 400), (400, 10 ** 9)):
    m = has & ~cell & (dist > lo) & (dist <= hi)
    print(f"  no surface, {lo} to {hi if hi < 10 ** 8 else 'any'} pixels from the nearest surface: {int(m.sum())} cells, {100 * lit[m].mean() if m.any() else 0:.2f}% of their pixels lit")
