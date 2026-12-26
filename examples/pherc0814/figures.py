"""Tables and figures of the depth test on PHerc0814 (docs/REPORT.md, section 1), from the sweeps examples/pherc0814/run.sh made.

  figures.py <sweeps root> <published pictures dir> <known ink dir> <tables out dir> <figures out dir>

<sweeps root>        <square>/square/direct.json and <square>/sweep/<model>/pred/... for every square of squares.tsv
<published dir>      the organisers' own ink pictures of the sheet on the 9.362 um scan: reader-v3.tif, reader-v4.tif,
                     argus-v3.tif, ink9um.tif (whole-sheet pictures; the squares are cut out of them here)
<known ink dir>      <square>_ink.png and <square>_valid.png

Writes  <tables>/depth_by_offset.tsv          every square, model, offset and order: share lit, AUC against the known ink
        <tables>/published_vs_depth.tsv       AUC of the organisers' published pictures and of the sweep at 0, -12, -16
        <figures>/pherc0814_side_by_side.jpg  known ink | organisers' published Reader V3 | this tool at 0, -12, -16
        <figures>/pherc0814_<model>_by_depth.jpg   one row a square, one tile an offset (order rev)
Run as  .venv/bin/python -I examples/pherc0814/figures.py ...
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))            # run with -I: the tools folder is added by hand
from depth_table import auc, find_maps, font, load_map, load_truth    # noqa: E402

Image.MAX_IMAGE_PIXELS = None
DARK = (17, 17, 17)
PUBLISHED = ("reader-v3", "reader-v4", "argus-v3", "ink9um")
MODELS = ("reader-v3", "prize0211")


def tile_of(a, mask, T):
    """A probability map (0..1) or picture (0..255) as a T x T grey tile, black off the piece."""
    a = np.asarray(a, np.float32)
    if a.max() <= 1.0:
        a = a * 255
    return Image.fromarray(np.where(mask, np.clip(a, 0, 255), 0).astype(np.uint8)).resize((T, T), Image.LANCZOS)


def scale_bar(dr, x, y, T, side_px, pixel_um, f):
    """A 5 mm bar at the lower left of a tile of T display pixels that shows side_px pixels of pixel_um each."""
    w = int(round(5000.0 / pixel_um / side_px * T))
    dr.rectangle([x + 8, y + T - 16, x + 8 + w, y + T - 11], fill=(255, 255, 255), outline=(0, 0, 0))
    dr.text((x + 8, y + T - 40), "5 mm", fill=(255, 255, 255), font=f, stroke_width=2, stroke_fill=(0, 0, 0))


def main():
    if len(sys.argv) < 6:
        raise SystemExit(__doc__)
    root, pubdir, known, tabdir, figdir = sys.argv[1:6]
    os.makedirs(tabdir, exist_ok=True)
    os.makedirs(figdir, exist_ok=True)
    squares = [ln.split() for ln in open(os.path.join(HERE, "squares.tsv")) if ln.strip() and not ln.startswith("#")]
    pub = {}
    for name in PUBLISHED:
        f = f"{pubdir}/{name}.tif"
        if os.path.exists(f):
            a = np.asarray(Image.open(f))
            pub[name] = a[..., 0] if a.ndim == 3 else a
    rng = np.random.default_rng(2412)
    S = {}
    rows_depth, rows_pub = [], []
    for name, row0, col0 in squares:
        q = f"{root}/{name}"
        dj = json.load(open(f"{q}/square/direct.json"))
        r0, c0, n = dj["row0"], dj["col0"], dj["size_px"]
        mask = np.load(f"{q}/sweep/mask.npy") == 1
        truth, ink, bare = load_truth(f"{known}/{name}_ink.png", f"{known}/{name}_valid.png", mask, 127.0, 64.0)
        s = dict(mask=mask, truth=truth, maps={}, auc={}, pub={}, pixel_um=9.362, n=n,
                 ink_share=float(ink.sum() / max((ink | bare).sum(), 1)))
        for model in MODELS:
            maps = find_maps(f"{q}/sweep", model)
            for (c, o), f in sorted(maps.items()):
                p = load_map(f)
                a = auc(p, ink, bare, rng)
                s["maps"][(model, c, o)] = f
                s["auc"][(model, c, o)] = a
                rows_depth.append((name, model, c, o, float((p[mask] > 0.5).mean()), a))
        for pname, a in pub.items():
            p = a[r0:r0 + n, c0:c0 + n].astype(np.float32) / (257.0 if a.dtype == np.uint16 else 1.0)
            s["pub"][pname] = p
            ours0 = load_map(s["maps"][("reader-v3", 0, "rev")]) if ("reader-v3", 0, "rev") in s["maps"] else None
            cc = float(np.corrcoef(p[mask], ours0[mask])[0, 1]) if ours0 is not None else float("nan")
            rows_pub.append((name, "organisers, published " + pname, float((p[mask] > 127.5).mean()), auc(p, ink, bare, rng), cc))
        for model in MODELS:
            for c in (0, -12, -16):
                if (model, c, "rev") in s["maps"]:
                    p = load_map(s["maps"][(model, c, "rev")])
                    rows_pub.append((name, f"this tool, {model}, offset {c:+d}, rev", float((p[mask] > 0.5).mean()), s["auc"][(model, c, "rev")], float("nan")))
        S[name] = s
        print(f"{name}: known ink on {100 * s['ink_share']:.0f}% of the judged pixels; " + "; ".join(
            "{} rev best {:.3f} at {:+d}".format(m, *max((a, c) for (mm, c, o), a in s['auc'].items() if mm == m and o == 'rev' and a == a)) for m in MODELS if any(mm == m for (mm, _, _) in s["auc"])))
    with open(f"{tabdir}/depth_by_offset.tsv", "w") as f:
        f.write("square\tmodel\toffset\torder\tlit\tauc\n")
        for name, model, c, o, lit, a in rows_depth:
            f.write(f"{name}\t{model}\t{c:+d}\t{o}\t{lit:.4f}\t{a:.4f}\n")
    with open(f"{tabdir}/published_vs_depth.tsv", "w") as f:
        f.write("square\tpicture\tlit\tauc_against_known_ink\tcorrelation_with_this_tool_reader-v3_offset_0_rev\n")
        for name, what, lit, a, cc in rows_pub:
            f.write(f"{name}\t{what}\t{lit:.4f}\t{a:.4f}\t{'' if cc != cc else f'{cc:.3f}'}\n")

    # figure 1: side by side
    T, gap, top, foot, left = 300, 6, 92, 26, 8
    cols = [("known ink (organisers, 2.4 um scan)", "truth", None)]
    if "reader-v3" in pub:
        cols.append(("published by the organisers (Reader V3)", "pub", "reader-v3"))
    cols += [("Reader V3 here, offset 0", "ours", 0), ("Reader V3 here, offset -12", "ours", -12), ("Reader V3 here, offset -16", "ours", -16)]
    W = left + len(cols) * (T + gap) + gap
    H = top + len(squares) * (T + foot + gap) + 8
    img = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    big, small = font(21), font(15)
    dr.text((left, 8), "PHerc0814, 9.362 um scan: the same model on the same traced sheet, at the surface and 12 to 16 voxels toward the core", fill=DARK, font=big)
    dr.text((left, 38), "One row a square of 1.08 cm of the organisers' sheet 20250926051122 (the four squares overlap). Under each tile: AUC against the known ink.", fill=DARK, font=small)
    for k, (label, _, _) in enumerate(cols):
        dr.text((left + k * (T + gap) + 3, top - 24), label, fill=DARK, font=small)
    for r, (name, _, _) in enumerate(squares):
        s = S[name]
        y = top + r * (T + foot + gap)
        for k, (_, kind, arg) in enumerate(cols):
            x = left + k * (T + gap)
            if kind == "truth":
                img.paste(tile_of(s["truth"], s["mask"], T), (x, y))
                scale_bar(dr, x, y, T, s["n"], s["pixel_um"], small)
                note = name
            elif kind == "pub":
                img.paste(tile_of(s["pub"][arg], s["mask"], T), (x, y))
                a = next(v[3] for v in rows_pub if v[0] == name and v[1].endswith("published " + arg))
                note = f"AUC {a:.2f}"
            else:
                key = ("reader-v3", arg, "rev")
                if key not in s["maps"]:
                    continue
                img.paste(tile_of(load_map(s["maps"][key]), s["mask"], T), (x, y))
                note = f"AUC {s['auc'][key]:.2f}"
            dr.text((x + 3, y + T + 4), note, fill=DARK, font=small)
    img.save(f"{figdir}/pherc0814_side_by_side.jpg", quality=90)

    # figure 2: every offset, order rev, one figure a model
    for model in MODELS:
        centres = sorted({c for (m, c, o) in next(iter(S.values()))["maps"] if m == model and o == "rev"})
        if not centres:
            continue
        T, gap, top, foot, left = 200, 5, 96, 24, 8
        W = left + (1 + len(centres)) * (T + gap) + gap
        H = top + len(squares) * (T + foot + gap) + 8
        img = Image.new("RGB", (W, H), (255, 255, 255))
        dr = ImageDraw.Draw(img)
        big, small, bold = font(21), font(15), font(17)
        dr.text((left, 8), f"PHerc0814, 9.362 um scan, sheet 20250926051122: {model} at {len(centres)} depths (layer order rev). One row a square of 1.08 cm.", fill=DARK, font=big)
        dr.text((left, 38), "Offset of the layer the model takes for the sheet from the organisers' traced surface, in voxels; negative = toward the core. Under each tile: AUC against the known ink.", fill=DARK, font=small)
        for k, c in enumerate([None] + centres):
            x = left + k * (T + gap)
            dr.text((x + 3, top - 24), "known ink" if c is None else (f"{c:+d}" + ("  (traced surface)" if c == 0 else "")), fill=DARK, font=small)
        for r, (name, _, _) in enumerate(squares):
            s = S[name]
            y = top + r * (T + foot + gap)
            img.paste(tile_of(s["truth"], s["mask"], T), (left, y))
            for k, c in enumerate(centres):
                x = left + (k + 1) * (T + gap)
                key = (model, c, "rev")
                if key not in s["maps"]:
                    continue
                img.paste(tile_of(load_map(s["maps"][key]), s["mask"], T), (x, y))
                a = s["auc"][key]
                dr.text((x + 3, y + T + 3), f"AUC {a:.2f}", fill=DARK, font=bold if a >= 0.75 else small)
        img.save(f"{figdir}/pherc0814_{model}_by_depth.jpg", quality=88)
    print(f"wrote {tabdir}/depth_by_offset.tsv, {tabdir}/published_vs_depth.tsv and the figures in {figdir}")


if __name__ == "__main__":
    main()
