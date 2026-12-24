"""Run the ink model behind the PHerc0211 First Letters Prize (Priyank Aranke, announced 15 Nov 2026) on one rendered
square, the way its author's inference code runs it, in both layer orders.

  prize0211_ink.py <layers.npy> <mask.npy | -> <out_dir> <weights.safetensors> [stride=64] [batch=4] [shift=0]
                   [sha256=<64 hex digits> | sha256=any] [device=auto|cuda|mps|cpu]

<layers.npy>   (D, H, W) uint8, the sheet at index D // 2, neighbouring layers one scan voxel apart, pixels one scan
               voxel wide (what window_render.py and tifxyz_render.py write; ours are 33 x 1157 x 1157)
<mask.npy>     optional: numbers are counted only where it is 1 (on the piece); "-" counts every predicted pixel
<weights>      models/prize0211/studio-softloss-20261023-ema.safetensors, the weights of the prize submission.
               The earlier stages of the same network (see KNOWN below) load the same way.
stride         step between windows in pixels: 64 is the tiling of the prize submission, 48 is what the author
               recommends for new maps (no faint squares in weak areas, about 1.7 times as long)
shift          move the 16-layer window by this many layers along the layer axis (0 = the author's placement)
sha256         by default the weights file must be one of the published files listed in KNOWN

Where the network and the recipe come from.  Repository github.com/priyankaranke/vesuvius-studio-multiscroll-cpt,
commit bf66f753176792a966bca17822629fb8821f20c8 (code under the MIT licence, copyright 2026 Priyank Aranke; the
weights are CC BY-NC 4.0).  Their files were read as text and nothing of theirs is imported or run:
  - the network below is written after studio-multiscroll-cpt-20261023/hf/model.py, class DeepResidualUNet with
    deeper=False (the same file, byte for byte, as donor-studio-resunet-scratch-20260926/hf-epoch-9/model.py).
    The module names are kept so that the published tensors load by name; 223,355,921 weights.
  - the recipe is studio-multiscroll-cpt-20261023/hf/inference.py as called by infer_release.py
    (--stride 64 --blend hann), redone here:
      * 16 neighbouring layers one voxel apart, the sheet at position 8 of the 16 counted from 0 (their renders are
        17 planes with the sheet in the middle, of which the first 16 are used: donor-studio-resunet-scratch-20260926/
        render.py; README.md: "render planes 00-30 ... and stack 23 down to 8")
      * values clipped to 0..200, divided by 255; no other normalisation
      * windows of 128 x 128 pixels, of which the central 96 x 96 are kept; a window every <stride> pixels plus one
        flush with the far edge; edges mirrored (numpy "reflect")
      * windows whose central part has no scan data are not run
      * sigmoid, then the central parts are averaged with a 96 x 96 Hann weight
      * pixels where all 16 layers are 0 are written as 0
      * no test-time averaging of any kind (the model card says so); 32-bit arithmetic (their path off CUDA)
Which way round the 16 layers go is a property of the render, not of this tool, so both are run:
"fwd" is the stack as stored, "rev" is the stack flipped along the layer axis.  Real ink shows in one of them.

The weights are read by the project's own safetensors reader (tools/v8in_common.py: a JSON header and raw numbers) and
loaded strictly: every name and every shape must match, so nothing in the file is executed.

Writes to <out_dir>:
    mean_fwd.npy, mean_rev.npy     the probability map of each order, float32 (H, W).  The name is the one the other
                                   tools read; there is one run per order here, nothing is averaged
    mean_fwd.png, mean_rev.png     the same as pictures, probability x 255 (no display stretch)
    summary.json                   the numbers, the recipe and the facts of the weights file
    log.txt                        what was printed

Run as  .venv-ink/bin/python -I -u tools/prize0211_ink.py ...
"""
import json
import math
import os
import resource
import sys
import time

import numpy as np
import torch
from PIL import Image
from torch import nn
from torch.nn import functional as F

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)                                   # our own tools folder (the -I flag leaves it out)
from v8in_common import read_safetensors, sha256_file       # noqa: E402

SOURCE = "github.com/priyankaranke/vesuvius-studio-multiscroll-cpt at bf66f753176792a966bca17822629fb8821f20c8"
KNOWN = {                                                   # published SHA-256 of the weights of this network
    "96b326286e38de99047f7cab36170c53749a18d5f43e5fde0c7c20f2980b0e90": "studio-softloss-20261023-ema (the prize submission)",
    "ec1f239a9764a6f5d5ed8ec5c217db07cc6c524ededa2467adbc4afd0c0606f5": "studio-multiscroll-cpt-20261023-ema (the stage before)",
    "6f8c1c49bbd11765ecdd178cbd0aa8c4ad34062bf8a6b1bd05b9d9f7129db0e9": "studio-multiscroll-cpt-20261023-raw",
    "ffffbf4fcb2f1eb91940a6899366cd0d22b2ea03987270d07dc2a205dbd91145": "Studio epoch 9 (the first stage: PHerc0814, PHerc0841, PHerc0009B only)",
}
PARAMETERS = 223355921
PLANES, BEFORE = 16, 8                                      # 16 layers; the sheet is layer 8 of them, counted from 0
WINDOW, CORE = 128, 96                                      # the network sees 128 x 128, the central 96 x 96 is kept
EDGE = (WINDOW - CORE) // 2
WIDTHS = (48, 96, 192, 384, 640)
ENCODER_BLOCKS = (2, 3, 4, 5, 6)
DECODER_BLOCKS = (3, 3, 2, 2)                               # for the levels 3, 2, 1, 0
DROPOUT = (0.02, 0.05, 0.10, 0.15, 0.20)                    # training only; in evaluation mode these layers pass through
LOG = None


def say(*a):
    line = " ".join(str(v) for v in a)
    print(line, flush=True)
    if LOG is not None:
        LOG.write(line + "\n")
        LOG.flush()


def rel(path):
    """A path as seen from the project folder (nothing about the machine goes into the output files)."""
    return os.path.relpath(os.path.abspath(path), ROOT)


def group_norm(channels):
    return nn.GroupNorm(math.gcd(32, channels), channels)


class Block(nn.Module):
    """x + (norm, SiLU, 3x3x3 convolution, norm, SiLU, dropout, 3x3x3 convolution)(x)."""

    def __init__(self, channels, dropout):
        super().__init__()
        self.branch = nn.Sequential(group_norm(channels), nn.SiLU(), nn.Conv3d(channels, channels, 3, padding=1, bias=False),
                                    group_norm(channels), nn.SiLU(), nn.Dropout3d(dropout),
                                    nn.Conv3d(channels, channels, 3, padding=1, bias=False))

    def forward(self, x):
        return x + self.branch(x)


class StudioNet(nn.Module):
    """The residual 3D U-Net of the prize model: five levels of 48 to 640 channels, four halvings in the plane (the
    first keeps all 16 layers, the other three halve the layers too), and at the end one logit per layer and pixel,
    summed over the layers with 16 learned weights (a softmax)."""

    def __init__(self):
        super().__init__()
        w = WIDTHS
        up_levels = (3, 2, 1, 0)
        self.stem = nn.Conv3d(1, w[0], 3, padding=1, bias=False)
        self.enc = nn.ModuleList([nn.Sequential(*[Block(c, p) for _ in range(n)]) for c, n, p in zip(w, ENCODER_BLOCKS, DROPOUT)])
        self.down = nn.ModuleList([nn.Sequential(group_norm(w[i]), nn.SiLU(),
                                                 nn.Conv3d(w[i], w[i + 1], 3, stride=((1, 2, 2) if i == 0 else (2, 2, 2)), padding=1, bias=False))
                                   for i in range(4)])
        self.up = nn.ModuleList([nn.Conv3d(w[i + 1], w[i], 1, bias=False) for i in up_levels])
        self.fuse = nn.ModuleList([nn.Sequential(group_norm(2 * w[i]), nn.SiLU(), nn.Conv3d(2 * w[i], w[i], 1, bias=False)) for i in up_levels])
        self.dec = nn.ModuleList([nn.Sequential(*[Block(w[i], DROPOUT[i]) for _ in range(n)]) for i, n in zip(up_levels, DECODER_BLOCKS)])
        self.head = nn.Sequential(group_norm(w[0]), nn.SiLU(), nn.Conv3d(w[0], 1, 1))
        self.depth_logits = nn.Parameter(torch.zeros(PLANES))

    def forward(self, x):
        """x: (N, 1, 16, 128, 128), values 0 .. 200/255.  Returns logits (N, 1, 128, 128)."""
        x = self.stem(x)
        kept = []
        for level, stage in enumerate(self.enc):
            x = stage(x)
            if level < 4:
                kept.append(x)
                x = self.down[level](x)
        for up, fuse, stage, skip in zip(self.up, self.fuse, self.dec, reversed(kept)):
            x = up(F.interpolate(x, size=skip.shape[-3:], mode="trilinear", align_corners=False))
            x = stage(fuse(torch.cat([x, skip], dim=1)))
        weight = self.depth_logits.softmax(0)
        return (self.head(x) * weight[None, None, :, None, None]).sum(2)


def load_model(path, want_sha):
    """The network with the weights of <path>, loaded strictly, in evaluation mode; and the facts of the file."""
    sha = sha256_file(path)
    if want_sha == "any":
        pass
    elif want_sha:
        if sha != want_sha:
            raise SystemExit(f"prize0211_ink: {rel(path)} has SHA-256 {sha}, not the one asked for; nothing was run")
    elif sha not in KNOWN:
        raise SystemExit(f"prize0211_ink: {rel(path)} (SHA-256 {sha}) is not one of the published files; give sha256=<its checksum> or sha256=any")
    weights, meta = read_safetensors(path)
    net = StudioNet()
    own = net.state_dict()
    if set(weights) != set(own):
        raise SystemExit(f"prize0211_ink: names differ: only in the file {sorted(set(weights) - set(own))[:5]}, only in the network {sorted(set(own) - set(weights))[:5]}")
    state = {}
    kinds = set()
    for k, v in own.items():
        w = weights[k]
        if tuple(w.shape) != tuple(v.shape):
            raise SystemExit(f"prize0211_ink: shape of {k} differs: file {tuple(w.shape)}, network {tuple(v.shape)}")
        kinds.add(str(w.dtype))
        state[k] = torch.from_numpy(np.array(w, dtype=np.float32))
    net.load_state_dict(state, strict=True)
    count = int(sum(p.numel() for p in net.parameters()))
    if count != PARAMETERS:
        raise SystemExit(f"prize0211_ink: {count} weights, the model card says {PARAMETERS}")
    facts = dict(file=rel(path), bytes=os.path.getsize(path), sha256=sha, known_as=KNOWN.get(sha), tensors=len(weights), parameters=count,
                 stored_types=sorted(kinds), file_metadata=meta,
                 depth_weights=[round(float(v), 4) for v in net.depth_logits.detach().softmax(0)])
    return net.eval(), facts


def window(vol, y, x):
    """The 128 x 128 window whose corner is (y, x), which may lie outside the picture; mirrored there (numpy "reflect")."""
    h, w = vol.shape[-2:]
    tile = np.asarray(vol[:, max(0, y):min(h, y + WINDOW), max(0, x):min(w, x + WINDOW)])
    pad = ((0, 0), (max(0, -y), max(0, y + WINDOW - h)), (max(0, -x), max(0, x + WINDOW - w)))
    return np.pad(tile, pad, mode="reflect") if any(a or b for a, b in pad) else tile


def hann_core():
    w = 0.5 - 0.5 * np.cos(2 * np.pi * (np.arange(CORE) + 0.5) / CORE)
    return (w[:, None] * w[None, :]).astype(np.float32)


def predict(net, vol, stride, dev, batch):
    """vol: (16, H, W) uint8 in the order the network is to read it.  Returns the probability map (0 where nothing was
    predicted or where there is no scan data), the map of where a value was predicted, and the number of windows run."""
    _, h, w = vol.shape
    empty = (np.asarray(vol) == 0).all(0)
    kernel = hann_core()
    acc = np.zeros((h, w), np.float32)
    wsum = np.zeros((h, w), np.float32)
    starts = lambda n: sorted(set(list(range(0, n, stride)) + [max(n - CORE, 0)]))
    todo = [(y, x) for y in starts(h) for x in starts(w) if not empty[y:y + CORE, x:x + CORE].all()]
    with torch.inference_mode():
        for i in range(0, len(todo), batch):
            part = todo[i:i + batch]
            raw = np.stack([window(vol, y - EDGE, x - EDGE) for y, x in part])
            t = torch.from_numpy(raw[:, None]).to(device=dev, dtype=torch.float32)
            t.clamp_(0, 200).div_(255)
            p = net(t)[:, 0, EDGE:EDGE + CORE, EDGE:EDGE + CORE].float().sigmoid().cpu().numpy()
            for (y, x), q in zip(part, p):
                hh, ww = min(CORE, h - y), min(CORE, w - x)
                acc[y:y + hh, x:x + ww] += q[:hh, :ww] * kernel[:hh, :ww]
                wsum[y:y + hh, x:x + ww] += kernel[:hh, :ww]
    prob = np.where(wsum > 0, acc / np.maximum(wsum, 1e-12), 0).astype(np.float32)
    prob[empty] = 0
    return prob, (wsum > 0) & ~empty, len(todo)


def stats(prob, where):
    v = prob[where]
    return dict(above_half=float((v > 0.5).mean()), median=float(np.median(v)), p99=float(np.percentile(v, 99)), mean=float(v.mean()))


def main():
    global LOG
    a = sys.argv
    if len(a) < 5:
        raise SystemExit(__doc__)
    opt = dict(stride=64, batch=4, shift=0, sha256="", device="auto")
    for kv in a[5:]:
        k, _, v = kv.partition("=")
        if k not in opt:
            raise SystemExit(f"prize0211_ink: unknown setting {k!r}")
        opt[k] = type(opt[k])(v)
    stride, batch, shift = opt["stride"], opt["batch"], opt["shift"]
    if not 1 <= stride <= CORE:
        raise SystemExit("prize0211_ink: stride must be 1 to 96 (above 96 the kept parts would leave gaps)")
    out = a[3].rstrip("/")
    os.makedirs(out, exist_ok=True)
    LOG = open(f"{out}/log.txt", "w")
    layers = np.load(a[1], mmap_mode="r", allow_pickle=False)
    if layers.ndim != 3 or layers.dtype != np.uint8:
        raise SystemExit(f"prize0211_ink: {rel(a[1])} is {layers.dtype} {layers.shape}; wanted uint8 (D, H, W)")
    mask = None if a[2] == "-" else np.load(a[2], allow_pickle=False)
    D, H, W = layers.shape
    mid = D // 2
    lo = mid - BEFORE + shift                                           # fwd reads layers lo .. lo + 15, the sheet at position 8
    lo_rev = (D - 1 - mid) - BEFORE + shift                             # the same window of the flipped stack
    if min(lo, lo_rev) < 0 or max(lo, lo_rev) + PLANES > D:
        raise SystemExit(f"prize0211_ink: the 16-layer window (shift {shift:+d}) leaves the stack of {D} layers")
    auto = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
    dev = torch.device(auto if opt["device"] == "auto" else opt["device"])
    t0 = time.time()
    net, facts = load_model(a[4], opt["sha256"])
    net = net.to(dev)
    say(f"stack {rel(a[1])} {tuple(layers.shape)}, weights {facts['file']} ({facts['known_as'] or 'not a published file'}), "
        f"{facts['tensors']} tensors, {facts['parameters']:,} weights, loaded strictly in {time.time() - t0:.0f} s")
    say(f"recipe of {SOURCE}: 16 layers (sheet at position 8), clip 0..200 / 255, windows 128 keep 96, stride {stride}, Hann weights, "
        f"shift {shift:+d}, batch {batch}, device {dev}, 32-bit")
    flipped = layers[::-1]
    maps, region, run = {}, None, {}
    for d, stack, first in (("fwd", layers, lo), ("rev", flipped, lo_rev)):
        t1 = time.time()
        vol = np.ascontiguousarray(stack[first:first + PLANES])
        prob, done, n = predict(net, vol, stride, dev, batch)
        if region is None:
            region = done & (mask == 1) if mask is not None else done
        maps[d] = prob
        run[d] = dict(stats(prob, region), windows=n, seconds=round(time.time() - t1, 1),
                      layers_read=[int(first), int(first + PLANES - 1)] if d == "fwd" else [int(D - 1 - first), int(D - 1 - (first + PLANES - 1))])
        np.save(f"{out}/mean_{d}.npy", prob)
        Image.fromarray((np.clip(prob, 0, 1) * 255).astype(np.uint8)).save(f"{out}/mean_{d}.png")
        say(f"{d}: layers {run[d]['layers_read'][0]} to {run[d]['layers_read'][1]} of the stored stack, {n} windows, {run[d]['seconds']:.0f} s; "
            f"above 0.5 {run[d]['above_half']:.2%}, median {run[d]['median']:.3f}, p99 {run[d]['p99']:.3f}")
    corr = float(np.corrcoef(maps["fwd"][region], maps["rev"][region])[0, 1])
    peak = dict(process_gb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 ** 3 if sys.platform == "darwin" else 1024 ** 2), 2))
    if dev.type == "mps":
        peak["mps_driver_gb"] = round(torch.mps.driver_allocated_memory() / 1024 ** 3, 2)
    summary = dict(stack=rel(a[1]), mask=None if mask is None else rel(a[2]), counted_pixels=int(region.sum()),
                   model=facts, source=SOURCE,
                   recipe=dict(planes=PLANES, sheet_at=BEFORE, layer_spacing_voxels=1, clip=[0, 200], divide_by=255, window=WINDOW, kept=CORE,
                               stride=stride, blend="Hann weight on the kept 96 x 96, probabilities averaged", test_time_averaging="none",
                               shift=shift, arithmetic="float32", device=str(dev), batch=batch),
                   mean_fwd={k: run["fwd"][k] for k in ("above_half", "median", "p99", "mean")},
                   mean_rev={k: run["rev"][k] for k in ("above_half", "median", "p99", "mean")},
                   runs=run, mean_maps_correlation_fwd_rev=corr, peak_memory=peak, seconds=round(time.time() - t0, 1))
    json.dump(summary, open(f"{out}/summary.json", "w"), indent=1)
    say(f"map: above 0.5 fwd {run['fwd']['above_half']:.2%} rev {run['rev']['above_half']:.2%}; p99 fwd {run['fwd']['p99']:.3f} rev {run['rev']['p99']:.3f}; "
        f"fwd and rev maps correlate {corr:+.2f}; peak memory {peak}; {time.time() - t0:.0f} s")
    LOG.close()


if __name__ == "__main__":
    main()
