"""PHerc0841, the squares of sharp_check.sh in one picture (docs/REPORT.md, section 6): all of them, none left out.

  sharp_figure.py <out/pherc0841> <out/pherc0841_sharp> <results/pherc0841_sharp> <picture>

A row is a square of 1,157 pixels (10.8 mm).  Two pairs: the 9.366 um scan read at the trace, beside what the sharper scan
(2.403 um) shows in the layer the trace runs in; and the 9.366 um scan read at depth, beside what the sharper scan shows in
the next layer.  Under each reading: how it correlates with the sharper scan's map of either layer (from sharp_confirm.py).
Run as  .venv/bin/python -I examples/pherc0841/sharp_figure.py ...
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "pherc0814"), os.path.join(HERE, "..", "..", "tools")]
from common import UM, maps                                     # noqa: E402
from depth_table import font, scaled                            # noqa: E402
from figure import drawn                                        # noqa: E402
from front_page import ACCENT, DARK, SOFT, WHITE, bar, bold     # noqa: E402

T, NEAR, PAIR, TOP, HEAD, FOOT = 420, 14, 64, 118, 52, 62
WHY = {"most": "largest gain of lit area with depth", "next": "second largest gain", "random": "drawn at random"}


def main():
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    out, sharp, results, picture = (v.rstrip("/") for v in sys.argv[1:])
    rows = []
    for line in open(f"{HERE}/sharp_places.txt"):
        if line.startswith("#") or not line.strip():
            continue
        sheet, r, c, z, why = line.split(None, 4)
        name = f"{sheet}_r{r}_c{c}"
        if os.path.isfile(f"{results}/{name}.json"):
            rows.append((name, sheet, int(r), int(c), int(z), WHY["random" if "random" in why else "next" if "next" in why else "most"]))
    if not rows:
        raise SystemExit("sharp_figure.py: no square has been read on the sharper scan yet")
    xs = [0, T + NEAR, 2 * T + NEAR + PAIR, 3 * T + 2 * NEAR + PAIR]
    high = HEAD + T + FOOT
    img = Image.new("RGB", (xs[-1] + T, TOP + len(rows) * high + 40), WHITE)
    dr = ImageDraw.Draw(img)
    depths = sorted({z for *_, z, _ in rows})
    mm = f"{-depths[0] * UM / 1000:.2f} mm to the side"
    for x0, head, sub in ((xs[0], "Read at the trace", "9 µm scan"), (xs[1], "The traced layer", "sharper scan, 2.4 µm"),
                          (xs[2], f"Read {mm}", f"9 µm scan, depth {depths[0]:+d}"), (xs[3], "The next layer", "sharper scan, 2.4 µm")):
        dr.text((x0, 8), head, fill=DARK, font=bold(32))
        dr.text((x0, 52), sub, fill=SOFT, font=font(26))
    for i, (name, sheet, r, c, z, why) in enumerate(rows):
        y0 = TOP + i * high
        res = json.load(open(f"{results}/{name}.json"))
        q = f"{out}/{sheet}/sq/r{r}_c{c}"
        there = np.load(f"{q}/square/mask.npy") > 0
        m, n = maps(q, "rev"), there.shape[0]
        layer = {w: scaled(np.load(f"{sharp}/{name}/h/{name}__{w}/prob_rev_s0.npy").astype(np.float32) / 255.0, n) for w in ("own", "next")}
        dr.text((0, y0 + HEAD - 26), f"Square {i + 1}: sheet {sheet}, row {r}, column {c}, {why}", fill=DARK, font=font(25), anchor="lm")
        for x0, a in zip(xs, (m[0] / 255.0, layer["own"], m[z] / 255.0, layer["next"])):
            img.paste(drawn(a, there, there, (T, T)), (x0, y0 + HEAD))
        for x0, d in ((xs[0], 0), (xs[2], z)):
            own, nxt = (res["corr"][w][str(d)] for w in ("own", "next"))
            for k, (label, v, more) in enumerate((("traced layer", own, own > nxt), ("next layer", nxt, nxt > own))):
                at = (x0 + k * (T // 2 + 10), y0 + HEAD + T + 24)
                dr.text(at, f"{v:+.2f}", fill=DARK if more else SOFT, font=bold(26) if more else font(26), anchor="lm")
                dr.text((at[0] + 74, at[1] + 1), label, fill=DARK if more else SOFT, font=font(23), anchor="lm")
    y = TOP + len(rows) * high + 18
    bar(dr, xs[1], y, T / (1157 * UM / 1000), font(24))
    dr.text((img.width, y), "numbers: correlation with the sharper scan's picture of each layer", fill=SOFT, font=font(24), anchor="rm")
    small = img.quantize(255, Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    small.putpalette(small.getpalette()[:765] + list(ACCENT))               # the bar's colour as it is, not the nearest of 255
    ImageDraw.Draw(small).rectangle([xs[2], TOP - 12, xs[2] + T - 1, TOP - 7], fill=255)
    small.save(picture, optimize=True)
    print(f"{len(rows)} squares, {picture}: {img.width} x {img.height}")


if __name__ == "__main__":
    main()
