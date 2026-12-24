"""Hecate 2.4 um (the checkpoint hecate_2.4um.pth of the organisers' Hecate release) on layer stacks rendered at 2.4 um.

  sharp_hecate.py <checkpoint> <out_dir> <name>=<stack_dir> [...] [shifts=0] [orders=fwd,rev] [batch=4]
                  [precision=bf16] [limit_gb=14] [threads=8] [gain=1]

<stack_dir>   layers.npy (uint8, layers x rows x columns, one voxel = 2.4 um between layers, the surface in layer
              layers // 2) and mask.npy, as written by tools/sharp_render.py
<out_dir>     <name>/prob_<order>_s<shift>.npy  uint8 = round(255 x probability), exactly what the model's own script
              stores; <name>/run.json
shifts        the model reads 64 planes.  Shift 0 takes the planes -32..+31 voxels from the surface; shift s moves that
              window by s planes along the stack (positive = toward higher layer numbers).  A stack of 96 layers allows
              shifts from -16 to +16.
orders        "fwd" = the stack as stored; "rev" = the 64 planes turned upside down (the script's --reverse)
gain          multiply the greys before the model sees them (clipped at 255).  The sharp volumes were stored with
              different grey windows (upper end 0.19 on PHerc1203, 0.22 on PHerc0814): the same papyrus is 1.136 times
              brighter in the first.  gain=1.136 shows a PHerc0814 stack as PHerc1203's window would have stored it,
              gain=0.88 the other way round.  Give such a run its own <name>.

The network and the tiling are NOT written here.  They are the release's own single-file runtime, hecate.py, at the
revision the catalogue pins (vendor/villa_hecate/hub/hecate.py; read through before use; it needs torch and numpy
only).  Two of its functions are called:
    load_model(checkpoint, device)   torch.load(..., weights_only=True), strict load
    predict(model, volume, output, reverse, stride, batch_size, precision)
                                     64 x 256 x 256 patches every 128 px, division by 200 without clipping, floored
                                     Hann blending, empty patches skipped, blank columns left at 0
The checkpoint's checksum is compared with the one the model hub lists before it is opened.

On an NVIDIA card the model runs in bf16 (the release's fast setting), on an Apple chip (mps) or a processor in fp32.

Run as  .venv-ink/bin/python -I -u tools/sharp_hecate.py ...
"""
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_SHA256 = "c232c18a1a86cfb91257a00db13288202bb8ae33732ba26f7291a9b8adb8da59"      # the file that was read through
CHECKPOINT_SHA256 = "fa2de3827ebd247ff2d33df1b6f899ea79d5269036cf16765997c62f0e9988c7"   # hecate_2.4um.pth, from the hub's file list
GB = 2 ** 30


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def say(*a):
    print(*a, flush=True)


def main():
    a = sys.argv
    if len(a) < 4:
        raise SystemExit(__doc__)
    ckpt, out = a[1], a[2].rstrip("/")
    opt = dict(shifts="0", orders="fwd,rev", batch=4, precision="bf16", limit_gb=14.0, threads=8, runtime="", gain=1.0)
    stacks = []
    for kv in a[3:]:
        k, v = kv.split("=", 1)
        if k in opt:
            opt[k] = type(opt[k])(v)
        else:
            stacks.append((k, v.rstrip("/")))
    runtime = opt["runtime"] or os.path.join(os.path.dirname(HERE), "vendor", "villa_hecate", "hub", "hecate.py")
    if sha256(runtime) != RUNTIME_SHA256:
        raise SystemExit(f"sharp_hecate.py: {runtime} is not the file that was read through (checksum differs); stopping.")
    if sha256(ckpt) != CHECKPOINT_SHA256:
        raise SystemExit(f"sharp_hecate.py: {ckpt} does not have the published checksum; stopping.")
    import torch
    torch.set_num_threads(opt["threads"])
    dev = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
    card = {}
    if dev == "cuda":
        free, total = torch.cuda.mem_get_info()
        used = total - free
        budget = max(0.5 * GB, opt["limit_gb"] * GB - used - 0.3 * GB)
        torch.cuda.set_per_process_memory_fraction(min(1.0, budget / total))
        card = dict(card_total_gb=round(total / GB, 2), card_used_before_gb=round(used / GB, 2), budget_gb=round(budget / GB, 2))
    spec = importlib.util.spec_from_file_location("hecate_runtime", runtime)
    hec = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hec)
    model = hec.load_model(ckpt, dev)
    say(f"sharp_hecate.py: {os.path.basename(ckpt)} on {dev} ({opt['precision'] if dev == 'cuda' else 'fp32'}), patch {model.patch_size}, divisor {model.divisor}, {card}")
    shifts = [int(s) for s in opt["shifts"].split(",")]
    orders = opt["orders"].split(",")
    os.makedirs(out, exist_ok=True)
    tmp_root = os.path.join(out, "tmp")
    os.makedirs(tmp_root, exist_ok=True)
    tempfile.tempdir = tmp_root                                   # the runtime's accumulators go here, not to /tmp
    for name, sdir in stacks:
        lay = np.load(f"{sdir}/layers.npy", mmap_mode="r")
        L, H, W = lay.shape
        c = L // 2
        os.makedirs(f"{out}/{name}", exist_ok=True)
        runs = []
        for s in shifts:
            k0 = c - 32 + s
            if k0 < 0 or k0 + 64 > L:
                say(f"   {name}: shift {s} does not fit in {L} layers, skipped")
                continue
            vol = lay[k0:k0 + 64]
            if opt["gain"] != 1.0:                                 # greys as another volume's window would have stored them
                vol = np.clip(np.rint(np.asarray(vol, np.float32) * opt["gain"]), 0, 255).astype(np.uint8)
            for order in orders:
                f = f"{out}/{name}/prob_{order}_s{s}.npy"
                if os.path.exists(f):
                    continue
                t0 = time.time()
                res = np.zeros((H, W), np.uint8)
                if dev == "cuda":
                    torch.cuda.reset_peak_memory_stats()
                hec.predict(model, vol, res, reverse=(order == "rev"), batch_size=opt["batch"], precision=opt["precision"] if dev == "cuda" else "fp32")
                np.save(f + ".part.npy", res)
                os.replace(f + ".part.npy", f)
                peak = torch.cuda.max_memory_allocated() / GB if dev == "cuda" else (torch.mps.driver_allocated_memory() / GB if dev == "mps" else 0.0)
                r = dict(name=name, shift=s, order=order, planes=[k0, k0 + 64], seconds=round(time.time() - t0, 1), lit=round(float((res > 127).mean()), 5),
                         peak_allocated_gb=round(peak, 2))
                runs.append(r)
                say(f"   {r}")
        if runs:
            old = json.load(open(f"{out}/{name}/run.json"))["runs"] if os.path.exists(f"{out}/{name}/run.json") else []
            json.dump(dict(stack=sdir, shape=[int(L), int(H), int(W)], checkpoint=os.path.basename(ckpt), device=dev, precision=opt["precision"] if dev == "cuda" else "fp32", batch=opt["batch"], gain=opt["gain"], card=card,
                           runs=old + runs), open(f"{out}/{name}/run.json", "w"), indent=1)
    if dev == "cuda":
        free, total = torch.cuda.mem_get_info()
        say(f"sharp_hecate.py: done; whole card now {(total - free) / GB:.2f} GB, peak reserved by this job {torch.cuda.max_memory_reserved() / GB:.2f} GB")


if __name__ == "__main__":
    main()
