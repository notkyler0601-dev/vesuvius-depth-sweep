"""Turns one output folder of the organisers' vc_tomography_composite into a render folder of ours, so that the ink
models (tools/window_ink.py) and tools/recon_compare.py read it like any square.

  vctomo_square.py <composite folder> <band.json of tools/vctomo_band.py> <out dir> [lo=-0.06] [hi=0.29] [flip=0] [like=<dir>]
                   [match=<dir>]

<composite folder>  holds composite.json, mask.png and layers/NN_offset+O.tif (float32, attenuation per cm when rendered
                    from the projections; grey values when rendered from a uint8 volume)
lo, hi              the window that becomes 0..255, as the published uint8 volumes use; for a composite made from a
                    uint8 volume give lo=0 hi=255
flip=1              stores the layers in the opposite order
like=<dir>          another folder written by this tool: keep exactly its rows and columns and its valid pixels (so that
                    a picture made from a whole volume is compared on the band a picture from the projections covers)
match=<dir>         another folder written by this tool: choose lo and hi so that this picture's sheet layer gets the
                    mean and spread that folder's sheet layer has through its own window (the same picture "at the
                    published contrast"; use with like= of the same folder so that the pixels are the same)
Writes <out dir>/layers.npy (uint8, layers x rows x cols), mask.npy (1 = every layer valid and inside the square) and
published_rc.npz (row and col of the published pictures at every pixel).  Only the part inside the square is kept.

Run as  .venv/bin/python -I tools/vctomo_square.py ...
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def main():
    a = sys.argv
    if len(a) < 4:
        raise SystemExit(__doc__)
    src, bandf, out = a[1].rstrip("/"), a[2], a[3].rstrip("/")
    lo, hi, flip, like, match = -0.06, 0.29, 0, None, None
    for kv in a[4:]:
        k, v = kv.split("=", 1)
        if k == "lo":
            lo = float(v)
        elif k == "hi":
            hi = float(v)
        elif k == "flip":
            flip = int(v)
        elif k == "like":
            like = v.rstrip("/")
        elif k == "match":
            match = v.rstrip("/")
    c = json.load(open(f"{src}/composite.json")); band = json.load(open(bandf))
    crop = c["crop"]; r0 = band["origin_row"] + crop["row0"]; c0 = band["origin_col"] + crop["col0"]
    files = sorted(glob.glob(f"{src}/layers/*.tif"))
    if not files:
        raise SystemExit(f"vctomo_square.py: no layers in {src}/layers")
    L = np.stack([np.asarray(Image.open(f)).astype(np.float32) for f in files])
    assert L.shape[1:] == (crop["rows"], crop["cols"]), (L.shape, crop)
    good = np.isfinite(L).all(0) & (np.asarray(Image.open(f"{src}/mask.png")) > 0)
    sq = band["square"]
    rows = r0 + np.arange(L.shape[1]); cols = c0 + np.arange(L.shape[2])
    kr = np.flatnonzero((rows >= sq["row"] - sq["half"]) & (rows <= sq["row"] + sq["half"]))
    kc = np.flatnonzero((cols >= sq["col"] - sq["half"]) & (cols <= sq["col"] + sq["half"]))
    L = L[:, kr[0]:kr[-1] + 1, kc[0]:kc[-1] + 1]; good = good[kr[0]:kr[-1] + 1, kc[0]:kc[-1] + 1]
    rows, cols = rows[kr[0]:kr[-1] + 1], cols[kc[0]:kc[-1] + 1]
    if like:
        o = np.load(f"{like}/published_rc.npz"); orow, ocol = o["row"][:, 0].astype(int), o["col"][0].astype(int)
        i0, j0 = int(orow[0] - rows[0]), int(ocol[0] - cols[0])
        assert i0 >= 0 and j0 >= 0 and i0 + orow.size <= rows.size and j0 + ocol.size <= cols.size, "like= folder is not inside this picture"
        L, good = L[:, i0:i0 + orow.size, j0:j0 + ocol.size], good[i0:i0 + orow.size, j0:j0 + ocol.size]
        rows, cols = rows[i0:i0 + orow.size], cols[j0:j0 + ocol.size]
        good = good & (np.load(f"{like}/mask.npy") == 1)
    keep = np.flatnonzero(good.any(1))
    if not like:
        L, good, rows = L[:, keep[0]:keep[-1] + 1], good[keep[0]:keep[-1] + 1], rows[keep[0]:keep[-1] + 1]
    if match:
        mj = json.load(open(f"{match}/vctomo_square.json")); mlo, mhi = mj["window"]
        mine = L[L.shape[0] // 2][good]
        k = (mj["sheet_layer_spread"] / (mhi - mlo)) / float(mine.std())      # share of the window per unit of this picture
        lo = float(mine.mean()) - ((mj["sheet_layer_mean"] - mlo) / (mhi - mlo)) / k; hi = lo + 1.0 / k
    u8 = np.clip((np.nan_to_num(L, nan=lo) - lo) / (hi - lo) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    u8[:, ~good] = 0
    if flip:
        u8 = u8[::-1]
    os.makedirs(out, exist_ok=True)
    np.save(f"{out}/layers.npy", np.ascontiguousarray(u8)); np.save(f"{out}/mask.npy", good.astype(np.uint8))
    rr, cc = np.meshgrid(rows.astype(np.float32), cols.astype(np.float32), indexing="ij")
    np.savez_compressed(f"{out}/published_rc.npz", row=rr, col=cc)
    on = L[L.shape[0] // 2][good]
    json.dump(dict(source=src, layers=len(files), layer_offsets_voxels=c.get("layer_offsets_voxels"), direction=c.get("direction"), flip=flip,
                   window=[lo, hi], shape=list(u8.shape), valid_share=float(good.mean()), published_row0=int(rows[0]), published_col0=int(cols[0]),
                   sheet_layer_mean=float(on.mean()), sheet_layer_spread=float(on.std()), filters=c.get("filters"), z=c.get("z")),
              open(f"{out}/vctomo_square.json", "w"), indent=1)
    print(f"{out}: {u8.shape[0]} layers of {u8.shape[1]} x {u8.shape[2]} px, {good.mean():.1%} valid; published rows {rows[0]}..{rows[-1]}, cols {cols[0]}..{cols[-1]}; "
          f"sheet layer mean {on.mean():.4g}, spread {on.std():.4g} (before the window {lo:.4g}..{hi:.4g})")


if __name__ == "__main__":
    main()
