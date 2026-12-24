"""One ink model on many small squares, loaded once (the patches of ATLAS-15k).

  atlas_read.py <file with one square folder per line> <checkpoint> <name> [centres=-6,-4,-2,0,2,4,6] [stride=192]
                [batch=8] [redo=0]

Each square folder holds layers.npy (33 layers, one voxel apart) and mask.npy, as tools/restack.py leaves them.
The prediction is tools/window_ink.py's own (its predict function: windows of the model's size, both layer orders,
the mean over the centres), on this machine's best device, with the model loaded the way tools/train_predict.py
loads it.  tools/window_ink.py itself starts a process and loads the model for every square, which costs more than
the reading when a square is 4 mm across.

Writes into <square>/<name>/: mean_fwd.npy and mean_rev.npy (16-bit floats), mean_fwd.png and mean_rev.png (8 bit),
summary.json: for both orders the share above one half, the median, the 99th percentile and the mean, counted on the
piece and on its inner part (40 pixels in from the piece's edge, where no window hangs over the edge); and under
"per_centre" the share above one half of every single centre's map (inner part), which is the depth profile.
"best3" the largest share any run of three neighbouring centres reaches (their mean map, inner part) and its middle
centre, per order; that map is saved as best_<order>.npy.
Prints one line per square.  A square that is already read is skipped unless redo=1.

Run from the folder the checkpoint path is relative to, with the ink environment:
  <python of the ink environment> -I -u tools/atlas_read.py ...
"""
import json
import os
import sys
import time

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # our own tools folder (the -I flag leaves it out)
import train_common as tc  # noqa: E402
import window_ink  # noqa: E402


def inner_of(region, margin=40):
    m = torch.from_numpy((~region).astype(np.float32))[None, None]
    grown = torch.nn.functional.max_pool2d(m, 2 * margin + 1, stride=1, padding=margin)[0, 0].numpy() > 0
    return region & ~grown


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    opt = dict(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) < 3:
        raise SystemExit(__doc__)
    squares = [l.strip().rstrip("/") for l in open(a[0]) if l.strip() and not l.startswith("#")]
    ckpt, name = a[1], a[2]
    centres = [int(v) for v in opt.get("centres", "-6,-4,-2,0,2,4,6").split(",")]
    stride, batch, redo = int(opt.get("stride", 192)), int(opt.get("batch", 8)), int(opt.get("redo", 0))
    tc.set_threads(int(os.environ.get("TRAIN_THREADS", "8")))
    dev = tc.device()
    guard = tc.gpu_guard(float(os.environ.get("LIMIT_GB", "14")))
    model, cfg, _, _, _ = tc.load_net(ckpt)
    model = model.eval().to(dev)
    depth, P = int(cfg.model.crop_size[0]), int(cfg.model.crop_size[1])
    print(f"atlas_read.py: {len(squares)} squares, {os.path.basename(ckpt)} ({depth} layers, window {P}), centres {centres}, stride {stride}, on {dev}"
          + (f" ({guard['card']})" if guard else ""), flush=True)
    t0 = time.time()
    done_n = 0
    for sq in squares:
        out = f"{sq}/{name}"
        if os.path.exists(f"{out}/summary.json") and not redo:
            continue
        if not os.path.exists(f"{sq}/layers.npy"):
            print(f"{sq}: no layers.npy", flush=True)
            continue
        layers = np.load(f"{sq}/layers.npy", mmap_mode="r")
        mask = np.load(f"{sq}/mask.npy")
        D, H, W = layers.shape
        if H < P or W < P:
            print(f"{sq}: {H} x {W} is smaller than the model's window", flush=True)
            continue
        mid = D // 2
        sums = {d: np.zeros((H, W), np.float64) for d in ("fwd", "rev")}
        each = {d: [] for d in ("fwd", "rev")}                              # one map per centre, for the depth profile
        used = []
        region, n = None, 0
        for c in centres:
            lo = mid + c - depth // 2
            if lo < 0 or lo + depth > D:
                continue
            stack = np.array(layers[lo:lo + depth])
            for d in ("fwd", "rev"):
                prob, covered = window_ink.predict(model, stack[::-1] if d == "rev" else stack, P, stride, dev, batch)
                if region is None:
                    region = covered & (mask == 1)
                sums[d] += prob
                each[d].append(prob.astype(np.float16))
            used.append(c)
            n += 1
        if not n or region is None or not region.any():
            print(f"{sq}: nothing could be read", flush=True)
            continue
        inner = inner_of(region)
        os.makedirs(out, exist_ok=True)
        s = dict(square=os.path.abspath(sq), checkpoint=os.path.basename(ckpt), centres=centres, stride=stride, runs=n,
                 counted_pixels=int(region.sum()), inner_pixels=int(inner.sum()))
        for d in ("fwd", "rev"):
            mean = (sums[d] / n).astype(np.float32)
            np.save(f"{out}/mean_{d}.npy", mean.astype(np.float16))
            Image.fromarray((np.clip(mean, 0, 1) * 255).astype(np.uint8)).save(f"{out}/mean_{d}.png")
            s[d] = window_ink.stats(mean, region)
            s[d + "_inner"] = window_ink.stats(mean, inner) if inner.sum() > 1000 else None
        part = inner if inner.sum() > 1000 else region
        s["per_centre"] = dict(centres=used, **{d: [float((m[part] > 0.5).mean()) for m in each[d]] for d in ("fwd", "rev")})
        # The best run of three neighbouring centres.  The dataset's surfaces lie at varying depths in the sheet, so
        # the mean over all centres dilutes ink that only some of them see.
        s["best3"] = {}
        for d in ("fwd", "rev"):
            bv, bi, bm = -1.0, 0, None
            for i in range(max(len(each[d]) - 2, 1)):
                m3 = np.mean([e.astype(np.float32) for e in each[d][i:i + 3]], axis=0)
                v = float((m3[part] > 0.5).mean())
                if v > bv:
                    bv, bi, bm = v, i, m3
            s["best3"][d] = dict(above_half=bv, centre=used[min(bi + 1, len(used) - 1)])
            np.save(f"{out}/best_{d}.npy", bm.astype(np.float16))
            Image.fromarray((np.clip(bm, 0, 1) * 255).astype(np.uint8)).save(f"{out}/best_{d}.png")
        with open(f"{out}/summary.json.new", "w") as f:
            json.dump(s, f, indent=1)
        os.replace(f"{out}/summary.json.new", f"{out}/summary.json")
        done_n += 1
        print(f"{'/'.join(sq.split('/')[-3:-1])}: above 0.5 fwd {s['fwd']['above_half']:.2%} rev {s['rev']['above_half']:.2%} | p99 {s['fwd']['p99']:.3f} / {s['rev']['p99']:.3f}"
              f"   ({time.time() - t0:.0f}s, {done_n} read)", flush=True)
    print(f"atlas_read.py: {done_n} squares read in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
