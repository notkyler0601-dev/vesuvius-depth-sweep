"""Picks the band of slices through a known-letters square that holds the most published ink, and writes the piece of
the surface that the organisers' vc_tomography_composite needs to render it.

  vctomo_band.py <tifxyz dir> <published argus tif> <published reader tif> <row> <col> <slices> <out dir> [half=578] [pad=3]

<tifxyz dir>   the published surface in the frame of the volume the tool rebuilds (x.tif, y.tif, z.tif, meta.json;
               one grid step is 1/scale pixels of the published pictures)
<row> <col>    centre of the square in pixels of the published pictures; the square is 2*half+1 pixels wide
<slices>       height of the band along the scroll (z), in slices
Writes <out dir>/{x,y,z}.tif and meta.json: the grid rows and columns that hold the band inside the square, with pad
grid steps more on every side.  And <out dir>/band.json: z0 and z1 (the slices to ask the tool for), where the crop
begins in published pixels, and how many INK and BARE pixels the band holds (the rule of tools/recon_compare.py).
The band is the one with the most INK among those that hold at least a third as much BARE as the whole square has per
slice on average, so that both kinds are there to compare.

Run as  .venv/bin/python -I tools/vctomo_band.py ...
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eye_features import PX_MM  # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def main():
    a = sys.argv
    if len(a) < 8:
        raise SystemExit(__doc__)
    src, pa, pr, R, C, n, out = a[1].rstrip("/"), a[2], a[3], int(a[4]), int(a[5]), int(a[6]), a[7].rstrip("/")
    half, pad = 578, 3
    for kv in a[8:]:
        k, v = kv.split("=", 1)
        if k == "half":
            half = int(v)
        elif k == "pad":
            pad = int(v)
    X, Y, Z = (np.asarray(Image.open(f"{src}/{c}.tif")).astype(np.float32) for c in "xyz")
    meta = json.load(open(f"{src}/meta.json"))
    s = float(meta["scale"][0]); step = int(round(1 / s))
    rows = np.arange(R - half, R + half + 1, dtype=np.float32); cols = np.arange(C - half, C + half + 1, dtype=np.float32)
    rr, cc = np.meshgrid(rows * s, cols * s, indexing="ij")
    ok = ndi.map_coordinates((Z > 0).astype(np.float32), [rr, cc], order=1) > 0.999
    z = ndi.map_coordinates(Z, [rr, cc], order=1)
    box = (C - half, R - half, C + half + 1, R + half + 1)
    Pa = np.asarray(Image.open(pa).crop(box)).astype(np.float32) / 255.0
    Pr = np.asarray(Image.open(pr).crop(box)).astype(np.float32) / 255.0
    strong = (Pa > 0.4) | (Pr > 0.45)
    far = ndi.distance_transform_edt(~strong) >= 0.3 * PX_MM
    inner = ndi.binary_erosion(ok, iterations=30)
    ink = ok & (Pa > 0.5) & inner
    bare = ok & (Pa < 0.22) & (Pr < 0.30) & far & inner
    zlo, zhi = float(z[ok].min()), float(z[ok].max())
    need = bare.sum() / max(zhi - zlo, 1.0) * n / 3.0
    best = None
    for z0 in range(int(np.floor(zlo)) // 8 * 8, int(np.ceil(zhi)) - n + 8, 8):
        inb = (z >= z0 + 20) & (z < z0 + n - 20)          # 20 slices kept clear at both ends: the layers lean along z
        ni, nb = int((ink & inb).sum()), int((bare & inb).sum())
        if nb >= need and (best is None or ni > best[1]):
            best = (z0, ni, nb)
    if best is None:
        raise SystemExit("vctomo_band.py: no band holds enough bare papyrus")
    z0, ni, nb = best; z1 = z0 + n
    inb = ok & (z >= z0) & (z < z1)
    ra, rb = np.flatnonzero(inb.any(1))[[0, -1]] + (R - half)
    G = Z.shape
    gr0, gr1 = max(0, int(np.floor(ra * s)) - pad), min(G[0], int(np.ceil(rb * s)) + pad + 1)
    gc0, gc1 = max(0, int(np.floor((C - half) * s)) - pad), min(G[1], int(np.ceil((C + half) * s)) + pad + 1)
    os.makedirs(out, exist_ok=True)
    for c, A in zip("xyz", (X, Y, Z)):
        Image.fromarray(np.ascontiguousarray(A[gr0:gr1, gc0:gc1])).save(f"{out}/{c}.tif")
    v = Z[gr0:gr1, gc0:gc1] > 0
    m = dict(meta)
    m["bbox"] = [[float(A[gr0:gr1, gc0:gc1][v].min()) for A in (X, Y, Z)], [float(A[gr0:gr1, gc0:gc1][v].max()) for A in (X, Y, Z)]]
    m["cropped_by_vctomo_band"] = dict(source=os.path.basename(src), grid_rows=[gr0, gr1], grid_cols=[gc0, gc1])
    json.dump(m, open(f"{out}/meta.json", "w"), indent=1)
    band = dict(z0=z0, z1=z1, slices=n, square=dict(row=R, col=C, half=half), origin_row=gr0 * step, origin_col=gc0 * step,
                grid_rows=[gr0, gr1], grid_cols=[gc0, gc1], step=step, ink_px=ni, bare_px=nb,
                ink_mm2=ni / PX_MM ** 2, bare_mm2=nb / PX_MM ** 2, square_ink_px=int(ink.sum()), square_bare_px=int(bare.sum()),
                published_rows_of_band=[int(ra), int(rb)], z_of_square=[zlo, zhi],
                radius_from_axis=None)
    json.dump(band, open(f"{out}/band.json", "w"), indent=1)
    print(f"band z {z0}..{z1 - 1} ({n} slices) of the square's z {zlo:.0f}..{zhi:.0f}: INK {ni / PX_MM ** 2:.1f} mm2 of the square's "
          f"{ink.sum() / PX_MM ** 2:.1f}, BARE {nb / PX_MM ** 2:.1f} mm2 of {bare.sum() / PX_MM ** 2:.1f}")
    print(f"surface piece: grid rows {gr0}..{gr1 - 1}, cols {gc0}..{gc1 - 1} ({gr1 - gr0} x {gc1 - gc0} points); published rows {ra}..{rb} -> {out}")


if __name__ == "__main__":
    main()
