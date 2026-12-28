"""The tables of docs/REPORT.md, section 6, printed as Markdown from what own_layer.py and neighbours.py wrote, and
sharp_check.sh, if <results/pherc0841>_sharp is there.

  tables.py <results/pherc0841>

A square is "confirmed" by the sharper scan, by the rule of December 27, 16:46, if the deep reading correlates more with the
sharp map of the neighbouring layer than the reading at the trace does, and the reading at the trace more with that of its own.
Run as  .venv/bin/python -I examples/pherc0841/tables.py results/pherc0841
"""
import csv
import json
import os
import sys

UM2 = 2.403                                                            # a voxel of the sharper scan


def rows(path):
    return list(csv.DictReader(open(path), delimiter="\t")) if os.path.exists(path) else []


def table(head, lines):
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for x in lines:
        print("| " + " | ".join(x) + " |")
    print()


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    d = sys.argv[1].rstrip("/")
    two = lambda v: f"{float(v):.2f}"                                  # noqa: E731
    own = rows(f"{d}/own_layer_verdict.tsv")
    print("Each sheet against its own known ink (median AUC over its squares)\n")
    depths = [k[7:] for k in own[0] if k.startswith("median_") and k[7] in "+-"]
    table(["sheet", "surface", "squares", "published"] + [f"at {z}" if z != "+0" else "at 0" for z in depths] + ["all depths in one"],
          [[f"`{x['sheet']}`", x["surface"], x["squares"], two(x["published_all"])] + [two(x[f"median_{z}"]) for z in depths] + [two(x["median_all_depths"])] for x in own])
    print("The verdict, on the right half of each sheet with the depth chosen on the left half\n")
    table(["sheet", "surface", "depth chosen", "published", "at that depth", "verdict"],
          [[f"`{x['sheet']}`", x["surface"], f"{int(x['chosen_depth']):+d}" if x["chosen_depth"] != "0" else "0", two(x["published_right"]), two(x["chosen_right"]), x["verdict"]] for x in own])
    near = rows(f"{d}/neighbours.tsv")
    for pixels in ("all ink", "new ink only"):
        print(f"A sheet's trace against the known ink of the sheet beside it ({pixels})\n")
        chance = [f"{two(x['chance_low'])} to {two(x['chance_high'])}" if x.get("chance_low") else "" for x in near if x["pixels"] == pixels]
        table(["sheet read", "ink known on", "distance, voxels", "area, cm2", "published", "at the trace", "at its depth", "other order", "other side", "that sheet's own published picture", "mark"] + ["chance"] * any(chance),
              [[f"`{x['reader']}`" if x["reader"][0] == "2" else "**all pairs**", f"`{x['known']}`" if x["known"][0] == "2" else "", x["voxels"] + (f" ({float(x['median_distance']):+.0f})" if x["median_distance"] else ""),
                f"{float(x['area_cm2']):.1f}", two(x["published"]), two(x["at the trace"]), f"**{two(x['at its depth'])}**", two(x["other order"]), two(x["other side"]), two(x["ceiling"]), x["mark"]] + [c] * any(chance)
               for x, c in zip((x for x in near if x["pixels"] == pixels), chance)])
    print("One depth for a whole overlap: all places where the other sheet lies less than 30 voxels away on that side\n")
    wide = [x for x in rows(f"{d}/neighbours_by_depth.tsv") if x["voxels"].startswith("0 to") and x["scored_against"] == "the neighbour's ink"]
    side = lambda x, z: x[f"{z if '+' in x['voxels'] else -z:+d}"]       # noqa: E731
    table(["sheet read", "ink known on", "distance, voxels", "area, cm2", "published", "at its depth"] + [f"at {z} on that side" for z in (8, 12, 16, 24)],
          [[f"`{x['reader']}`", f"`{x['known']}`", x["voxels"], f"{float(x['area_cm2']):.1f}", two(x["published"]), f"**{two(x['at its depth'])}**"] + [two(side(x, z)) for z in (8, 12, 16, 24)] for x in wide])
    sharp(f"{d}_sharp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "sharp_places.txt"))


def signed(v):
    return "0.00" if abs(v) < 0.005 else f"{v:+.2f}"


def sharp(d, places):
    lines = []
    for sheet, row, column, depth, why in (x.split(None, 4) for x in open(places) if x.strip() and x[0] != "#"):
        name = f"{d}/{sheet}_r{row}_c{column}"
        if not os.path.exists(f"{name}.json"):
            continue
        j, layer = json.load(open(f"{name}.json")), json.load(open(f"{name}_layer.json"))
        own, beside = (j["corr"][k] for k in ("own", "next"))
        lit = j["blocks"]["rev"][depth]
        lines.append([f"`{sheet}`, row {row}, column {column}", why.split(",")[0], f"{(layer['own_middle'][1] - layer['next_middle'][1]) * UM2 / 1000:.2f}",
                      f"**{signed(own['0'])}**", signed(own[depth]), signed(beside["0"]), f"**{signed(beside[depth])}**", signed(j["corr_published"]["next"]), signed(j["corr_other_order"]["next"][depth]),
                      f"{lit['and_next']} of {lit['lit']}", f"{j['blocks']['sharp_next'] - lit['and_next']} of {j['blocks']['blocks'] - lit['lit']}", "yes" if beside[depth] > beside["0"] and own["0"] > own[depth] else "no"])
    if lines:
        print(f"Squares looked at on the sharper scan: how the readings correlate with the sharp maps of the two layers (deep reading: {depth} voxels)\n")
        table(["square", "chosen", "distance of the layers, mm", "own layer: read at the trace", "read deep", "next layer: read at the trace", "read deep", "published picture", "other order, deep", "blocks lit by the deep reading that the sharp scan lights in the next layer", "of the other blocks", "confirmed"], lines)


main()
