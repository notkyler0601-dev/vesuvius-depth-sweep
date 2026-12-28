"""Does the sharp scan see the ink that a 9 um scan shows at each depth, layer by layer?

  sharp_confirm.py <sharp run dir> <id> <row0> <col0> <9 um sweep dir> <published picture, tif> <out prefix>
                   [model=reader-v3] [order=rev] [centres=-16,-12,-8,-4,0] [truth=<picture or .npy> valid=<picture or .npy>]
                   [sheet=<out prefix of tools/sheet_compose.py> rules=region,pixmax] [deeper=-12]
                   [scan=9.362] [next="toward the core"]        (only words: the scan and the side, as they are to be called)

<sharp run dir>/h/<id>__own/prob_rev_s0.npy and <id>__next/prob_rev_s0.npy are the organisers' sharp-scan model's maps
of the square after it was carried into the scroll's 2.4 um scan (tools/sharp_from9.py, tools/sharp_render.py,
tools/sharp_layer.py, tools/sharp_hecate.py; examples/pherc0814/sharp_check.sh runs them): the papyrus layer the
traced surface sits in, and the next layer toward the core.  Their grid is the square's own, about
3.9 times finer.  <9 um sweep dir> is the square's sweep by tools/depth_sweep.sh; (row0, col0) its corner in the
published picture.

Sharp picture S = per pixel the larger of the two layers' maps, averaged down to the square's size.
Sharp ink = S above 0.5, sharp bare = S below 0.25.  Printed: how the 9 um maps at every centre correlate with each
sharp layer, and the AUC against the sharp ink, and the correlation with S, of the published picture, of every centre and of
the composite (per pixel the largest value over the centres).  With truth= (the organisers' own sharp picture laid on the square)
the same AUCs against that, and S's own.  With sheet= the whole-sheet composites of tools/sheet_compose.py, cut at
the square's corner, are scored beside them ("sheet <rule>").  Two controls are printed and stored as well: the
correlations of the other layer order's maps with each sharp layer (a written face shows in one order), and a count in
blocks of 128 pixels, the blocks of tools/sheet_compose.py laid from the square's own corner: of the blocks a 9 um map
lights on a tenth or more, how many the sharp scan lights on a tenth or more in each layer.
Writes <out>.json and <out>.jpg: the published
picture, then two pairs, the 9 um read at the surface beside the sharp scan's layer of the surface, and the 9 um read
at <deeper> beside the sharp scan's next layer (and the known ink, with truth=).

Run as  .venv/bin/python -I tools/sharp_confirm.py ...
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from depth_table import auc, find_maps, font, load_map, load_truth, scaled  # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def corr(a, b):
    a = a - a.mean(); b = b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else float("nan")


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    o = dict(model="reader-v3", order="rev", centres="-16,-12,-8,-4,0", truth="", valid="", sheet="", rules="region,pixmax", deeper="-12",
             scan="9.362", next="toward the core")
    o.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 7:
        raise SystemExit(__doc__)
    run, sid, r0, c0, sweep, pubf, out = a[0].rstrip("/"), a[1], int(a[2]), int(a[3]), a[4].rstrip("/"), a[5], a[6]
    centres = [int(c) for c in o["centres"].split(",")]
    mask = np.load(f"{sweep}/mask.npy") > 0
    n = mask.shape[0]
    def prob(w):                                   # stored as uint8 = round(255 x probability) by tools/sharp_hecate.py
        x = np.load(f"{run}/h/{sid}__{w}/prob_rev_s0.npy")
        return scaled(x.astype(np.float32) / (255.0 if x.dtype == np.uint8 else 1.0), n)

    sharp = {w: prob(w) for w in ("own", "next")}
    S = np.maximum(sharp["own"], sharp["next"])
    files = find_maps(sweep, o["model"])
    maps = {c: load_map(files[(c, o["order"])]) for c in centres}
    comp = np.stack([maps[c] for c in centres]).max(axis=0)
    pub = np.asarray(Image.open(pubf))
    pub = (pub[..., 0] if pub.ndim == 3 else pub)[r0:r0 + n, c0:c0 + n].astype(np.float32) / 255.0
    res = dict(id=sid, row0=r0, col0=c0, sharp_lit={w: float((sharp[w][mask] > 0.5).mean()) for w in sharp}, S_lit=float((S[mask] > 0.5).mean()))
    print(f"{sid}: sharp model lit on {100 * res['sharp_lit']['own']:.1f}% (own layer), {100 * res['sharp_lit']['next']:.1f}% (next layer {o['next']}), {100 * res['S_lit']:.1f}% (either)")
    res["corr"] = {w: {str(c): corr(maps[c][mask], sharp[w][mask]) for c in centres} for w in sharp}
    res["corr_published"] = {w: corr(pub[mask], sharp[w][mask]) for w in sharp}
    res["data"] = float(mask.mean())
    res["sharp_lit_both"] = float(((sharp["own"] > 0.5) & (sharp["next"] > 0.5))[mask].mean())
    other = "fwd" if o["order"] == "rev" else "rev"
    omaps = {c: load_map(files[(c, other)]) for c in centres if (c, other) in files}
    dp = int(o["deeper"]) if int(o["deeper"]) in maps else min(maps)
    for w in sharp:
        print(f"  9 um map by centre, correlation with the sharp {w} layer: " + "  ".join(f"{c:+d}:{res['corr'][w][str(c)]:+.2f}" for c in centres)
              + f"   published: {res['corr_published'][w]:+.2f}")
    if omaps:                                       # control: the other layer order, in which a written face does not show
        res["corr_other_order"] = {w: {str(c): corr(omaps[c][mask], sharp[w][mask]) for c in omaps} for w in sharp}
        for w in sharp:
            print(f"  control, order {other}, correlation with the sharp {w} layer: " + "  ".join(f"{c:+d}:{res['corr_other_order'][w][str(c)]:+.2f}" for c in omaps))
    kb, Tb = 128, 0.10                              # blocks as in tools/sheet_compose.py, laid from the square's own corner
    nb = n // kb
    blk = lambda x: x[:nb * kb, :nb * kb].astype(np.float32).reshape(nb, kb, nb, kb).mean(axis=(1, 3))  # noqa: E731
    fullb = blk(mask) >= 0.9
    lit_b = lambda x: (blk((x > 0.5) & mask) >= Tb)[fullb]  # noqa: E731
    sb = {w: lit_b(sharp[w]) for w in sharp}
    cnt = lambda l9: dict(lit=int(l9.sum()), and_own=int((l9 & sb["own"]).sum()), and_next=int((l9 & sb["next"]).sum()))  # noqa: E731
    B = dict(block=kb, floor=Tb, blocks=int(fullb.sum()), sharp_own=int(sb["own"].sum()), sharp_next=int(sb["next"].sum()), sharp_both=int((sb["own"] & sb["next"]).sum()),
             published=cnt(lit_b(pub)))
    for nm, mm in ((o["order"], maps), (other, omaps)):
        B[nm] = {str(c): cnt(lit_b(mm[c])) for c in sorted({0, dp}) if c in mm}
    res["blocks"] = B
    print(f"  blocks of {kb} pixels with data on 90% or more: {B['blocks']}; the sharp scan lights (a tenth or more of the block) {B['sharp_own']} in the own layer, "
          f"{B['sharp_next']} in the next, {B['sharp_both']} in both")
    for nm in (o["order"], other):
        for c, v in B.get(nm, {}).items():
            print(f"    9 um map, order {nm}, centre {int(c):+d}: lights {v['lit']} blocks; of these the sharp scan lights {v['and_own']} in the own layer, {v['and_next']} in the next")
    cells = [("published", pub)] + [(f"centre {c:+d}", maps[c]) for c in centres] + [("composite", comp)]
    if o["sheet"]:
        for rule in o["rules"].split(","):
            x = np.asarray(Image.open(f"{o['sheet']}_{rule}.tif"))[r0:r0 + n, c0:c0 + n].astype(np.float32) / 255.0
            if x.shape == mask.shape:
                cells.append((f"sheet {rule}", x))
    res["corr_S"] = {nm: corr(x[mask], S[mask]) for nm, x in cells}
    print("  correlation with the sharp picture S (either layer): " + "  ".join(f"{nm} {v:+.2f}" for nm, v in res["corr_S"].items()))
    ink, bare = mask & (S > 0.5), mask & (S < 0.25)
    res["auc_sharp"] = {nm: auc(x, ink, bare) for nm, x in cells}
    print(f"  AUC against the sharp ink ({100 * ink.sum() / mask.sum():.0f}% of the square): " + "  ".join(f"{nm} {v:.3f}" for nm, v in res["auc_sharp"].items()))
    known = None
    if o["truth"]:
        known, tink, tbare = load_truth(o["truth"], o["valid"], mask, 127.0, 64.0)
        res["auc_truth"] = {nm: auc(x, tink, tbare) for nm, x in cells + [("sharp S", S), ("sharp own", sharp["own"]), ("sharp next", sharp["next"])]}
        print("  AUC against the organisers' own sharp picture: " + "  ".join(f"{nm} {v:.3f}" for nm, v in res["auc_truth"].items()))
    T, f = 520, font(22)
    beside = f"{-dp} voxels deeper" if o["next"] == "toward the core" else f"at {dp:+d} voxels"
    tiles = [(f"published ({o['scan']} um, at the surface)", pub), (f"here, {o['scan']} um, at the surface", maps[0]), ("2.4 um scan: layer of the surface", sharp["own"]),
             (f"here, {o['scan']} um, {beside}", maps[dp]), (f"2.4 um scan: next layer {o['next']}", sharp["next"])]
    if known is not None:
        tiles.append(("known ink (the organisers' 2.4 um picture)", np.asarray(known, np.float32) / max(1.0, float(np.max(known)))))
    img = Image.new("L", (len(tiles) * (T + 8) + 8, T + 44), 255)
    dr = ImageDraw.Draw(img)
    for i, (nm, x) in enumerate(tiles):
        t = Image.fromarray((255.0 * np.clip(np.where(mask, x, 0.0), 0, 1)).astype(np.uint8)).resize((T, T), Image.LANCZOS)
        img.paste(t, (8 + i * (T + 8), 36))
        dr.text((8 + i * (T + 8), 6), nm, fill=0, font=f)
    img.save(f"{out}.jpg", quality=88)
    json.dump(res, open(f"{out}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
