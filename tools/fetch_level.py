"""Download one resolution level (or a sub-box of it) of a public zarr v2 array to a .npy file.

Usage:
  fetch_level.py <zarr_base_url> <level> <out.npy> [z0 z1 y0 y1 x0 x1]

The box is in voxels of that level. Chunks that do not exist on the server are left as zeros.
"""
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import requests

_local = threading.local()


def session():
    s = getattr(_local, "s", None)
    if s is None:
        s = requests.Session()
        _local.s = s
    return s


def get(url, tries=5):
    """The bytes behind <url>, or None if there is nothing.  A path without http is read from this computer's disk."""
    if not url.startswith(("http://", "https://")):
        return open(url, "rb").read() if os.path.isfile(url) else None
    last = None
    for k in range(tries):
        if k:
            time.sleep(2 ** k)                      # 2, 4, 8, 16 seconds: a short break in the connection passes
        try:
            r = session().get(url, timeout=60)
            if r.status_code in (403, 404):
                return None
            r.raise_for_status()
            return r.content
        except Exception as e:                      # network hiccup: retry
            last = e
    raise RuntimeError(f"failed {url}: {last}")


def main():
    base, level, out = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
    meta = json.loads(get(f"{base}/{level}/.zarray"))
    shape, chunks = meta["shape"], meta["chunks"]
    dtype = np.dtype(meta["dtype"])
    sep = meta.get("dimension_separator", ".")
    comp = meta.get("compressor")
    codec = None
    if comp is not None:
        import numcodecs
        codec = numcodecs.get_codec(comp)

    box = [0, shape[0], 0, shape[1], 0, shape[2]]
    if len(sys.argv) >= 10:
        box = [int(v) for v in sys.argv[4:10]]
    z0, z1, y0, y1, x0, x1 = box
    z1, y1, x1 = min(z1, shape[0]), min(y1, shape[1]), min(x1, shape[2])
    arr = np.lib.format.open_memmap(out, mode="w+", dtype=dtype, shape=(z1 - z0, y1 - y0, x1 - x0))

    jobs = [
        (cz, cy, cx)
        for cz in range(z0 // chunks[0], (z1 - 1) // chunks[0] + 1)
        for cy in range(y0 // chunks[1], (y1 - 1) // chunks[1] + 1)
        for cx in range(x0 // chunks[2], (x1 - 1) // chunks[2] + 1)
    ]

    def work(c):
        raw = get(f"{base}/{level}/{sep.join(str(i) for i in c)}")
        if raw is None:
            return c, None
        if codec is not None:
            raw = codec.decode(raw)
        return c, np.frombuffer(raw, dtype=dtype).reshape(chunks)

    done = missing = 0
    with ThreadPoolExecutor(int(os.environ.get('FETCH_THREADS', '32'))) as ex:
        for fut in as_completed([ex.submit(work, c) for c in jobs]):
            c, a = fut.result()
            done += 1
            if a is None:
                missing += 1
                continue
            # overlap of this chunk with the requested box
            lo = [c[i] * chunks[i] for i in range(3)]
            s = [max(lo[0], z0), max(lo[1], y0), max(lo[2], x0)]
            e = [min(lo[0] + chunks[0], z1), min(lo[1] + chunks[1], y1), min(lo[2] + chunks[2], x1)]
            arr[s[0] - z0:e[0] - z0, s[1] - y0:e[1] - y0, s[2] - x0:e[2] - x0] = a[
                s[0] - lo[0]:e[0] - lo[0], s[1] - lo[1]:e[1] - lo[1], s[2] - lo[2]:e[2] - lo[2]
            ]
            if done % 2000 == 0:
                print(f"  {done}/{len(jobs)} chunks", flush=True)
    arr.flush()
    print(f"level {level}: level shape {shape}, saved {arr.shape} {dtype} to {out}; {missing}/{len(jobs)} chunks absent")


if __name__ == "__main__":
    main()
