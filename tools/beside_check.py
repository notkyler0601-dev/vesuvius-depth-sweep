"""Where another traced sheet runs beside the one that was read: does the reading at that depth show what the other sheet's
own picture shows?  A check of a depth that needs no sharper scan and no second model, only a second trace nearby.
What it proves depends on that picture.  One made from the same scan by the same model checks the depth, not the ink, because
both see the same voxels.  One from a sharper scan, or by another model, says something about the ink as well.

  beside_check.py <run of tools/read_sheet.sh> <the other sheet, a tifxyz folder> <a picture of the other sheet> <out prefix>
                  [drawn_on=sheet|copy] [published=<picture of the sheet that was read>] [near=10] [far=18] [order=rev]
                  [ink=127] [bare=64] [step=2] [model=<name>]

<run>         the out folder of tools/read_sheet.sh: the surface that was read, and its squares at every depth and in both orders
<a picture>   what is taken for true: the other sheet's published ink picture, or its picture on a sharper scan.  It covers
              the other sheet's grid, at any scale, in 8 or 16 bits or as shares from 0 to 1; 0 = no data
drawn_on      copy: the picture was drawn on a finer copy of the sheet's grid, as the organisers' pictures of a sharper scan
              are.  Such a copy begins almost half a step before the grid's first point, about 7 pixels of the flat picture
              (0.07 mm)
published     covers the grid of the sheet that was read, at any scale
near, far     only places where the other sheet lies this many voxels away, on either side.  A 17-layer model sees 8 voxels
              to either side, so what lies 10 or more away is out of sight for a reading at the trace
ink, bare     the picture counts as ink above the one value and as bare sheet under the other
step          every step-th pixel each way is used
model         only needed if the run holds the readings of more than one model

At every pixel of the sheet that was read, d is the distance to the other sheet along the normal (below zero: on the side
of the negative depths), taken from the two traced surfaces alone.  The reading at the depth nearest to d is compared with
the other sheet's picture, laid on this sheet's grid.  Scores are AUC (0.5 is chance, 1 is perfect), next to those of
  at the trace   the reading at depth 0
  other order    the same depth in the other layer order (a control)
  other side     the same distance on the other side of the trace (a control), where that depth was read
  published      the picture given with published=
and of every single depth.  Writes <out>.json and <out>.jpg.
Run as  .venv/bin/python -I tools/beside_check.py ...
"""
import glob
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from depth_table import font                                           # noqa: E402

Image.MAX_IMAGE_PIXELS = None
CELL = 20                              # pixels of a flat picture between two points of the grid, if a function is not told otherwise


def stop(why):
    raise SystemExit(f"beside_check.py: {why}")


def gray8(path):
    """A picture as 8 bits: 16 bits and shares from 0 to 1 are scaled.  0 means "no data", so nothing else becomes 0."""
    if not os.path.isfile(path):
        stop(f"there is no picture {path}")
    im = Image.open(path)
    a = np.asarray(im.convert("L") if im.mode in ("1", "P", "LA", "RGB", "RGBA", "CMYK") else im)
    if a.dtype == np.uint8:
        return a
    shares, a = a.dtype.kind == "f", np.nan_to_num(a.astype(np.float32))
    top = float(a.max())
    if a.min() < 0 or top > 65535:
        stop(f"{path} holds values from {a.min():g} to {top:g}; needed are 8 or 16 bits, or shares from 0 to 1")
    a = a * 255 if top <= (1.01 if shares else 1) else a / 257 if top > 255 else a
    return np.where(a > 0, np.clip(a, 1, 255), 0).astype(np.uint8)


def surface(folder):
    a = np.stack([np.asarray(Image.open(f"{folder}/{k}.tif"), np.float64) for k in "xyz"], -1)
    return a, (a > 0).all(-1)


def cell_of(folder):
    """How many pixels of its flat picture lie between two points of a sheet's grid, by its meta.json."""
    try:
        return int(round(1.0 / float(json.load(open(f"{folder}/meta.json"))["scale"][0])))
    except (OSError, KeyError, TypeError, ValueError, ZeroDivisionError):
        stop(f"{folder}/meta.json does not give the step of the sheet's grid (\"scale\")")


def normals(a, ok):
    """The grid's normal, columns x rows on coordinates in the order x, y, z: the direction of the positive depths, unless
    the run was made with core= (see direction)."""
    b = np.where(ok[..., None], a, np.nan)
    n = np.cross(np.gradient(b, axis=1), np.gradient(b, axis=0))
    n = n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12)
    return n, np.isfinite(n).all(-1)


def beside(a, b, fine=4, aside=5.0):
    """For every grid point of surface a: the distance to surface b along a's normal, and the place on b's grid (row,
    column).  NaN where b's nearest point is more than <aside> voxels off to the side."""
    (pa, oa), (pb, ob) = a, b
    n, on = normals(pa, oa)
    oa = oa & on
    r, c = np.mgrid[0:(pb.shape[0] - 1) * fine + 1, 0:(pb.shape[1] - 1) * fine + 1] / fine
    g = map_coordinates(ob.astype(float), [r, c], order=1) > 0.999
    r, c = r[g], c[g]
    p = np.stack([map_coordinates(pb[..., k], [r, c], order=1) for k in range(3)], -1)
    dist, k = cKDTree(p).query(pa[oa], workers=4)
    along = ((p[k] - pa[oa]) * n[oa]).sum(1)
    near = np.sqrt(np.maximum(dist ** 2 - along ** 2, 0)) < aside
    out = [np.full(oa.shape, np.nan) for _ in range(3)]
    for o, v in zip(out, (along, r[k], c[k])):
        o[oa] = np.where(near, v, np.nan)
    return out


def finer(grid, shape, step, cell=CELL):
    """A value for every grid point -> for every step-th pixel of the flat picture."""
    r, c = np.mgrid[0:shape[0]:step, 0:shape[1]:step] / float(cell)
    return map_coordinates(grid, [r, c], order=1, mode="nearest")


def sample(a, r, c):
    return map_coordinates(np.asarray(a, np.float32), [np.clip(r, 0, a.shape[0] - 1), np.clip(c, 0, a.shape[1] - 1)], order=1)


def on_flat(picture, grid, copy=False, cell=CELL):
    """A picture of a sheet, at any scale -> 8 bits at every pixel of its flat picture (grid: the rows and columns of the sheet's
    points).  copy: it was drawn on a finer copy of the grid.  Point r of the grid is point f (r + 1/2) - 1/2 of a copy that is
    f times finer, and both pictures have <cell> pixels between two points: so pixel x is pixel f x + (f - 1) cell / 2 there."""
    b = Image.fromarray(gray8(picture))
    h, w = (cell * v for v in grid)
    fy, fx = b.height / h, b.width / w
    if abs(fy / fx - 1) > max(0.01, 1 / min(grid)):                        # a part of the sheet would be stretched over all of it
        stop(f"{picture} ({b.height} x {b.width} pixels) does not have the shape of the sheet's flat picture ({h} x {w}); needed is a picture of the whole sheet")
    b = b.reduce((max(1, int(fx)), max(1, int(fy))))                      # whole numbers first, so that every pixel counts
    ky, kx = b.height / h, b.width / w
    sy, sx = ((cell - 1) / 2 * (1 - 1 / f) if copy else 0 for f in (fy, fx))
    b = b.transform((w, h), Image.Transform.AFFINE, (kx, 0, kx * sx, 0, ky, ky * sy), Image.Resampling.BILINEAR)
    return np.clip(np.asarray(b, np.float32).round(), 0, 255).astype(np.uint8)


def squares(run):
    """Every square of the run that was read: row, column, folder."""
    found = []
    for q in glob.glob(f"{glob.escape(run)}/sq/r*_c*"):
        if os.path.exists(f"{q}/done") and open(f"{q}/done").read().startswith("ok"):
            r, c = re.search(r"r(\d+)_c(\d+)$", q).groups()
            found.append((int(r), int(c), q))
    return sorted(found)


def surface_of(run):
    """The folder of the surface a run was read on: the smoothed one, or with smooth=0 the sheet itself."""
    for folder in (f"{run}/surface", f"{run}/sheet"):
        if os.path.exists(f"{folder}/x.tif"):
            return folder
    said = open(f"{run}/settings.txt").readline().split(" ", 1) if os.path.exists(f"{run}/settings.txt") else []
    if len(said) == 2 and os.path.exists(f"{said[1].strip()}/x.tif"):
        return said[1].strip()
    stop(f"the surface that {run} was read on is not there any more")


def direction(run):
    """+1 if the depths of a run grow along the grid's own normal; -1 if they grow against it, as with core= on a sheet whose
    grid faces the core."""
    ways = {json.load(open(f"{q}/square/direct.json")).get("grid_normal_points", "outward") for _, _, q in squares(run)}
    if len(ways) > 1:
        stop(f"some squares of {run} count their depths one way and some the other; read it in parts")
    return -1 if ways == {"inward"} else 1


def models(run):
    """The names of the models whose readings a run holds."""
    return sorted({os.path.basename(os.path.dirname(f)) for _, _, q in squares(run)[:1] for f in glob.glob(f"{glob.escape(q)}/sweep/*/pred")})


def reading(path):
    """One map of a square as 8 bits: a picture, or shares from 0 to 1 (.npy)."""
    return (np.clip(np.load(path), 0, 1) * 255).astype(np.uint8) if path.endswith(".npy") else np.asarray(Image.open(path).convert("L"))


def sheet_maps(run, model, order, shape, step=1, only=None):
    """{depth: 8-bit map of the whole sheet}, every step-th pixel, and where the sheet was read: the squares laid down where
    they belong and blended where they overlap."""
    size = [len(range(0, v, step)) for v in shape]
    laid, depths = [], set()
    for r, c, q in squares(run):
        m = np.load(f"{q}/square/mask.npy") > 0
        ramp = np.minimum(np.minimum(np.arange(1, m.shape[0] + 1), np.arange(m.shape[0], 0, -1)), 133) / 133.0
        own = np.s_[-r % step::step, -c % step::step]
        w = (np.outer(ramp, ramp).astype(np.float32) * m)[own]
        at = np.s_[-(-r // step):-(-r // step) + w.shape[0], -(-c // step):-(-c // step) + w.shape[1]]
        files = {int(re.search(r"_c([+-]?\d+)_", f).group(1)): f for kind in ("png", "npy") for f in glob.glob(f"{glob.escape(q)}/sweep/{model}/pred/{model}_c*_{order}.{kind}")}
        laid.append((at, own, w, files))
        depths |= set(files)
    total = np.zeros(size, np.float32)
    for at, _, w, _ in laid:
        total[at] += w
    seen, out = total > 0, {}
    for z in sorted(depths if only is None else depths & set(only)):
        s = np.zeros(size, np.float32)
        for at, own, w, files in laid:
            s[at] += reading(files[z])[own] * w
        out[z] = np.where(seen, (s / np.maximum(total, 1e-6)).round(), 0).astype(np.uint8)
    return out, seen


def counts(v, ink, bare):
    """How often each of the 256 values stands on ink and on bare sheet.  Such counts can be added up over several sheets."""
    q = v if v.dtype == np.uint8 else np.clip(np.asarray(v, np.float32).round(), 0, 255).astype(np.uint8)
    return np.stack([np.bincount(q[w], minlength=256) for w in (ink, bare)]).astype(np.float64)


def score(h):
    """The area under the ROC curve from such counts, equal values counting half."""
    p, n = h
    return float((p * (np.cumsum(n) - n / 2)).sum() / (p.sum() * n.sum())) if min(p.sum(), n.sum()) >= 100 else float("nan")


def readings(rev, fwd, d):
    """What is compared, from the maps of both orders and the distance: name -> map; where a depth within 2 voxels of the other
    sheet was read; and where one was read on the other side of the trace.  With the same depths on both sides these are the
    same places."""
    depths = np.array(sorted(rev))
    at, back = (np.abs(depths[:, None, None] - v[None]).argmin(0) for v in (d, -d))
    take = lambda maps, index: np.take_along_axis(np.stack([maps[z] for z in depths]), index[None], 0)[0]      # noqa: E731
    shown = {"at the trace": rev[0], "at its depth": take(rev, at), "other order": take(fwd, at), "other side": take(rev, back)}
    return shown, np.abs(depths[at] - d) <= 2.01, np.abs(depths[back] + d) <= 2.01


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    o = dict(drawn_on="sheet", published="", near=10.0, far=18.0, order="rev", model="", ink=127, bare=64, step=2)
    for v in sys.argv[1:]:
        if "=" in v:
            k, x = v.split("=", 1)
            if k not in o:
                stop(f"no option {k}=\n{__doc__}")
            try:
                o[k] = type(o[k])(x)
            except ValueError:
                stop(f"{k}= needs a {'whole number' if isinstance(o[k], int) else 'number'}, not {x}")
    if len(a) != 4 or o["drawn_on"] not in ("sheet", "copy"):
        raise SystemExit(__doc__)
    run, other, picture, out = a[0].rstrip("/"), a[1].rstrip("/"), a[2], a[3]
    span = f"{o['near']:g} to {o['far']:g} voxels away"
    if not squares(run):
        stop(f"{run} is not a finished run of tools/read_sheet.sh")
    names = models(run)
    if o["model"] not in names and (o["model"] or len(names) != 1):
        stop(f"{run} holds the readings of {' and '.join(names) or 'no model'}; say which with model=")
    o["model"] = o["model"] or names[0]
    me, step, cell, its = surface(surface_of(run)), o["step"], cell_of(surface_of(run)), cell_of(other)
    shape = tuple(cell * v for v in me[1].shape)
    d, r, c = (finer(g, shape, step, cell) for g in beside(me, surface(other)))
    ok = np.isfinite(d) & np.isfinite(r) & np.isfinite(c)
    d, r, c = (np.where(ok, g, 0) for g in (d, r, c))
    d = direction(run) * d
    b = on_flat(picture, surface(other)[1].shape, o["drawn_on"] == "copy", its)
    truth, there = sample(b, its * r, its * c), sample(b > 0, its * r, its * c) > 0.999
    rev, seen = sheet_maps(run, o["model"], o["order"], shape, step)
    if 0 not in rev:
        stop(f"{run} holds no reading of {o['model']} at depth 0 in the order {o['order']}")
    fwd, _ = sheet_maps(run, o["model"], "fwd" if o["order"] == "rev" else "rev", shape, step)
    shown, hit, opposite = readings(rev, fwd, d)
    if o["published"]:
        shown["published"] = on_flat(o["published"], me[1].shape, cell=cell)[::step, ::step]
    far = ok & seen & there
    asked = far & (np.abs(d) >= o["near"]) & (np.abs(d) < o["far"])
    zone = asked & hit
    voxels = float(zone.sum() * step ** 2)
    if not asked.any():
        q = np.percentile(np.abs(d[far]), (5, 50, 95)) if far.any() else None
        stop(f"the other sheet is nowhere {span}" + (f"; where it runs beside this one it is {q[0]:.0f} to {q[2]:.0f} away, {q[1]:.0f} at the median" if q is not None else ""))
    if not voxels:
        stop(f"the other sheet lies {span} in places ({np.median(d[asked]):+.0f} at the median), but nothing was read within 2 voxels of it; this run has the depths {', '.join(f'{z:+d}' for z in rev)}")
    ink, bare = zone & (truth > o["ink"]), zone & (truth < o["bare"])
    if min(ink.sum(), bare.sum()) < 100:
        stop(f"where it counts, {picture} shows ink on {ink.sum():,} and bare sheet on {bare.sum():,} of {zone.sum():,} pixels, too few to score.  Ink is above {o['ink']} of 255 (ink=), "
             f"bare sheet under {o['bare']} (bare=), and 0 means no data")
    scores = {n: score(counts(v, ink & opposite, bare & opposite) if n == "other side" else counts(v, ink, bare)) for n, v in shown.items()}
    if not (zone & opposite).any():
        del scores["other side"]
    res = dict(run=os.path.basename(run), other=other, picture=picture, near=o["near"], far=o["far"], order=o["order"], model=o["model"], share_at_that_distance=float(asked.sum() / seen.sum()),
               share_scored=float(zone.sum() / seen.sum()), other_side_read_on=float((zone & opposite).sum() / zone.sum()), square_voxels=voxels,
               median_distance=float(np.median(d[zone])), ink=float(ink.sum() / zone.sum()), scores=scores,
               scores_by_depth={f"{z:+d}": score(counts(rev[z], ink, bare)) for z in rev})
    print(f"the other sheet lies {span} on {100 * res['share_at_that_distance']:.0f}% of this one" + (f"; on {100 * res['share_scored']:.0f}% a depth within 2 voxels of it was read" if (asked & ~hit).any() else "")
          + f".  Scored: {voxels / 1e6:.2f} million square voxels, {res['median_distance']:+.1f} at the median, {100 * res['ink']:.0f}% of them ink")
    print("score against the other sheet's picture:  " + "   ".join(f"{n} {v:.2f}" for n, v in res["scores"].items()))
    if (zone & ~opposite).any():
        print(f"the other side of the trace was read at that distance on {100 * (zone & opposite).sum() / zone.sum():.0f}% of these places" + ("; that control stands on those" if "other side" in scores else ", so that control is left out"))
    print("one depth for the whole sheet:  " + "  ".join(f"{z} {v:.2f}" for z, v in res["scores_by_depth"].items()))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(res, open(f"{out}.json", "w"), indent=1)
    rows, cols = np.flatnonzero(zone.any(1)), np.flatnonzero(zone.any(0))
    w = np.s_[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    tiles = [(n, shown[n]) for n in (["published"] if o["published"] else []) + ["at the trace", "at its depth"]] + [("the other sheet's picture", truth)]
    k = min(700 / (cols[-1] + 1 - cols[0]), 900 / (rows[-1] + 1 - rows[0]))
    W, H = (max(1, int(round(k * (v[-1] + 1 - v[0])))) for v in (cols, rows))
    img = Image.new("L", (len(tiles) * (W + 10) - 10, H + 34), 255)
    dr = ImageDraw.Draw(img)
    for n, (name, v) in enumerate(tiles):
        v = np.where(zone, np.asarray(v, np.float32), 0.3 * np.asarray(v, np.float32) * (seen if n < len(tiles) - 1 else far))[w]
        img.paste(Image.fromarray(np.clip(v, 0, 255).astype(np.uint8)).resize((W, H), Image.BOX if k < 1 else Image.BILINEAR), (n * (W + 10), 34))
        dr.text((n * (W + 10) + 2, 5), name + (f" (score {res['scores'][name]:.2f})" if name in res["scores"] else ""), fill=0, font=font(22))
    img.save(f"{out}.jpg", quality=90)


if __name__ == "__main__":
    main()
