"""A whole traced sheet from its squares, read at several depths, on the grid of the published flat picture: one picture
per depth, and composites of the depths.

  sheet_compose.py <run dir> <out prefix> shape=<rows>,<cols> [model=reader-v3] [order=rev] [centres=-16,-12,-8,-4,0]
                   [rules=region,pixmax] [box=1025] [size=1157] [published=<the organisers' picture of the sheet, tif>]
                   [known=<squares.tsv> known_dir=<folder with <name>_ink.png and <name>_valid.png>] [strips=4] [down=6]
                   [write=-12] [deep=-12] [window=<row0>,<row1>,<col0>,<col1>] [table=0] [minus=core] [across=1]

<run dir>/r<row0>_c<col0>/ holds, for every square cut with tools/tifxyz_direct.py at that corner, square/mask.npy and
sweep/<model>/pred/<model>_c<centre>_<fwd|rev>.png (or .npy) as tools/depth_sweep.sh writes them.  Pixel (r, c) of a square is
pixel (row0 + r, col0 + c) of the published flat picture, so the squares are laid down as they are; where two overlap
they are blended with a weight that falls to zero at a square's edge.  One whole-sheet map is made per centre.  Ink
at the surface and ink 12 to 16 voxels deeper are in general two layers of writing (the layer the surface runs in and
the next one), so the maps of single centres are the pictures to read; the composites put the layers into one:

  pixmax   per pixel the largest value over <centres>.  Finds ink at any of the depths, and adds the fog of all of them;
           where two layers carry ink it shows them over each other.
  region   the depth changes over centimetres, not from pixel to pixel: for every centre the share of lit pixels
           (above one half) in the <box> pixel box round a pixel; each pixel takes the centre with the largest share
           (centre 0 when none is lit) and its value from that centre's map alone.

Writes, for every rule,
        <out>_<rule>.tif          8 bit, the same grid as the published picture
        <out>_<rule>_centre.tif   the centre each pixel was taken from: 0 = no data, 1 + its place in <centres>
        <out>_<rule>_squares.tsv  per square of the run: data share; lit shares of the composite, of centre 0, of the
                                  other layer order at the same centres and of the published picture; the share of the
                                  lit composite pixels taken from a centre other than 0; correlation of the composite
                                  and of centre 0 with the published picture; the share of the published picture's
                                  lit pixels that are lit in the composite and in centre 0 ("kept")
and     <out>_centre0.tif         the same model at the traced surface alone
        <out>_c<centre>.tif       the same model at every centre named in write= (default: 12 voxels toward the core)
        <out>_summary.json        every number that is printed
        <out>_blocks.npz          per block of 128 pixels: share with data ("valid") and, for every centre, the share of
                                  the block that is lit ("lit"; "lit_other_order" for the other layer order); "corner" is the
                                  row and column of the first block
        <out>_part<k>.jpg         strips at 1/<down> scale, under each other: the published picture, centre 0, the centres
                                  of write=, every composite; with across=<n> above 1, for a small piece of a sheet, one
                                  picture (_part1.jpg) with <n> of them side by side and the centres in the order of depth
It also counts the blocks with data on 90% or more by where the model lights them (10% or more of the block): at the
surface (centre 0), at the centres of deep= (the larger of them, if several), at both or at neither; and it makes the
same count in the other layer order, in which a written face does not show: a control for how much of the count is
the model's false response.
With known= it prints the AUC of every picture against the known ink on each named square (name, row0, col0).
With window= only that part of the sheet is put together (its corner is moved up and left to a multiple of 128) and shown
in the strips; the TIFFs keep the size of the whole sheet.  table=1 also prints, and keeps in the summary, the share of
the surface the model lights at every depth in both layer orders.  minus=core says that negative centres lie toward the
core of the scroll, which is what the pictures' captions then say; minus=grid says only that they lie against the
grid's own normal.

Run as  .venv/bin/python -I tools/sheet_compose.py ...
"""
import glob
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import uniform_filter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from depth_table import auc, font, load_map, load_truth  # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def corr(a, b):
    a = a - a.mean(); b = b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else float("nan")


def as_8bit(a, path):
    """A picture as 0 to 255: 8 bits as they are, 16 bits and shares from 0 to 1 scaled; anything else stops."""
    a = a[..., 0] if a.ndim == 3 else a
    if a.dtype == np.uint8:
        return a
    if a.dtype == bool:
        return a.astype(np.uint8) * 255
    top = float(np.nanmax(a)) if a.size else 0.0
    if float(np.nanmin(a)) >= 0 and np.issubdtype(a.dtype, np.integer) and top <= 65535:
        return (a / (257.0 if top > 255 else 1.0)).astype(np.uint8)
    if float(np.nanmin(a)) >= 0 and np.issubdtype(a.dtype, np.floating) and top <= 1.0:
        return (np.nan_to_num(a) * 255).astype(np.uint8)
    raise SystemExit(f"sheet_compose: {path} holds {a.dtype} values up to {top:g}; needed are 8 or 16 bits, or shares from 0 to 1")


def taken(stack, pick):
    """From every pixel's column of <stack> the value at <pick>, centre by centre: a whole sheet is too large to index at once."""
    out = np.zeros(pick.shape, np.uint8)
    for i, layer in enumerate(stack):
        here = pick == i
        out[here] = layer[here]
    return out


def brightest(stack):
    """For every pixel the place in <stack> of its largest value (the first of equals), one layer at a time."""
    pick, best = np.zeros(stack.shape[1:], np.uint8), stack[0].copy()
    for i in range(1, len(stack)):
        more = stack[i] > best
        pick[more] = i
        best[more] = stack[i][more]
    return pick


def region_pick(stack, ok, centres, box, k=8):
    """Index into <centres> for every pixel: the centre with the largest share of lit pixels in the box round it."""
    H, W = ok.shape
    Hp, Wp = -(-H // k) * k, -(-W // k) * k
    small = lambda x: np.pad(x, ((0, Hp - H), (0, Wp - W))).reshape(Hp // k, k, Wp // k, k).mean(axis=(1, 3), dtype=np.float32)  # noqa: E731
    b = max(3, int(round(box / k)) | 1)
    valid = np.maximum(uniform_filter(small(ok), b, mode="constant"), 1e-6)
    first = sorted(range(len(centres)), key=lambda i: abs(centres[i]))          # ties go to the centre nearest the surface
    share = np.stack([uniform_filter(small((stack[i] > 127) & ok), b, mode="constant") / valid for i in first])
    pick = np.asarray(first, np.uint8)[share.argmax(axis=0)]
    return np.repeat(np.repeat(pick, k, axis=0), k, axis=1)[:H, :W]


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    o = dict(model="reader-v3", order="rev", centres="-16,-12,-8,-4,0", size="1157", published="", strips="4", down="6", shape="",
             rules="region,pixmax", box="1025", known="", known_dir="", write="-12", deep="-12", window="", table="0", minus="core", across="1")
    o.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 2 or not o["shape"]:
        raise SystemExit(__doc__)
    run, out, model, order = a[0].rstrip("/"), a[1], o["model"], o["order"]
    other = "fwd" if order == "rev" else "rev"
    centres = [int(c) for c in o["centres"].split(",")]
    S, (sheetH, sheetW) = int(o["size"]), [int(v) for v in o["shape"].split(",")]
    row_at, col_at, H, W = 0, 0, sheetH, sheetW     # the part of the sheet that is put together: its corner and its size
    if o["window"]:
        r0, r1, c0, c1 = [int(v) for v in o["window"].split(",")]
        row_at, col_at = r0 // 128 * 128, c0 // 128 * 128
        H, W = min(r1, sheetH) - row_at, min(c1, sheetW) - col_at

    def save(a, path):                              # always on the grid of the whole sheet
        if (H, W) != (sheetH, sheetW):
            big = np.zeros((sheetH, sheetW), a.dtype)
            big[row_at:row_at + H, col_at:col_at + W] = a
            a = big
        Image.fromarray(a).save(path, compression="tiff_lzw")

    def side(c):                                    # in words, where the layers of centre <c> lie
        if o["minus"] == "core":
            return f"{abs(c)} voxels " + ("toward the core" if c < 0 else "outward")
        return f"{abs(c)} voxels " + ("against" if c < 0 else "along") + " the grid's normal"

    pub = None
    if o["published"]:
        pub = as_8bit(np.asarray(Image.open(o["published"])), o["published"])
        if pub.shape != (sheetH, sheetW):
            raise SystemExit(f"sheet_compose: the published picture is {pub.shape[0]} x {pub.shape[1]} pixels, not {sheetH} x {sheetW}")
        pub = pub[row_at:row_at + H, col_at:col_at + W]
    edge = np.minimum(np.arange(S) + 1, S - np.arange(S)).astype(np.float32)
    feather = np.minimum(np.minimum.outer(edge, edge), 133.0)
    squares, short = [], []
    for d in sorted(glob.glob(f"{run}/r*_c*")):
        m = re.search(r"/r(\d+)_c(\d+)$", d)
        f = {(c, k): f"{d}/sweep/{model}/pred/{model}_c{c:+d}_{k}" for c in centres for k in (order, other)}
        f = {key: p + (".npy" if os.path.exists(p + ".npy") else ".png") for key, p in f.items()}
        if not m:
            continue
        r0, c0 = int(m.group(1)) - row_at, int(m.group(2)) - col_at
        if r0 < 0 or c0 < 0 or r0 + S > H or c0 + S > W:
            continue                                # not wholly inside the part that is put together
        if all(os.path.exists(p) for p in f.values()):
            squares.append((r0, c0, np.load(f"{d}/square/mask.npy") > 0, f))
        elif os.path.isdir(f"{d}/sweep"):
            short.append(os.path.basename(d))
    if short:
        print(f"left out, because some of their maps are missing: {' '.join(short)}", file=sys.stderr)
    if not squares:
        raise SystemExit(f"sheet_compose: no square in {run} has the maps of {model} at the centres {o['centres']}")
    wsum = np.zeros((H, W), np.float32)
    for r0, c0, there, _ in squares:
        wsum[r0:r0 + S, c0:c0 + S] += feather * there
    ok = wsum > 0

    def lay(c, k, m8):                              # the map of centre c in order k, put together in m8
        acc = np.zeros((H, W), np.float32)
        for r0, c0, there, f in squares:
            acc[r0:r0 + S, c0:c0 + S] += feather * there * load_map(f[(c, k)])
        for a in range(0, H, 1024):                 # in bands, to keep the memory small
            b = ok[a:a + 1024]
            m8[a:a + 1024][b] = np.clip(255.0 * acc[a:a + 1024][b] / wsum[a:a + 1024][b], 0, 255).astype(np.uint8)

    stack, ostack = np.zeros((len(centres), H, W), np.uint8), np.zeros((len(centres), H, W), np.uint8)
    for i, c in enumerate(centres):
        lay(c, order, stack[i])
        lay(c, other, ostack[i])
    del wsum
    zero8 = stack[centres.index(0)]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    save(zero8, f"{out}_centre0.tif")
    singles = {c: stack[centres.index(c)] for c in (int(v) for v in o["write"].split(",") if v) if c in centres}
    for c, m8 in singles.items():
        save(m8, f"{out}_c{c:+d}.tif")
    lit_single = {str(c): float((m8[ok] > 127).mean()) for c, m8 in singles.items()}
    summ = dict(squares=len(squares), data_share_of_grid=float(ok.mean()), data_megapixels=float(ok.sum()) / 1e6, lit_centre0=float((zero8[ok] > 127).mean()),
                lit_published=float((pub[ok] > 127).mean()) if pub is not None else None, centres=centres, model=model, order=order, lit_single=lit_single, rules={}, known={})
    print(f"{len(squares)} squares laid down; data on {100.0 * ok.mean():.1f}% of the grid; centre 0 lit on {100.0 * (zero8[ok] > 127).mean():.1f}% of it"
          + (f", the published picture on {100.0 * (pub[ok] > 127).mean():.1f}%" if pub is not None else ""))
    if o["table"] == "1":
        share = {nm: [float((st[i][ok] > 127).mean()) for i in range(len(centres))] for nm, st in ((order, stack), (other, ostack))}
        summ["lit_by_centre"] = {nm: {str(c): v for c, v in zip(centres, share[nm])} for nm in share}
        print("share of the surface the model lights, in % (columns: voxels from the traced surface; rows: layer order)")
        print("       " + "".join(f"{c:+7d}" for c in centres))
        for nm, v in share.items():
            print(f"  {nm}  " + "".join(f"{100 * x:7.1f}" for x in v))
    kb = 128                                        # lit share of every centre in blocks, for a map of the ink's depth
    Hb, Wb = H // kb, W // kb
    blk = lambda x: x[:Hb * kb, :Wb * kb].reshape(Hb, kb, Wb, kb).mean(axis=(1, 3), dtype=np.float32)  # noqa: E731
    deep = [c for c in (int(v) for v in o["deep"].split(",") if v) if c in centres]
    lit_b = np.stack([blk((stack[i] > 127) & ok) for i in range(len(centres))])
    lit_o = np.stack([blk((ostack[i] > 127) & ok) for i in range(len(centres))])
    np.savez_compressed(f"{out}_blocks.npz", block=kb, corner=np.asarray([row_at, col_at]), centres=np.asarray(centres), valid=blk(ok), lit=lit_b, lit_other_order=lit_o, deep=np.asarray(deep, int))
    if deep:                                        # two layers: where does the model light a block, at the surface, deeper, or both?
        full, T = blk(ok) >= 0.9, 0.10              # the same count in the other layer order is the control: a written face shows in one order
        for key, nm, L in (("layers", order, lit_b), ("layers_other_order", other, lit_o)):
            top = L[centres.index(0)][full] >= T
            low = np.max([L[centres.index(c)] for c in deep], axis=0)[full] >= T
            lay = dict(order=nm, blocks=int(full.sum()), block=kb, lit_floor=T, deep_centres=deep, surface_only=float((top & ~low).mean()), deeper_only=float((~top & low).mean()),
                       both=float((top & low).mean()), neither=float((~top & ~low).mean()))
            summ[key] = lay
            print(f"layers, order {nm}{'' if key == 'layers' else ' (the other layer order, a control)'}: of {lay['blocks']} blocks of {kb} pixels with data on 90% or more, "
                  f"lit on {100 * T:.0f}% or more at the surface only: {100 * lay['surface_only']:.1f}%; only {' or '.join(str(-c) for c in deep)} voxels deeper: "
                  f"{100 * lay['deeper_only']:.1f}%; both: {100 * lay['both']:.1f}%; neither: {100 * lay['neither']:.1f}%")
        summ["layers_block_share_correlation"] = {str(c): float(np.corrcoef(lit_b[centres.index(c)][full], lit_o[centres.index(c)][full])[0, 1]) for c in [0] + deep}
    comps = {}
    for rule in o["rules"].split(","):
        if rule == "pixmax":
            pick = brightest(stack)
        elif rule == "region":
            pick = region_pick(stack, ok, centres, int(o["box"]))
        else:
            raise SystemExit(f"unknown rule {rule}")
        comp = taken(stack, pick)
        oth = taken(ostack, pick) if rule == "region" else ostack.max(axis=0)
        comp[~ok] = 0
        comps[rule] = comp
        save(comp, f"{out}_{rule}.tif")
        save(np.where(ok, pick + 1, 0).astype(np.uint8), f"{out}_{rule}_centre.tif")
        rows = []
        for r0, c0, _, _ in squares:
            sl = (slice(r0, r0 + S), slice(c0, c0 + S))
            m = ok[sl]
            if not m.any():
                continue
            lit = comp[sl][m] > 127
            row = dict(row0=r0 + row_at, col0=c0 + col_at, data=100.0 * m.mean(), lit_composite=100.0 * lit.mean(), lit_centre0=100.0 * (zero8[sl][m] > 127).mean(),
                       lit_other_order=100.0 * (oth[sl][m] > 127).mean(),
                       off_surface=100.0 * (np.asarray(centres)[pick[sl][m]][lit] != 0).mean() if lit.any() else float("nan"))
            if pub is not None:
                p = pub[sl][m].astype(np.float32)
                row.update(lit_published=100.0 * (p > 127).mean(), corr_composite=corr(comp[sl][m].astype(np.float32), p), corr_centre0=corr(zero8[sl][m].astype(np.float32), p))
                plit = p > 127                       # kept: the share of the published picture's lit pixels that stay lit
                row.update(kept_composite=100.0 * (comp[sl][m][plit] > 127).mean() if plit.any() else float("nan"),
                           kept_centre0=100.0 * (zero8[sl][m][plit] > 127).mean() if plit.any() else float("nan"))
            rows.append(row)
        keys = list(rows[0].keys())
        with open(f"{out}_{rule}_squares.tsv", "w") as fh:
            fh.write("\t".join(keys) + "\n")
            for r in rows:
                fh.write("\t".join(str(r[k]) if isinstance(r[k], int) else f"{r[k]:.3f}" for k in keys) + "\n")
        v, n = np.unique(pick[ok], return_counts=True)
        print(f"{rule}: composite lit on {100.0 * (comp[ok] > 127).mean():.1f}% of the data; pixels by centre: " + " ".join(f"{centres[int(c)]:+d}:{100.0 * k / n.sum():.0f}%" for c, k in zip(v, n)))
        sr = summ["rules"][rule] = dict(lit=float((comp[ok] > 127).mean()), pixels_by_centre={str(centres[int(c)]): float(k / n.sum()) for c, k in zip(v, n)})
        if pub is not None:
            full = [r for r in rows if r["data"] >= 90]
            a_ = [r for r in full if r["lit_published"] >= 15]
            if a_:
                print(f"{rule}, against the published picture: on the {len(a_)} squares with data on 90% or more where that picture is lit on 15% or more, the composite "
                      f"correlates with it at {np.median([r['corr_composite'] for r in a_]):+.2f} at the median (centre 0: {np.median([r['corr_centre0'] for r in a_]):+.2f})")
                print(f"{rule}, kept: on the same {len(a_)} squares the composite keeps {np.median([r['kept_composite'] for r in a_]):.0f}% of the published picture's lit pixels "
                      f"at the median, {np.min([r['kept_composite'] for r in a_]):.0f}% at the least (centre 0: {np.median([r['kept_centre0'] for r in a_]):.0f}%, {np.min([r['kept_centre0'] for r in a_]):.0f}%)")
                sr.update(squares_published_lit_15=len(a_), corr_published_median=float(np.median([r["corr_composite"] for r in a_])),
                          corr_published_median_centre0=float(np.median([r["corr_centre0"] for r in a_])),
                          kept_median=float(np.median([r["kept_composite"] for r in a_])), kept_min=float(np.min([r["kept_composite"] for r in a_])),
                          kept_median_centre0=float(np.median([r["kept_centre0"] for r in a_])), kept_min_centre0=float(np.min([r["kept_centre0"] for r in a_])))
            b_ = [r for r in full if r["lit_published"] < 8]
            gain = [r for r in b_ if r["lit_composite"] >= 10 and r["off_surface"] > 50 and r["lit_other_order"] < 0.5 * r["lit_composite"]]
            print(f"{rule}, where the published picture is nearly empty: {len(b_)} squares with data on 90% or more where it is lit on under 8%; in {len(gain)} of them the "
                  f"composite is lit on 10% or more, mostly from below the surface and at least twice as much as in the other layer order: " + " ".join(f"r{r['row0']}c{r['col0']}" for r in gain))
            sr.update(squares_full=len(full), squares_published_lit_under_8=len(b_), squares_gain=[f"r{r['row0']}c{r['col0']}" for r in gain])
    if o["known"]:
        print("AUC against the known ink on the known squares, every picture cut at the square's corner:")
        for ln in open(o["known"]):
            if not ln.strip() or ln.startswith("#"):
                continue
            name, r0, c0 = ln.split()[0], int(ln.split()[1]) - row_at, int(ln.split()[2]) - col_at
            if r0 < 0 or c0 < 0 or r0 + S > H or c0 + S > W:
                continue
            sl = (slice(r0, r0 + S), slice(c0, c0 + S))
            if ok[sl].mean() < 0.5:                 # that square was not read in this run
                continue
            _, ink, bare = load_truth(f"{o['known_dir']}/{name}_ink.png", f"{o['known_dir']}/{name}_valid.png", ok[sl], 127.0, 64.0)
            cells = ([("published", pub[sl])] if pub is not None else []) + [("centre 0", zero8[sl])] + [(f"centre {c:+d}", m8[sl]) for c, m8 in singles.items()]
            cells += [(r, c[sl]) for r, c in comps.items()]
            summ["known"][name] = {nm: auc(x.astype(np.float32), ink, bare) for nm, x in cells}
            print(f"  {name}: " + "  ".join(f"{nm} {v:.3f}" for nm, v in summ["known"][name].items()))
    json.dump(summ, open(f"{out}_summary.json", "w"), indent=1)
    k, n, across = int(o["down"]), int(o["strips"]), int(o["across"])
    shown = 1 + len(singles) + len(comps) + (pub is not None)
    k = max(k, -(-(-(-shown // across) * H) // 60000))                         # a JPEG ends at 65,500 rows
    h, w = H // k * k, W // k * k
    small = lambda x: x[:h, :w].reshape(h // k, k, w // k, k).mean(axis=(1, 3)).astype(np.uint8)  # noqa: E731
    if across > 1:
        cells = [("the published picture", pub)] if pub is not None else []
        cells += [("0: the traced surface" if c == 0 else f"{c:+d}: {side(c)}", m8) for c, m8 in sorted([(0, zero8)] + list(singles.items()), key=lambda x: x[0])]
        cells += [("all in one: " + dict(region="the depth lit most round each spot", pixmax="the brightest of all depths")[r], c) for r, c in comps.items()]
        ph, pw, top, gap = h // k, w // k, 44, 16    # one panel: its height and width
        size = 26                                   # captions as large as the longest of them allows
        while size > 9 and max(font(size).getlength(nm) for nm, _ in cells) > pw:
            size -= 1
        rows = -(-len(cells) // across)
        im = Image.new("L", (across * (pw + gap) - gap, top + rows * (ph + gap + 34)), 255)
        dr = ImageDraw.Draw(im)
        dr.text((0, 6), f"{model}, layer order {order}; rows {row_at} to {row_at + h}, columns {col_at} to {col_at + w} of the flat picture", fill=0, font=font(min(26, size + 4)))
        for i, (name, m8) in enumerate(cells):
            x, y = i % across * (pw + gap), top + i // across * (ph + gap + 34)
            dr.text((x, y + 32 - size - 4), name, fill=0, font=font(size))
            im.paste(Image.fromarray(small(m8)), (x, y + 34))
        im.save(f"{out}_part1.jpg", quality=88)
        return
    panels = ([("the published picture", small(pub))] if pub is not None else []) + [(f"{model}, centre 0 (the traced surface)", small(zero8))]
    says = "" if order == "rev" else ", the other layer order"
    panels += [(f"{model}, centre {c:+d} ({side(c)}){says}", small(m8)) for c, m8 in singles.items()]
    panels += [(f"{model}, composite of the depths ({r})", small(c)) for r, c in comps.items()]
    step, fnt = (w // k) // n, font(26)
    for j in range(n):
        im = Image.new("L", (step, len(panels) * (h // k + 34)), 255)
        dr = ImageDraw.Draw(im)
        for i, (name, p) in enumerate(panels):
            y = i * (h // k + 34)
            dr.text((6, y + 2), f"{name}; columns {col_at + j * step * k} to {col_at + (j + 1) * step * k}", fill=0, font=fnt)
            im.paste(Image.fromarray(p[:, j * step:(j + 1) * step]), (0, y + 34))
        im.save(f"{out}_part{j + 1}.jpg", quality=85)


if __name__ == "__main__":
    main()
