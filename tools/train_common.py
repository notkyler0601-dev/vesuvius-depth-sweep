"""Shared pieces of the tools/train_*.py scripts: fine-tuning the ink models on one graphics card.

Nothing here runs on its own.  The scripts that use it:
    train_predict.py        window_ink.py on a CUDA card (same code, same output files)
    train_infer_check.py    compares such a run with a run made on another machine
    train_bench.py          peak memory and seconds per step of one full fine-tuning step
    train_finetune.py       fine-tunes one checkpoint on a flat stack with a spatial hold-out
    train_holdout_eval.py   scores checkpoints on the part of the stack that training never saw
    train_tiles_compare.py  base model against fine-tuned model on rendered tiles, as pictures and numbers

What is taken from the official code in vendor/villa, unchanged: the settings reader (InkConfig), the network builder
(make_model), the weight loader (load_model_state), the loss (create_loss: Dice + cross-entropy with smoothed
targets) and the optimiser factory.  What is written here: reading a checkpoint in the safe mode, cutting training
tiles out of one flat stack, labels from a published prediction picture, the warm-up + cosine learning-rate
schedule (the official formula, written out) and one training step.

Checkpoints are only ever opened with torch.load(..., weights_only=True): arrays of numbers and plain values, no
code from the file is run.  A checkpoint written by save_checkpoint() has the same three entries as the published
ones ("model", "config", "step"), so tools/window_ink.py reads it as it is.

Run every script as  <python of the ink environment> -I -u tools/train_....py ...
"""
import contextlib
import io
import json
import os
import resource
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)                                                 # our own tools folder (the -I flag leaves it out)
from ink_infer import InkConfig, load_model_state, make_model, robust_norm  # noqa: E402  (also puts vendor/villa on the path)

PLAIN_LOSS = {"bce_label_smoothing": 0.5, "dice_label_smoothing": 0.0}   # the entry the official checkpoints carry
GB = float(2 ** 30)


def say(*a):
    print(*a, flush=True)


def kv_args(argv, defaults):
    """Splits a command line into plain arguments and key=value options (only keys named in defaults count as options)."""
    plain, opt = [], dict(defaults)
    for item in argv:
        k, sep, v = item.partition("=")
        if sep and k in defaults:
            opt[k] = v
        else:
            plain.append(item)
    return plain, opt


def set_threads(n=8):
    """Keeps this process to n CPU threads (set the *_NUM_THREADS variables to the same number before starting)."""
    torch.set_num_threads(int(n))
    with contextlib.suppress(RuntimeError):
        torch.set_num_interop_threads(2)


def device():
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def peak_rss_gb():
    """Largest amount of system memory this process has held (Linux reports kB, macOS bytes)."""
    v = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return v / (GB if sys.platform == "darwin" else 2 ** 20)


def gpu_guard(limit_gb=14.0):
    """Caps this process so that the card as a whole stays under limit_gb, whatever else is using it.

    Reads how much of the card is in use right now (the desktop, other programs, this process's own start-up cost)
    and allows PyTorch only the rest up to the limit.  A step that needs more then fails with an ordinary
    out-of-memory error inside this process instead of squeezing the desktop.  Returns the numbers, or None when
    there is no CUDA card."""
    if not torch.cuda.is_available():
        return None
    torch.cuda.init()
    free, total = torch.cuda.mem_get_info()
    used_before = total - free
    budget = float(limit_gb) * GB - used_before
    if budget < 1.0 * GB:
        raise SystemExit(f"train: {used_before / GB:.2f} GB of the card is already in use; less than 1 GB is left under the {limit_gb} GB limit")
    torch.cuda.set_per_process_memory_fraction(min(budget / total, 1.0))
    return dict(card=torch.cuda.get_device_name(0), card_total_gb=total / GB, card_used_before_gb=used_before / GB,
                limit_gb=float(limit_gb), budget_gb=budget / GB)


def gpu_now():
    """Peak memory of this process's tensors, and how much of the whole card is in use at this moment."""
    if not torch.cuda.is_available():
        return {}
    free, total = torch.cuda.mem_get_info()
    return dict(peak_allocated_gb=torch.cuda.max_memory_allocated() / GB, peak_reserved_gb=torch.cuda.max_memory_reserved() / GB,
                card_used_gb=(total - free) / GB)


def load_net(path):
    """Opens a checkpoint in the safe mode and builds the official network from the settings stored in it.

    Returns (model on the CPU, typed settings, the settings exactly as stored, step, loss_replaced).  The one
    case where the stored settings are not used as they are is the one tools/window_ink_lossshim.py describes: a
    training loss the official reader does not know (Reader V4).  Then, and only then, the "loss" entry is replaced
    by the plain official one, and loss_replaced is True.  Every tensor of the network must come from the file and
    the file must hold no other tensor, or the checkpoint is refused."""
    ck = torch.load(path, map_location="cpu", weights_only=True)        # weights_only: nothing in the file is executed
    raw = ck["config"]
    replaced = False
    try:
        cfg = InkConfig.from_mapping(raw)
    except ValueError as e:
        if "Unsupported loss term" not in str(e):
            raise
        cfg = InkConfig.from_mapping({**raw, "loss": dict(PLAIN_LOSS)})
        replaced = True
    with contextlib.redirect_stdout(io.StringIO()):
        model = make_model(cfg)
    load_model_state(model, ck["model"])
    strip = lambda k: k[len("module."):] if k.startswith("module.") else k
    have, want = {strip(k) for k in ck["model"].keys()}, {strip(k) for k in model.state_dict().keys()}
    if have != want:
        raise SystemExit(f"train: {path} does not match the official network ({len(want - have)} tensors missing, {len(have - want)} unexpected); not used.")
    return model, cfg, raw, int(ck.get("step", -1)), replaced


def save_checkpoint(path, model, raw_config, step, note):
    """Writes a checkpoint that torch.load(weights_only=True) and tools/window_ink.py can read: the weights, the
    settings of the checkpoint it started from (unchanged, so the same network is built), the step, and a plain
    dictionary saying how it was made."""
    state = {k: v.detach().to("cpu") for k, v in model.state_dict().items()}
    tmp = path + ".part"
    torch.save({"model": state, "config": raw_config, "step": int(step), "train_note": note}, tmp)
    os.replace(tmp, path)


def unwrap(out):
    """The network returns {"ink": logits}; older variants a list.  Gives the logits, (batch, 1, height, width)."""
    if isinstance(out, dict):
        out = out["ink"]
    if isinstance(out, (list, tuple)):
        out = out[0]
    return out


def normalise(x_u8, dev):
    """uint8 tiles (batch, depth, P, P) -> the network's input (batch, 1, depth, P, P): the per-tile robust
    normalisation of tools/ink_infer.py, one tile at a time so that a tile's values never depend on its batch."""
    x = x_u8.to(dev, non_blocking=True).float()
    with torch.no_grad():
        x = torch.cat([robust_norm(x[i:i + 1]) for i in range(x.shape[0])])
    return x[:, None]


# ----------------------------------------------------------------------------------------------------------------------
# data: one flat stack, labels from a published prediction picture

def read_picture(path):
    """An 8-bit prediction picture (value / 255 = the model's output) as a uint8 array."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    return np.asarray(Image.open(path))


def make_labels(target_u8, mask, lo=0.4, hi=0.6):
    """Labels from a published prediction picture, which is another model's output and not a human reading.

    ink = 1 where the picture is above hi, 0 where it is below lo.  Pixels between lo and hi (the picture is not
    sure) and pixels where the stack holds no data are ignored by the loss.  Returns (label, ignore), both uint8."""
    p = target_u8.astype(np.float32) / 255.0
    label = (p > hi).astype(np.uint8)
    ignore = ((mask != 1) | ((p >= lo) & (p <= hi))).astype(np.uint8)
    return label, ignore


def window_lo(n_layers, depth, centre):
    """First layer of the depth-layer window whose middle sits `centre` layers from the middle of the stack."""
    lo = n_layers // 2 + int(centre) - depth // 2
    if lo < 0 or lo + depth > n_layers:
        raise ValueError(f"a {depth}-layer window at centre {centre:+d} leaves the {n_layers}-layer stack")
    return lo


def sample_batch(rng, layers, mask, label, ignore, cols, P, batch, depth, jitter=2, augment=True, min_data=0.5, reverse=False):
    """Cuts `batch` random training tiles whose columns lie wholly inside cols = (c0, c1).

    A tile is kept when at least min_data of it holds data (the rule prediction uses to skip empty tiles).  The
    depth window is moved by up to +-jitter layers, as in the checkpoints' own training settings.  augment = random
    mirror and quarter turns in the plane of the sheet; the order of the layers is never changed unless reverse is
    set (for stacks stored the other way up).  Returns x uint8 (batch, depth, P, P) and y float32 (batch, 2, P, P),
    y[:, 0] the label and y[:, 1] the ignore map, which is the form the official loss takes."""
    c0, c1 = cols
    H = layers.shape[1]
    xs, ys = [], []
    tries = 0
    while len(xs) < batch:
        tries += 1
        if tries > 5000 * batch:
            raise RuntimeError("sample_batch: could not find tiles with enough data inside the given columns")
        y = int(rng.integers(0, H - P + 1))
        x = int(rng.integers(c0, c1 - P + 1))
        if mask[y:y + P, x:x + P].mean() < min_data:
            continue
        lo = window_lo(layers.shape[0], depth, int(rng.integers(-jitter, jitter + 1)) if jitter else 0)
        v = np.array(layers[lo:lo + depth, y:y + P, x:x + P])
        if reverse:
            v = v[::-1]
        t = np.stack([label[y:y + P, x:x + P], ignore[y:y + P, x:x + P]]).astype(np.float32)
        if augment:
            if rng.random() < 0.5:
                v, t = v[:, ::-1], t[:, ::-1]
            if rng.random() < 0.5:
                v, t = v[:, :, ::-1], t[:, :, ::-1]
            k = int(rng.integers(0, 4))
            if k:
                v, t = np.rot90(v, k, axes=(1, 2)), np.rot90(t, k, axes=(1, 2))
        xs.append(np.ascontiguousarray(v))
        ys.append(np.ascontiguousarray(t))
    return torch.from_numpy(np.stack(xs)), torch.from_numpy(np.stack(ys))


def grid_tiles(mask, cols, P, min_data=0.5):
    """Fixed tiles side by side (no overlap except at the far edges) inside cols, for the quick check during training."""
    c0, c1 = cols
    H = mask.shape[0]
    pos = lambda a, b: sorted(set(list(range(a, max(b - P, a) + 1, P)) + [max(b - P, a)]))
    return [(y, x) for y in pos(0, H) for x in pos(c0, c1) if mask[y:y + P, x:x + P].mean() >= min_data]


# ----------------------------------------------------------------------------------------------------------------------
# one training step, as the official loop does it

def make_optimizer(model, raw_config, name="own", lr=None):
    """The official optimiser factory with the checkpoint's own settings (name, weight decay; SGD with momentum 0.99
    and Nesterov as the official defaults), on the parameters that are still trainable."""
    from vesuvius.models.training.optimizers import create_optimizer
    params = [p for p in model.parameters() if p.requires_grad]
    spec = dict(name=str(raw_config.get("optimizer", "sgd")) if name == "own" else name,
                learning_rate=float(raw_config.get("learning_rate", 0.003)) if lr is None else float(lr),
                weight_decay=float(raw_config.get("weight_decay", 3e-5)),
                momentum=float(raw_config.get("optimizer_momentum", 0.99)), nesterov=bool(raw_config.get("optimizer_nesterov", True)))
    return create_optimizer(spec, params), spec


def make_schedule(optimizer, lr, steps, warmup):
    """Linear warm-up from zero, then half a cosine down to zero: the schedule named in every checkpoint's settings
    ("diffusers_cosine_warmup").  The formula is the one in vendor/villa (vesuvius/models/training/lr_schedulers.py),
    written out here because that file also imports a package that the ink environment does not have."""
    import math
    steps, warmup = int(steps), int(warmup)

    def factor(step):
        if step < warmup:
            return float(step) / float(max(1, warmup))
        progress = float(step - warmup) / float(max(1, steps - warmup))
        return max(0.0, 0.5 * (1.0 + math.cos(math.pi * progress)))

    return torch.optim.lr_scheduler.LambdaLR(optimizer, factor)


def make_loss(cfg):
    from vesuvius.ink_detection.training.losses import create_loss
    return create_loss(cfg)


def freeze(model, what):
    """what = none | stem | encoder.  stem: the 3D part that reads the 17 layers stays as it is.  encoder: the 3D part
    and the downward half of the 2D network stay as they are, only the upward half learns."""
    if what in ("stem", "encoder"):
        for p in model.depth_fusion.parameters():
            p.requires_grad = False
    if what == "encoder":
        for p in model.shared_encoder.parameters():
            p.requires_grad = False
    if what not in ("none", "stem", "encoder"):
        raise SystemExit(f"train: freeze={what} is not one of none, stem, encoder")
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


AMP = {"fp32": None, "fp16": torch.float16, "bf16": torch.bfloat16}


def make_scaler(precision, dev):
    """fp16 needs gradient scaling (what the official loop gets from its 'fp16' setting); fp32 and bf16 do not."""
    return torch.amp.GradScaler(dev.type) if precision == "fp16" and dev.type == "cuda" else None


def forward_loss(model, loss_fn, x_u8, y, precision, dev):
    """Forward pass under the chosen precision, loss in 32-bit on the logits, as in the official loop."""
    x = normalise(x_u8, dev)
    y = y.to(dev, non_blocking=True)
    if AMP[precision] is None:
        out = unwrap(model(x))
    else:
        with torch.autocast(dev.type, dtype=AMP[precision]):
            out = unwrap(model(x))
    out = out.float()
    if out.shape[-2:] != y.shape[-2:]:
        y = F.interpolate(y, size=out.shape[-2:], mode="nearest")
    return loss_fn(out, y), out, y


def train_step(model, loss_fn, optimizer, scaler, x_u8, y, precision, dev, grad_clip=1.0):
    """One optimiser step on one batch.  Returns the loss as a number.  Stops on a loss that is not finite."""
    loss, _, _ = forward_loss(model, loss_fn, x_u8, y, precision, dev)
    if not bool(torch.isfinite(loss)):
        raise RuntimeError("train_step: the loss is not a finite number")
    optimizer.zero_grad(set_to_none=True)
    params = [p for p in model.parameters() if p.requires_grad]
    if scaler is not None:
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        if grad_clip:
            torch.nn.utils.clip_grad_norm_(params, grad_clip)
        scaler.step(optimizer)
        scaler.update()
    else:
        loss.backward()
        if grad_clip:
            torch.nn.utils.clip_grad_norm_(params, grad_clip)
        optimizer.step()
    return float(loss.detach())


# ----------------------------------------------------------------------------------------------------------------------
# scores against a published picture

def auc(score, pos, neg, n=400_000, seed=0):
    """Chance that a random pos pixel has a higher score than a random neg pixel (ties count half).  The same
    definition as tools/control_compare.py: 0.5 = no relation, 1 = perfect."""
    rng = np.random.default_rng(seed)
    a, b = score[pos], score[neg]
    if a.size == 0 or b.size == 0:
        return float("nan")
    if a.size > n:
        a = rng.choice(a, n, replace=False)
    if b.size > n:
        b = rng.choice(b, n, replace=False)
    both = np.concatenate([a, b])
    order = both.argsort(kind="mergesort")
    ranks = np.empty(both.size, np.float64)
    ranks[order] = np.arange(1, both.size + 1)
    s = both[order]
    start = np.flatnonzero(np.r_[True, s[1:] != s[:-1]])
    end = np.r_[start[1:], s.size]
    mean_rank = (start + 1 + end) / 2.0
    ranks[order] = np.repeat(mean_rank, end - start)
    return float((ranks[:a.size].sum() - a.size * (a.size + 1) / 2.0) / (a.size * b.size))


def scores(prob, target_u8, where, lo=0.4, hi=0.6):
    """How close a prediction is to a published picture on the pixels in `where`.

    correlation: plain correlation of the two maps.  auc: published ink = the picture's brightest 5% in `where`,
    background = its darker half (as tools/control_compare.py).  dice, precision, recall: ours above 0.5 against
    the picture above hi, counted where the picture is sure (outside lo..hi).  dice_best: the same Dice with our
    cut-off moved to wherever between 0.30 and 0.70 it scores highest, so that a map which draws the same shapes
    but is less generous is not marked down for that.  bce: plain cross-entropy against those sure labels.
    above_half: share of `where` with our value above 0.5."""
    t = target_u8.astype(np.float32)[where] / 255.0
    p = prob[where].astype(np.float32)
    out = dict(pixels=int(p.size), above_half=float((p > 0.5).mean()), target_above_half=float((t > 0.5).mean()),
               correlation=float(np.corrcoef(p, t)[0, 1]) if p.size > 1 and p.std() > 0 and t.std() > 0 else float("nan"),
               mean_abs_difference=float(np.abs(p - t).mean()))
    thr = np.percentile(t, 95)
    out["auc"] = auc(p, t >= thr, t <= np.median(t))
    sure = (t < lo) | (t > hi)
    lab = t[sure] > hi
    hit = p[sure] > 0.5
    tp, fp, fn = float((hit & lab).sum()), float((hit & ~lab).sum()), float((~hit & lab).sum())
    out["dice"] = 2 * tp / max(2 * tp + fp + fn, 1.0)
    out["precision"] = tp / max(tp + fp, 1.0)
    out["recall"] = tp / max(tp + fn, 1.0)
    best = (-1.0, 0.5)                                                      # the same Dice with the cut-off that suits this map best:
    ps, n_lab = p[sure], float(lab.sum())                                   # separates "draws the same shapes" from "is more or less generous"
    for thr in np.arange(0.30, 0.701, 0.02):
        h = ps > thr
        tp_t = float((h & lab).sum())
        d = 2 * tp_t / max(float(h.sum()) + n_lab, 1.0)
        if d > best[0]:
            best = (d, float(thr))
    out["dice_best"], out["dice_best_cutoff"] = best
    q = np.clip(p[sure], 1e-6, 1 - 1e-6)
    out["bce"] = float(-(np.where(lab, np.log(q), np.log(1 - q))).mean())
    out["sure_share"] = float(sure.mean())
    out["target_ink_share_of_sure"] = float(lab.mean())
    return out


def write_json(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1)


def stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")
