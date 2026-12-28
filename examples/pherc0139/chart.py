"""PHerc0139, the chart of docs/REPORT.md, section 7: the score by depth along each of the two traces, against the known ink of the
traced turn and of the turns on both sides of it.  Every layer shows at its own depth.

  chart.py <results/pherc0139> <picture to write>

From turns_by_depth.tsv: a neighbour's ink is scored where that turn lies 10 to 18 voxels away, the trace's own in the whole window.
Run as  .venv/bin/python -I examples/pherc0139/chart.py results/pherc0139 docs/figures/pherc0139_by_depth.png
"""
import csv
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "pherc0814"), os.path.join(HERE, "..", "..", "tools")]
from depth_table import font                                           # noqa: E402
from front_page import DARK, SOFT, WHITE, bold                         # noqa: E402

UM, K = 9.362, 2                                                       # everything is drawn twice as large and made smaller at the end
LINES = {-1: (37, 125, 224), 0: (244, 114, 48), 1: (0, 184, 148)}      # toward the core, the traced turn, outward: told apart by people who see colours differently
GRID, LOW, HIGH = (226, 226, 226), 0.4, 0.9


def panel(dr, x0, y0, w, h, trace, lines, first):
    """One trace: a line for each turn.  lines: [(side, name, {depth: score})]"""
    depths = sorted(lines[0][2])
    px = lambda z: x0 + w * (z - depths[0]) / (depths[-1] - depths[0])      # noqa: E731
    py = lambda v: y0 + h * (HIGH - v) / (HIGH - LOW)                       # noqa: E731
    dr.text((x0, y0 - 118 * K), f"Along the trace of turn {trace}", fill=DARK, font=bold(30 * K))
    for v in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        dr.line([x0, py(v), x0 + w, py(v)], fill=GRID, width=K)
        if first:
            dr.text((x0 - 14 * K, py(v)), f"{v:.1f}", fill=SOFT, font=font(24 * K), anchor="rm")
    for x in range(int(x0), int(x0 + w), 10 * K):                           # the level of guessing
        dr.line([x, py(0.5), min(x + 6 * K, x0 + w), py(0.5)], fill=SOFT, width=int(1.5 * K))
    for z in depths[::2]:
        dr.text((px(z), y0 + h + 14 * K), f"{z:+d}" if z else "0", fill=SOFT, font=font(24 * K), anchor="mt")
    dr.text((x0 + w / 2, y0 + h + 50 * K), f"depth read, in voxels from the trace ({UM / 1000:.3f} mm each)", fill=SOFT, font=font(24 * K), anchor="mt")
    for side, name, s in lines:
        dr.line([(px(z), py(s[z])) for z in depths], fill=LINES[side], width=3 * K, joint="curve")
    for side, name, s in lines:
        best = max(s, key=s.get)
        x, y, r = px(best), py(s[best]), 6 * K
        dr.ellipse([x - r - 2 * K, y - r - 2 * K, x + r + 2 * K, y + r + 2 * K], fill=WHITE)
        dr.ellipse([x - r, y - r, x + r, y + r], fill=LINES[side])
        anchor, x = {-1: ("lb", x0), 0: ("mb", px(0)), 1: ("rb", x0 + w)}[side]
        dr.text((x, y0 - 34 * K), f"turn {name}", fill=DARK, font=bold(25 * K), anchor=anchor)
        dr.text((x, y0 - 8 * K), {-1: "toward the core", 0: "traced here", 1: "outward"}[side] + f": {s[best]:.2f}", fill=SOFT, font=font(24 * K), anchor=anchor)
        w_name = dr.textlength(f"turn {name}", font=bold(25 * K))
        left = {-1: x, 0: x - w_name / 2, 1: x - w_name}[side]
        dr.line([left, y0 - 66 * K, left + w_name, y0 - 66 * K], fill=LINES[side], width=5 * K)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    rows = list(csv.DictReader(open(f"{sys.argv[1].rstrip('/')}/turns_by_depth.tsv"), delimiter="\t"))
    traces = list(dict.fromkeys(x["trace"] for x in rows))
    W, H, left, gap, top, foot = 800, 340, 76, 90, 190, 100
    img = Image.new("RGB", ((left + len(traces) * (W + gap) - gap + 30) * K, (top + H + foot) * K), WHITE)
    dr = ImageDraw.Draw(img)
    dr.text((0, 2 * K), "Score against the known ink of each turn (0.5, dashed, is guessing)", fill=SOFT, font=font(27 * K))
    for n, trace in enumerate(traces):
        lines = []
        for x in rows:
            whose = x["scored_against"].split()[-1]
            if x["trace"] == trace and whose == (x["beside"] or trace):
                lines.append((0 if whose == trace else -1 if int(whose[1:]) < int(trace[1:]) else 1, whose, {int(k): float(v) for k, v in x.items() if k[0] in "+-" and v}))
        panel(dr, (left + n * (W + gap)) * K, top * K, W * K, H * K, trace, sorted(lines), n == 0)
    os.makedirs(os.path.dirname(os.path.abspath(sys.argv[2])), exist_ok=True)
    img.resize((img.width // K, img.height // K), Image.LANCZOS).save(sys.argv[2], optimize=True)


if __name__ == "__main__":
    main()
