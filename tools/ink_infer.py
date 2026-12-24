"""Run the official scrollprize/ink_9um model on a flattened layer stack.

Usage:
  ink_infer.py <layers.npy> <checkpoint.pth> <out_prefix> [centres=0] [directions=fwd,rev] [stride=64]

layers.npy is (D, H, W) uint8 with the traced sheet at index D//2. For each centre offset
and direction it takes the model's 17-slice window, runs 128x128 tiles with Hann blending,
and saves <out_prefix>_c<centre>_<dir>.npy (raw probabilities) and a .png for viewing.
"""
import sys

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0] + "/vendor/villa/vesuvius/src")   # the official code, cloned into vendor/
from vesuvius.ink_detection.config import InkConfig  # noqa: E402
from vesuvius.ink_detection.models.checkpoint import load_model_state  # noqa: E402
from vesuvius.ink_detection.models.model import make_model  # noqa: E402


def robust_norm(x):
    """Per-tile robust normalisation, matching vc_reader 'robust' (clip 1-99%, median, 1.4826*MAD)."""
    b = x.shape[0]
    flat = x.reshape(b, -1)
    q = torch.quantile(flat, torch.tensor([0.01, 0.99], device=x.device), dim=1)
    lo, hi = q[0][:, None], q[1][:, None]
    std = flat.std(dim=1, keepdim=True)
    flat = torch.minimum(torch.maximum(flat, lo), hi)
    med = flat.median(dim=1, keepdim=True).values
    mad = (flat - med).abs().median(dim=1, keepdim=True).values
    scale = 1.4826 * mad
    scale = torch.where(scale >= 1e-6, scale, torch.where(std >= 1e-6, std, torch.clamp((hi - lo) / 2, min=1e-6)))
    return ((flat - med) / scale).reshape(x.shape)


def main():
    a = sys.argv
    layers = np.load(a[1], mmap_mode="r")
    ckpt_path, prefix = a[2], a[3]
    centres = [int(v) for v in (a[4] if len(a) > 4 else "0").split(",")]
    directions = (a[5] if len(a) > 5 else "fwd,rev").split(",")
    stride = int(a[6]) if len(a) > 6 else 64

    ck = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    cfg = InkConfig.from_mapping(ck["config"])
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        model = make_model(cfg)
    load_model_state(model, ck["model"])
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    model.eval().to(dev)
    depth = int(cfg.model.crop_size[0])
    P = int(cfg.model.crop_size[1])
    print("model depth", depth, "tile", P, "device", dev)

    D, H, W = layers.shape
    mid = D // 2
    ys = list(range(0, max(H - P, 0) + 1, stride))
    xs = list(range(0, max(W - P, 0) + 1, stride))
    if ys[-1] != H - P:
        ys.append(H - P)
    if xs[-1] != W - P:
        xs.append(W - P)
    win = torch.hann_window(P + 2, periodic=False)[1:-1]
    wmap = (win[:, None] * win[None, :]).numpy().astype(np.float32) + 1e-3
    tiles = [(y, x) for y in ys for x in xs]

    for c in centres:
        lo = mid + c - depth // 2
        if lo < 0 or lo + depth > D:
            print("skip centre", c, "(window outside the stack)")
            continue
        stack = np.asarray(layers[lo:lo + depth])  # (depth, H, W)
        for d in directions:
            vol = stack[::-1] if d == "rev" else stack
            vol_t = torch.from_numpy(np.ascontiguousarray(vol))
            acc = np.zeros((H, W), np.float32)
            wsum = np.zeros((H, W), np.float32)
            B = 32
            with torch.inference_mode():
                for i in range(0, len(tiles), B):
                    batch = tiles[i:i + B]
                    x = torch.stack([vol_t[:, y:y + P, x_:x_ + P] for y, x_ in batch]).float()
                    occupied = (x > 0).flatten(1).float().mean(1) > 0.5
                    if not bool(occupied.any()):
                        continue
                    x = x.to(dev)
                    x = robust_norm(x)[:, None]  # B,1,Z,Y,X
                    out = model(x)
                    if isinstance(out, dict):
                        out = out["ink"]
                    if isinstance(out, (list, tuple)):
                        out = out[0]
                    p = out.float().sigmoid()
                    if p.shape[-2:] != (P, P):
                        p = torch.nn.functional.interpolate(p, size=(P, P), mode="bilinear", align_corners=False)
                    p = p[:, 0].cpu().numpy()
                    for k, (y, x_) in enumerate(batch):
                        if not bool(occupied[k]):
                            continue
                        acc[y:y + P, x_:x_ + P] += p[k] * wmap
                        wsum[y:y + P, x_:x_ + P] += wmap
            prob = np.where(wsum > 0, acc / np.maximum(wsum, 1e-6), 0).astype(np.float32)
            name = f"{prefix}_c{c:+d}_{d}"
            np.save(name + ".npy", prob)
            disp = np.clip((prob - 0.25) / 0.5, 0, 1)
            Image.fromarray((disp * 255).astype(np.uint8)).save(name + ".png")
            v = prob[wsum > 0]
            print(f"{name}: prob median {np.median(v):.3f} p99 {np.percentile(v, 99):.3f} max {v.max():.3f} frac>0.5 {(v > 0.5).mean():.4f}")


if __name__ == "__main__":
    main()
