"""Compare the output of window_ink.py on a control crop with ink predictions that other people published for the
same segment.  Nothing is predicted here; it only reads pictures and counts.

  control_compare.py <ink_dir> <crop_dir> <name=published.tif> [<name=published.tif> ...] [label=<name>] [out=<dir>]

<ink_dir>    an output folder of window_ink.py (summary.json, mean_fwd.npy, mean_rev.npy, pred/*.png)
<crop_dir>   the folder control_crop.py wrote (crop.json says which rows and columns of the segment the crop is;
             mask.npy says where the stack holds data)
published    full-size prediction pictures of the whole segment (8-bit, same pixel grid as the layer stack), each with
             a short name, for example  argus-v3=data/control_x/published/argus.tif
label=<name> which published picture defines "published ink" for the scores (default: the first one)

"Published ink" is the brightest 5% of that picture inside the crop, "published background" its darker half.  These
are another model's opinion, not a human reading; they answer one question only: does our model fire where the
published picture has its letters?

Prints and saves as <out>/compare.json (out defaults to <ink_dir>/compare):
  - for the averaged forward map, the averaged reversed map and every single run: the correlation with every published
    picture, and the score "AUC": the chance that a published-ink pixel gets a higher value than a published-background
    pixel (0.5 = no relation, 1 = perfect)
  - the share of published-ink pixels where the averaged map is above 0.5, against the same share on background
Saves pictures: <out>/side_by_side.png (ours forward, ours reversed, each published picture, all the same crop) and
<out>/overlay_fwd.png, overlay_rev.png (our averaged map in orange over the outline of published ink).

Run as  .venv/bin/python -I tools/control_compare.py ...
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

Image.MAX_IMAGE_PIXELS = None


def auc(score, pos, neg, n=400_000, seed=0):
    """Chance that a random pos pixel has a higher score than a random neg pixel (ties count half)."""
    rng = np.random.default_rng(seed)
    a, b = score[pos], score[neg]
    if len(a) > n:
        a = rng.choice(a, n, replace=False)
    if len(b) > n:
        b = rng.choice(b, n, replace=False)
    allv = np.concatenate([a, b])
    order = np.argsort(allv, kind="stable")
    ranks = np.empty(len(allv)); ranks[order] = np.arange(1, len(allv) + 1)
    sv = allv[order]                                                       # average the ranks of equal values
    edges = np.flatnonzero(np.diff(sv)) + 1
    starts = np.concatenate([[0], edges]); ends = np.concatenate([edges, [len(sv)]])
    mean_rank = (starts + ends + 1) / 2.0
    ranks[order] = np.repeat(mean_rank, ends - starts)
    return float((ranks[:len(a)].sum() - len(a) * (len(a) + 1) / 2) / (len(a) * len(b)))


def show(p):
    return (np.clip((p - 0.25) / 0.5, 0, 1) * 255).astype(np.uint8)


def main():
    a = sys.argv
    if len(a) < 4:
        raise SystemExit(__doc__)
    ink, crop = a[1].rstrip("/"), a[2].rstrip("/")
    pubs, label, out = {}, None, f"{ink}/compare"
    for kv in a[3:]:
        k, v = kv.split("=", 1)
        if k == "label":
            label = v
        elif k == "out":
            out = v.rstrip("/")
        else:
            pubs[k] = v
    label = label or next(iter(pubs))
    os.makedirs(out, exist_ok=True)
    cj = json.load(open(f"{crop}/crop.json"))
    (r0, r1), (c0, c1) = cj["rows"], cj["cols"]
    mask = np.load(f"{crop}/mask.npy") == 1
    s = json.load(open(f"{ink}/summary.json"))
    mf, mr = np.load(f"{ink}/mean_fwd.npy"), np.load(f"{ink}/mean_rev.npy")
    P = {k: np.asarray(Image.open(v), np.float32)[r0:r1, c0:c1] / 255 for k, v in pubs.items()}
    reg = mask & (mf > 0)                                                   # where the stack has data and a prediction was made
    for k, p in P.items():
        if p.shape != mf.shape:
            raise SystemExit(f"control_compare.py: {k} is {p.shape} after cropping, the prediction is {mf.shape}")
    L = P[label]
    hi, mid = np.percentile(L[reg], 95), np.percentile(L[reg], 50)
    pos, neg = reg & (L >= hi), reg & (L <= mid)
    res = dict(ink_dir=os.path.abspath(ink), crop=cj, counted_pixels=int(reg.sum()), label=label,
               published_ink_px=int(pos.sum()), published_background_px=int(neg.sum()), label_thresholds=[float(hi), float(mid)])
    cc = lambda x, y: float(np.corrcoef(x[reg], y[reg])[0, 1])
    rows = {}
    for nm, m in (("mean_fwd", mf), ("mean_rev", mr)):
        rows[nm] = dict(corr={k: cc(m, p) for k, p in P.items()}, auc=auc(m, pos, neg),
                        above_half_on_published_ink=float((m[pos] > 0.5).mean()), above_half_on_published_background=float((m[neg] > 0.5).mean()),
                        mean_on_published_ink=float(m[pos].mean()), mean_on_published_background=float(m[neg].mean()))
    res["averaged_maps"] = rows
    res["published_against_each_other"] = {f"{k1} vs {k2}": cc(P[k1], P[k2]) for i, k1 in enumerate(P) for k2 in list(P)[i + 1:]}
    res["published_auc_against_label"] = {k: auc(p, pos, neg) for k, p in P.items() if k != label}
    runs = []
    for r in s["runs"]:
        row = dict(checkpoint=r["checkpoint"], centre=r["centre"], fwd_above_half=r["fwd"]["above_half"], rev_above_half=r["rev"]["above_half"])
        for d in ("fwd", "rev"):
            p = np.asarray(Image.open(f"{ink}/pred/{r['checkpoint']}_c{r['centre']:+d}_{d}.png"), np.float32) / 255
            row[f"auc_{d}"] = auc(p, pos, neg, n=150_000)
            row[f"corr_{d}"] = cc(p, L)
        runs.append(row)
    res["runs"] = runs
    json.dump(res, open(f"{out}/compare.json", "w"), indent=1)

    print(f"crop rows {r0}-{r1}, columns {c0}-{c1}; {int(reg.sum())} pixels counted; 'published ink' = brightest 5% of {label} ({int(pos.sum())} px), "
          f"'published background' = its darker half ({int(neg.sum())} px)")
    print("\n| Map | " + " | ".join(f"corr. with {k}" for k in P) + " | AUC | above 0.5 on published ink | above 0.5 on published background |")
    print("|---|" + "---|" * (len(P) + 3))
    for nm, title in (("mean_fwd", "ours, forward average"), ("mean_rev", "ours, reversed average")):
        q = rows[nm]
        print(f"| {title} | " + " | ".join(f"{q['corr'][k]:+.3f}" for k in P) + f" | {q['auc']:.3f} | {q['above_half_on_published_ink']:.1%} | {q['above_half_on_published_background']:.1%} |")
    print("\npublished pictures against each other (correlation): " + "; ".join(f"{k} {v:+.3f}" for k, v in res["published_against_each_other"].items()))
    print("published pictures scored against the label (AUC): " + "; ".join(f"{k} {v:.3f}" for k, v in res["published_auc_against_label"].items()))
    af = np.array([r["auc_fwd"] for r in runs]); ar = np.array([r["auc_rev"] for r in runs])
    print(f"\nsingle runs: AUC forward mean {af.mean():.3f} (min {af.min():.3f}, max {af.max():.3f}); reversed mean {ar.mean():.3f} (min {ar.min():.3f}, max {ar.max():.3f}); "
          f"forward above reversed in {int((af > ar).sum())} of {len(runs)}")
    cks = list(dict.fromkeys(r["checkpoint"] for r in runs)); cs = sorted(set(r["centre"] for r in runs))
    by = {(r["checkpoint"], r["centre"]): r for r in runs}
    print("\nAUC of every run, forward / reversed:\n\n| Checkpoint | " + " | ".join(f"{c:+d}" for c in cs) + " | Mean of the row |")
    print("|---|" + "---|" * (len(cs) + 1))
    for k in cks:
        have = [by[(k, c)] for c in cs if (k, c) in by]
        print(f"| {k} | " + " | ".join(f"{by[(k, c)]['auc_fwd']:.3f} / {by[(k, c)]['auc_rev']:.3f}" if (k, c) in by else "" for c in cs)
              + f" | {np.mean([h['auc_fwd'] for h in have]):.3f} / {np.mean([h['auc_rev'] for h in have]):.3f} |")
    print("| **Mean of the column** | " + " | ".join(f"{np.mean([by[(k, c)]['auc_fwd'] for k in cks if (k, c) in by]):.3f} / {np.mean([by[(k, c)]['auc_rev'] for k in cks if (k, c) in by]):.3f}" for c in cs)
          + f" | **{af.mean():.3f} / {ar.mean():.3f}** |")

    # pictures
    H, W = mf.shape
    f = 2 if max(H, W) > 1400 else 1
    small = lambda arr: Image.fromarray(arr).resize((W // f, H // f), Image.LANCZOS)
    tiles = [("ours: ink_9um, average of all runs, forward", show(mf)), ("ours: ink_9um, average of all runs, reversed (control)", show(mr))]
    tiles += [(f"published: {k}", (np.clip(p, 0, 1) * 255).astype(np.uint8)) for k, p in P.items()]
    w, h = W // f, H // f
    cols = 2
    rws = (len(tiles) + cols - 1) // cols
    card = Image.new("RGB", (cols * (w + 10) + 10, rws * (h + 26) + 10), (255, 255, 255))
    d = ImageDraw.Draw(card)
    for i, (title, arr) in enumerate(tiles):
        x, y = 10 + (i % cols) * (w + 10), 22 + (i // cols) * (h + 26)
        card.paste(small(arr).convert("RGB"), (x, y))
        d.text((x, y - 15), title, fill=(0, 0, 0))
    card.save(f"{out}/side_by_side.png")
    edge = ndi.binary_dilation(pos, iterations=2) & ~ndi.binary_erosion(pos, iterations=1)
    for nm, m in (("fwd", mf), ("rev", mr)):
        g = show(m).astype(np.float32)
        rgb = np.stack([g, g * 0.62, g * 0.15], -1)                        # our map in orange on black
        rgb[edge] = (90, 200, 255)                                         # outline of published ink in light blue
        rgb[~mask] = (40, 40, 40)
        small(rgb.astype(np.uint8)).save(f"{out}/overlay_{nm}.png")
    print(f"\nsaved {out}/compare.json, side_by_side.png, overlay_fwd.png, overlay_rev.png")


if __name__ == "__main__":
    main()
