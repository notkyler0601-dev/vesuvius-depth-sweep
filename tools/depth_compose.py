"""One picture from a depth sweep: every pixel taken at a depth where the ink model answers.

  depth_compose.py <sweep dir> [model=reader-v3] [order=rev] [rule=tile] [centres=-20,-16,-12,-8,-4,0,4,8]
                   [box=385] [truth=<picture or .npy>] [valid=<picture or .npy>] [ink=127] [bare=64] [all=0]

<sweep dir> is what tools/depth_sweep.sh leaves: mask.npy and <model>/pred/<model>_c<centre>_<fwd|rev>.png|.npy.
Ink can show at the traced surface and in the next layer, so no single centre shows all of it; where both layers
carry ink a composite shows two layers of writing over each other, and the single centres are the pictures to read.  Rules:

  pixmax5   per pixel the largest value over the centres -16 to 0
  pixmax8   per pixel the largest value over all <centres>
  best3     the mean map of every run of three neighbouring centres, per pixel the largest of them
  tile      per pixel the centre whose map is lit (above one half) on the largest share of the <box> pixel box round it;
            the composite takes each pixel from its chosen centre's map
  tile_sig  as tile, but the share is that of <order> minus that of the other order at the same centre

Writes <sweep dir>/<model>/compose_<rule>_<order>.npy (16-bit floats) and .png, and for the tile rules
compose_<rule>_<order>_centre.npy (the chosen centre of every pixel, int8).  With truth= it prints the AUC of the
composite against the known ink beside that of every single centre; all=1 prints every rule.

Run as  .venv/bin/python -I tools/depth_compose.py ...
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from depth_table import auc, find_maps, load_map, load_truth  # noqa: E402

RULES = ("pixmax5", "pixmax8", "best3", "tile", "tile_sig")


def compose(rule, maps, order, centres, box):
    """(composite, chosen centre per pixel or None).  maps[(centre, order)] = float map 0..1."""
    other = "fwd" if order == "rev" else "rev"
    cs = [c for c in centres if (c, order) in maps]
    if rule == "pixmax5":
        cs = [c for c in cs if -16 <= c <= 0]
    stack = np.stack([maps[(c, order)] for c in cs])
    if rule in ("pixmax5", "pixmax8"):
        return stack.max(axis=0), None
    if rule == "best3":
        return np.stack([stack[i:i + 3].mean(axis=0) for i in range(len(cs) - 2)]).max(axis=0), None
    share = np.stack([uniform_filter((m > 0.5).astype(np.float32), box, mode="nearest") for m in stack])
    if rule == "tile_sig":
        share = share - np.stack([uniform_filter((maps[(c, other)] > 0.5).astype(np.float32), box, mode="nearest") for c in cs])
    pick = share.argmax(axis=0)
    return np.take_along_axis(stack, pick[None], axis=0)[0], np.asarray(cs, np.int8)[pick]


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    o = dict(model="reader-v3", order="rev", rule="tile", centres="-20,-16,-12,-8,-4,0,4,8", box="385", truth="", valid="", ink="127", bare="64", all="0")
    o.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 1:
        raise SystemExit(__doc__)
    d, model, order = a[0].rstrip("/"), o["model"], o["order"]
    centres = [int(c) for c in o["centres"].split(",")]
    mask = np.load(f"{d}/mask.npy") > 0
    files = find_maps(d, model)
    maps = {k: load_map(f) for k, f in files.items() if k[0] in centres}
    truth = None
    if o["truth"]:
        truth, ink, bare = load_truth(o["truth"], o["valid"], mask, float(o["ink"]), float(o["bare"]))
        rng = np.random.default_rng(0)
        print(f"{order} by centre: " + "  ".join(f"{c:+d}:{auc(maps[(c, order)], ink, bare, rng):.3f}" for c in centres if (c, order) in maps))
    for rule in (RULES if o["all"] == "1" else (o["rule"],)):
        comp, pick = compose(rule, maps, order, centres, int(o["box"]))
        comp = np.where(mask, comp, 0.0)
        line = f"{rule:9s} lit {100.0 * (comp[mask] > 0.5).mean():5.1f}%"
        if truth is not None:
            line += f"  AUC {auc(comp, ink, bare, np.random.default_rng(0)):.3f}"
        if pick is not None:
            v, n = np.unique(pick[mask], return_counts=True)
            line += "  chosen centres: " + " ".join(f"{int(c):+d}:{100.0 * k / n.sum():.0f}%" for c, k in zip(v, n))
        print(line)
        if rule == o["rule"] or o["all"] != "1":
            np.save(f"{d}/{model}/compose_{rule}_{order}.npy", comp.astype(np.float16))
            Image.fromarray((255.0 * np.clip(comp, 0, 1)).astype(np.uint8)).save(f"{d}/{model}/compose_{rule}_{order}.png")
            if pick is not None:
                np.save(f"{d}/{model}/compose_{rule}_{order}_centre.npy", pick)


if __name__ == "__main__":
    main()
