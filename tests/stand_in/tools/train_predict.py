"""A stand-in for tools/train_predict.py, for tests/run.sh only: no weights, no graphics card, a second a square.

It is NOT an ink model.  It takes the same arguments and writes the same files, and it lights a pixel where the 17
layers it is given are brighter just behind their middle than just before it, compared with the rest of the square.
tests/tiny_scroll.py paints its letters on one side of the papyrus, so this answers near one depth and in one layer
order only.  That is all the test needs: if the tools cut, order or place the layers wrongly, it sees nothing.
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

DEPTH = 17


def answer(window, mask):
    v = ndi.uniform_filter(window[10:13].astype(np.float32).mean(0) - window[4:7].astype(np.float32).mean(0), 5)
    v -= np.median(v[mask])
    return np.where(mask, 1.0 / (1.0 + np.exp(-(v - 25.0) / 6.0)), 0.0)


def main():
    layers, mask, out, ck, centres = np.load(sys.argv[1], mmap_mode="r"), np.load(sys.argv[2]) == 1, sys.argv[3], sys.argv[4], sys.argv[5]
    name = os.path.basename(ck)[:-len(".pth")]
    if name.startswith("step-"):                    # the naming rule of tools/window_ink.py
        name = os.path.basename(os.path.dirname(ck)) + "_" + name
    os.makedirs(f"{out}/pred", exist_ok=True)
    mid, runs = layers.shape[0] // 2, []
    for c in (int(v) for v in centres.split(",")):
        lo = mid + c - DEPTH // 2
        assert lo >= 0 and lo + DEPTH <= layers.shape[0], f"the window of centre {c} leaves the stack"
        for order in ("fwd", "rev"):
            w = np.asarray(layers[lo:lo + DEPTH])
            p = answer(w[::-1] if order == "rev" else w, mask)
            Image.fromarray((p * 255).astype(np.uint8)).save(f"{out}/pred/{name}_c{c:+d}_{order}.png")
            runs.append(dict(centre=c, order=order, above_half=float((p[mask] > 0.5).mean())))
    json.dump(dict(stand_in=True, runs=runs), open(f"{out}/summary.json", "w"), indent=1)


if __name__ == "__main__":
    main()
