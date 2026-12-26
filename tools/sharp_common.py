"""Shared pieces for work on the sharp (2.4 um) scans of the public bucket: chunk download with a size ledger, dense
boxes, trilinear sampling.  Used by the sharp_*.py tools; nothing here is specific to one scroll.

The public volumes are zarr version 2 arrays.  The scans are stored as raw 128^3 uint8 chunks without compression; the
sheet prediction "m7" is stored as 192^3 chunks packed with blosc (decoded here with numcodecs, which is data-only).
Chunks are kept on disk exactly as the server sent them:
    <cache>/L<level>/<cz>_<cy>_<cx>.bin      (an empty file = the server has no such chunk = all zeros)
Every downloaded byte is counted in <ledger> (a json file); a fetch that would take the total over the limit stops
before it downloads anything.

Python: standard library, numpy, scipy; numcodecs only when a packed array is read.
"""
import json
import os
import threading
import time
import http.client
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
from scipy import ndimage as ndi

from scan_cache import claim_cache                                   # the tool that imports this module has put our folder on the path

BUCKET = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"
AGENT = "Mozilla/5.0 (compatible; data-fetch)"
_lock = threading.Lock()
_local = threading.local()


def say(*a):
    print(*a, flush=True)


def _connection(host):
    """One kept-open HTTPS connection per thread and host: the name is looked up once, not for every chunk."""
    pool = getattr(_local, "pool", None)
    if pool is None:
        pool = _local.pool = {}
    if host not in pool:
        pool[host] = http.client.HTTPSConnection(host, timeout=120)
    return pool[host]


def get(url, tries=6):
    """The bytes at url, or None when the server says there is no such object."""
    u = urllib.parse.urlsplit(url)
    path = u.path + ("?" + u.query if u.query else "")
    last = None
    for k in range(tries):
        try:
            c = _connection(u.netloc)
            c.request("GET", path, headers={"User-Agent": AGENT, "Connection": "keep-alive"})
            r = c.getresponse()
            body = r.read()
            if r.status == 200:
                return body
            if r.status in (403, 404):
                return None
            if r.status in (301, 302, 303, 307, 308):               # the model hub redirects to its file store
                return get(urllib.parse.urljoin(url, r.getheader("Location")), tries)
            last = f"http {r.status}"
        except Exception as e:                                      # network hiccup: new connection, wait, try again
            last = e
        getattr(_local, "pool", {}).pop(u.netloc, None)
        time.sleep(1.5 * (k + 1))
    raise RuntimeError(f"failed {url}: {last}")


class Ledger:
    """Running total of downloaded bytes in one json file, with a hard limit."""

    def __init__(self, path, limit_gb):
        self.path, self.limit = path, limit_gb * 1e9
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def total(self):
        return json.load(open(self.path))["bytes"] if os.path.exists(self.path) else 0

    def check(self, extra_bytes, what):
        t = self.total()
        if t + extra_bytes > self.limit:
            raise SystemExit(f"sharp_common: {what} would add {extra_bytes / 1e9:.2f} GB to {t / 1e9:.2f} GB already downloaded, over the limit of {self.limit / 1e9:.0f} GB; nothing was downloaded.")

    def add(self, n, what):
        with _lock:
            d = json.load(open(self.path)) if os.path.exists(self.path) else {"bytes": 0, "log": []}
            d["bytes"] += int(n)
            d["log"].append([time.strftime("%Y-%m-%d %H:%M:%S"), what, int(n)])
            with open(self.path + ".part", "w") as f:
                json.dump(d, f)
            os.replace(self.path + ".part", self.path)


class Volume:
    """One level of a public zarr version 2 array, read through a chunk cache on disk."""

    def __init__(self, url, level, cache, ledger=None):
        self.url, self.level, self.cache, self.ledger = url.rstrip("/"), int(level), cache.rstrip("/"), ledger
        self.dir = f"{self.cache}/L{self.level}"
        claim_cache(self.cache, self.url)
        os.makedirs(self.dir, exist_ok=True)
        meta = f"{self.dir}/zarray.json"
        if not os.path.exists(meta):
            raw = get(f"{self.url}/{self.level}/.zarray")
            if raw is None:
                raise SystemExit(f"sharp_common: no array at {self.url}/{self.level}")
            open(meta, "wb").write(raw)
        z = json.load(open(meta))
        if z["zarr_format"] != 2 or z["dtype"] != "|u1" or z["order"] != "C" or z.get("filters"):
            raise SystemExit(f"sharp_common: unexpected array layout {z}")
        self.shape, self.ch = tuple(z["shape"]), tuple(z["chunks"])
        self.sep = z.get("dimension_separator", ".")
        self.codec = None
        if z["compressor"] is not None:
            if z["compressor"].get("id") != "blosc":
                raise SystemExit(f"sharp_common: unknown compressor {z['compressor']}")
            from numcodecs import Blosc
            self.codec = Blosc()
        self.raw_bytes = self.ch[0] * self.ch[1] * self.ch[2]

    def path(self, c):
        return f"{self.dir}/{c[0]}_{c[1]}_{c[2]}.bin"

    def inside(self, c):
        return all(0 <= c[i] and c[i] * self.ch[i] < self.shape[i] for i in range(3))

    def _download(self, c):
        raw = get(f"{self.url}/{self.level}/" + self.sep.join(str(v) for v in c)) or b""
        with open(self.path(c) + ".part", "wb") as f:
            f.write(raw)
        os.replace(self.path(c) + ".part", self.path(c))
        return len(raw)

    def fetch(self, chunks, threads=8, what="chunks", worst_bytes=None):
        """Make sure these chunks are in the cache.  Returns numbers.  worst_bytes: assumed size of one missing chunk
        for the check against the limit (default: the unpacked size)."""
        need = sorted({tuple(int(v) for v in c) for c in chunks if self.inside(c)})
        missing = [c for c in need if not os.path.exists(self.path(c))]
        worst = len(missing) * (self.raw_bytes if worst_bytes is None else worst_bytes)
        if self.ledger is not None and missing:
            self.ledger.check(worst, what)
        t0, got, booked = time.time(), 0, 0
        if missing:
            try:
                with ThreadPoolExecutor(threads) as ex:
                    futs = [ex.submit(self._download, c) for c in missing]
                    for k, fut in enumerate(as_completed(futs)):
                        got += fut.result()
                        if (k + 1) % 500 == 0:
                            say(f"   {k + 1}/{len(missing)} chunks, {got / 1e9:.2f} GB, {time.time() - t0:.0f} s")
                            if self.ledger is not None:             # booked as it goes, so a stopped run is counted too
                                self.ledger.add(got - booked, what); booked = got
            finally:
                if self.ledger is not None and got > booked:
                    self.ledger.add(got - booked, what)
        return dict(chunks=len(need), downloaded=len(missing), downloaded_gb=round(got / 1e9, 3), seconds=round(time.time() - t0, 1))

    def chunk(self, c):
        """The chunk as an array, or None when it is absent (all zeros).  It must be in the cache already."""
        p = self.path(c)
        if not os.path.exists(p):
            raise SystemExit(f"sharp_common: chunk {c} of level {self.level} is not in the cache {self.dir}; fetch it first.")
        raw = open(p, "rb").read()
        if not raw:
            return None
        if self.codec is not None:
            raw = self.codec.decode(raw)
        a = np.frombuffer(raw, np.uint8)
        if a.size != self.raw_bytes:
            raise SystemExit(f"sharp_common: chunk {c} has {a.size} bytes, expected {self.raw_bytes}")
        return a.reshape(self.ch)

    def chunks_of_box(self, lo, hi):
        lo = np.maximum(np.array(lo, int), 0); hi = np.minimum(np.array(hi, int), np.array(self.shape))
        if (hi <= lo).any():
            return []
        r = [range(lo[i] // self.ch[i], (hi[i] - 1) // self.ch[i] + 1) for i in range(3)]
        return [(a, b, c) for a in r[0] for b in r[1] for c in r[2]]

    def box(self, lo, hi, only=None):
        """Dense uint8 array of the voxels lo <= index < hi (zeros outside the volume and where chunks are absent).
        only: a set of chunks; chunks of the box that are not in it are left at zero and not read."""
        lo = np.array(lo, int); hi = np.array(hi, int)
        out = np.zeros(tuple(hi - lo), np.uint8)
        for c in self.chunks_of_box(lo, hi):
            if only is not None and c not in only:
                continue
            a = self.chunk(c)
            if a is None:
                continue
            c0 = np.array(c) * np.array(self.ch)
            s = np.maximum(c0, lo); e = np.minimum(c0 + np.array(self.ch), hi)
            out[tuple(slice(s[j] - lo[j], e[j] - lo[j]) for j in range(3))] = a[tuple(slice(s[j] - c0[j], e[j] - c0[j]) for j in range(3))]
        return out


def chunks_touched(pts, ch, pad=1.0):
    """Chunks (edge ch voxels) that hold any of the sample points pts (3, N), with pad voxels to spare for interpolation."""
    p = pts.reshape(3, -1)
    keys = []
    for dz in (-pad, pad):
        for dy in (-pad, pad):
            for dx in (-pad, pad):
                q = np.floor((p + np.array([[dz], [dy], [dx]])) / ch).astype(np.int64)
                keys.append(np.unique((q[0] << 42) | (q[1] << 21) | q[2]))      # one number per chunk: fast to make unique
    k = np.unique(np.concatenate(keys))
    m = (1 << 21) - 1
    return set(zip((k >> 42).tolist(), ((k >> 21) & m).tolist(), (k & m).tolist()))


def sample(vol, pts, order=1, only=None):
    """Samples of vol at points pts = (3, ...) in voxels of that level (zyx), by interpolation of the given order.
    Returns float32 of shape pts.shape[1:]."""
    flat = pts.reshape(3, -1)
    lo = np.floor(flat.min(1)).astype(int) - 2
    hi = np.ceil(flat.max(1)).astype(int) + 3
    a = vol.box(lo, hi, only)
    out = ndi.map_coordinates(a, [flat[i] - lo[i] for i in range(3)], order=order, mode="constant", cval=0.0, output=np.float32)
    return out.reshape(pts.shape[1:])
