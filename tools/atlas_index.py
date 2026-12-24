"""Index of the public surface-patch dataset ATLAS-15k (Hugging Face dataset Qualzz20/ATLAS-15k, MIT):
one line per patch without its point grid, so that the patches of a scroll can be counted, mapped and
chosen without loading 8.6 GB.

  atlas_index.py <folder of parquet files> <out.tsv>

Every row of the dataset is one small patch of a papyrus sheet's written face (recto): an id, the scroll, the address
of the full-resolution scan it lies in, and three grids x, y, z of scan positions, one grid point every 2 voxels.
The files are data only; they are read with pyarrow and nothing in them is run.

Columns written: id, scroll, scan (the volume's folder name), voxel_um, width_vx, height_vx (as the dataset gives
size_vx), cx, cy, cz (centre), x0, y0, z0, x1, y1, z1 (box), area_cm2, allowed (the dataset's flag for the 3D ink
prize, 1 or 0), file, row (where the patch's grid is).

Run as  .venv/bin/python -I tools/atlas_index.py ...
"""
import glob
import os
import sys

import pyarrow.parquet as pq

LIGHT = ["id", "scroll", "scan", "voxel_um", "size_vx", "centre_xyz", "box_min_xyz", "box_max_xyz", "area_cm2", "3DINK_PRIZE_ALLOWED"]


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    src, out = sys.argv[1].rstrip("/"), sys.argv[2]
    files = sorted(glob.glob(f"{src}/*.parquet"))
    if not files:
        raise SystemExit(f"atlas_index.py: no parquet file in {src}")
    n = 0
    per = {}
    with open(out + ".new", "w") as f:
        f.write("id\tscroll\tscan\tvoxel_um\twidth_vx\theight_vx\tcx\tcy\tcz\tx0\ty0\tz0\tx1\ty1\tz1\tarea_cm2\tallowed\tfile\trow\n")
        for path in files:
            t = pq.read_table(path, columns=LIGHT).to_pydict()
            for i in range(len(t["id"])):
                scan = t["scan"][i].rstrip("/").split("/")
                scan = scan[-2] if scan[-1].isdigit() else scan[-1]
                w, h = t["size_vx"][i]
                c, a, b = t["centre_xyz"][i], t["box_min_xyz"][i], t["box_max_xyz"][i]
                f.write(f"{t['id'][i]}\t{t['scroll'][i]}\t{scan}\t{t['voxel_um'][i]:.3f}\t{w}\t{h}\t{c[0]}\t{c[1]}\t{c[2]}\t"
                        f"{a[0]}\t{a[1]}\t{a[2]}\t{b[0]}\t{b[1]}\t{b[2]}\t{t['area_cm2'][i]:.4f}\t{int(bool(t['3DINK_PRIZE_ALLOWED'][i]))}\t"
                        f"{os.path.basename(path)}\t{i}\n")
                s = per.setdefault(t["scroll"][i], [0, 0.0])
                s[0] += 1
                s[1] += t["area_cm2"][i]
                n += 1
    os.replace(out + ".new", out)
    print(f"{n} patches in {len(files)} files -> {out}")
    for k in sorted(per):
        print(f"  {k:14s} {per[k][0]:5d} patches  {per[k][1]:7.1f} cm2")


if __name__ == "__main__":
    main()
