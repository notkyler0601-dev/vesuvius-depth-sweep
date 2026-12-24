"""Patches of the public dataset ATLAS-15k written out as "tifxyz" folders, the form this project's direct renderer
reads.

  atlas_tifxyz.py <index.tsv> <folder of parquet files> <out root> <file with one patch id per line>

For every id: <out root>/<scroll>/<id>/x.tif, y.tif, z.tif (the patch's scan positions as 32-bit numbers, one grid
point every two picture pixels) and meta.json ("scale": 0.5, plus what the index says about the patch and
"size_px": the side of the square that tools/tifxyz_direct.py should take, at least 384 so that one window of the
readers fits).  The dataset is data only: it is read with pyarrow and nothing in it is run.

Measured on 200 patches before this was written: the grid's rows run along the scan's z (slices downward) and its
columns round the roll, like every square of this project, so nothing is turned here.

Prints one line per patch: <scroll> <id> <size_px> <scan folder>.
Run as  .venv/bin/python -I tools/atlas_tifxyz.py ...
"""
import json
import os
import sys

import numpy as np
import pyarrow.parquet as pq
from PIL import Image


def grid(cell):
    rows = cell.values                                            # the inner lists: one per grid row
    n = len(rows)
    a = np.asarray(rows.flatten(), dtype=np.float32)
    return a.reshape(n, -1)


def main():
    if len(sys.argv) < 5:
        raise SystemExit(__doc__)
    idx, src, root, ids = sys.argv[1], sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/"), sys.argv[4]
    want = [l.strip() for l in open(ids) if l.strip() and not l.startswith("#")]
    rows = [l.rstrip("\n").split("\t") for l in open(idx)]
    col = {k: i for i, k in enumerate(rows[0])}
    by_id = {r[col["id"]]: r for r in rows[1:]}
    missing = [i for i in want if i not in by_id]
    if missing:
        raise SystemExit(f"atlas_tifxyz.py: {len(missing)} ids are not in the index, first {missing[0]}")
    by_file = {}
    for i in want:
        by_file.setdefault(by_id[i][col["file"]], []).append(i)
    for fname in sorted(by_file):
        todo = [i for i in by_file[fname] if not os.path.exists(f"{root}/{by_id[i][col['scroll']]}/{i}/meta.json")]
        if not todo:
            for i in by_file[fname]:
                m = json.load(open(f"{root}/{by_id[i][col['scroll']]}/{i}/meta.json"))
                print(by_id[i][col["scroll"]], i, m["size_px"], by_id[i][col["scan"]])
            continue
        t = pq.read_table(f"{src}/{fname}", columns=["id", "x", "y", "z"])
        ids_in = t.column("id").to_pylist()
        for i in by_file[fname]:
            r = by_id[i]
            d = f"{root}/{r[col['scroll']]}/{i}"
            if not os.path.exists(f"{d}/meta.json"):
                k = int(r[col["row"]])
                assert ids_in[k] == i, (ids_in[k], i)
                os.makedirs(d, exist_ok=True)
                shape = None
                for c in "xyz":
                    a = grid(t.column(c)[k])
                    shape = a.shape
                    Image.fromarray(a, mode="F").save(f"{d}/{c}.tif")
                size = max(2 * shape[0], 2 * shape[1], 384)
                meta = dict(scale=[0.5, 0.5], source="ATLAS-15k (Hugging Face dataset Qualzz20/ATLAS-15k)", id=i, scroll=r[col["scroll"]],
                            scan=r[col["scan"]], voxel_um=float(r[col["voxel_um"]]), grid_shape=list(shape), size_px=int(size),
                            centre_xyz=[int(r[col[c]]) for c in ("cx", "cy", "cz")], area_cm2=float(r[col["area_cm2"]]),
                            allowed_3d_ink_prize=int(r[col["allowed"]]))
                with open(f"{d}/meta.json.new", "w") as f:
                    json.dump(meta, f, indent=1)
                os.replace(f"{d}/meta.json.new", f"{d}/meta.json")
            m = json.load(open(f"{d}/meta.json"))
            print(r[col["scroll"]], i, m["size_px"], r[col["scan"]])
        del t


if __name__ == "__main__":
    main()
