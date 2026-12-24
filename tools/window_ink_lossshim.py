"""window_ink.py for a checkpoint whose saved training settings name a loss the vendored official code does not know.

  window_ink_lossshim.py <layers.npy> <mask.npy | -> <out_dir> <checkpoints> [centres] [stride] [batch]

Same arguments, same output files and the same prediction code as tools/window_ink.py: this file imports that module
and calls its main().  The only thing it replaces is the three-line model loader, and only for this one case:

  Reader V4 (models/reader-v4/reader-v4.pth) was trained with a loss called "BrierNNPULoss".  The official config
  reader in vendor/villa (vesuvius/ink_detection/config.py, LossConfig.from_mapping) stops with "Unsupported loss term"
  when it meets any loss name other than its own, before the network is ever built.  The loss is a training setting:
  the network builder (models/model.py, make_model) never reads it, and nothing at prediction time uses it.

What the loader here does:
  1. torch.load(path, map_location="cpu", weights_only=True)  - the same call, the same mode, no other mode is tried.
  2. InkConfig.from_mapping(config) exactly as window_ink.py.  If, and only if, that fails with "Unsupported loss term",
     it is tried once more with the "loss" entry of the settings replaced by the plain entry the official checkpoints
     carry ({"bce_label_smoothing": 0.5, "dice_label_smoothing": 0.0}).  Every other entry is left as it is.
  3. make_model(cfg) and load_model_state(model, weights) as in window_ink.py, then a strict check that every tensor
     of the official network was filled from the file and that the file holds no tensor the network does not have.
A line is printed whenever step 2 had to replace the entry.

Run as  .venv-ink/bin/python -I -u tools/window_ink_lossshim.py ...
"""
import contextlib
import io
import os
import sys

import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # our own tools folder (the -I flag leaves it out)
import window_ink  # noqa: E402
from ink_infer import InkConfig, load_model_state, make_model  # noqa: E402

PLAIN_LOSS = {"bce_label_smoothing": 0.5, "dice_label_smoothing": 0.0}


def load_model(path, dev):
    ck = torch.load(path, map_location="cpu", weights_only=True)        # weights_only: nothing in the file is executed
    config = ck["config"]
    try:
        cfg = InkConfig.from_mapping(config)
    except ValueError as e:
        if "Unsupported loss term" not in str(e):
            raise
        window_ink.say(f"{os.path.basename(path)}: the official config reader refused the training loss ({e}); "
                       f"building the network with the 'loss' entry replaced by {PLAIN_LOSS} (the loss is not used for prediction)")
        cfg = InkConfig.from_mapping({**config, "loss": dict(PLAIN_LOSS)})
    with contextlib.redirect_stdout(io.StringIO()):
        model = make_model(cfg)
    load_model_state(model, ck["model"])
    have, want = set(ck["model"].keys()), set(model.state_dict().keys())
    if have != want:
        raise SystemExit(f"window_ink_lossshim.py: {path} does not match the official network "
                         f"({len(want - have)} tensors missing, {len(have - want)} unexpected); not used.")
    return model.eval().to(dev), int(cfg.model.crop_size[0]), int(cfg.model.crop_size[1])


if __name__ == "__main__":
    window_ink.load_model = load_model
    window_ink.main()
