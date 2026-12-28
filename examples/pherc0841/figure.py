"""PHerc0841, the pictures of docs/REPORT.md, section 6.

  figure.py <data/pherc0841> <out/pherc0841> <results/pherc0841> <figures dir>

pherc0841_layers.png   the whole of sheet 20260220213127: what the model shows along this one trace at three depths, and
                       under each the known ink of the sheet that lies there.  Nothing in it is chosen: the two depths are the
                       ones nearest to the median distance of the other two sheets, over the places where these lie 10 to 18
                       and 18 to 30 voxels away (the two ranges of neighbours.py)
pherc0841_square.png   one square centimetre of it: the published picture | the same trace read at -12 | the known ink of
                       the sheet that lies there.  The square is chosen by geometry alone (rule of December 27, 17:43, before
                       any window was looked for): of all squares of 1,157 pixels with their corner on a lattice of 64, the
                       one with the largest share of pixels where sheet 20260220214732 lies 10 to 18 voxels away.
pherc0841_own.png      the published picture | this tool at the depth chosen for the sheet | the sheet's own known ink, on the
                       square with the median gain (rule of December 27, 16:46) among all squares that the verdicts of
                       own_layer.py rest on: the right halves of the three sheets.  Reads the tables own_layer.py wrote
Scores (AUC) are over the pixels where the other sheet lies at that distance.  Papyrus is drawn darker there than elsewhere.
Run as  .venv/bin/python -I examples/pherc0841/figure.py ...
"""
import csv
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "pherc0814"), os.path.join(HERE, "..", "..", "tools")]
from common import BARE, INK, UM, auc, cm2, known, maps, published    # noqa: E402
from neighbours import laid, sweep_of                            # noqa: E402
from depth_table import font                                     # noqa: E402
from front_page import ACCENT, DARK, FROM, GROUND, SOFT, TO, WHITE, bold, bar, resized  # noqa: E402
from front_page import INK as INK_COLOR                          # noqa: E402

ME, MINUS, PLUS = "20260220213127", "20260220214732", "20260221022814"
N, LATTICE = 1157, 64


def drawn(a, full, there, size):
    """A map (0..1) as dark ink on papyrus wherever <there>, on white elsewhere; the papyrus is paler where not <full>."""
    t = np.clip((resized(a, size) - FROM) / (TO - FROM), 0, 1)[..., None]
    f, h = (np.clip(resized(m, size), 0, 1)[..., None] for m in (full, there))
    ground = 255.0 + (GROUND - 255.0) * np.maximum(np.minimum(f, h), 0.3 * h)
    return Image.fromarray(np.clip((ground + (INK_COLOR - ground) * t * h).round(), 0, 255).astype(np.uint8))


def lies(data, out, other, shape, lo, hi):
    """Another sheet on this one's grid: its known ink, where it lies lo to hi voxels away, its distance, where it is known."""
    d, ink, _, ok, _ = laid(data, out, ME, other, shape, 1)
    return ink, ok & (np.abs(d) >= lo) & (np.abs(d) < hi), d, ok


def triple(columns, zone, there, picture):
    """Three pictures of one square: the two readings with their scores, and the ink to be found."""
    T, gap, top, foot = 544, 24, 112, 76
    n = zone.shape[1]
    img = Image.new("RGB", (3 * T + 2 * gap, top + T + foot), WHITE)
    dr = ImageDraw.Draw(img)
    for i, (m, head, sub, score, note) in enumerate(columns):
        x0 = i * (T + gap)
        img.paste(drawn(m / 255.0, zone, there, (T, T)), (x0, top))
        dr.text((x0, 18), head, fill=DARK, font=bold(38))
        dr.text((x0, 66), sub, fill=SOFT, font=font(29))
        if i == 1:
            dr.rectangle([x0, top - 7, x0 + T - 1, top - 2], fill=ACCENT)
        if score is not None:
            f = bold(38)
            dr.text((x0, top + T + 38), f"score {score:.2f}", fill=DARK, font=f, anchor="lm")
            dr.text((x0 + dr.textlength(f"score {score:.2f}", font=f) + 14, top + T + 40), note, fill=SOFT, font=font(27), anchor="lm")
        else:
            bar(dr, x0, top + T + 40, T / (n * UM / 1000), font(27))
            dr.text((x0 + T, top + T + 40), note, fill=SOFT, font=font(27), anchor="rm")
    img.quantize(256, Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(picture, optimize=True)


def median_square(data, out, results, picture):
    """The square with the median gain among those the verdicts rest on (the lower of the two middle ones, if it is even)."""
    read = lambda name: list(csv.DictReader(open(f"{results}/{name}"), delimiter="\t"))                        # noqa: E731
    depth = {x["sheet"]: int(x["chosen_depth"]) for x in read("own_layer_verdict.tsv") if x["surface"].startswith("smoothed")}
    use = [x for x in read("own_layer.tsv") if x["surface"].startswith("smoothed") and x["counts"] == "yes" and x["half"] == "right"]
    gain = lambda x: float(x[f"rev_{depth[x['sheet']]:+d}"]) - float(x["published_reader-v3"])                    # noqa: E731
    use.sort(key=gain)
    x = use[(len(use) - 1) // 2]
    sheet, r, c, z = x["sheet"], int(x["row"]), int(x["column"]), depth[x["sheet"]]
    q = f"{out}/{sheet}/sq/r{r}_c{c}"
    m = np.load(f"{q}/square/mask.npy") > 0
    w = np.s_[r:r + m.shape[0], c:c + m.shape[1]]
    k, there = (v[w] for v in known(data, sheet))
    before, after = (float(x[n]) for n in ("published_reader-v3", f"rev_{z:+d}"))
    print(f"median gain {gain(x):+.3f} of {len(use)} squares ({gain(use[0]):+.2f} to {gain(use[-1]):+.2f}): {sheet}, row {r}, column {c}, depth {z}")
    triple(((published(data, sheet, "reader-v3")[w], "The published picture", "read at the trace", before, "(0.50 is guessing)"),
            (maps(q, "rev")[z], "This tool", "same model, best depth: " + (f"{z:+d} voxels" if z else "the trace itself"), after, "(1.00 is perfect)"),
            (k, "The ink to be found", "of this sheet, sharper scan", None, "")), m & there, m, picture)


def square(data, out, pub, sweep, minus, picture):
    k, zone, d, _ = minus
    s = np.pad(zone.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    share = {(y, x): (s[y + N, x + N] - s[y, x + N] - s[y + N, x] + s[y, x]) / N ** 2
             for y in range(0, zone.shape[0] - N + 1, LATTICE) for x in range(0, zone.shape[1] - N + 1, LATTICE)}
    (y, x), best = max(share.items(), key=lambda v: v[1])
    w = np.s_[y:y + N, x:x + N]
    zone, k, deep, everywhere = zone[w], k[w], sweep[-12][w], np.ones((N, N), bool)
    ink, bare = zone & (k > INK), zone & (k < BARE)
    before, after = auc(pub[w], ink, bare), auc(deep, ink, bare)
    print(f"square at row {y}, column {x}: {MINUS} lies 10 to 18 voxels away on {best:.0%} of it ({np.median(d[w][zone]):+.1f} at the median), known ink there {ink.sum() / zone.sum():.1%}")
    print(f"  published picture {before:.2f}, the same trace at -12 {after:.2f}, at 0 {auc(sweep[0][w], ink, bare):.2f}")
    triple(((pub[w], "The published picture", "read at the trace", before, "(0.50 is guessing)"),
            (deep, "This tool", f"same model, {12 * UM / 1000:.2f} mm to the side", after, "(1.00 is perfect)"),
            (k, "The ink to be found", "of the sheet that lies there", None, "pale: not scored")), zone, everywhere, picture)


def stacked(columns, w, sheet, um, note, picture):
    """Readings of one trace, in the window w of its flat picture, and under each the known ink of the sheet that lies there.
    A column: head, second line, the reading, the known ink, where it counts, where it is known, the score with a remark, whose
    ink it is, and whether the reading is this tool's."""
    T, gap, top, mid, foot = 544, 24, 112, 124, 64
    n = len(columns)
    h = int(round(T * (w[0].stop - w[0].start) / (w[1].stop - w[1].start)))
    img = Image.new("RGB", (n * (T + gap) - gap, top + 2 * h + mid + foot), WHITE)
    dr = ImageDraw.Draw(img)
    for i, (head, sub, m, k, zone, there, score, remark, whose, ours) in enumerate(columns):
        x0, y1 = i * (T + gap), top + h + mid
        img.paste(drawn(m[w] / 255.0, sheet[w], sheet[w], (T, h)), (x0, top))
        img.paste(drawn(k[w] / 255.0, zone[w], there[w], (T, h)), (x0, y1))
        dr.text((x0, 18), head, fill=DARK, font=bold(34))
        dr.text((x0, 66), sub, fill=SOFT, font=font(27))
        if ours:
            dr.rectangle([x0, top - 7, x0 + T - 1, top - 2], fill=ACCENT)
        dr.text((x0, top + h + 30), f"score {score:.2f}", fill=DARK, font=bold(34), anchor="lm")
        dr.text((x0 + dr.textlength(f"score {score:.2f}", font=bold(34)) + 14, top + h + 32), remark, fill=SOFT, font=font(27), anchor="lm")
        dr.text((x0, y1 - 26), whose, fill=DARK, font=font(27), anchor="lm")
    bar(dr, 0, top + 2 * h + mid + 34, T / ((w[1].stop - w[1].start) * um / 1000), font(27), mm=10)
    dr.text((n * (T + gap) - gap, top + 2 * h + mid + 34), note, fill=SOFT, font=font(27), anchor="rm")
    img.quantize(256, Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(picture, optimize=True)


def layers(data, pub, sweep, sheet, minus, plus, at, picture):
    own, own_there = known(data, ME)
    rows, cols = np.flatnonzero(sheet.any(1)), np.flatnonzero(sheet.any(0))
    columns = []
    for head, sub, m, k, zone, there, name in (
            (f"{-at[0] * UM / 1000:.2f} mm to one side", f"this tool, depth {at[0]:+d}", sweep[at[0]], minus[0], minus[1] & sheet, minus[3], MINUS),
            ("At the trace", "the published picture", pub, own, own_there & sheet, own_there, ME),
            (f"{at[1] * UM / 1000:.2f} mm to the other side", f"this tool, depth {at[1]:+d}", sweep[at[1]], plus[0], plus[1] & sheet, plus[3], PLUS)):
        ink, bare = zone & (k > INK), zone & (k < BARE)
        score, before = auc(m, ink, bare), auc(pub, ink, bare)
        print(f"{head}: {name} known on {cm2(zone.sum()):.1f} cm2; score of the picture above {score:.2f}, of the published picture {before:.2f}")
        columns.append((head, sub, m, k, zone, there & sheet, score, f"({before:.2f} in the published picture)" if name != ME else "", "Known ink of the sheet that lies there" if name != ME else "Known ink of the traced sheet", name != ME))
    stacked(columns, np.s_[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1], sheet, UM, "pale papyrus: the sheet lies nearer or farther, not scored; white: not traced", picture)


def main():
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    data, out, results, figures = (v.rstrip("/") for v in sys.argv[1:])
    os.makedirs(figures, exist_ok=True)
    median_square(data, out, results, f"{figures}/pherc0841_own.png")
    pub = published(data, ME, "reader-v3")
    minus, plus = lies(data, out, MINUS, pub.shape, 10, 18), lies(data, out, PLUS, pub.shape, 18, 30)
    at = [4 * int(round(float(np.median(d[zone])) / 4)) for _, zone, d, _ in (minus, plus)]
    sweep, sheet = sweep_of(out, ME, "rev", pub.shape, 1, {-12, 0, *at})
    square(data, out, pub, sweep, minus, f"{figures}/pherc0841_square.png")
    if set(at) <= set(sweep):
        layers(data, pub, sweep, sheet, minus, plus, at, f"{figures}/pherc0841_layers.png")
    else:
        print(f"depth {at[1]:+d} has not been read yet: no picture of the three layers")


if __name__ == "__main__":
    main()
