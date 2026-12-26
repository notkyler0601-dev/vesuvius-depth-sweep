"""A stand-in for tools/prize0211_ink.py, for tests/run.sh only: no weights, no graphics card.  It is NOT an ink model.

It takes the same arguments and writes the same files in the same order (the two maps, then summary.json), with the
answer of the other stand-in (train_predict.py).  Like the real one it looks at 16 layers with the sheet at place 8, moved by
shift=, once in the stored stack ("fwd") and once in the stack turned round ("rev").
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from train_predict import answer  # noqa: E402

PLANES, BEFORE = 16, 8


def main():
    layers, mask, out = np.load(sys.argv[1], mmap_mode="r"), np.load(sys.argv[2]) == 1, sys.argv[3]
    shift = int(dict(v.split("=", 1) for v in sys.argv[5:])["shift"])
    os.makedirs(out, exist_ok=True)
    D = layers.shape[0]
    for order, stack, mid in (("fwd", layers, D // 2), ("rev", layers[::-1], D - 1 - D // 2)):
        lo = mid - BEFORE + shift
        assert lo >= 0 and lo + PLANES <= D, f"the window at shift {shift} leaves the stack"
        np.save(f"{out}/mean_{order}.npy", answer(np.asarray(stack[lo:lo + PLANES]), mask).astype(np.float32))
    json.dump(dict(stand_in=True, shift=shift), open(f"{out}/summary.json", "w"))


if __name__ == "__main__":
    main()
