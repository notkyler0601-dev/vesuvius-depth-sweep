"""The checks of tests/run.sh.

  check.py prepare <dir>     small extra inputs: a "published" picture, a list of known ink, a sheet of another scan
  check.py judge <dir>       looks at what the runs wrote; prints one line a check; exit code 1 if one fails
"""
import json
import os
import shutil
import sys

import numpy as np
import tifffile
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from depth_table import auc  # noqa: E402

EDGE = 24                                         # strokes this near the rim of the surface are not judged
bad = []


def check(what, ok, seen=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {what}{'   (' + seen + ')' if seen else ''}")
    if not ok:
        bad.append(what)


def picture(path):
    return np.asarray(Image.open(path)).astype(np.float32)


def prepare(t):
    deeper = np.asarray(Image.open(f"{t}/scroll/deeper.png"))
    surface = np.asarray(Image.open(f"{t}/scroll/surface.png"))
    Image.fromarray(surface).save(f"{t}/published.tif")            # what a read at the traced surface would show
    tifffile.imwrite(f"{t}/published_16bit.tif", surface.astype(np.uint16) * 257)
    tifffile.imwrite(f"{t}/scroll/below_16bit.tif", np.asarray(Image.open(f"{t}/scroll/below.png")).astype(">u2") * 257, byteorder=">")
    whole = Image.open(f"{t}/scroll/below.png")                     # a part of it, and a mask of zeros and ones
    whole.crop((0, 0, whole.width, whole.height * 9 // 10)).save(f"{t}/scroll/below_cut.png")
    Image.fromarray((np.asarray(whole) > 127).astype(np.uint8)).save(f"{t}/scroll/below_mask.png")
    os.makedirs(f"{t}/known", exist_ok=True)
    Image.fromarray(deeper[:460, :460]).save(f"{t}/known/left_ink.png")
    Image.fromarray(np.full((460, 460), 255, np.uint8)).save(f"{t}/known/left_valid.png")
    with open(f"{t}/known.tsv", "w") as f:
        f.write("# name row0 col0\nleft 0 0\n")
    shutil.copytree(f"{t}/scroll/sheet", f"{t}/elsewhere")          # the same sheet, 5,000 slices further down
    tifffile.imwrite(f"{t}/elsewhere/z.tif", tifffile.imread(f"{t}/scroll/sheet/z.tif") + 5000)
    shutil.copytree(f"{t}/scroll/scan.zarr", f"{t}/gaps.zarr")      # the same scan with every third piece missing
    pieces = sorted(os.path.join(d, f) for d, _, fs in os.walk(f"{t}/gaps.zarr/0") for f in fs if not f.startswith("."))
    for p in pieces[::3]:
        os.remove(p)


def score(shown, letters, where):
    """AUC of a picture against painted letters (1 = perfect, 0.5 = chance), over the pixels <where>."""
    return auc(shown, letters & where, ~letters & where)


def best_shift(shown, letters, reach=12):
    """The shift (rows, columns) at which a picture fits painted letters best."""
    a, best = letters.astype(np.float32) - letters.mean(), (-2.0, None)
    for dr in range(-reach, reach + 1, 2):
        for dc in range(-reach, reach + 1, 2):
            c = np.corrcoef(np.roll(shown, (-dr, -dc), (0, 1))[40:-40, 40:-40].ravel(), a[40:-40, 40:-40].ravel())[0, 1]
            best = max(best, (c, (dr, dc)))
    return best[1]


def judge(t):
    deeper = np.asarray(Image.open(f"{t}/scroll/deeper.png")) > 127
    surface = np.asarray(Image.open(f"{t}/scroll/surface.png")) > 127
    where = np.zeros(deeper.shape, bool)
    where[EDGE:440 - EDGE, EDGE:900 - EDGE] = True                  # the grid's last points are at row 440, column 900
    exits = {n: int(open(f"{t}/{n}.exit").read()) for n in ("read", "mirror", "mirror_nc", "window", "no_scan", "elsewhere", "mixed", "bad_range", "hand", "damaged", "mirror_fwd", "web", "no_sheet", "prize",
                                                             "gaps", "fraction", "two_scans", "fine", "beside", "beside_none", "beside_copy", "beside_uncopied", "beside_mirror",
                                                             "beside_16bit", "beside_fine", "beside_prize", "beside_window", "beside_unread", "beside_cut", "beside_mask", "beside_none_there")}
    log = {n: open(f"{t}/{n}.log").read() for n in exits}

    print("the score")
    rng = np.random.default_rng(1)
    v = rng.integers(0, 12, 1400).astype(np.float32); pos = np.arange(1400) < 600
    by_hand = np.mean((v[pos][:, None] > v[~pos][None]) + 0.5 * (v[pos][:, None] == v[~pos][None]))
    check("the AUC is the share of ink-and-bare pairs in the right order, ties counted half", abs(auc(v, pos, ~pos) - by_hand) < 1e-9)

    print("the sheet, read with one command")
    check("tools/read_sheet.sh ends well", exits["read"] == 0, log["read"].strip().splitlines()[-1][:90] if exits["read"] else "")
    if exits["read"]:
        print(log["read"]); return
    pre = f"{t}/read/tiny"
    at0, at12, at8 = picture(f"{pre}_centre0.tif"), picture(f"{pre}_c-12.tif"), picture(f"{pre}_c-8.tif")
    check("the pictures have the size of the sheet's flat picture", at0.shape == at12.shape == deeper.shape, f"{at12.shape[0]} x {at12.shape[1]}")
    s = {(n, d): score(p, m, where) for n, m in (("hidden", deeper), ("own", surface)) for d, p in ((0, at0), (-8, at8), (-12, at12))}
    check("12 voxels deeper it finds the letters hidden in the next layer", s["hidden", -12] > 0.95, f"score {s['hidden', -12]:.2f}")
    check("at the traced surface it does not see them", s["hidden", 0] < 0.6, f"score {s['hidden', 0]:.2f}")
    check("at the traced surface it finds that layer's own letters", s["own", 0] > 0.95, f"score {s['own', 0]:.2f}")
    check("12 voxels deeper it does not see those", s["own", -12] < 0.6, f"score {s['own', -12]:.2f}")
    check("4 voxels off the right depth the letters are already weaker", s["hidden", -8] < s["hidden", -12] - 0.1, f"score {s['hidden', -8]:.2f}")
    move = best_shift(at12, deeper)
    check("the letters stand where they were painted", max(abs(v) for v in move) <= 2, f"best fit when moved by {move[0]}, {move[1]} pixels")
    j = json.load(open(f"{pre}_summary.json"))
    lit = j["lit_by_centre"]
    painted = deeper[:441, :901].mean()                              # the share of the surface the hidden letters cover
    check("they show in one layer order only", lit["rev"]["-12"] > painted / 2 and lit["fwd"]["-12"] < painted / 10,
          f"painted {painted:.1%} of the surface; lit {lit['rev']['-12']:.1%} and {lit['fwd']['-12']:.1%}")
    known = j["known"].get("left", {})
    check("the known-ink table gives the same answer", known.get("centre -12", 0) > 0.95 and known.get("published", 1) < 0.6,
          f"published {known.get('published', 0):.2f}, 12 deeper {known.get('centre -12', 0):.2f}")
    both, pick = picture(f"{pre}_pixmax.tif"), np.asarray(Image.open(f"{pre}_pixmax_centre.tif"))
    check("the picture of all depths shows both layers", score(both, deeper | surface, where) > 0.95)
    centres = [-16, -12, -8, 0, 12]
    lit_px = where & deeper & ~surface & (both > 200)
    check("and says from which depth a pixel came", np.isin(pick[lit_px], [1 + centres.index(-12), 1 + centres.index(-16)]).mean() > 0.9)
    check("nothing is drawn where the sheet has no points", at12[441:].max() == 0 and at12[:, 901:].max() == 0)
    wide, high = Image.open(f"{pre}_part1.jpg").size
    check("the overview picture is written, and fits a screen", os.path.getsize(f"{pre}_part1.jpg") > 10000 and wide <= 2700 and high <= 3 * wide, f"{wide} x {high} pixels")

    print("which side is deeper")
    hid = np.zeros_like(deeper)                                      # the mirrored sheet's columns run the other way:
    hid[:, :901] = deeper[:, 900::-1]                                # its column c is the sheet's column 900 - c
    part = np.zeros_like(where); part[EDGE:440 - EDGE, EDGE:460 - EDGE] = True
    a, b = picture(f"{t}/mirror/tiny_c-12.tif"), picture(f"{t}/mirror/tiny_c+12.tif")
    check("with the scroll's centre line, minus is toward the core even on a mirrored sheet", exits["mirror"] == 0 and score(a, hid, part) > 0.95 and b[part].max() < 128,
          f"score {score(a, hid, part):.2f}")
    j = json.load(open(f"{t}/mirror_nc/tiny_summary.json"))["lit_by_centre"]
    painted = hid[:441, :460].mean()
    check("without it, the letters turn up at plus 12 and in the other order", exits["mirror_nc"] == 0 and j["fwd"]["12"] > painted / 2
          and max(j["rev"]["-12"], j["rev"]["12"], j["fwd"]["-12"]) < painted / 10, f"painted {painted:.1%}, lit {j['fwd']['12']:.1%}")
    drawn = picture(f"{t}/mirror_nc/tiny_fwd_c+12.tif") if exits["mirror_fwd"] == 0 else np.zeros(hid.shape, np.float32)
    check("and order=fwd draws them there", score(drawn, hid, part) > 0.95, f"score {score(drawn, hid, part):.2f}")

    print("a window of the sheet")
    w = picture(f"{t}/a window/tiny_c-12.tif") if exits["window"] == 0 else np.zeros(deeper.shape, np.float32)
    part[:] = False; part[EDGE:440 - EDGE, 300 + EDGE:760 - EDGE] = True
    check("it is read alone and lands in its place", exits["window"] == 0 and w.shape == deeper.shape and score(w, deeper, part) > 0.95 and w[:, :300].max() == 0 and w[:, 760:].max() == 0,
          f"score {score(w, deeper, part):.2f}")

    print("the other model's way through the tools")
    part[:] = False; part[EDGE:440 - EDGE, EDGE:460 - EDGE] = True
    none = np.zeros(deeper.shape, np.float32)
    w, w0 = [picture(f"{t}/prize/tiny_{n}.tif") if exits["prize"] == 0 else none for n in ("c-12", "centre0")]
    check("model=prize0211 finds the hidden letters at the same depth", score(w, deeper, part) > 0.95 and score(w0, deeper, part) < 0.6,
          f"score {score(w0, deeper, part):.2f} at the surface, {score(w, deeper, part):.2f} deeper")
    lit = json.load(open(f"{t}/prize/tiny_summary.json"))["lit_published"] if exits["prize"] == 0 else -1
    check("a published picture of 16 bits is read as one", abs(lit - surface[:441, :460].mean()) < 0.001, f"painted {surface[:441, :460].mean():.2%}, lit {lit:.2%}")

    print("over the web")
    w = picture(f"{t}/web/stand-in_cols0-460_c-12.tif") if exits["web"] == 0 else none
    pieces = [f for f in os.listdir(f"{t}/web/chunks") if f.endswith(".bin")]
    check("a sheet and a scan behind web addresses give the same", score(w, deeper, part) > 0.95 and len(pieces) > 0,
          f"score {score(w, deeper, part):.2f}, {len(pieces)} pieces of the scan fetched")

    print("a second sheet, traced in the next layer")
    def beside(n):
        """The distance and the scores of one run of the tool; without a result nothing passes."""
        j = json.load(open(f"{t}/{n}.json")) if exits[n] == 0 else {}
        return j.get("median_distance", 0), {**{k: float("nan") for k in ("at its depth", "at the trace", "published", "other order")}, **j.get("scores", {})}
    d, s = beside("beside")
    check("tools/beside_check.py finds it 13 voxels to the minus side", abs(d + 13) < 1, f"{d:+.1f}")
    check("the reading at that depth shows what that sheet's own picture shows", s["at its depth"] > 0.95, f"score {s['at its depth']:.2f}")
    others = {n: s.get(n, float("nan")) for n in ("at the trace", "published", "other order", "other side")}
    check("the reading at the trace, the published picture and both controls do not", all(v < 0.6 for v in others.values()), ", ".join(f"{n} {v:.2f}" for n, v in others.items()))
    for n, what in (("beside_mirror", "it also finds it on a sheet whose grid faces the core, read with core="), ("beside_fine", "on a sheet with a grid point every 10 pixels"),
                    ("beside_prize", "in a run with the other model, at two depths only"), ("beside_window", "and in a part of the sheet that was read without smoothing")):
        d, x = beside(n)
        check(what, abs(d + 13) < 1 and x["at its depth"] > 0.95 and x["at the trace"] < 0.6 and x["other order"] < 0.6 and ("other side" in x) == (n == "beside_mirror"), f"{d:+.1f}, score {x['at its depth']:.2f}")
    x = beside("beside_16bit")[1]
    check("pictures of 16 bits give the same scores as those of 8", all(abs(x.get(n, float("nan")) - v) < 0.005 for n, v in s.items()), ", ".join(f"{n} {v:.2f}" for n, v in x.items() if n in s))
    copy, uncopied = (beside(n)[1]["at its depth"] for n in ("beside_copy", "beside_uncopied"))
    check("a picture drawn on a finer copy of the grid is laid right with drawn_on=copy", copy > 0.95 and uncopied < copy - 0.02, f"score {copy:.2f}, without it {uncopied:.2f}")

    print("a scan with gaps")
    check("the pieces that are not there are counted", exits["gaps"] == 0 and "pieces of the scan are not there" in log["gaps"],
          ([ln.split("; ")[-1] for ln in log["gaps"].splitlines() if "not there" in ln] or [""])[0])

    print("one square, step by step")
    rows = [ln.split("\t") for ln in open(f"{t}/hand/sweep/stand-in/depth.tsv").read().splitlines()] if exits["hand"] == 0 else []
    by = {(int(r[0]), r[1]): float(r[3]) for r in rows[1:]}
    check("tools/depth_sweep.sh gives the same answer", by.get((-12, "rev"), 0) > 0.95 and by.get((0, "rev"), 1) < 0.6,
          f"score {by.get((0, 'rev'), 0):.2f} at the surface, {by.get((-12, 'rev'), 0):.2f} deeper")

    print("mistakes stop with a sentence")
    for n, what, words in (("no_scan", "a scan that is not there", "no scan found"), ("elsewhere", "a sheet of another scan", "is it the scan the sheet was traced on"),
                           ("no_sheet", "a web address without a sheet", "could not fetch"),
                           ("mixed", "other settings in the same folder", "made with other settings"), ("bad_range", "rows outside the sheet", "rows= and cols="),
                           ("fraction", "half a gigabyte", "whole numbers"), ("damaged", "a damaged piece of the scan", "is damaged"),
                           ("two_scans", "two scans in one folder of pieces", "pieces of another scan"),
                           ("beside_none", "no other sheet at that distance", "nowhere 30 to 40 voxels away"),
                           ("beside_unread", "another sheet at a depth that was not read", "nothing was read within 2 voxels of it"),
                           ("beside_cut", "a picture of a part of the other sheet", "does not have the shape"), ("beside_mask", "a picture without known ink", "too few to score"),
                           ("beside_none_there", "a picture that is not there", "there is no picture")):
        check(what, exits[n] != 0 and words in log[n], log[n].strip().splitlines()[-1][:110])


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("prepare", "judge"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "prepare":
        prepare(sys.argv[2])
    else:
        judge(sys.argv[2])
        print("all checks passed" if not bad else f"{len(bad)} checks FAILED")
        raise SystemExit(1 if bad else 0)
