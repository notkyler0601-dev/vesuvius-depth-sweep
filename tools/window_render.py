"""Render one small window of an assembled layer at full resolution, on a grid with true lengths.

  window_render.py <layer.npz> <centre_slice> <centre_column> <out_dir> [size_cm=1.0] [key=value ...]

<layer.npz> is one label of along_assemble.py (best with HOPS=1, which adds the stripe numbers).  The centre is given in
level-1 scan coordinates (slice along the scroll, column across it), as hop_windows.py prints it.

What it does, in order:
 1. Surface patch.  Only pixels of the single most common stripe number in the window are used (the hop-free piece;
    all verified pixels if the file has no stripe numbers).  The surface height is smoothed lightly and, in the same
    step, carried smoothly across everything that is not on the piece (a least-squares surface that follows the piece
    pixels and bends as little as possible).  Narrow gaps and small holes (no wider than 2 x bridge pixels) are
    "bridged": rendered from that interpolated surface and marked 2 in the mask.  Anything else off the piece is left
    blank (0 in the mask and in the stack).
 2. True-length grid.  The patch is flattened so that distances on the picture equal distances along the sheet in every
    direction: the flat coordinates are the least-squares fit to "local stretch of the surface, turned by a small local
    rotation" (as-rigid-as-possible, about 30 rounds; each round is two fast Poisson solves).  The output pixels are an
    even grid in those flat coordinates.  The residual is printed and saved: the share of neighbouring grid points
    whose 3D distance is within 3% of the nominal pixel size (along rows, columns and both diagonals).
 3. Sampling.  2*half+1 layers (default 33) at one-voxel steps along the full 3D surface normal, centred on the sheet,
    read from the full-resolution scan by trilinear interpolation.  Chunks come from the same cache as
    sheet_fullres.py (its loader is imported; nothing is cached twice).  It stops before downloading if the missing
    chunks would exceed max_gb.
 4. Files in <out_dir>:
      layers.npy          (2*half+1, N, N) uint8, sheet at index half; offsets grow with scan y (outward in the lower
                          half of the roll); rows = along the scroll (slice number grows downward), columns = across
      mask.npy, mask.png  0 blank, 1 on the piece, 2 bridged gap or hole (interpolated surface)
      xyz.npz             full-resolution scan coordinates (z, y, x) and unit normal of every pixel, for a mesh later
      surface.npz         the level-1 patch: raw and smoothed height, piece, mask, where it sits (for window_sections.py)
      render.json         every setting and number printed
      layers/             one picture per layer (same grey scale for all)
      contact_sheet.png   all layers on one page
      enhanced/           the middle layers with local contrast enhancement and a 1 cm scale bar

Keys (defaults): pixel_um=8.64 (size of an output pixel; 8.64 is the scan voxel), step_um=<scan voxel> (distance between
layers), half=16, smooth=2.5 (level-1 pixels, about the sigma of a Gaussian), bridge=6 (level-1 pixels), margin=48,
max_gb=3, cache=<data/l0chunks>, pictures=1, snap=0.
Another scroll: SCROLL_ID and SCROLL_SCAN in the environment (see sheet_fullres.py); the cache is then data/l0chunks_<SCROLL_ID>.
snap=<voxels> (off by default; 5 is a sound value where sheets are 11 to 16 voxels apart, keep it under half the sheet
spacing) moves the smoothed surface, before the grid is built, onto the nearest bright ridge of the scan itself: the
stripe prediction the surfaces come from runs along the sheet but can sit a few voxels beside its brightest depth.
Each surface point climbs, one voxel per round, toward higher brightness of the scan (averaged over about 50 um
sideways), never more than <snap> voxels from where it started, and the move is smoothed over about 170 um so that it
cannot jump to the next sheet in one place.  The moves are saved (snap_offset in xyz.npz and surface.npz) and
summarised in render.json.  The grid is then built on the moved surface, so lengths stay true.
For comparison only: grid=scan uses the scan's own (slice, column) grid and normal=inslice takes the normal from the
across-slope alone, which together is what sheet_fullres.py does (stretched and sheared pictures).

Run as  .venv/bin/python -I -u tools/window_render.py ...
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
from scipy import ndimage as ndi
from scipy.fft import dctn, idctn

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)                       # our own tools folder (the -I flag leaves it out)
from scan_cache import claim_cache  # noqa: E402
import sheet_fullres  # noqa: E402  (chunk download + cache: load_chunk, CH; nothing in it runs on import)

VOXEL_UM = 8.64                                 # full-resolution voxel
L1_UM = 2 * VOXEL_UM                            # level-1 voxel, the unit of every project surface
CH = sheet_fullres.CH


def say(*a):
    print(*a, flush=True)


def to_full(v):
    """Level-1 coordinate -> full-resolution coordinate (centre of level-1 voxel i is at 2 i + 0.5)."""
    return 2.0 * v + 0.5


# ------------------------------------------------------------------------------------------------ surface patch
def load_patch(layer_path, cz, cx, size_cm, margin):
    """The level-1 patch around the window: raw height, the piece to use, and where the patch sits in the scan."""
    d = np.load(layer_path)
    z0, x0 = int(d["z0"]), int(d["x0"])
    n = int(round(size_cm * 1e4 / L1_UM))                       # window side in level-1 pixels (579 for 1 cm)
    za, xa = cz - z0 - n // 2 - margin, cx - x0 - n // 2 - margin
    side = n + 2 * margin
    Z, X = d["verified"].shape
    if za < 0 or xa < 0 or za + side > Z or xa + side > X:
        raise SystemExit(f"window_render.py: the window plus a {margin} px margin leaves the layer map ({Z} x {X}); nothing was written.")
    sl = (slice(za, za + side), slice(xa, xa + side))
    verified = d["verified"][sl]
    y = d["y"][sl].astype(np.float64)
    win = (slice(margin, margin + n), slice(margin, margin + n))
    info = dict(window_px_l1=n, verified_share=float(verified[win].mean()),
                contested_share=float(d["contested"][sl][win].mean()) if "contested" in d.files else None)
    if "stripe" in d.files:
        stripe = d["stripe"][sl]
        vals, cnt = np.unique(stripe[win][verified[win]], return_counts=True)
        best = int(vals[np.argmax(cnt)])
        lab, k = ndi.label(verified & (stripe == best))
        sizes = np.bincount(lab.ravel())[1:]
        piece = lab == 1 + int(np.argmax(sizes))
        info.update(stripe_number=best, stripe_numbers_in_window={int(v): float(c) / n ** 2 for v, c in zip(vals, cnt)}, piece_from="most common stripe number")
        if "hopgap" in d.files:
            info["hop_gap_places_in_window"] = int(ndi.label(ndi.binary_dilation(d["hopgap"][sl][win]))[1])
    else:
        piece = verified.copy()
        info.update(stripe_number=None, piece_from="all verified pixels (no stripe numbers in the file: it was not made with HOPS=1)")
    info["piece_share"] = float(piece[win].mean())
    return dict(y=y, piece=piece, z_first=za + z0, x_first=xa + x0, n=n, margin=margin, info=info)


def smooth_fill(y, w, sigma, max_iters=4000, tol=1e-3):
    """Surface that follows y where w is true and bends as little as possible everywhere (penalised least squares:
    sum over w of (f - y)^2 + s * sum of (Laplacian f)^2, solved with cosine transforms, Garcia 2010).  One step does
    the light smoothing and the filling of gaps.  s is chosen so the smoothing acts like a Gaussian of that sigma."""
    n0, n1 = y.shape
    zz, xx = np.mgrid[0:n0, 0:n1].astype(np.float64)
    A = np.stack([np.ones(int(w.sum())), zz[w], xx[w], zz[w] ** 2, xx[w] ** 2, zz[w] * xx[w]], 1)
    coef = np.linalg.lstsq(A, y[w], rcond=None)[0]              # take a smooth bowl out first, so the edges behave
    trend = coef[0] + coef[1] * zz + coef[2] * xx + coef[3] * zz ** 2 + coef[4] * xx ** 2 + coef[5] * zz * xx
    r = np.where(w, y - trend, 0.0)
    nearest = ndi.distance_transform_edt(~w, return_distances=False, return_indices=True)
    f = r[tuple(nearest)]
    s = (max(sigma, 1e-3) / 1.177) ** 4
    lam = (2 - 2 * np.cos(np.pi * np.arange(n0) / n0))[:, None] + (2 - 2 * np.cos(np.pi * np.arange(n1) / n1))[None, :]
    gamma = 1.0 / (1.0 + s * lam ** 2)
    wf = w.astype(np.float64)
    near = ndi.distance_transform_edt(~w) <= 16                # convergence is judged on and near the piece
    change, it = np.inf, 0
    for it in range(1, max_iters + 1):
        fn = idctn(gamma * dctn(wf * (r - f) + f, norm="ortho"), norm="ortho")
        fn = 1.75 * fn - 0.75 * f
        change = float(np.abs(fn - f)[near].max())
        f = fn
        if change < tol:
            break
    return f + trend, it, change


def classify(piece, bridge):
    """0 blank, 1 on the piece, 2 bridged: off the piece but inside a gap or hole no wider than 2 x bridge pixels."""
    grown = ndi.distance_transform_edt(~piece) <= bridge
    closed = ndi.distance_transform_edt(grown) > bridge
    mask = np.zeros(piece.shape, np.uint8)
    mask[closed & ~piece] = 2
    mask[piece] = 1
    return mask


# ------------------------------------------------------------------------------------------------ true-length grid
def _poisson(gz, gx):
    """Least-squares u with du/dz = gz and du/dx = gx (no condition at the border), by cosine transform."""
    n0, n1 = gz.shape
    a, b = (gz[1:] + gz[:-1]) / 2, (gx[:, 1:] + gx[:, :-1]) / 2
    rhs = np.zeros((n0, n1))
    rhs[1:] += a; rhs[:-1] -= a
    rhs[:, 1:] += b; rhs[:, :-1] -= b
    lam = (2 - 2 * np.cos(np.pi * np.arange(n0) / n0))[:, None] + (2 - 2 * np.cos(np.pi * np.arange(n1) / n1))[None, :]
    lam[0, 0] = 1.0
    D = dctn(rhs, norm="ortho") / lam
    D[0, 0] = 0.0
    return idctn(D, norm="ortho")


def flatten(f, rounds=30):
    """Flat coordinates (U along the scroll, V across) for every pixel of the height map f, in level-1 pixels, such that
    flat distances match distances on the surface as well as a flat sheet can (as-rigid-as-possible)."""
    gz, gx = np.gradient(f)
    p2 = gz ** 2 + gx ** 2
    c = np.sqrt(1 + p2)
    small = p2 < 1e-12
    k = np.where(small, 0.5, (c - 1) / np.where(small, 1, p2))             # stretch S = sqrt(metric) = I + k p p^T
    ki = np.where(small, 0.5, (1 - 1 / c) / np.where(small, 1, p2))        # S^-1 = I - ki p p^T
    S11, S12, S22 = 1 + k * gz * gz, k * gz * gx, 1 + k * gx * gx
    T11, T12, T22 = 1 - ki * gz * gz, -ki * gz * gx, 1 - ki * gx * gx
    theta = np.zeros(f.shape)
    change = 0.0
    for _ in range(rounds):
        co, si = np.cos(theta), np.sin(theta)
        U = _poisson(co * S11 - si * S12, co * S12 - si * S22)
        V = _poisson(si * S11 + co * S12, si * S12 + co * S22)
        Uz, Ux = np.gradient(U); Vz, Vx = np.gradient(V)
        M11, M12 = Uz * T11 + Ux * T12, Uz * T12 + Ux * T22                # current map with the stretch taken out
        M21, M22 = Vz * T11 + Vx * T12, Vz * T12 + Vx * T22
        new = np.arctan2(M21 - M12, M11 + M22)                             # the rotation nearest to it
        change = float(np.abs(new - theta).max()); theta = new
    return U, V, float(np.degrees(np.abs(theta)).max()), change


def grid_on_surface(f, n, margin, N, p1, grid):
    """Patch coordinates (z, x) of every output pixel.  grid="true": an even grid in the flat coordinates of flatten(),
    centred on the window centre.  grid="scan": the scan's own (slice, column) grid (what sheet_fullres.py does)."""
    zc = xc = float(margin + n // 2)
    t = (np.arange(N) - (N - 1) / 2) * p1
    ut, vt = np.meshgrid(t, t, indexing="ij")
    if grid == "scan":
        return zc + ut, xc + vt, {}
    U, V, max_rot, last = flatten(f)
    at = lambda a, z, x: ndi.map_coordinates(a, [z, x], order=1, mode="nearest")
    Uz, Ux = np.gradient(U); Vz, Vx = np.gradient(V)
    one = (np.array([zc]), np.array([xc]))
    # turn the flat frame so that, on average over the window, it is not rotated against the scan's (slice, column) axes
    w = (slice(margin, margin + n), slice(margin, margin + n))
    ang = float(np.arctan2(Vz[w].mean() - Ux[w].mean(), Uz[w].mean() + Vx[w].mean()))
    co, si = np.cos(ang), np.sin(ang)
    U, V = co * U + si * V, -si * U + co * V
    U -= at(U, *one)[0]; V -= at(V, *one)[0]
    Uz, Ux = np.gradient(U); Vz, Vx = np.gradient(V)
    z, x = zc + ut, xc + vt
    step, it = np.inf, 0
    for it in range(1, 61):                                                # Newton steps: find (z, x) with U = ut, V = vt
        du, dv = ut - at(U, z, x), vt - at(V, z, x)
        a, b, c, d = at(Uz, z, x), at(Ux, z, x), at(Vz, z, x), at(Vx, z, x)
        det = a * d - b * c
        dz, dx = (d * du - b * dv) / det, (a * dv - c * du) / det
        z += dz; x += dx
        step = float(max(np.abs(dz).max(), np.abs(dx).max()))
        if step < 1e-4:
            break
    return z, x, dict(flatten_rounds=30, largest_local_rotation_deg=max_rot, last_rotation_change_rad=last, inversion_steps=it, inversion_last_step_px=step)


def stretch_report(P, p1, ok):
    """How true the grid is.  P: (N, N, 3) surface points in level-1 voxels, p1: nominal pixel size in the same unit."""
    d_row = np.linalg.norm(P[1:] - P[:-1], axis=-1) / p1
    d_col = np.linalg.norm(P[:, 1:] - P[:, :-1], axis=-1) / p1
    d_dg1 = np.linalg.norm(P[1:, 1:] - P[:-1, :-1], axis=-1) / (p1 * np.sqrt(2))
    d_dg2 = np.linalg.norm(P[1:, :-1] - P[:-1, 1:], axis=-1) / (p1 * np.sqrt(2))
    e0, e1 = P[1:, :-1] - P[:-1, :-1], P[:-1, 1:] - P[:-1, :-1]
    cosang = (e0 * e1).sum(-1) / (np.linalg.norm(e0, axis=-1) * np.linalg.norm(e1, axis=-1))
    shear = np.degrees(np.arccos(np.clip(cosang, -1, 1))) - 90
    within = lambda d: float((np.abs(d - 1) < 0.03).mean())
    both = np.concatenate([d_row.ravel(), d_col.ravel()])
    diag = np.concatenate([d_dg1.ravel(), d_dg2.ravel()])
    okr, okc = ok[1:] & ok[:-1], ok[:, 1:] & ok[:, :-1]
    rep = dict(within_3pct_rows_and_columns=within(both), within_3pct_rows=within(d_row), within_3pct_columns=within(d_col),
               within_3pct_diagonals=within(diag), within_3pct_rows_and_columns_on_the_piece=within(np.concatenate([d_row[okr], d_col[okc]])),
               mean_length_rows=float(d_row.mean()), mean_length_columns=float(d_col.mean()),
               p1_p99_rows=[float(v) for v in np.percentile(d_row, (1, 99))], p1_p99_columns=[float(v) for v in np.percentile(d_col, (1, 99))],
               p1_p99_diagonals=[float(v) for v in np.percentile(diag, (1, 99))],
               shear_deg_std=float(shear.std()), shear_deg_p99_abs=float(np.percentile(np.abs(shear), 99)))
    return rep


# ------------------------------------------------------------------------------------------------ scan volume
class Box:
    """A dense box of the full-resolution scan, filled chunk by chunk through sheet_fullres.load_chunk."""

    def __init__(self, lo, hi):
        self.lo = np.array([int(v) for v in lo])
        self.shape = tuple(int(b - a) for a, b in zip(lo, hi))
        self.a = np.zeros(self.shape, np.uint8)
        self.absent = 0

    def chunks(self):
        hi = self.lo + np.array(self.shape) - 1
        return {(cz, cy, cx) for cz in range(self.lo[0] // CH, hi[0] // CH + 1) for cy in range(self.lo[1] // CH, hi[1] // CH + 1)
                for cx in range(self.lo[2] // CH, hi[2] // CH + 1)}

    def fill(self, need, cache, max_gb, threads=16):
        need = sorted(need)
        missing = [c for c in need if not os.path.exists("{}/{}_{}_{}.bin".format(cache, *sheet_fullres.real_chunk(c)))]
        gb = len(missing) * CH ** 3 / 1e9
        say(f"   chunks needed {len(need)}, already in the cache {len(need) - len(missing)}, to download {len(missing)} ({gb:.2f} GB)")
        if gb > max_gb:
            raise SystemExit(f"window_render.py: {gb:.2f} GB of chunks would have to be downloaded, over the limit max_gb={max_gb:g}; nothing was downloaded.")
        claim_cache(cache, sheet_fullres.VOL)
        t0, done = time.time(), 0
        with ThreadPoolExecutor(threads) as ex:
            for fut in as_completed([ex.submit(sheet_fullres.load_chunk, c, cache) for c in need]):
                c, a = fut.result(); done += 1
                if a is None:
                    self.absent += 1
                    continue
                lo = np.array(c) * CH
                s = np.maximum(lo, self.lo); e = np.minimum(lo + CH, self.lo + np.array(self.shape))
                if (e <= s).any():
                    continue
                self.a[tuple(slice(s[j] - self.lo[j], e[j] - self.lo[j]) for j in range(3))] = a[tuple(slice(s[j] - lo[j], e[j] - lo[j]) for j in range(3))]
                if done % 100 == 0:
                    say(f"   {done}/{len(need)} chunks ({time.time() - t0:.0f}s)")
        if self.absent:
            say(f"   {self.absent} of the {len(need)} chunks are not there and are read as empty (a masked scan leaves out what is not papyrus)")
        return dict(chunks=len(need), downloaded=len(missing), downloaded_gb=gb, absent_on_server=self.absent)

    def sample(self, zyx):
        """Trilinear samples at full-resolution coordinates zyx = (3, ...)."""
        return ndi.map_coordinates(self.a, [zyx[i] - self.lo[i] for i in range(3)], order=1, mode="constant", cval=0.0, output=np.float32)


def chunks_touched(lo_pts, hi_pts):
    """Chunks touched by straight sample lines whose two ends are lo_pts and hi_pts (each (3, ...)), with 1 voxel to spare."""
    a = np.floor((np.minimum(lo_pts, hi_pts) - 1) / CH).astype(np.int64).reshape(3, -1)
    b = np.floor((np.maximum(lo_pts, hi_pts) + 1) / CH).astype(np.int64).reshape(3, -1)
    boxes = np.unique(np.concatenate([a, b], 0).T, axis=0)
    need = set()
    for z0, y0, x0, z1, y1, x1 in boxes:
        need.update((cz, cy, cx) for cz in range(z0, z1 + 1) for cy in range(y0, y1 + 1) for cx in range(x0, x1 + 1))
    return need


def snap_patch(f, mask1, z_first, x_first, n, margin, limit, cache, max_gb, lateral=3.0, smooth=10.0, pad=16):
    """Move the level-1 height map f onto the nearest bright ridge of the full-resolution scan, see snap= above.
    Returns the new height map, the move along the normal in full-resolution voxels (whole patch), and numbers."""
    a, b, side = margin - pad, margin + n + pad, f.shape[0]
    reg = (slice(a, b), slice(a, b))                                    # the window and a little around it
    gz, gx = np.gradient(f)
    c = np.sqrt(1 + gz ** 2 + gx ** 2)
    zz, xx = np.mgrid[a:b, a:b].astype(np.float64)
    P = np.stack([to_full(zz + z_first), to_full(f[reg]), to_full(xx + x_first)])
    nrm = np.stack([-gz[reg], np.ones(zz.shape), -gx[reg]]) / c[reg]
    R = int(np.ceil(limit)) + 2
    ends = P - (R + 1) * nrm, P + (R + 1) * nrm
    box = Box(np.floor(np.minimum(*ends).reshape(3, -1).min(1)).astype(int) - 2, np.ceil(np.maximum(*ends).reshape(3, -1).max(1)).astype(int) + 3)
    dl = box.fill(chunks_touched(*ends) & box.chunks(), cache, max_gb, int(os.environ.get("FETCH_THREADS", "16")))
    offs = np.arange(-R, R + 1)
    ok = mask1[reg] == 1
    den = np.maximum(ndi.gaussian_filter(ok.astype(np.float32), lateral), 1e-3)
    prof = np.empty((len(offs),) + ok.shape, np.float32)
    for i, o in enumerate(offs):
        prof[i] = ndi.gaussian_filter(np.where(ok, box.sample(P + float(o) * nrm), 0), lateral) / den
    prof = ndi.gaussian_filter1d(prof, 1.0, axis=0)
    den2 = np.maximum(ndi.gaussian_filter(ok.astype(np.float32), smooth), 1e-3)
    ii, jj = np.indices(ok.shape)
    d = np.zeros(ok.shape, np.float32)
    for _ in range(int(2 * limit) + 4):                                 # climb one voxel a round, then smooth the move
        k = np.clip(np.rint(d).astype(np.int64) + R, 1, len(offs) - 2)
        here, up, down = prof[k, ii, jj], prof[k + 1, ii, jj], prof[k - 1, ii, jj]
        step = np.where((up > here) & (up >= down), 1, np.where(down > here, -1, 0))
        target = np.clip(k - R + step, -limit, limit).astype(np.float32)
        d = ndi.gaussian_filter(np.where(ok, target, 0), smooth) / den2
    d_all = np.pad(d, ((a, side - b), (a, side - b)), mode="edge").astype(np.float64)
    info = dict(limit_voxels=limit, median=float(np.median(d[ok])), p5=float(np.percentile(d[ok], 5)), p95=float(np.percentile(d[ok], 95)),
                moved_more_than_2=float((np.abs(d[ok]) > 2).mean()), moved_more_than_5=float((np.abs(d[ok]) > 5).mean()), chunks=dl)
    return f + d_all / 2 * c, d_all, info                              # a move d along the normal is d * c straight down; /2: level-1 units


# ------------------------------------------------------------------------------------------------ pictures
def enhance(img, ok, highpass=0.0, clip=0.004):
    """Local contrast enhancement (CLAHE) of one flat picture; ok marks the pixels that hold data.  highpass > 0 first
    takes out brightness changes wider than about that many pixels."""
    from skimage import exposure
    a = img.astype(np.float32)
    if not ok.any():
        return np.zeros(img.shape, np.uint8)
    if highpass > 0:
        num = ndi.gaussian_filter(np.where(ok, a, 0), highpass); den = ndi.gaussian_filter(ok.astype(np.float32), highpass)
        a = a - num / np.maximum(den, 1e-3)
    lo, hi = np.percentile(a[ok], (0.5, 99.5))
    a = np.clip((a - lo) / max(hi - lo, 1e-6), 0, 1)
    a[~ok] = float(np.median(a[ok]))
    e = exposure.equalize_adapthist(a, kernel_size=max(img.shape[0] // 8, 16), clip_limit=clip)
    e[~ok] = 0
    return (e * 255).astype(np.uint8)


def with_bar(img, pixel_um, title="", cm=1.0):
    """The picture on a white card with a scale bar under it (dark text on white)."""
    from PIL import Image, ImageDraw
    im = Image.fromarray(img) if isinstance(img, np.ndarray) else img
    bar = cm * 1e4 / pixel_um
    card = Image.new("RGB", (max(im.width, int(np.ceil(bar)) + 1), im.height + 44), (255, 255, 255))
    card.paste(im.convert("RGB"), (0, 0))
    d = ImageDraw.Draw(card)
    d.rectangle([0, im.height + 8, int(round(bar)), im.height + 15], fill=(0, 0, 0))
    d.text((2, im.height + 22), f"{cm:g} cm" + (f"     {title}" if title else ""), fill=(0, 0, 0))
    return card


def save_pictures(out, layers, mask, pixel_um, step_um):
    from PIL import Image, ImageDraw
    D, N, _ = layers.shape
    half = D // 2
    ok = mask > 0
    os.makedirs(f"{out}/layers", exist_ok=True); os.makedirs(f"{out}/enhanced", exist_ok=True)
    lo, hi = np.percentile(layers[:, ok], (0.5, 99.5)) if ok.any() else (0, 255)
    stretch = lambda a: (np.clip((a.astype(np.float32) - lo) / max(hi - lo, 1), 0, 1) * 255).astype(np.uint8)
    off = lambda k: (k - half) * step_um / VOXEL_UM
    Image.fromarray(np.array([0, 255, 128], np.uint8)[mask]).save(f"{out}/mask.png")
    for k in range(D):
        Image.fromarray(stretch(layers[k])).save(f"{out}/layers/layer_{k:02d}.png")
    # contact sheet: every layer, small, numbered
    cols = 6; s = max(N // 3, 1); rows = (D + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (s + 6) + 6, rows * (s + 22) + 6), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    for k in range(D):
        tile = Image.fromarray(stretch(layers[k])).resize((s, s), Image.LANCZOS)
        x, y = 6 + (k % cols) * (s + 6), 6 + (k // cols) * (s + 22)
        sheet.paste(tile, (x, y + 16))
        d.text((x, y + 2), f"layer {k}: {off(k):+.1f} voxels" + ("  (on the sheet)" if k == half else ""), fill=(0, 0, 0))
    sheet.save(f"{out}/contact_sheet.png")
    # the middle layers, enhanced, with a 1 cm bar
    f32 = lambda a, b: layers[a:b + 1].astype(np.float32).mean(0)
    for k in range(max(half - 6, 0), min(half + 6, D - 1) + 1):
        with_bar(enhance(layers[k], ok), pixel_um, f"layer {k} ({off(k):+.1f} voxels from the sheet), local contrast enhanced").save(f"{out}/enhanced/layer_{k:02d}.png")
    views = [("mean_-1_+1", f32(half - 1, half + 1), 0, "mean of the 3 middle layers"),
             ("mean_-3_+3", f32(max(half - 3, 0), min(half + 3, D - 1)), 0, "mean of the 7 middle layers"),
             ("mean_-1_+1_highpass", f32(half - 1, half + 1), 40.0, "mean of the 3 middle layers, slow brightness changes removed"),
             ("mean_-6_-2", f32(max(half - 6, 0), max(half - 2, 0)), 0, "mean of layers 2 to 6 voxels toward the core"),
             ("mean_+2_+6", f32(min(half + 2, D - 1), min(half + 6, D - 1)), 0, "mean of layers 2 to 6 voxels away from the core")]
    for name, a, hp, title in views:
        e = enhance(a, ok, highpass=hp)
        with_bar(e, pixel_um, title + ", local contrast enhanced").save(f"{out}/enhanced/{name}.png")
        if name == "mean_-1_+1":
            rgb = np.stack([e] * 3, -1).astype(np.float32)
            rgb[mask == 2] = rgb[mask == 2] * 0.55 + np.array([255, 200, 0]) * 0.45
            rgb[mask == 0] = (120, 0, 0)
            with_bar(rgb.astype(np.uint8), pixel_um, "same picture; yellow = bridged gap or hole (interpolated surface), dark red = blank").save(f"{out}/enhanced/mean_-1_+1_mask.png")


# ------------------------------------------------------------------------------------------------ main
def main():
    a = sys.argv
    if len(a) < 5:
        raise SystemExit(__doc__)
    layer_path, cz, cx, out = a[1], int(a[2]), int(a[3]), a[4].rstrip("/")
    rest = a[5:]
    size_cm = float(rest[0]) if rest and "=" not in rest[0] else 1.0
    opt = dict(pixel_um=VOXEL_UM, step_um=VOXEL_UM, half=16, smooth=2.5, bridge=6.0, margin=48, max_gb=3.0, grid="true", normal="3d", snap=0.0,
               cache=os.path.join(os.path.dirname(TOOLS), "data", "l0chunks" if sheet_fullres.SCROLL_ID == "PHerc1218" else f"l0chunks_{sheet_fullres.SCROLL_ID}"), pictures=1)
    for kv in rest:
        if "=" in kv:
            k, v = kv.split("=", 1)
            if k not in opt:
                raise SystemExit(f"window_render.py: unknown setting {k!r}")
            opt[k] = type(opt[k])(v)
    if opt["grid"] not in ("true", "scan") or opt["normal"] not in ("3d", "inslice"):
        raise SystemExit("window_render.py: grid must be true or scan, normal must be 3d or inslice")
    pixel_um, step_um, half, margin = opt["pixel_um"], opt["step_um"], int(opt["half"]), int(opt["margin"])
    t_start = time.time()
    os.makedirs(out, exist_ok=True)

    # 1. the surface patch
    patch = load_patch(layer_path, cz, cx, size_cm, margin)
    y, piece, n, info = patch["y"], patch["piece"], patch["n"], patch["info"]
    say(f"window: {size_cm:g} cm, centre slice {cz}, column {cx} (level 1) = {n} level-1 px; verified {info['verified_share']:.1%}, "
        f"on the piece {info['piece_share']:.1%} ({info['piece_from']})")
    f, iters, change = smooth_fill(y, piece, opt["smooth"])
    res = (y - f)[piece]
    mask1 = classify(piece, opt["bridge"])
    win = (slice(margin, margin + n), slice(margin, margin + n))
    say(f"surface: smoothed (sigma about {opt['smooth']:g} level-1 px, {iters} rounds, last change {change:.1e} px); it moved the piece pixels by "
        f"{res.std():.3f} px rms, {np.percentile(np.abs(res), 99):.2f} px at the 99th percentile; in the window {np.mean(mask1[win] == 2):.2%} is bridged, "
        f"{np.mean(mask1[win] == 0):.2%} is left blank")
    snap = float(opt["snap"])
    snap_info, d_patch, f_before = None, np.zeros(f.shape), f
    if snap > 0:
        f, d_patch, snap_info = snap_patch(f, mask1, patch["z_first"], patch["x_first"], n, margin, snap, opt["cache"], opt["max_gb"])
        say(f"snap: surface moved onto the scan's bright ridge, by {snap_info['median']:+.1f} voxels in the middle (5th to 95th percentile {snap_info['p5']:+.1f} to "
            f"{snap_info['p95']:+.1f}); {snap_info['moved_more_than_2']:.1%} of the piece moved more than 2 voxels, {snap_info['moved_more_than_5']:.1%} more than 5")

    # 2. the grid
    N = int(round(size_cm * 1e4 / pixel_um))
    p1 = pixel_um / L1_UM
    z, x, ginfo = grid_on_surface(f, n, margin, N, p1, opt["grid"])
    side = n + 2 * margin
    if z.min() < 2 or x.min() < 2 or z.max() > side - 3 or x.max() > side - 3:
        raise SystemExit("window_render.py: the grid leaves the patch; raise margin=")
    gz, gx = np.gradient(f)
    at = lambda arr, order=1: ndi.map_coordinates(arr, [z, x], order=order, mode="nearest")
    ys, sz, sx = at(f, 3), at(gz), at(gx)
    mask = ndi.map_coordinates(mask1, [z, x], order=0, mode="nearest")
    if opt["normal"] == "inslice":
        sz = np.zeros_like(sz)
    nrm = np.sqrt(1 + sz ** 2 + sx ** 2)
    normal = np.stack([-sz / nrm, 1 / nrm, -sx / nrm])                     # (z, y, x) parts; y part positive = outward (down)
    P1 = np.stack([z, ys, x], -1)
    rep = stretch_report(P1, p1, mask == 1)
    say(f"grid: {N} x {N} px of {pixel_um:g} um ({opt['grid']} grid). Neighbouring points within 3% of the nominal distance: "
        f"{rep['within_3pct_rows_and_columns']:.2%} along rows and columns ({rep['within_3pct_rows']:.2%} / {rep['within_3pct_columns']:.2%}), "
        f"{rep['within_3pct_diagonals']:.2%} along the diagonals; shear {rep['shear_deg_std']:.2f} deg rms")
    say(f"      footprint in the scan: slices {z.min() + patch['z_first']:.0f}-{z.max() + patch['z_first']:.0f}, columns {x.min() + patch['x_first']:.0f}-{x.max() + patch['x_first']:.0f} (level 1)")
    centre = np.stack([to_full(z + patch["z_first"]), to_full(ys), to_full(x + patch["x_first"])])       # full-resolution (z, y, x)

    # 3. sample the scan along the normal
    reach = half * step_um / VOXEL_UM
    ends = centre - reach * normal, centre + reach * normal
    lo = np.floor(np.minimum(*ends).reshape(3, -1).min(1)).astype(int) - 2
    hi = np.ceil(np.maximum(*ends).reshape(3, -1).max(1)).astype(int) + 3
    box = Box(lo, hi)
    say(f"scan box: full-resolution z {lo[0]}-{hi[0]}, y {lo[1]}-{hi[1]}, x {lo[2]}-{hi[2]} ({box.a.nbytes / 1e9:.2f} GB in memory)")
    dl = box.fill(chunks_touched(*ends) & box.chunks(), opt["cache"], opt["max_gb"], int(os.environ.get("FETCH_THREADS", "16")))
    layers = np.lib.format.open_memmap(f"{out}/layers.npy", "w+", np.uint8, (2 * half + 1, N, N))
    blank = mask == 0
    for k in range(2 * half + 1):
        v = box.sample(centre + (k - half) * step_um / VOXEL_UM * normal)
        v = np.clip(np.rint(v), 0, 255).astype(np.uint8)
        v[blank] = 0
        layers[k] = v
    layers.flush()
    prof = [float(layers[k][mask == 1].mean()) for k in range(2 * half + 1)]
    say("mean brightness of each layer on the piece: " + " ".join(f"{v:.0f}" for v in prof))

    # 4. files
    np.save(f"{out}/mask.npy", mask)
    np.savez_compressed(f"{out}/xyz.npz", z=centre[0].astype(np.float32), y=centre[1].astype(np.float32), x=centre[2].astype(np.float32),
                        nz=normal[0].astype(np.float32), ny=normal[1].astype(np.float32), nx=normal[2].astype(np.float32), mask=mask,
                        pixel_um=pixel_um, step_um=step_um, snap_offset=at(d_patch).astype(np.float32))
    np.savez_compressed(f"{out}/surface.npz", y_raw=y.astype(np.float32), y_smooth=f.astype(np.float32), y_before_snap=f_before.astype(np.float32),
                        snap_offset=d_patch.astype(np.float32), piece=piece, mask=mask1,
                        z_first=patch["z_first"], x_first=patch["x_first"], n=n, margin=margin, grid_z=z.astype(np.float32), grid_x=x.astype(np.float32))
    meta = dict(layer_file=os.path.abspath(layer_path), centre_slice_l1=cz, centre_column_l1=cx, size_cm=size_cm, settings={k: v for k, v in opt.items() if k != "cache"},
                output_px=N, layers=2 * half + 1, layer_offsets_voxels=[(k - half) * step_um / VOXEL_UM for k in range(2 * half + 1)],
                window=info, smoothing=dict(rounds=iters, last_change_px=change, moved_piece_rms_px=float(res.std()), moved_piece_p99_px=float(np.percentile(np.abs(res), 99))),
                mask_shares=dict(on_piece=float(np.mean(mask == 1)), bridged=float(np.mean(mask == 2)), blank=float(np.mean(mask == 0))),
                grid=dict(ginfo, **rep), snap=snap_info, footprint_l1=dict(slices=[float(z.min() + patch["z_first"]), float(z.max() + patch["z_first"])],
                                                           columns=[float(x.min() + patch["x_first"]), float(x.max() + patch["x_first"])],
                                                           depth_y=[float(ys[mask > 0].min()), float(ys[mask > 0].max())]),
                scan_box_full_res=dict(lo=[int(v) for v in lo], hi=[int(v) for v in hi]), chunks=dl, layer_mean_on_piece=prof,
                seconds=None)
    if int(opt["pictures"]):
        save_pictures(out, np.asarray(layers), mask, pixel_um, step_um)
    meta["seconds"] = round(time.time() - t_start, 1)
    json.dump(meta, open(f"{out}/render.json", "w"), indent=1)
    say(f"saved {out}/layers.npy {layers.shape}; on the piece {meta['mask_shares']['on_piece']:.2%}, bridged {meta['mask_shares']['bridged']:.2%}, "
        f"blank {meta['mask_shares']['blank']:.2%}; {meta['seconds']:.0f} s")


if __name__ == "__main__":
    main()
