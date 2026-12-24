"""A whole traced sheet from its squares, read at several depths, on the grid of the published flat picture: one picture
per depth, and composites of the depths.

  sheet_compose.py <run dir> <out prefix> shape=<rows>,<cols> [model=reader-v3] [order=rev] [centres=-16,-12,-8,-4,0]
                   [rules=region,pixmax] [box=1025] [size=1157] [published=<the organisers' picture of the sheet, tif>]
                   [known=<squares.tsv> known_dir=<folder with <name>_ink.png and <name>_valid.png>] [strips=4] [down=6]
                   [write=-12] [deep=-12]

<run dir>/r<row0>_c<col0>/ holds, for every square cut with tools/tifxyz_direct.py at that corner, square/mask.npy and
sweep/<model>/pred/<model>_c<centre>_<fwd|rev>.png as tools/depth_sweep.sh writes them.  Pixel (r, c) of a square is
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
                                  the block that is lit ("lit"; "lit_other_order" for the other layer order)
        <out>_part<k>.jpg         strips at 1/<down> scale: published picture, centre 0, every composite
It also counts the blocks with data on 90% or more by where the model lights them (10% or more of the block): at the
surface (centre 0), at the centres of deep= (the larger of them, if several), at both or at neither; and it makes the
same count in the other layer order, in which a written face does not show: a control for how much of the count is
the model's false response.
With known= it prints the AUC of every picture against the known ink on each named square (name, row0, col0).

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


def region_pick(stack, ok, centres, box, k=8):
    """Index into <centres> for every pixel: the centre with the largest share of lit pixels in the box round it."""
    H, W = ok.shape
    Hp, Wp = -(-H // k) * k, -(-W // k) * k
    small = lambda x: np.pad(x.astype(np.float32), ((0, Hp - H), (0, Wp - W))).reshape(Hp // k, k, Wp // k, k).mean(axis=(1, 3))  # noqa: E731
    b = max(3, int(round(box / k)) | 1)
    valid = np.maximum(uniform_filter(small(ok), b, mode="constant"), 1e-6)
    first = sorted(range(len(centres)), key=lambda i: abs(centres[i]))          # ties go to the centre nearest the surface
    share = np.stack([uniform_filter(small((stack[i] > 127) & ok), b, mode="constant") / valid for i in first])
    pick = np.asarray(first, np.uint8)[share.argmax(axis=0)]
    return np.repeat(np.repeat(pick, k, axis=0), k, axis=1)[:H, :W]


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    o = dict(model="reader-v3", order="rev", centres="-16,-12,-8,-4,0", size="1157", published="", strips="4", down="6", shape="",
             rules="region,pixmax", box="1025", known="", known_dir="", write="-12", deep="-12")
    o.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 2 or not o["shape"]:
        raise SystemExit(__doc__)
    run, out, model, order = a[0].rstrip("/"), a[1], o["model"], o["order"]
    other = "fwd" if order == "rev" else "rev"
    centres = [int(c) for c in o["centres"].split(",")]
    S, (H, W) = int(o["size"]), [int(v) for v in o["shape"].split(",")]
    pub = None
    if o["published"]:
        pub = np.asarray(Image.open(o["published"]))
        pub = pub[..., 0] if pub.ndim == 3 else pub
        assert pub.shape == (H, W), (pub.shape, H, W)
    edge = np.minimum(np.arange(S) + 1, S - np.arange(S)).astype(np.float32)
    feather = np.minimum(np.minimum.outer(edge, edge), 133.0)
    squares = []
    for d in sorted(glob.glob(f"{run}/r*_c*")):
        m = re.search(r"/r(\d+)_c(\d+)$", d)
        f = {(c, k): f"{d}/sweep/{model}/pred/{model}_c{c:+d}_{k}.png" for c in centres for k in (order, other)}
        if m and all(os.path.exists(p) for p in f.values()):
            squares.append((int(m.group(1)), int(m.group(2)), feather * (np.load(f"{d}/square/mask.npy") > 0), f))
    wsum = np.zeros((H, W), np.float32)
    for r0, c0, w, _ in squares:
        wsum[r0:r0 + S, c0:c0 + S] += w
    ok = wsum > 0

    def laid(c, k):
        acc = np.zeros((H, W), np.float32)
        for r0, c0, w, f in squares:
            acc[r0:r0 + S, c0:c0 + S] += w * load_map(f[(c, k)])
        m8 = np.zeros((H, W), np.uint8)
        m8[ok] = np.clip(255.0 * acc[ok] / wsum[ok], 0, 255).astype(np.uint8)
        return m8

    stack = np.stack([laid(c, order) for c in centres])
    ostack = np.stack([laid(c, other) for c in centres])
    zero8 = stack[centres.index(0)]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    Image.fromarray(zero8).save(f"{out}_centre0.tif", compression="tiff_lzw")
    singles = {c: stack[centres.index(c)] for c in (int(v) for v in o["write"].split(",") if v) if c in centres}
    for c, m8 in singles.items():
        Image.fromarray(m8).save(f"{out}_c{c:+d}.tif", compression="tiff_lzw")
    lit_single = {str(c): float((m8[ok] > 127).mean()) for c, m8 in singles.items()}
    summ = dict(squares=len(squares), data_share_of_grid=float(ok.mean()), data_megapixels=float(ok.sum()) / 1e6, lit_centre0=float((zero8[ok] > 127).mean()),
                lit_published=float((pub[ok] > 127).mean()) if pub is not None else None, centres=centres, model=model, order=order, lit_single=lit_single, rules={}, known={})
    print(f"{len(squares)} squares laid down; data on {100.0 * ok.mean():.1f}% of the grid; centre 0 lit on {100.0 * (zero8[ok] > 127).mean():.1f}% of it"
          + (f", the published picture on {100.0 * (pub[ok] > 127).mean():.1f}%" if pub is not None else ""))
    kb = 128                                        # lit share of every centre in blocks, for a map of the ink's depth
    Hb, Wb = H // kb, W // kb
    blk = lambda x: x[:Hb * kb, :Wb * kb].astype(np.float32).reshape(Hb, kb, Wb, kb).mean(axis=(1, 3))  # noqa: E731
    deep = [c for c in (int(v) for v in o["deep"].split(",") if v) if c in centres]
    lit_b = np.stack([blk((stack[i] > 127) & ok) for i in range(len(centres))])
    lit_o = np.stack([blk((ostack[i] > 127) & ok) for i in range(len(centres))])
    np.savez_compressed(f"{out}_blocks.npz", block=kb, centres=np.asarray(centres), valid=blk(ok), lit=lit_b, lit_other_order=lit_o, deep=np.asarray(deep, int))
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
            pick = stack.argmax(axis=0).astype(np.uint8)
        elif rule == "region":
            pick = region_pick(stack, ok, centres, int(o["box"]))
        else:
            raise SystemExit(f"unknown rule {rule}")
        comp = np.take_along_axis(stack, pick[None], axis=0)[0]
        oth = np.take_along_axis(ostack, pick[None], axis=0)[0] if rule == "region" else ostack.max(axis=0)
        comp[~ok] = 0
        comps[rule] = comp
        Image.fromarray(comp).save(f"{out}_{rule}.tif", compression="tiff_lzw")
        Image.fromarray(np.where(ok, pick + 1, 0).astype(np.uint8)).save(f"{out}_{rule}_centre.tif", compression="tiff_lzw")
        rows = []
        for r0, c0, _, _ in squares:
            sl = (slice(r0, r0 + S), slice(c0, c0 + S))
            m = ok[sl]
            if not m.any():
                continue
            lit = comp[sl][m] > 127
            row = dict(row0=r0, col0=c0, data=100.0 * m.mean(), lit_composite=100.0 * lit.mean(), lit_centre0=100.0 * (zero8[sl][m] > 127).mean(),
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
            name, r0, c0 = ln.split()[0], int(ln.split()[1]), int(ln.split()[2])
            sl = (slice(r0, r0 + S), slice(c0, c0 + S))
            if ok[sl].mean() < 0.5:                 # that square was not read in this run
                continue
            _, ink, bare = load_truth(f"{o['known_dir']}/{name}_ink.png", f"{o['known_dir']}/{name}_valid.png", ok[sl], 127.0, 64.0)
            cells = ([("published", pub[sl])] if pub is not None else []) + [("centre 0", zero8[sl])] + [(f"centre {c:+d}", m8[sl]) for c, m8 in singles.items()]
            cells += [(r, c[sl]) for r, c in comps.items()]
            summ["known"][name] = {nm: auc(x.astype(np.float32), ink, bare) for nm, x in cells}
            print(f"  {name}: " + "  ".join(f"{nm} {v:.3f}" for nm, v in summ["known"][name].items()))
    json.dump(summ, open(f"{out}_summary.json", "w"), indent=1)
    k, n = int(o["down"]), int(o["strips"])
    h, w = H // k * k, W // k * k
    small = lambda x: x[:h, :w].reshape(h // k, k, w // k, k).mean(axis=(1, 3)).astype(np.uint8)  # noqa: E731
    panels = ([("the organisers' published picture", small(pub))] if pub is not None else []) + [(f"{model}, centre 0 (the traced surface)", small(zero8))]
    panels += [(f"{model}, centre {c:+d} ({-c} voxels toward the core)", small(m8)) for c, m8 in singles.items()]
    panels += [(f"{model}, composite of the depths ({r})", small(c)) for r, c in comps.items()]
    step, fnt = (w // k) // n, font(26)
    for j in range(n):
        im = Image.new("L", (step, len(panels) * (h // k + 34)), 255)
        dr = ImageDraw.Draw(im)
        for i, (name, p) in enumerate(panels):
            y = i * (h // k + 34)
            dr.text((6, y + 2), f"{name}; columns {j * step * k} to {(j + 1) * step * k}", fill=0, font=fnt)
            im.paste(Image.fromarray(p[:, j * step:(j + 1) * step]), (0, y + 34))
        im.save(f"{out}_part{j + 1}.jpg", quality=85)


if __name__ == "__main__":
    main()
