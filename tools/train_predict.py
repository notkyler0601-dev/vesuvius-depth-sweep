"""tools/window_ink.py on whatever card this machine has (CUDA, then MPS, then the CPU), for any checkpoint the
train_ scripts can load, fine-tuned ones included.

  train_predict.py <layers.npy> <mask.npy | -> <out_dir> <checkpoints> [centres=-6,-4,-2,0,2,4,6] [stride=64] [batch=32]

Same arguments, same prediction code and the same output files as tools/window_ink.py: this file imports that
module and calls its main().  Two of its functions are replaced, in the way tools/window_ink_lossshim.py replaces
one:

  load_model   uses train_common.load_net: the same safe loading mode, the same official network builder, the
               Reader V4 loss workaround of window_ink_lossshim.py, and the same strict check that file and network
               hold exactly the same tensors.
  predict      is window_ink.predict itself, called with this machine's best device.  window_ink.py only knows
               "mps" and "cpu", so on a CUDA machine it would silently run on the CPU.

window_ink.py still prints its own "device ..." in its first line; the line above it, printed here, is the device
really used.  On a CUDA card the process is first capped so that the whole card stays under 14 GB (LIMIT_GB in the
environment changes that).  Predictions are made in 32-bit.

Run as  <python of the ink environment> -I -u tools/train_predict.py ...
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # our own tools folder (the -I flag leaves it out)
import train_common as tc  # noqa: E402
import window_ink  # noqa: E402

DEV = tc.device()
_predict = window_ink.predict


def load_model(path, dev_ignored):
    model, cfg, _, _, replaced = tc.load_net(path)
    if replaced:
        window_ink.say(f"{os.path.basename(path)}: training loss unknown to the official reader, 'loss' entry replaced by {tc.PLAIN_LOSS} (not used for prediction)")
    return model.eval().to(DEV), int(cfg.model.crop_size[0]), int(cfg.model.crop_size[1])


def predict(model, vol, P, stride, dev_ignored, batch):
    return _predict(model, vol, P, stride, DEV, batch)


if __name__ == "__main__":
    tc.set_threads(int(os.environ.get("TRAIN_THREADS", "8")))
    guard = tc.gpu_guard(float(os.environ.get("LIMIT_GB", "14")))
    window_ink.say(f"train_predict.py: predicting on {DEV}" + (f" ({guard['card']}, {guard['card_used_before_gb']:.2f} GB in use before, budget {guard['budget_gb']:.2f} GB)" if guard else ""))
    window_ink.load_model = load_model
    window_ink.predict = predict
    window_ink.main()
    if guard:
        g = tc.gpu_now()
        window_ink.say(f"train_predict.py: peak GPU memory {g['peak_allocated_gb']:.2f} GB allocated, {g['peak_reserved_gb']:.2f} GB reserved; peak system memory {tc.peak_rss_gb():.2f} GB")
