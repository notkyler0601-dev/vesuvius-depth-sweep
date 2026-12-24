"""Shared pieces of the v8in_ tools: the "v8-in" family of ink models (a ResNet3D-50 encoder with a 2D decoder that
reads 24 layers of a flat stack), which includes the fine-tunes made on scrolls of our own scan batch.

  models/ink-8um-v8in/                      the base model (trained on other scrolls)
  models/ink-8um-v8in-pherc1447-loo-w062/   its fine-tune on PHerc1447 (our batch)
  models/pherc0306b-ink-ahn/checkpoints/*/  fine-tunes on PHerc1447 and PHerc0306B labels (our batch)

The network definition is the repositories' own file, copied unchanged into vendor/ink8um/modeling.py at a pinned
revision (see vendor/ink8um/SOURCES.txt) and checked by its SHA-256 before it is imported.  It imports one mixin
class from huggingface_hub; an empty stand-in is given to it here, so that package is not needed and not loaded.

The weights are safetensors files.  They are read by the reader below (a JSON header and raw numbers), so nothing in
a weights file can be executed and no package is needed for it.

The recipe is the repositories' (their ink8um/inference.py, read as text, not run), redone here:
  - 24 neighbouring layers of the stack, values clipped to 0..200, times 1/255
  - tiles of 64 x 64 pixels every 21 pixels, only where the whole tile lies on rendered papyrus (some layer > 0,
    closed with a 7 x 7 ellipse)
  - 16-bit arithmetic on the card, sigmoid
  - stitching: every tile weighted by a Gaussian window (the tile spans -nsig..+nsig standard deviations, peak 1).
    The official v8-in recipe divides the weighted sum by the NUMBER of tiles on a pixel, which scales every value
    down by about a quarter; the PHerc0306B team's recipe uses nsig = 3 and divides by the sum of the weights.
    Both results are returned: "official" (weighted sum / count) and "mean" (weighted sum / sum of weights).
"""
import importlib.util
import json
import math
import os
import struct
import sys
import time
import types

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELING = os.path.join(ROOT, "vendor", "ink8um", "modeling.py")
MODELING_SHA256 = "0656550dc10556ad09f5b6c21b36c97aa97a5696f71ef4b384eada124095c109"
GB = 1024 ** 3
DTYPES = {"F32": (np.float32, 4), "F16": (np.float16, 2), "F64": (np.float64, 8), "I64": (np.int64, 8), "I32": (np.int32, 4)}


def say(*a):
    print(*a, flush=True)


def sha256_file(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 22), b""):
            h.update(part)
    return h.hexdigest()


def read_safetensors(path):
    """{name: numpy array}, metadata.  Layout: 8 bytes (header length, little endian), a JSON header (name -> dtype,
    shape, byte range), then the raw numbers.  Only plain number types are accepted; every byte range is checked."""
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        if not 2 <= n <= 50_000_000:
            raise SystemExit(f"v8in: {path} does not look like a safetensors file (header length {n})")
        header = json.loads(f.read(n).decode("utf-8"))
        data = f.read()
    meta = header.pop("__metadata__", {}) or {}
    out = {}
    for name, e in header.items():
        if e["dtype"] not in DTYPES:
            raise SystemExit(f"v8in: tensor {name} in {path} has type {e['dtype']}; not used")
        dt, size = DTYPES[e["dtype"]]
        shape = tuple(int(s) for s in e["shape"])
        count = int(np.prod(shape, dtype=np.int64)) if shape else 1
        a, b = (int(v) for v in e["data_offsets"])
        if b - a != size * count or a < 0 or b > len(data):
            raise SystemExit(f"v8in: tensor {name} in {path} is not plain data of its stated size; not used")
        out[name] = np.frombuffer(data, dtype=np.dtype(dt).newbyteorder("<"), count=count, offset=a).reshape(shape)
    return out, meta


def load_model(model_dir):
    """The network of <model_dir> (config.json + model.safetensors), loaded strictly, in evaluation mode, and facts."""
    import torch
    if sha256_file(MODELING) != MODELING_SHA256:
        raise SystemExit("v8in: vendor/ink8um/modeling.py is not the file that was read through")
    stand_in = types.ModuleType("huggingface_hub")

    class PyTorchModelHubMixin:                                       # empty stand-in: the real one downloads weights by name
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

    stand_in.PyTorchModelHubMixin = PyTorchModelHubMixin
    before = sys.modules.get("huggingface_hub")
    sys.modules["huggingface_hub"] = stand_in
    try:
        spec = importlib.util.spec_from_file_location("ink8um_modeling_vendored", MODELING)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        if before is None:
            sys.modules.pop("huggingface_hub", None)
        else:
            sys.modules["huggingface_hub"] = before
    cfg = json.load(open(f"{model_dir}/config.json"))
    net = mod.InkDetector(**cfg)
    weights, meta = read_safetensors(f"{model_dir}/model.safetensors")
    own = net.state_dict()
    if set(weights) != set(own):
        raise SystemExit(f"v8in: names differ: only in the file {sorted(set(weights) - set(own))[:5]}, only in the network {sorted(set(own) - set(weights))[:5]}")
    state = {}
    for k, v in own.items():
        w = weights[k]
        if tuple(w.shape) != tuple(v.shape):
            raise SystemExit(f"v8in: shape of {k} differs: file {w.shape}, network {tuple(v.shape)}")
        state[k] = torch.from_numpy(np.array(w)).to(v.dtype)
    net.load_state_dict(state, strict=True)
    net.eval()
    facts = dict(config=cfg, tensors=len(weights), parameters=int(sum(p.numel() for p in net.parameters())),
                 weights_sha256=sha256_file(f"{model_dir}/model.safetensors"), file_metadata=meta)
    return net, facts


def gkern(kernlen=64, nsig=1.0):
    """The stitching window: a 2D Gaussian from differences of the normal distribution, the tile spanning
    -nsig .. +nsig standard deviations; scaled to a peak of 1."""
    x = np.linspace(-nsig, nsig, kernlen + 1)
    cdf = np.array([0.5 * (1.0 + math.erf(v / math.sqrt(2.0))) for v in x])
    k = np.outer(np.diff(cdf), np.diff(cdf))
    return (k / k.max()).astype(np.float32)


ELLIPSE7 = np.array([[0, 0, 0, 1, 0, 0, 0], [0, 1, 1, 1, 1, 1, 0], [1, 1, 1, 1, 1, 1, 1], [1, 1, 1, 1, 1, 1, 1],
                     [1, 1, 1, 1, 1, 1, 1], [0, 1, 1, 1, 1, 1, 0], [0, 0, 0, 1, 0, 0, 0]], bool)


def coverage_mask(layers):
    """Where there is rendered papyrus: some layer above 0, then closed with a 7 x 7 ellipse."""
    from scipy import ndimage as ndi
    m = layers.max(0) > 0
    if m.all():
        return m
    return ndi.binary_erosion(ndi.binary_dilation(m, ELLIPSE7), ELLIPSE7, border_value=1)


def tile_positions(mask, tile=64, stride=21):
    """Top-left (y, x) of every tile lying fully inside the mask."""
    H, W = mask.shape
    integral = np.pad(mask.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    ys, xs = np.arange(0, H - tile + 1, stride), np.arange(0, W - tile + 1, stride)
    Y, X = np.meshgrid(ys, xs, indexing="ij")
    total = integral[Y + tile, X + tile] - integral[Y, X + tile] - integral[Y + tile, X] + integral[Y, X]
    ok = total == tile * tile
    return np.stack([Y[ok], X[ok]], 1)


def predict_stack(net, layers, dev, start=None, reverse=False, stride=21, batch=16, nsig=1.0):
    """Ink picture of a stack.

    layers   uint8 [D, H, W], D >= 24; with reverse=True the stack is first turned upside down
    start    index of the first of the 24 layers used, counted in the stack as given to the model (after turning);
             None = the central 24, the repositories' rule: (D - 24) // 2
    Returns dict(mean=[H, W] weighted sum / sum of weights, official=[H, W] weighted sum / number of tiles,
    covered=[H, W] bool, tiles, seconds, start)."""
    import torch
    depth, tile = int(net.in_depth), int(net.tile_size)
    L = layers[::-1] if reverse else layers
    if start is None:
        start = max(0, (L.shape[0] - depth) // 2)
    L = np.ascontiguousarray(L[start:start + depth])
    if L.shape[0] != depth:
        raise SystemExit(f"v8in: need {depth} layers from index {start}, the stack has {layers.shape[0]}")
    L = np.minimum(L, int(net.clip_max)).astype(np.uint8)
    pts = tile_positions(coverage_mask(L), tile, stride)
    H, W = L.shape[1:]
    g = torch.as_tensor(gkern(tile, nsig), device=dev)
    num = torch.zeros((H, W), dtype=torch.float32, device=dev)
    wsum = torch.zeros_like(num)
    cnt = torch.zeros_like(num)
    vol = torch.as_tensor(L, device=dev)
    t0 = time.time()
    with torch.inference_mode():
        for s in range(0, len(pts), batch):
            part = pts[s:s + batch]
            x = torch.stack([vol[:, y:y + tile, x_:x_ + tile] for y, x_ in part]).float().mul_(np.float32(1.0 / 255.0))
            with torch.autocast(device_type="cuda", enabled=dev.type == "cuda"):
                logits = net(x)
            p = torch.sigmoid(logits.float())[:, 0]
            for j, (y, x_) in enumerate(part):
                num[y:y + tile, x_:x_ + tile] += p[j] * g
                wsum[y:y + tile, x_:x_ + tile] += g
                cnt[y:y + tile, x_:x_ + tile] += 1.0
    if dev.type == "cuda":
        torch.cuda.synchronize()
    mean = torch.where(wsum > 0, num / wsum.clamp_min(1e-12), torch.zeros_like(num)).clamp(0, 1)
    official = torch.where(cnt > 0, num / cnt.clamp_min(1), torch.zeros_like(num)).clamp(0, 1)
    return dict(mean=mean.cpu().numpy(), official=official.cpu().numpy(), covered=(cnt > 0).cpu().numpy(), tiles=int(len(pts)),
                seconds=time.time() - t0, start=int(start))


def gpu_guard(limit_gb):
    """Keeps the whole card under limit_gb: this job may take what is left under the line, less 0.3 GB."""
    import torch
    if not torch.cuda.is_available():
        return dict(device="cpu")
    free, total = torch.cuda.mem_get_info()
    used = total - free
    budget = max(0.5 * GB, limit_gb * GB - used - 0.3 * GB)
    torch.cuda.set_per_process_memory_fraction(min(1.0, budget / total))
    return dict(card_total_gb=total / GB, card_used_before_gb=used / GB, limit_gb=limit_gb, budget_gb=budget / GB)
