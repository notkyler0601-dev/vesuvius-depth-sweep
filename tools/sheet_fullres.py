"""Pull one numbered sheet out of the full-resolution scan as a flat layer stack (for texture and ink).

Usage: sheet_fullres.py <work_dir> <k> <out_dir> [half=16] [chunk_cache_dir]

<work_dir> holds sheets.npz from band_sheets.py (level-1 coordinates of the box).
Downloads only the full-resolution chunks the sheet passes through.
Writes <out_dir>/k<k>_layers.npy  (2*half+1, Z, X) uint8, sheet at index half, offsets along the in-slice normal,
       <out_dir>/k<k>_xyz.npz     full-res scan coordinates of every flat pixel + trust mask.
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, __file__.rsplit("/", 1)[0])   # our own tools folder (the -I flag leaves it out)
from fetch_level import get  # noqa: E402
from scan_cache import claim_cache  # noqa: E402

# The scan the chunks come from.  SCROLL_ID and SCROLL_SCAN in the environment (the same two that along_band.sh reads)
# point every tool that loads chunks through this module at another scroll of the same release.  Left unset it is
# PHerc1218, as before.  Chunks of another scroll never go into PHerc1218's cache: default_cache() gives them a folder
# of their own and load_chunk() refuses PHerc1218's folder.
SCROLL_ID = os.environ.get("SCROLL_ID", "PHerc1218")
SCROLL_SCAN = os.environ.get("SCROLL_SCAN", "20250521120456")
# SCROLL_VOLTAG: the middle of the volume's name; 9.362um-1.2m-113keV for the scrolls scanned on July 20, 2025.
SCROLL_VOLTAG = os.environ.get("SCROLL_VOLTAG", "8.640um-1.2m-116keV")
VOL = f"https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/{SCROLL_ID}/volumes/{SCROLL_SCAN}-{SCROLL_VOLTAG}-masked.zarr"
# How the chunks of VOL are stored.  Plain 128^3 bytes (the scans of the 2025 release) are used as they are.  "blosc" = each
# chunk is one blosc frame (the reconstructions published in December 2026, e.g. ...-vctomo-pag1000-masked.zarr); it is
# unpacked with numcodecs after reading, the cache keeps the bytes as downloaded.  Unpacking only decompresses; nothing is
# executed.  Left unset, the scan is asked (its 0/.zarray) as soon as a chunk is not plain.
VOL_CODEC = os.environ.get("SCROLL_CODEC", "")


def find_origin(work):
    """z, y, x of the level-1 box the sheets were made in.  There is no default any more (review bug B4): a wrong origin
    samples the wrong part of the scan and still writes a normal-looking stack.  Looked for, in this order: the
    ORIGIN_L1 environment variable ("z,y,x"), <work>/origin.json (assembled pieces), <work>/box.json, and box.json in
    the folder above <work> (a band folder with runs A, B, ...)."""
    env = os.environ.get("ORIGIN_L1")
    if env:
        o = tuple(int(v) for v in env.split(","))
        if len(o) != 3:
            raise SystemExit(f"ORIGIN_L1 must be z,y,x (three whole numbers), got {env!r}")
        return o, "ORIGIN_L1"
    w = os.path.abspath(work.rstrip("/"))            # does not follow links, so a run folder that is a link still finds its band
    for path in (f"{w}/origin.json", f"{w}/box.json", f"{os.path.dirname(w)}/box.json"):
        if os.path.exists(path):
            b = json.load(open(path))
            return (int(b["z0"]), int(b["y0"]), int(b["x0"])), path
    raise SystemExit(f"sheet_fullres.py: cannot tell where {work} sits in the scan: no origin.json or box.json in it, no box.json "
                     f"in the folder above it, and ORIGIN_L1 is not set.  Nothing was written.")


CH = 128


def default_cache():
    """Folder where downloaded full-resolution chunks are kept (data/l0chunks beside the tools folder; for another
    scroll, data/l0chunks_<SCROLL_ID>)."""
    return __file__.rsplit("/", 2)[0] + "/data/l0chunks" + ("" if SCROLL_ID == "PHerc1218" else f"_{SCROLL_ID}")


SWAP = os.environ.get("SCROLL_SWAP", "")          # "xy": every tool that reads the scan through load_chunk sees it with its
                                                  # y and x axes exchanged, so a sheet that faces scan x becomes a height map
                                                  # over (slice, column) for the renderer


def real_chunk(c):
    """The chunk of the real scan behind chunk c of the scan as the tools see it."""
    return (c[0], c[2], c[1]) if SWAP == "xy" else c


def load_chunk(c, cache):
    """load_chunk_real, or with SCROLL_SWAP=xy the chunk of the scan with y and x exchanged (the cache holds real chunks)."""
    if SWAP == "xy":
        _, a = load_chunk_real(real_chunk(c), cache)
        return c, (None if a is None else np.ascontiguousarray(a.transpose(0, 2, 1)))
    if SWAP:
        raise SystemExit(f"sheet_fullres.py: unknown SCROLL_SWAP {SWAP!r} (known: xy)")
    return load_chunk_real(c, cache)


def load_chunk_real(c, cache):
    """One full-resolution chunk c = (cz, cy, cx): read from <cache>, or downloaded from the public bucket and kept there.
    Returns (c, 128^3 uint8 array), or (c, None) if the server has no such chunk.  Module-level so that other tools
    (window_render.py) import it instead of keeping a second cache."""
    if SCROLL_ID != "PHerc1218" and os.path.abspath(cache) == os.path.abspath(__file__.rsplit("/", 2)[0] + "/data/l0chunks"):
        raise SystemExit(f"sheet_fullres.py: SCROLL_ID={SCROLL_ID} but the cache is PHerc1218's data/l0chunks; give a cache folder of its own.")
    path = f"{cache}/{c[0]}_{c[1]}_{c[2]}.bin"          # downloaded chunks are kept, so other sheets reuse them
    if os.path.exists(path):
        raw = open(path, "rb").read()
    else:
        raw = get(f"{VOL}/0/{c[0]}/{c[1]}/{c[2]}") or b""
        part = f"{path}.part{os.getpid()}"      # one name per process: two renders may want the same chunk at once
        with open(part, "wb") as f:
            f.write(raw)
        os.replace(part, path)
    if raw and len(raw) != CH ** 3:
        raw = unpacked(raw, path)
    return c, (np.frombuffer(raw, np.uint8).reshape(CH, CH, CH) if raw else None)


@lru_cache(maxsize=None)
def scan_codec(vol):
    """What the scan at <vol> says its chunks are packed with: "" for plain bytes, else the name of the packing."""
    meta = get(f"{vol}/0/.zarray")
    return ((json.loads(meta).get("compressor") if meta else None) or {}).get("id", "")


def unpacked(raw, path):
    """The 128^3 bytes of a chunk that did not come as plain bytes.  One that cannot be unpacked stops the run: it must not
    pass for a place without papyrus."""
    codec = VOL_CODEC or scan_codec(VOL)
    if codec not in ("", "blosc"):
        raise SystemExit(f"sheet_fullres.py: the scan's chunks are packed with {codec!r}, which this tool cannot unpack (known: blosc)")
    if codec == "blosc":
        import numcodecs
        try:
            raw = bytes(numcodecs.Blosc().decode(raw))
        except (RuntimeError, ValueError):
            raw = b""
    if len(raw) != CH ** 3:
        raise SystemExit(f"sheet_fullres.py: {path} is damaged or is not a chunk of 128 x 128 x 128 bytes; delete it and start again")
    return raw


def main():
    work, k, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    half = int(sys.argv[4]) if len(sys.argv) > 4 else 16
    sh = np.load(f"{work}/sheets.npz")
    i = list(sh["ks"]).index(k)
    y1, ok1 = sh["y"][i], sh["ok"][i]
    Z1, X1 = y1.shape
    Z, X = 2 * Z1, 2 * X1
    zf = np.clip((np.arange(Z) - 0.5) / 2, 0, Z1 - 1)
    xf = np.clip((np.arange(X) - 0.5) / 2, 0, X1 - 1)
    grid = np.meshgrid(zf, xf, indexing="ij")
    y = 2 * ndi.map_coordinates(y1, grid, order=1, mode="nearest") + 0.5      # full-res voxels, relative to the box
    y = ndi.gaussian_filter(y, 2.0)
    ok = ndi.map_coordinates(ok1.astype(np.float32), grid, order=1, mode="nearest") > 0.5
    slope = np.gradient(y, axis=1)
    norm = np.sqrt(1 + slope ** 2)
    ny, nx = 1 / norm, -slope / norm                                             # outward (down) in-slice normal
    origin, origin_from = find_origin(work)
    print(f"box origin (level 1, z y x) {origin} from {origin_from}", flush=True)
    oz, oy, ox = (2 * v for v in origin)
    ylo = int(np.floor(y.min())) - half - 8
    yhi = int(np.ceil(y.max())) + half + 8
    print(f"sheet {k}: {Z} x {X} full-res pixels = {Z * 8.64e-4:.2f} x {X * 8.64e-4:.2f} cm; depth range {yhi - ylo} voxels", flush=True)

    # which chunks does the sheet (plus margin) pass through?
    need = set()
    for cz in range(oz // CH, (oz + Z - 1) // CH + 1):
        za, zb = max(cz * CH - oz, 0), min((cz + 1) * CH - oz, Z)
        for cx in range((ox - half) // CH, (ox + X - 1 + half) // CH + 1):
            xa, xb = max(cx * CH - ox - half, 0), min((cx + 1) * CH - ox + half, X)
            if xa >= xb:
                continue
            blk = y[za:zb, xa:xb]
            for cy in range(int(blk.min() + oy - half - 4) // CH, int(blk.max() + oy + half + 4) // CH + 1):
                need.add((cz, cy, cx))
    print(f"downloading {len(need)} full-resolution chunks ({len(need) * 2.1 / 1000:.1f} GB)", flush=True)
    os.makedirs(out, exist_ok=True)
    dense_path = f"{out}/k{k}_scan_tmp.npy"
    dense = np.lib.format.open_memmap(dense_path, "w+", np.uint8, (Z, yhi - ylo, X + 2 * half))
    gx0 = ox - half                                                              # global x of dense column 0
    gy0 = oy + ylo

    cache = sys.argv[5] if len(sys.argv) > 5 else default_cache()
    claim_cache(cache, VOL)

    def work_chunk(c):
        return load_chunk(c, cache)

    t0 = time.time(); done = 0
    with ThreadPoolExecutor(int(os.environ.get("FETCH_THREADS", "24"))) as ex:
        for fut in as_completed([ex.submit(work_chunk, c) for c in sorted(need)]):
            c, a = fut.result(); done += 1
            if a is None:
                continue
            lo = (c[0] * CH, c[1] * CH, c[2] * CH)
            s = (max(lo[0], oz), max(lo[1], gy0), max(lo[2], gx0))
            e = (min(lo[0] + CH, oz + Z), min(lo[1] + CH, gy0 + dense.shape[1]), min(lo[2] + CH, gx0 + dense.shape[2]))
            if any(e[j] <= s[j] for j in range(3)):
                continue
            dense[s[0] - oz:e[0] - oz, s[1] - gy0:e[1] - gy0, s[2] - gx0:e[2] - gx0] = a[
                s[0] - lo[0]:e[0] - lo[0], s[1] - lo[1]:e[1] - lo[1], s[2] - lo[2]:e[2] - lo[2]]
            if done % 200 == 0:
                print(f"   {done}/{len(need)} chunks ({time.time() - t0:.0f}s)", flush=True)
    dense.flush()

    offs = np.arange(-half, half + 1, dtype=np.float32)
    layers = np.lib.format.open_memmap(f"{out}/k{k}_layers.npy", "w+", np.uint8, (len(offs), Z, X))
    xs = np.arange(X, dtype=np.float32)
    for z in range(Z):
        sl = np.asarray(dense[z]).astype(np.float32)
        yy = (y[z] - ylo)[None, :] + offs[:, None] * ny[z][None, :]
        xx = (xs + half)[None, :] + offs[:, None] * nx[z][None, :]
        layers[:, z] = np.clip(ndi.map_coordinates(sl, [yy, xx], order=1, mode="nearest"), 0, 255)
    layers.flush()
    zz, xx = np.meshgrid(np.arange(Z) + oz, np.arange(X) + ox, indexing="ij")
    np.savez_compressed(f"{out}/k{k}_xyz.npz", z=zz.astype(np.float32), y=(y + oy).astype(np.float32), x=xx.astype(np.float32),
                        ny=ny.astype(np.float32), nx=nx.astype(np.float32), ok=ok)
    os.remove(dense_path)
    print(f"saved {layers.shape} layer stack; trusted share {ok.mean():.0%}", flush=True)


if __name__ == "__main__":
    main()
