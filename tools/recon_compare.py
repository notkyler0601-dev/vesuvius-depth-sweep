"""Does a new reconstruction of a scan show known ink better than the old one?

  recon_compare.py <out_dir> <published_argus.tif> <published_reader.tif> <name>=<render_dir> [<name>=<render_dir> ...] [order=auto|fwd|rev] [maskfile=mask.npy]

Each <render_dir> is the same square of a published, written segment rendered by tools/tifxyz_render.py from one
reconstruction of the scan (layers.npy, mask.npy, published_rc.npz), with tools/window_ink.py run or not run into
<render_dir>/argus-v3 and <render_dir>/reader-v3.  The published ink pictures say which pixels are INK and which BARE
papyrus (the rule of tools/eye_features.py: Argus above 0.5 is ink; bare is Argus below 0.22 and Reader below 0.30 and
at least 0.3 mm from any strong place; 30 px in from the edge of the piece).  The same published pixels are used for
every render, so the renders can be compared with each other.

Printed and saved per render:
  greys            mean and spread of the sheet layer on the piece
  contrast by depth  (mean on INK - mean on BARE) / spread on BARE, for every layer from -8 to +8 (+ is toward the
                   written face), raw and smoothed over 12 px: how far the ink lifts the grey, in units of the
                   papyrus's own variation
  single measurements  AUC of each measurement of tools/eye_features.py (0.5 = coin toss)
  mix              one straight-line mix of all measurements at a smoothing, fitted on one half of the square and
                   scored on the other half, both ways
  models           where window_ink.py was run: AUC and the lit share on INK and on BARE of the averaged map
maskfile names the mask read from every <render_dir> (default mask.npy, the piece).  For a render of one of our own
sheets a mask_on_published.npy can be given: the piece where it lies on the published sheet.
order=auto reads the depth direction from the first render: the order in which the first model's map agrees better
with the published picture; without a model run it must be given.

Writes <out_dir>/recon_compare.json and recon_compare.png (per render: sheet layer, best single measurement, the mix,
each model's map, the published picture in that render's frame).

Run as  .venv/bin/python -I -u tools/recon_compare.py ...
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eye_features import PX_MM, SIGMAS, auc, features, smooth  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
MODELS = ("argus-v3", "reader-v3")


def fisher(Xi, Xb):
    mu_i, mu_b = Xi.mean(0), Xb.mean(0)
    S = np.cov(Xi, rowvar=False) + np.cov(Xb, rowvar=False)
    S += 1e-3 * np.trace(S) / S.shape[0] * np.eye(S.shape[0])
    return np.linalg.solve(S, mu_i - mu_b)


def main():
    a = sys.argv
    if len(a) < 5:
        raise SystemExit(__doc__)
    out, pa, pr = a[1].rstrip("/"), a[2], a[3]
    order, renders, maskfile = "auto", [], "mask.npy"
    for kv in a[4:]:
        k, v = kv.split("=", 1)
        if k == "order":
            order = v
        elif k == "maskfile":
            maskfile = v
        else:
            renders.append((k, v.rstrip("/")))
    os.makedirs(out, exist_ok=True)
    rng = np.random.default_rng(0)
    pub = {"argus-v3": np.asarray(Image.open(pa)).astype(np.float32) / 255.0, "reader-v3": np.asarray(Image.open(pr)).astype(np.float32) / 255.0}

    # masks per render, from the published pictures read at that render's own pixels
    R = {}
    for name, d in renders:
        mask = np.load(f"{d}/{maskfile}") == 1
        rc = np.load(f"{d}/published_rc.npz")
        Pm = {m: ndi.map_coordinates(pub[m], [rc["row"], rc["col"]], order=1, mode="constant", cval=0.0) for m in pub}
        strong = (Pm["argus-v3"] > 0.4) | (Pm["reader-v3"] > 0.45)
        far = ndi.distance_transform_edt(~strong) >= 0.3 * PX_MM
        inner = ndi.binary_erosion(mask, iterations=30)
        ink = mask & (Pm["argus-v3"] > 0.5) & inner
        bare = mask & (Pm["argus-v3"] < 0.22) & (Pm["reader-v3"] < 0.30) & far & inner
        R[name] = dict(dir=d, mask=mask, ink=ink, bare=bare, pub=Pm["argus-v3"], rows=np.asarray(rc["row"]))
        print(f"{name}: on the piece {mask.mean():.1%}; INK {ink.sum() / PX_MM ** 2:.1f} mm2, BARE {bare.sum() / PX_MM ** 2:.1f} mm2", flush=True)

    # models, both orders
    res = dict(order=None, renders={})
    for name, d in renders:
        r = R[name]; r["models"] = {}
        for m in MODELS:
            for o in ("fwd", "rev"):
                p = f"{d}/{m}/mean_{o}.npy"
                if os.path.exists(p):
                    x = np.load(p).astype(np.float32)
                    r["models"][f"{m} {o}"] = dict(map=x, auc=auc(x[r["ink"]], x[r["bare"]], rng), lit_ink=float((x[r["ink"]] > 0.5).mean()), lit_bare=float((x[r["bare"]] > 0.5).mean()))
    if order == "auto":
        first = R[renders[0][0]]["models"]
        if f"{MODELS[0]} fwd" not in first:
            raise SystemExit("recon_compare.py: order=auto needs window_ink.py run on the first render; or give order=fwd or order=rev.")
        order = "fwd" if first[f"{MODELS[0]} fwd"]["auc"] >= first[f"{MODELS[0]} rev"]["auc"] else "rev"
    res["order"] = order
    print(f"ink order: {order}")

    names_f = None
    for name, d in renders:
        r = R[name]
        L = np.load(f"{d}/layers.npy").astype(np.float32)
        if order == "rev":
            L = L[::-1]
        mid = L.shape[0] // 2
        sheet = L[mid]
        prof = []
        for k in range(-8, 9):
            x = L[mid + k]; xs = smooth(x, r["mask"], 12)
            prof.append([k, float((x[r["ink"]].mean() - x[r["bare"]].mean()) / x[r["bare"]].std()), float((xs[r["ink"]].mean() - xs[r["bare"]].mean()) / xs[r["bare"]].std()),
                         float(x[r["ink"]].mean()), float(x[r["bare"]].mean())])
        F = features(L, r["mask"]); names_f = list(F)
        table = {n: auc(F[n][r["ink"]], F[n][r["bare"]], rng) for n in names_f}
        # the mix: fitted on one half of the published rows, scored on the other
        cut = np.median(r["rows"][r["ink"] | r["bare"]])
        halves = (r["rows"] < cut, r["rows"] >= cut)
        mix, mixmap = {}, None
        for s in SIGMAS:
            use = [n for n in names_f if n.endswith(f"smooth {s}")]
            sc = []
            for h in (0, 1):
                fit, test = halves[h], halves[1 - h]
                def take(m):
                    idx = np.flatnonzero(m); idx = idx[rng.integers(0, idx.size, min(60000, idx.size))]
                    return np.stack([F[n].ravel()[idx] for n in use], 1).astype(np.float64)
                Xi, Xb = take(r["ink"] & fit), take(r["bare"] & fit)
                mu, sd = np.concatenate([Xi, Xb]).mean(0), np.concatenate([Xi, Xb]).std(0) + 1e-6
                w = fisher((Xi - mu) / sd, (Xb - mu) / sd)
                Ti, Tb = take(r["ink"] & test), take(r["bare"] & test)
                sc.append(auc(((Ti - mu) / sd) @ w, ((Tb - mu) / sd) @ w, rng))
                if s == SIGMAS[-1] and h == 0:
                    mixmap = sum(wi * (F[n] - m_) / s_ for wi, n, m_, s_ in zip(w, use, mu, sd)).astype(np.float32)
            mix[str(s)] = sc
        best = max(names_f, key=lambda n: abs(table[n] - 0.5))
        r.update(sheet=sheet, best=F[best], bestname=best, mixmap=mixmap)
        on = sheet[r["mask"]]
        res["renders"][name] = dict(dir=d, grey_mean=float(on.mean()), grey_sd=float(on.std()), ink_mm2=float(r["ink"].sum() / PX_MM ** 2), bare_mm2=float(r["bare"].sum() / PX_MM ** 2),
                                    contrast_by_depth=prof, single=table, mix_unseen_half=mix,
                                    models={k: {kk: vv for kk, vv in v.items() if kk != "map"} for k, v in r["models"].items()})
        print(f"\n{name}: sheet layer grey {on.mean():.1f} +- {on.std():.1f}")
        print("  contrast by depth (ink minus bare, in spreads of bare; raw / smoothed 12 px):")
        print("   " + "  ".join(f"{k:+d}:{c:+.2f}/{cs:+.2f}" for k, c, cs, _, _ in prof))
        for s in SIGMAS:
            b = max((n for n in names_f if n.endswith(f"smooth {s}")), key=lambda n: abs(table[n] - 0.5))
            print(f"  best single measurement at smoothing {s:2d}: {b:28s} AUC {table[b]:.3f};  mix on the unseen half {mix[str(s)][0]:.3f}, {mix[str(s)][1]:.3f}")
        for k, v in r["models"].items():
            print(f"  model {k}: AUC {v['auc']:.3f}, lit on INK {v['lit_ink']:.1%}, on BARE {v['lit_bare']:.1%}")
    # the same measurement on every render, side by side
    if len(renders) > 1:
        print("\nSingle measurements side by side (AUC), the twelve strongest on any render: " + " | ".join(n for n, _ in renders))
        top = sorted(names_f, key=lambda n: -max(abs(res["renders"][nm]["single"][n] - 0.5) for nm, _ in renders))[:12]
        for n in top:
            print(f"  {n:28s} " + " | ".join(f"{res['renders'][nm]['single'][n]:.3f}" for nm, _ in renders))
    json.dump(res, open(f"{out}/recon_compare.json", "w"), indent=1)

    # picture
    sc = 0.5
    def grey(x, m, lo=1, hi=99, inv=False):
        a_, b_ = np.percentile(x[m], (lo, hi)); g = np.clip((x - a_) / max(b_ - a_, 1e-6), 0, 1)
        g = 1 - g if inv else g
        return (np.where(m, g, 0) * 255).astype(np.uint8)
    rowsimg = []
    for name, d in renders:
        r = R[name]; m = r["mask"]
        inv = res["renders"][name]["single"][r["bestname"]] < 0.5
        panels = [(f"{name}: sheet layer", grey(r["sheet"], m)), (f"{name}: best single ({r['bestname']}{', turned' if inv else ''})", grey(r["best"], m, 2, 98, inv)),
                  (f"{name}: mix of all, smoothing {SIGMAS[-1]}", grey(r["mixmap"], m, 2, 98))]
        for mname in MODELS:
            k = f"{mname} {order}"
            if k in r["models"]:
                panels.append((f"{name}: {mname}, ink order (AUC {r['models'][k]['auc']:.3f})", (np.clip(r["models"][k]["map"], 0, 1) * m * 255).astype(np.uint8)))
        panels.append((f"{name}: published Argus V3 here", (np.clip(r["pub"], 0, 1) * m * 255).astype(np.uint8)))
        ims = []
        for title, x in panels:
            im = Image.fromarray(x); im = im.resize((int(im.width * sc), int(im.height * sc)), Image.BOX)
            c = Image.new("L", (im.width, im.height + 18), 30); c.paste(im, (0, 18)); ImageDraw.Draw(c).text((3, 3), title[:int(im.width / 6.2)], fill=235)
            ims.append(c)
        rowsimg.append(ims)
    W = max(sum(i.width + 6 for i in ims) for ims in rowsimg); H = sum(ims[0].height + 6 for ims in rowsimg)
    sheet_im = Image.new("L", (W, H), 30); y = 0
    for ims in rowsimg:
        x = 0
        for i in ims:
            sheet_im.paste(i, (x, y)); x += i.width + 6
        y += ims[0].height + 6
    sheet_im.save(f"{out}/recon_compare.png")
    print(f"\nwrote {out}/recon_compare.json and recon_compare.png")


if __name__ == "__main__":
    main()
