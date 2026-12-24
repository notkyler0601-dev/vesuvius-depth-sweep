"""Moves a stack of layers that is already rendered from one Paganin strength to another, without the projections.

  vctomo_refilter.py <composite folder> <out folder> <from delta/beta> <to delta/beta> [energy_kev=116] [distance_m=1.1919883738942316]
                     [pixel_um=8.64] [pad=16] [us_from=<coeff>] [us_to=<coeff>] [us_sigma=1.2]

Why this can work.  The reconstruction tool applies the phase filter to every projection as one fixed blur,
H = 1 / (1 + pfact (2 - cos f0 - cos f1)) with pfact = 2 (l / 2 pi)^2 and l^2 = pi lambda D delta/beta in pixels
(src/core/filters.cpp of the organisers' vc_tomography).  For an object that takes little out of the beam the steps
after it are linear, and a blur that is the same in every projection is the same blur of the finished volume in all
three directions.  So a volume made with one strength should be turned into a volume made with another by multiplying
its spectrum with H_to / H_from.  This tool does that on the 33 layers along a surface (one voxel apart, one voxel a
pixel), with the filter taken round in all directions: 1 + pfact (1 - cos |k|), |k| held at pi beyond it.  It is a
first-order statement; how well it holds is measured against the tool's own rebuilds, not assumed.

The unsharp mask of the published chain is a fixed filter of the same kind, applied in the same pass:
U = (1 + coeff) - coeff G(f0) G(f1), G the transform of a Gaussian of us_sigma pixels (apply_unsharp in the same
file; the published volumes have coeff 4, sigma 1.2).  us_from and us_to move a stack from one coefficient to another
in the same way (multiply by U_to / U_from, G taken round in all directions); left out, the mask is not touched.

<composite folder>  a folder of vc_tomography_composite (composite.json, mask.png, layers/NN_offset+O.tif, float32)
<out folder>        gets the same files with the layers refiltered, so that tools/vctomo_square.py reads it as it is
pad                 layers and pixels added on every side by mirroring before the transform, taken off again after

Pixels without data are filled with the layer's mean before the transform and set back to no data after it.  Going
to a stronger filter (a blur) is unreliable within about a dozen pixels of the piece's edge and in the outermost
layers; going to a weaker one (a sharpening) reaches only a pixel or two.

Run as  .venv/bin/python -I tools/vctomo_refilter.py ...
"""
import glob
import json
import os
import shutil
import sys

import numpy as np
import tifffile


def pfact(db, energy_kev, distance_m, pixel_um):
    lam_um = 1.239842e-3 / energy_kev
    l2 = lam_um * distance_m * 1.0e6 * db * np.pi / pixel_um ** 2          # (l / px)^2
    return 2.0 * l2 / (2 * np.pi) ** 2


def response(shape, pf):
    k = np.meshgrid(*[2 * np.pi * np.fft.fftfreq(n) for n in shape[:-1]] + [2 * np.pi * np.fft.rfftfreq(shape[-1])], indexing="ij", sparse=True)
    kk = np.minimum(np.sqrt(sum(x * x for x in k)), np.pi)
    return 1.0 + pf * (1.0 - np.cos(kk))                                     # 1 / H


def unsharp(shape, coeff, sigma):
    """(1 + coeff) - coeff G(|k|): G is the transform of the tool's own sampled, normalised Gaussian, taken at the radius."""
    k = np.meshgrid(*[2 * np.pi * np.fft.fftfreq(n) for n in shape[:-1]] + [2 * np.pi * np.fft.rfftfreq(shape[-1])], indexing="ij", sparse=True)
    kk = np.minimum(np.sqrt(sum(x * x for x in k)), np.pi)
    i = np.arange(1, 40)
    w = np.exp(-np.minimum(i * i / (2.0 * sigma * sigma), 100.0))
    G = (1.0 + 2.0 * sum(wi * np.cos(kk * ii) for wi, ii in zip(w, i))) / (1.0 + 2.0 * w.sum())
    return (1.0 + coeff) - coeff * G


def main():
    a = [v for v in sys.argv[1:] if "=" not in v]
    o = dict(energy_kev="116", distance_m="1.1919883738942316", pixel_um="8.64", pad="16", us_from="0", us_to="0", us_sigma="1.2")
    o.update(v.split("=", 1) for v in sys.argv[1:] if "=" in v)
    if len(a) != 4:
        raise SystemExit(__doc__)
    src, out, d0, d1 = a[0].rstrip("/"), a[1].rstrip("/"), float(a[2]), float(a[3])
    e, dist, px, pad = float(o["energy_kev"]), float(o["distance_m"]), float(o["pixel_um"]), int(o["pad"])
    files = sorted(glob.glob(f"{src}/layers/*.tif"))
    L = np.stack([tifffile.imread(f).astype(np.float32) for f in files])
    bad = ~np.isfinite(L)
    for i in range(L.shape[0]):
        L[i][bad[i]] = L[i][~bad[i]].mean() if (~bad[i]).any() else 0.0
    P = np.pad(L, pad, mode="reflect")
    inv0, inv1 = response(P.shape, pfact(d0, e, dist, px)), response(P.shape, pfact(d1, e, dist, px))
    ratio = inv0 / inv1
    u0, u1, us = float(o["us_from"]), float(o["us_to"]), float(o["us_sigma"])
    if u0 != u1:
        ratio = ratio * unsharp(P.shape, u1, us) / unsharp(P.shape, u0, us)
    F = np.fft.irfftn(np.fft.rfftn(P) * ratio, s=P.shape, axes=(0, 1, 2)).astype(np.float32)[pad:-pad, pad:-pad, pad:-pad]
    F[bad] = np.nan
    os.makedirs(f"{out}/layers", exist_ok=True)
    for f, x in zip(files, F):
        tifffile.imwrite(f"{out}/layers/{os.path.basename(f)}", x)
    shutil.copy(f"{src}/mask.png", f"{out}/mask.png")
    c = json.load(open(f"{src}/composite.json"))
    c["refiltered_by_vctomo_refilter"] = dict(source=os.path.basename(src), from_delta_beta=d0, to_delta_beta=d1, pfact_from=pfact(d0, e, dist, px), pfact_to=pfact(d1, e, dist, px),
                                              energy_kev=e, distance_m=dist, pixel_um=px, pad=pad, unsharp_coeff_from=u0, unsharp_coeff_to=u1, unsharp_sigma=us)
    json.dump(c, open(f"{out}/composite.json", "w"))
    mid = L.shape[0] // 2
    print(f"{os.path.basename(src)} -> {os.path.basename(out)}: delta/beta {d0:g} to {d1:g} (pfact {pfact(d0, e, dist, px):.2f} to {pfact(d1, e, dist, px):.2f}){f', unsharp coeff {u0:g} to {u1:g}' if u0 != u1 else ''}; "
          f"sheet layer spread {np.nanstd(np.where(bad[mid], np.nan, L[mid])):.4g} before, {np.nanstd(F[mid]):.4g} after")


if __name__ == "__main__":
    main()
