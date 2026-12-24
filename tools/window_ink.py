"""Run the official scrollprize/ink_9um model on one rendered window, the way its model card asks: several depth
windows, several checkpoints, both layer orders, then averages.

  window_ink.py <layers.npy> <mask.npy | -> <out_dir> <checkpoints> [centres=-6,-4,-2,0,2,4,6] [stride=64] [batch=32]

<layers.npy>   (D, H, W) uint8 with the sheet at index D // 2 (from window_render.py, or any flat stack)
<mask.npy>     optional: numbers are counted only where it is 1 (on the piece); "-" counts every pixel that was predicted
<checkpoints>  .pth files separated by commas, and/or folders (every .pth below them is used)

For every checkpoint, every centre offset and both layer orders it takes the model's 17-layer window, runs 128 x 128
tiles with Hann blending (the same normalisation, tiling and blending as tools/ink_infer.py, which was checked against
the official code and a published prediction) and counts the share of pixels above 0.5.  "fwd" is the stack's own order
(layer index grows with scan depth y, outward in the lower half of the roll); "rev" is the same window upside down.
One of the two is the control for the other: real ink shows in one order and not the other.

Writes to <out_dir>:
    runs.tsv                 one line per checkpoint and centre: share above 0.5, median and 99th percentile, fwd and rev
    pred/<ckpt>_c<c>_<dir>.png   every single prediction, raw probability x 255
    mean_fwd.npy/.png, mean_rev.npy/.png        the average over every checkpoint and centre
    best_fwd.png, best_rev.png                   the single run with the largest share above 0.5 in each order
    summary.json             everything above as numbers
The .png pictures of means and bests use the model card's display scale (p - 0.25) / 0.5, because the model was trained
with label smoothing and its "surely no ink" sits near 0.25.

Run as  .venv-ink/bin/python -I -u tools/window_ink.py ...
"""
import contextlib
import glob
import io
import json
import os
import sys
import time

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # our own tools folder (the -I flag leaves it out)
from ink_infer import InkConfig, load_model_state, make_model, robust_norm  # noqa: E402


def say(*a):
    print(*a, flush=True)


def load_model(path, dev):
    ck = torch.load(path, map_location="cpu", weights_only=True)        # weights_only: nothing in the file is executed
    cfg = InkConfig.from_mapping(ck["config"])
    with contextlib.redirect_stdout(io.StringIO()):
        model = make_model(cfg)
    load_model_state(model, ck["model"])
    return model.eval().to(dev), int(cfg.model.crop_size[0]), int(cfg.model.crop_size[1])


def predict(model, vol, P, stride, dev, batch):
    """vol: (depth, H, W) uint8.  Returns the blended probability map and the map of where anything was predicted."""
    _, H, W = vol.shape
    pos = lambda n: sorted(set(list(range(0, max(n - P, 0) + 1, stride)) + [max(n - P, 0)]))
    tiles = [(y, x) for y in pos(H) for x in pos(W)]
    win = torch.hann_window(P + 2, periodic=False)[1:-1]
    wmap = (win[:, None] * win[None, :]).numpy().astype(np.float32) + 1e-3
    acc = np.zeros((H, W), np.float32); wsum = np.zeros((H, W), np.float32)
    vol_t = torch.from_numpy(np.ascontiguousarray(vol))
    with torch.inference_mode():
        for i in range(0, len(tiles), batch):
            part = tiles[i:i + batch]
            x = torch.stack([vol_t[:, y:y + P, x_:x_ + P] for y, x_ in part]).float()
            occupied = (x > 0).flatten(1).float().mean(1) > 0.5       # as ink_infer.py: skip tiles that are mostly empty
            if not bool(occupied.any()):
                continue
            out = model(robust_norm(x.to(dev))[:, None])
            if isinstance(out, dict):
                out = out["ink"]
            if isinstance(out, (list, tuple)):
                out = out[0]
            p = out.float().sigmoid()
            if p.shape[-2:] != (P, P):
                p = torch.nn.functional.interpolate(p, size=(P, P), mode="bilinear", align_corners=False)
            p = p[:, 0].cpu().numpy()
            for k, (y, x_) in enumerate(part):
                if bool(occupied[k]):
                    acc[y:y + P, x_:x_ + P] += p[k] * wmap
                    wsum[y:y + P, x_:x_ + P] += wmap
    return np.where(wsum > 0, acc / np.maximum(wsum, 1e-6), 0).astype(np.float32), wsum > 0


def stats(prob, where):
    v = prob[where]
    return dict(above_half=float((v > 0.5).mean()), median=float(np.median(v)), p99=float(np.percentile(v, 99)), mean=float(v.mean()))


def show(prob):
    return (np.clip((prob - 0.25) / 0.5, 0, 1) * 255).astype(np.uint8)


def main():
    a = sys.argv
    if len(a) < 5:
        raise SystemExit(__doc__)
    layers = np.load(a[1], mmap_mode="r")
    mask = None if a[2] == "-" else np.load(a[2])
    out = a[3].rstrip("/")
    ckpts = []
    for item in a[4].split(","):
        ckpts += sorted(glob.glob(f"{item.rstrip('/')}/**/*.pth", recursive=True)) if os.path.isdir(item) else [item]
    centres = [int(v) for v in (a[5] if len(a) > 5 else "-6,-4,-2,0,2,4,6").split(",")]
    stride = int(a[6]) if len(a) > 6 else 64
    batch = int(a[7]) if len(a) > 7 else 32
    os.makedirs(f"{out}/pred", exist_ok=True)
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    D, H, W = layers.shape
    mid = D // 2
    name_of = lambda p: (os.path.basename(os.path.dirname(p)) + "_" if os.path.basename(p).startswith("step-") else "") + os.path.basename(p)[:-4]
    say(f"stack {layers.shape}, {len(ckpts)} checkpoints, centres {centres}, stride {stride}, device {dev}")
    rows = []
    sums = {"fwd": np.zeros((H, W), np.float64), "rev": np.zeros((H, W), np.float64)}
    per_ckpt, per_centre = {}, {}
    best = {"fwd": (-1, None, None), "rev": (-1, None, None)}
    region = None
    t0 = time.time()
    for path in ckpts:
        model, depth, P = load_model(path, dev)
        cname = name_of(path)
        for c in centres:
            lo = mid + c - depth // 2
            if lo < 0 or lo + depth > D:
                say(f"skip centre {c:+d}: the {depth}-layer window leaves the stack")
                continue
            stack = np.array(layers[lo:lo + depth])                      # a copy in memory (the file is opened read-only)
            row = dict(checkpoint=cname, centre=c)
            for d in ("fwd", "rev"):
                prob, done = predict(model, stack[::-1] if d == "rev" else stack, P, stride, dev, batch)
                if region is None:
                    region = done & (mask == 1) if mask is not None else done
                s = stats(prob, region)
                row[d] = s
                sums[d] += prob
                per_ckpt.setdefault((cname, d), []).append(s["above_half"]); per_centre.setdefault((c, d), []).append(s["above_half"])
                Image.fromarray((np.clip(prob, 0, 1) * 255).astype(np.uint8)).save(f"{out}/pred/{cname}_c{c:+d}_{d}.png")
                if s["above_half"] > best[d][0]:
                    best[d] = (s["above_half"], f"{cname} c{c:+d}", prob.copy())
            rows.append(row)
            say(f"{cname} c{c:+d}: above 0.5 fwd {row['fwd']['above_half']:.2%} rev {row['rev']['above_half']:.2%} | median {row['fwd']['median']:.3f} / {row['rev']['median']:.3f} | "
                f"p99 {row['fwd']['p99']:.3f} / {row['rev']['p99']:.3f}   ({time.time() - t0:.0f}s)")
        del model
        if dev.type == "mps":
            torch.mps.empty_cache()
    n = len(rows)
    if not n:
        raise SystemExit("window_ink.py: no run was made")
    summary = dict(stack=os.path.abspath(a[1]), mask=None if mask is None else os.path.abspath(a[2]), counted_pixels=int(region.sum()), runs=rows,
                   checkpoints=[name_of(p) for p in ckpts], centres=centres, stride=stride)
    with open(f"{out}/runs.tsv", "w") as f:
        f.write("checkpoint\tcentre\tfwd_above_half\trev_above_half\tfwd_median\trev_median\tfwd_p99\trev_p99\n")
        for r in rows:
            f.write(f"{r['checkpoint']}\t{r['centre']:+d}\t{r['fwd']['above_half']:.5f}\t{r['rev']['above_half']:.5f}\t{r['fwd']['median']:.4f}\t{r['rev']['median']:.4f}\t{r['fwd']['p99']:.4f}\t{r['rev']['p99']:.4f}\n")
    for d in ("fwd", "rev"):
        mean = (sums[d] / n).astype(np.float32)
        np.save(f"{out}/mean_{d}.npy", mean)
        Image.fromarray(show(mean)).save(f"{out}/mean_{d}.png")
        Image.fromarray(show(best[d][2])).save(f"{out}/best_{d}.png")
        summary[f"mean_{d}"] = stats(mean, region)
        summary[f"best_{d}"] = dict(run=best[d][1], above_half=best[d][0])
        summary[f"single_runs_{d}"] = dict(mean_above_half=float(np.mean([r[d]["above_half"] for r in rows])), min=float(min(r[d]["above_half"] for r in rows)),
                                           max=float(max(r[d]["above_half"] for r in rows)))
    summary["per_checkpoint"] = {k: dict(fwd=float(np.mean(per_ckpt[(k, "fwd")])), rev=float(np.mean(per_ckpt[(k, "rev")]))) for k in summary["checkpoints"] if (k, "fwd") in per_ckpt}
    summary["per_centre"] = {f"{c:+d}": dict(fwd=float(np.mean(per_centre[(c, "fwd")])), rev=float(np.mean(per_centre[(c, "rev")]))) for c in centres if (c, "fwd") in per_centre}
    mf, mr = np.load(f"{out}/mean_fwd.npy"), np.load(f"{out}/mean_rev.npy")
    summary["mean_maps_correlation_fwd_rev"] = float(np.corrcoef(mf[region], mr[region])[0, 1])
    json.dump(summary, open(f"{out}/summary.json", "w"), indent=1)
    say(f"ALL {n} runs: single runs above 0.5, mean fwd {summary['single_runs_fwd']['mean_above_half']:.2%} (min {summary['single_runs_fwd']['min']:.2%}, max {summary['single_runs_fwd']['max']:.2%}) "
        f"rev {summary['single_runs_rev']['mean_above_half']:.2%} (min {summary['single_runs_rev']['min']:.2%}, max {summary['single_runs_rev']['max']:.2%})")
    say(f"averaged map: above 0.5 fwd {summary['mean_fwd']['above_half']:.2%} rev {summary['mean_rev']['above_half']:.2%}; p99 fwd {summary['mean_fwd']['p99']:.3f} rev {summary['mean_rev']['p99']:.3f}; "
        f"fwd and rev maps correlate {summary['mean_maps_correlation_fwd_rev']:+.2f}")
    say(f"best single run: fwd {summary['best_fwd']['run']} {summary['best_fwd']['above_half']:.2%}; rev {summary['best_rev']['run']} {summary['best_rev']['above_half']:.2%}; {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
