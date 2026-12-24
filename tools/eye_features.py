"""Can any simple picture of the papyrus show the control's ink to the eye?

    python -I -u tools/eye_features.py [out_dir=out/look/eye]

On the PHerc0343 control squares (our own renders, 33 layers each) the published Argus V3 and Reader V3 pictures say
which pixels are INK and which are BARE papyrus (same rule as out/tiles_inner/thin_control.py).  For a list of simple
per-pixel measurements of the rendered layers this prints how well each one separates the two (AUC: 0.5 is a coin
toss, 1.0 is perfect), per square, and then fits one straight-line mix of all of them on two squares and scores it
on the third.  Depth is turned so that +1 is always one layer toward the written face.

Measurements (each at three smoothing widths, 0 / 4 / 12 px; a stroke is about 58 px wide):
  layer k        brightness of one layer, k = -8 .. +8      (27 measurements in all, each at the three widths)
  front-back     mean of layers +1..+4 minus mean of layers -4..-1
  peak           brightest value over depth; where it is; how wide the bright sheet is
  rough k        local roughness (spread of fine detail within 6 px) on layers -2, 0, +2
  edges k        strength of fine edges (gradient size) on layers -2, 0, +2
Writes <out_dir>/eye_features.json and, per square, a picture of the best mix beside the published ink.
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = f"{P}/out/tiles_inner/control"
PUB = {"argus-v3": f"{P}/data/control_PHerc0343/published/20261117205746-argus-v3-tile384-stride192.tif",
       "reader-v3": f"{P}/data/control_PHerc0343/published/20261019111505-reader-v3-tile384-stride192.tif"}
TILES = [("C2", f"{T}/C2/s1.0", "rev"), ("C3", f"{T}/C3/s1.0", "rev"), ("U4", f"{T}/U4/s1.0", "fwd")]
PX_MM = 1000 / 8.64
SIGMAS = (0, 4, 12)
Image.MAX_IMAGE_PIXELS = None


def auc(a, b, rng, n=40000):
    """How often a value from a beats a value from b."""
    a = a[rng.integers(0, a.size, min(n, a.size))] if a.size > n else a
    b = b[rng.integers(0, b.size, min(n, b.size))] if b.size > n else b
    r = np.argsort(np.argsort(np.concatenate([a, b]), kind="stable"), kind="stable").astype(np.float64) + 1
    return float((r[:a.size].sum() - a.size * (a.size + 1) / 2) / (a.size * b.size))


def smooth(x, mask, s):
    if s == 0:
        return x
    w = ndi.gaussian_filter(mask.astype(np.float32), s)
    return ndi.gaussian_filter(np.where(mask, x, 0).astype(np.float32), s) / np.maximum(w, 1e-3)


def features(L, mask):
    """L: (33, H, W) float32, depth turned so that higher index = toward the written face."""
    mid = L.shape[0] // 2
    base = {}
    for k in range(-8, 9):
        base[f"layer {k:+d}"] = L[mid + k]
    base["front-back"] = L[mid + 1:mid + 5].mean(0) - L[mid - 4:mid].mean(0)
    core = L[mid - 8:mid + 9]
    base["peak value"] = core.max(0)
    base["peak place"] = core.argmax(0).astype(np.float32) - 8
    base["sheet width"] = (core > 0.5 * (core.max(0) + core.min(0))[None]).sum(0).astype(np.float32)
    for k in (-2, 0, 2):
        x = L[mid + k]
        fine = x - ndi.gaussian_filter(x, 3)
        base[f"rough {k:+d}"] = np.sqrt(ndi.gaussian_filter(fine * fine, 6))
        base[f"edges {k:+d}"] = ndi.gaussian_gradient_magnitude(x, 1.5)
    out = {}
    for name, x in base.items():
        for s in SIGMAS:
            out[f"{name} | smooth {s}"] = smooth(x.astype(np.float32), mask, s)
    return out


def main():
    out = f"{P}/out/look/eye"
    for a in sys.argv[1:]:
        if a.startswith("out_dir="):
            out = a.split("=", 1)[1]
    os.makedirs(out, exist_ok=True)
    rng = np.random.default_rng(0)
    pub = {m: np.asarray(Image.open(p)).astype(np.float32) / 255.0 for m, p in PUB.items()}
    data, names = {}, None
    for name, d, order in TILES:
        mask = np.load(f"{d}/mask.npy") == 1
        rc = np.load(f"{d}/published_rc.npz")
        Pm = {m: ndi.map_coordinates(pub[m], [rc["row"], rc["col"]], order=1, mode="constant", cval=0.0) for m in pub}
        ink = mask & (Pm["argus-v3"] > 0.5)
        strong = (Pm["argus-v3"] > 0.4) | (Pm["reader-v3"] > 0.45)
        far = ndi.distance_transform_edt(~strong) >= 0.3 * PX_MM
        bare = mask & (Pm["argus-v3"] < 0.22) & (Pm["reader-v3"] < 0.30) & far
        inner = ndi.binary_erosion(mask, iterations=30)          # stay away from the torn edge of the piece
        ink, bare = ink & inner, bare & inner
        L = np.load(f"{d}/layers.npy").astype(np.float32)
        if order == "rev":
            L = L[::-1]
        F = features(L, mask)
        names = list(F)
        data[name] = dict(F=F, ink=ink, bare=bare, mask=mask, pub=Pm["argus-v3"], sheet=L[L.shape[0] // 2],
                          dist=ndi.distance_transform_edt(~strong), peak=L[L.shape[0] // 2 - 8:L.shape[0] // 2 + 9].max(0))
        print(f"{name}: ink {ink.sum() / PX_MM ** 2:.1f} mm2, bare {bare.sum() / PX_MM ** 2:.1f} mm2", flush=True)

    table = {}
    for n in names:
        table[n] = [auc(data[t]["F"][n][data[t]["ink"]], data[t]["F"][n][data[t]["bare"]], rng) for t in data]
    order = sorted(names, key=lambda n: -min(abs(a - 0.5) for a in table[n]) if (min(table[n]) - 0.5) * (max(table[n]) - 0.5) > 0 else 0)
    print("\nSingle measurements, best first by the weakest of the three squares (AUC on " + ", ".join(data) + "):")
    for n in order[:25]:
        print(f"  {n:28s} " + "  ".join(f"{a:.3f}" for a in table[n]))
    for s in SIGMAS:
        best = max((n for n in names if n.endswith(f"smooth {s}")), key=lambda n: min(abs(a - 0.5) for a in table[n]) if (min(table[n]) - 0.5) * (max(table[n]) - 0.5) > 0 else 0)
        print(f"  best at smoothing {s:2d}: {best:28s} " + "  ".join(f"{a:.3f}" for a in table[best]))

    # is the brightness signal the ink itself, or only solid sheet against cracks?
    print("\nBrightest value through the sheet, smoothing 20 px: ink against all bare | bare on solid sheet only | bare within 0.5 mm of a stroke")
    local = {}
    for t, d in data.items():
        f = smooth(d["peak"], d["mask"], 20)
        wide = smooth(d["peak"], d["mask"], 25)
        solid = wide > np.percentile(wide[d["ink"]], 10)            # as solid as nine tenths of the inked places
        near = d["bare"] & (d["dist"] < 0.5 * PX_MM)
        local[t] = [auc(f[d["ink"]], f[d["bare"]], rng), auc(f[d["ink"]], f[d["bare"] & solid], rng), auc(f[d["ink"]], f[near], rng)]
        print(f"  {t}: {local[t][0]:.3f} | {local[t][1]:.3f} | {local[t][2]:.3f}")

    # one straight-line mix of everything (Fisher's rule), fitted on two squares, scored on the third
    mix = {}
    for s in SIGMAS:
        use = [n for n in names if n.endswith(f"smooth {s}")]
        for held in data:
            Xi, Xb = [], []
            for t in data:
                if t == held:
                    continue
                d = data[t]
                for dst, m in ((Xi, d["ink"]), (Xb, d["bare"])):
                    idx = np.flatnonzero(m)
                    idx = idx[rng.integers(0, idx.size, 60000)]
                    X = np.stack([d["F"][n].ravel()[idx] for n in use], 1)
                    dst.append(X)
            Xi, Xb = np.concatenate(Xi), np.concatenate(Xb)
            mu, sd = np.concatenate([Xi, Xb]).mean(0), np.concatenate([Xi, Xb]).std(0) + 1e-6
            Zi, Zb = (Xi - mu) / sd, (Xb - mu) / sd
            S = np.cov(Zi.T) + np.cov(Zb.T) + 0.05 * np.eye(len(use))
            w = np.linalg.solve(S, Zi.mean(0) - Zb.mean(0))
            d = data[held]
            score = sum(((d["F"][n] - mu[i]) / sd[i]) * w[i] for i, n in enumerate(use))
            a = auc(score[d["ink"]], score[d["bare"]], rng)
            mix[f"smooth {s} | held out {held}"] = a
            print(f"  mix of all at smoothing {s:2d}, fitted without {held}, scored on {held}: AUC {a:.3f}", flush=True)
            if s == SIGMAS[-1]:
                m = d["mask"]
                lo, hi = np.percentile(score[m], [2, 98])
                v = np.clip((score - lo) / (hi - lo), 0, 1)
                v[~m] = 0
                sh = d["sheet"]
                lo2, hi2 = np.percentile(sh[m], [0.5, 99.5])
                sh = np.clip((sh - lo2) / (hi2 - lo2), 0, 1)
                sh[~m] = 0
                row = np.concatenate([sh, np.full((sh.shape[0], 12), 0.3, np.float32), v, np.full((sh.shape[0], 12), 0.3, np.float32), np.clip(d["pub"], 0, 1)], 1)
                Image.fromarray((row * 255).astype(np.uint8)).resize((row.shape[1] // 2, row.shape[0] // 2), Image.LANCZOS).save(f"{out}/mix_{held}.png")
    json.dump(dict(tiles=list(data), single=table, mix=mix, peak_smooth20_all_solid_near=local), open(f"{out}/eye_features.json", "w"), indent=1)
    print(f"\nwrote {out}/eye_features.json and mix_<square>.png (sheet layer | best simple mix | published ink)")


if __name__ == "__main__":
    main()
