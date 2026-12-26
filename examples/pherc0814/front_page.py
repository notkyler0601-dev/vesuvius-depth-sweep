"""The three pictures of the README's front page, from what run.sh and sheet.sh left behind.

  front_page.py [<sweeps root> <published pictures dir> <known ink dir> <whole-sheet picture 12 voxels deeper> <figures out dir>]

Without arguments it takes these where the two scripts put them, and writes to docs/figures.
<sweeps root>        out/pherc0814, as run.sh leaves it (square sq_r2082_c28262: its maps and its layers.npy)
<published dir>      data/pherc0814/published: the organisers' ink pictures of the sheet on the 9.362 um scan (reader-v3.tif is used)
<known ink dir>      examples/pherc0814/known
<whole-sheet ...>    out/pherc0814_sheet/pherc0814_20250926051122_reader-v3_c-12.tif, as sheet.sh leaves it

Writes  opening.png      one square centimetre: the published picture | the same model 12 voxels deeper | the known ink
        depth_sweep.gif  the same square at seven depths, with a cut through the scan and the score at every depth
        window.jpg       1.9 x 2.6 cm of the sheet: the published picture | 12 voxels deeper

The ink maps are drawn like ink on papyrus: the darker, the surer the model is.  Every map of a picture gets the same
tones; white = no data, or, for the known ink, not known there.  The scores in the pictures are computed here, by the
function that made results/pherc0814/depth_by_offset.tsv, and compared with that table.
The square is the clearest of the four, and the cut (one place of 2 mm in it) was picked by eye for showing the two layers apart.
Run as  .venv/bin/python -I examples/pherc0814/front_page.py ...
"""
import csv
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))            # run with -I: the tools folder is added by hand
from depth_table import auc, font, load_map, load_truth                # noqa: E402

Image.MAX_IMAGE_PIXELS = None
NAME, ROW, COL, N = "sq_r2082_c28262", 2082, 28262, 1157
UM = 9.362                                                             # micrometres in a voxel, and in a pixel of the flat picture
GROUND, INK = np.array([238, 224, 194.0]), np.array([38, 24, 14.0])    # papyrus and ink
FROM, TO = 0.22, 0.85                                                  # the probabilities drawn as bare papyrus and as full ink
DARK, SOFT, FAINT, ACCENT, WHITE = (28, 25, 23), (87, 83, 78), (214, 208, 200), (217, 72, 15), (255, 255, 255)
CUT_ROW, CUT_COL = 204, 749                                            # the middle of the cut, in pixels of the square
WINDOW = (1500, 3500, 28000, 30800)                                    # rows and columns of window.jpg


def bold(size):
    for p in ("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return font(size)


def resized(a, size):
    return np.asarray(Image.fromarray(np.asarray(a, np.float32)).resize(size, Image.LANCZOS))


def papyrus(a, seen, size):
    """A map (0..1) as dark ink on papyrus, white where <seen> is False.  size = (width, height)."""
    t = np.clip((resized(np.where(seen, a, FROM), size) - FROM) / (TO - FROM), 0, 1)[..., None]
    there = np.clip(resized(seen, size), 0, 1)[..., None]
    rgb = (GROUND + (INK - GROUND) * t) * there + 255.0 * (1 - there)
    return Image.fromarray(np.clip(rgb.round(), 0, 255).astype(np.uint8))


def bar(dr, x, y, px_per_mm, f, mm=5):
    """A scale bar with its length written beside it; x, y = its left end."""
    w = int(round(mm * px_per_mm))
    dr.rectangle([x, y - 2, x + w, y + 2], fill=DARK)
    dr.rectangle([x, y - 8, x + 3, y + 8], fill=DARK)
    dr.rectangle([x + w - 3, y - 8, x + w, y + 8], fill=DARK)
    dr.text((x + w + 14, y), f"{mm} mm", fill=DARK, font=f, anchor="lm")


def published_crop(d, r0, r1, c0, c1):
    a = np.asarray(Image.open(f"{d}/reader-v3.tif"))
    a = a[..., 0] if a.ndim == 3 else a
    return a[r0:r1, c0:c1].astype(np.float32) / (65535.0 if a.dtype == np.uint16 else 255.0)


def opening(pub, deep, known, seen, scores, out):
    T, gap, edge, top, foot = 544, 24, 0, 112, 76
    img = Image.new("RGB", (3 * T + 2 * gap + 2 * edge, top + T + foot), WHITE)
    dr = ImageDraw.Draw(img)
    everywhere = np.ones_like(seen)
    panels = ((pub, everywhere, "The usual picture", "read at the trace", f"score {scores[0]:.2f}", "(0.50 is guessing)"),
              (deep, everywhere, "This tool", "same model, 0.11 mm deeper", f"score {scores[1]:.2f}", "(1.00 is perfect)"),
              (known, seen, "The ink to be found", "known from a sharper scan", None, None))
    for k, (a, ok, head, sub, score, note) in enumerate(panels):
        x = edge + k * (T + gap)
        img.paste(papyrus(a, ok, (T, T)), (x, top))
        dr.text((x, 18), head, fill=DARK, font=bold(38))
        dr.text((x, 66), sub, fill=SOFT, font=font(29))
        if k == 1:
            dr.rectangle([x, top - 7, x + T - 1, top - 2], fill=ACCENT)
        if score:
            f = bold(38)
            dr.text((x, top + T + 38), score, fill=DARK, font=f, anchor="lm")
            dr.text((x + dr.textlength(score, font=f) + 14, top + T + 40), note, fill=SOFT, font=font(27), anchor="lm")
        else:
            bar(dr, x, top + T + 40, T / (N * UM / 1000), font(27))
            dr.text((x + T, top + T + 40), "white: unknown", fill=SOFT, font=font(27), anchor="rm")
    img.quantize(256, Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(out, optimize=True)


def moving(maps, scores, layers, out):
    """maps, scores: {depth: map 0..1}, {depth: AUC}; layers: the stack the maps were read from (layer half + d lies d voxels outward)."""
    Z = 2                                                              # drawn twice as large, then scaled down: smooth lines
    W, H, T = 928, 562, 448
    X, CH, up, px = 480, 240, 8.5, 6                                   # the cut: left edge, height; from +8.5 to -31.5 voxels, 6 px a voxel
    depths = sorted(maps, reverse=True)
    half = layers.shape[0] // 2
    w = T // 2 // 2                                                    # 2 px a voxel along the sheet, 6 px a voxel across it
    a = np.asarray(layers[:, CUT_ROW - 4:CUT_ROW + 5, CUT_COL - w:CUT_COL + w], np.float32).mean(1)
    a = a[half - 31:half + 9][::-1]                                    # outward is up, toward the core is down
    lo, hi = np.percentile(a, (1, 99.7))
    cut = Image.fromarray((np.clip((a - lo) / (hi - lo), 0, 1) * 235 + 10).astype(np.uint8)).resize((T * Z, CH * Z), Image.BICUBIC).convert("RGB")
    inks = {d: papyrus(m, np.ones(m.shape, bool), (T * Z, T * Z)) for d, m in maps.items()}
    PY, PH = 414, 104                                                  # the chart: its top and height; score 0.5 at the bottom, 1 at the top
    cx = lambda d: X + 14 + (T - 28) * (d / depths[-1])                # noqa: E731
    cy = lambda s: PY + PH * (1.0 - s) / 0.5                           # noqa: E731
    F = lambda f, s: f(s * Z)                                          # noqa: E731

    def tag(dr, x, y, text, anchor):
        f = F(font, 18)
        l, t, r, b = dr.textbbox((x * Z, y * Z), text, font=f, anchor=anchor)
        dr.rounded_rectangle([l - 7 * Z, t - 4 * Z, r + 7 * Z, b + 4 * Z], 6 * Z, fill=WHITE)
        dr.text((x * Z, y * Z), text, fill=DARK, font=f, anchor=anchor)

    def frame(d0, d1, t):
        d = d0 + (d1 - d0) * t
        img = Image.new("RGB", (W * Z, H * Z), WHITE)
        img.paste(Image.blend(inks[d0], inks[d1], t), (0, 92 * Z))
        img.paste(cut, (X * Z, 92 * Z))
        y = 92 + (up - d) * px
        band = Image.new("L", img.size, 0)                             # the 17 layers the model gets at this depth
        ImageDraw.Draw(band).rectangle([X * Z, max(92, y - 8.5 * px) * Z, (X + T) * Z - 1, min(92 + CH, y + 8.5 * px) * Z - 1], fill=70)
        img.paste(Image.new("RGB", img.size, ACCENT), (0, 0), band)
        dr = ImageDraw.Draw(img)
        dr.text((0, 14 * Z), "The ink picture", fill=DARK, font=F(bold, 25))
        dr.text((0, 50 * Z), "what the model sees at this depth", fill=SOFT, font=F(font, 20))
        dr.text((X * Z, 14 * Z), "Where the model looks", fill=DARK, font=F(bold, 25))
        dr.text((X * Z, 50 * Z), "papyrus layers seen from the side (height x 3)", fill=SOFT, font=F(font, 20))
        y0 = 92 + up * px
        for x in range(X, X + T, 16):
            dr.line([x * Z, y0 * Z, (x + 8) * Z, y0 * Z], fill=WHITE, width=2 * Z)
        dr.rectangle([X * Z, (y - 2) * Z, (X + T) * Z - 1, (y + 2) * Z - 1], fill=ACCENT)
        if y - y0 > 30:
            tag(dr, X + 14, y0 - 3, "the trace", "lb")
        tag(dr, X + T - 14, y - 8 if y - y0 < 150 else y - 10, "at the trace" if abs(d) < 0.5 else f"{-d * UM / 1000:.2f} mm deeper", "rb")
        near = d0 if t < 0.5 else d1
        dr.text((X * Z, (PY - 58) * Z), "Match with the known ink", fill=DARK, font=F(bold, 25))
        dr.text(((X + T) * Z, (PY - 60) * Z), f"{scores[near]:.2f}", fill=DARK, font=F(bold, 30), anchor="ra")
        for s, label in ((1.0, "1 = perfect"), (0.5, "0.5 = guessing")):
            dr.line([X * Z, cy(s) * Z, (X + T) * Z, cy(s) * Z], fill=FAINT, width=Z)
            dr.text(((X + T) * Z, (cy(s) + (4 if s > 0.9 else -4)) * Z), label, fill=SOFT, font=F(font, 16), anchor="rt" if s > 0.9 else "rb")
        pts = [(cx(q) * Z, cy(scores[q]) * Z) for q in depths]
        dr.line(pts, fill=SOFT, width=2 * Z, joint="curve")
        for qx, qy in pts:
            dr.ellipse([qx - 4 * Z, qy - 4 * Z, qx + 4 * Z, qy + 4 * Z], fill=SOFT, outline=WHITE, width=Z)
        mx, my = cx(d) * Z, cy(scores[d0] + (scores[d1] - scores[d0]) * t) * Z
        dr.ellipse([mx - 9 * Z, my - 9 * Z, mx + 9 * Z, my + 9 * Z], fill=ACCENT, outline=WHITE, width=2 * Z)
        for q, label, anchor in ((0, "at the trace", "lt"), (-12, "0.11 mm deeper", "mt"), (depths[-1], f"{-depths[-1] * UM / 1000:.2f} mm", "rt")):
            dr.text(((X if q == 0 else X + T if q == depths[-1] else cx(q)) * Z, (PY + PH + 8) * Z), label, fill=SOFT, font=F(font, 17), anchor=anchor)
        return img.resize((W, H), Image.LANCZOS)

    hold = {0: 1700, -12: 1900, -16: 1300, depths[-1]: 1500}
    frames, times = [], []
    for k, d in enumerate(depths):
        frames.append(frame(d, d, 0.0))
        times.append(hold.get(d, 700))
        if k + 1 < len(depths):
            for t in (0.25, 0.5, 0.75):
                frames.append(frame(d, depths[k + 1], t))
                times.append(70)
    # the colours a GIF may have (256), chosen by hand: papyrus to ink, greys, greys under the band, and the edges of text and line
    mix = lambda a, b, n: [np.asarray(a) + (np.asarray(b, float) - np.asarray(a)) * k / (n - 1) for k in range(n)]    # noqa: E731
    grey = mix((0, 0, 0), (255, 255, 255), 64)
    colours = (mix(GROUND, INK, 72) + grey + [g + (np.asarray(ACCENT) - g) * 70 / 255 for g in grey[2:62]] + mix(WHITE, DARK, 16)
               + mix(WHITE, SOFT, 12) + mix(WHITE, ACCENT, 10) + mix(DARK, ACCENT, 6) + [np.asarray(FAINT)])
    colours = np.round(colours[:256]).astype(np.uint8)
    nearest = cKDTree(colours.astype(float))

    def indexed(f):                                                    # every pixel gets the nearest of these colours
        seen, back = np.unique(np.asarray(f).reshape(-1, 3), axis=0, return_inverse=True)
        img = Image.fromarray(nearest.query(seen.astype(float))[1].astype(np.uint8)[back].reshape(H, W))
        img.putpalette(colours.tobytes())
        return img
    frames = [indexed(f) for f in frames]
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=times, loop=0, optimize=True, disposal=1)


def window(pub, deep, out):
    r0, r1, c0, c1 = WINDOW
    T, gap, edge, top, foot = 828, 24, 0, 112, 60
    th = round(T * (r1 - r0) / (c1 - c0))
    img = Image.new("RGB", (2 * T + gap + 2 * edge, top + th + foot), WHITE)
    dr = ImageDraw.Draw(img)
    there = deep > 0                                                   # 0 = no traced surface there
    for k, (a, head, sub) in enumerate(((pub, "The usual picture", "read at the trace"), (deep, "This tool", "same model, 0.11 mm deeper"))):
        x = edge + k * (T + gap)
        img.paste(papyrus(a, there, (T, th)), (x, top))
        dr.text((x, 18), head, fill=DARK, font=bold(38))
        dr.text((x, 66), sub, fill=SOFT, font=font(29))
        if k == 1:
            dr.rectangle([x, top - 7, x + T - 1, top - 2], fill=ACCENT)
    bar(dr, edge, top + th + 32, T / ((c1 - c0) * UM / 1000), font(27))
    img.save(out, quality=90, subsampling=0, optimize=True)


def main():
    top = os.path.join(HERE, "..", "..")
    args = sys.argv[1:] or [os.path.join(top, p) for p in ("out/pherc0814", "data/pherc0814/published", "examples/pherc0814/known",
                            "out/pherc0814_sheet/pherc0814_20250926051122_reader-v3_c-12.tif", "docs/figures")]
    if len(args) != 5:
        raise SystemExit(__doc__)
    root, pubdir, known, sheet, figdir = args
    os.makedirs(figdir, exist_ok=True)
    sweep = f"{root}/{NAME}/sweep"
    mask = np.load(f"{sweep}/mask.npy") == 1
    truth, ink, bare = load_truth(f"{known}/{NAME}_ink.png", f"{known}/{NAME}_valid.png", mask, 127.0, 64.0)
    valid = np.asarray(Image.open(f"{known}/{NAME}_valid.png").convert("L").resize((N, N))) > 0
    maps = {d: load_map(f"{sweep}/reader-v3/pred/reader-v3_c{d:+d}_rev.png") for d in range(0, -25, -4)}
    scores = {d: auc(m, ink, bare) for d, m in maps.items()}
    with open(os.path.join(HERE, "..", "..", "results", "pherc0814", "depth_by_offset.tsv")) as f:
        table = {int(r["offset"]): float(r["auc"]) for r in csv.DictReader(f, delimiter="\t")
                 if (r["square"], r["model"], r["order"]) == (NAME, "reader-v3", "rev")}
    for d, s in scores.items():
        print(f"{d:+4d} voxels: score {s:.4f}, in the table {table[d]:.4f}" + ("" if abs(s - table[d]) < 0.005 else "   DIFFERENT"))
    pub = published_crop(pubdir, ROW, ROW + N, COL, COL + N)
    p0 = auc(pub, ink, bare)
    print(f"the published picture: score {p0:.4f}")
    opening(pub, maps[-12], truth / 255.0, valid & mask, (p0, scores[-12]), f"{figdir}/opening.png")
    moving(maps, scores, np.load(f"{sweep}/layers.npy", mmap_mode="r"), f"{figdir}/depth_sweep.gif")
    r0, r1, c0, c1 = WINDOW
    deep = np.asarray(Image.open(sheet))[r0:r1, c0:c1].astype(np.float32) / 255.0
    window(published_crop(pubdir, r0, r1, c0, c1), deep, f"{figdir}/window.jpg")
    for f in ("opening.png", "depth_sweep.gif", "window.jpg"):
        print(f"wrote {figdir}/{f}: {Image.open(f'{figdir}/{f}').size[0]} x {Image.open(f'{figdir}/{f}').size[1]}, {os.path.getsize(f'{figdir}/{f}') / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
