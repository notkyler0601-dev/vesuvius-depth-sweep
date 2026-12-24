"""Is a square's flat picture a true view of the face it reads, or its mirror image?

  true_view.py <square dir> [...]

Writing is read looking at the written face from outside.  A flat picture (columns to the right, rows downwards) is a
true view of a face when "right x down" points away from the viewer, into the sheet; else it is the mirror image.
The directions are taken from the square's own scan coordinates (xyz.npz), so the answer does not rest on a rule
of thumb: for a patch made with SCROLL_SWAP=xy (file SWAPPED_XY.txt in the patch folder or its run folder) the file's y is scan x and
its x scan y, and the two are put back first.  fwd reads the face towards larger file y, rev the other face.
Prints one line per square: which face is a true view as rendered, and which needs a left-right flip.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from facing import swapped_patch  # noqa: E402

for d in sys.argv[1:]:
    d = d.rstrip("/")
    X = np.load(d + "/xyz.npz"); m = np.load(d + "/mask.npy") == 1
    patch = os.path.dirname(os.path.dirname(d))
    swapped = swapped_patch(patch)
    fz, fy, fx = X["z"].astype(float), X["y"].astype(float), X["x"].astype(float)
    # real scan coordinates (z, y, x)
    P = np.stack([fz, fx, fy] if swapped else [fz, fy, fx], axis=-1)
    ok = m & np.isfinite(P).all(-1)
    s = 16
    dcol = (P[:, s:] - P[:, :-s]); okc = ok[:, s:] & ok[:, :-s]
    drow = (P[s:, :] - P[:-s, :]); okr = ok[s:, :] & ok[:-s, :]
    e_col = dcol[okc].mean(0); e_row = drow[okr].mean(0)
    e_col /= np.linalg.norm(e_col); e_row /= np.linalg.norm(e_row)
    # components are (z, y, x); cross product in a right-handed (x, y, z) frame
    to_xyz = lambda v: np.array([v[2], v[1], v[0]])
    c = np.cross(to_xyz(e_col), to_xyz(e_row))          # "right x down"
    # outward normal of the fwd face: towards larger file y = real x when swapped, real y otherwise
    n_fwd = np.array([1.0, 0, 0]) if swapped else np.array([0, 1.0, 0])
    into = float(np.dot(c, -n_fwd))                      # > 0: right x down points into the sheet seen from the fwd side
    fwd_true = into > 0
    name = "/".join(d.split("/")[-4:])
    print(f"{name}: {'made with the sideways switch; ' if swapped else ''}columns run along ({'z' if abs(e_col[0]) > 0.7 else 'y' if abs(e_col[1]) > 0.7 else 'x'} {'+' if e_col[np.argmax(np.abs(e_col))] > 0 else '-'}), rows along ({'z' if abs(e_row[0]) > 0.7 else 'y' if abs(e_row[1]) > 0.7 else 'x'} {'+' if e_row[np.argmax(np.abs(e_row))] > 0 else '-'}); "
          f"fwd is {'a true view' if fwd_true else 'a MIRROR image'} as rendered, rev is {'a MIRROR image' if fwd_true else 'a true view'} as rendered  (|check| {abs(into):.2f})")
