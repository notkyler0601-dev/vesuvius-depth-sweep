# Which tool is which

Most people need one of them: `read_sheet.sh`. It runs the others of the first table. The top of every file says what it
does and how it is called. Run the tools from the repository's root, with `-I` as shown there.

## Read a sheet at many depths

| tool | what it does |
|---|---|
| **`read_sheet.sh`** | a whole sheet, or a part of one, with one command: one picture per depth |
| `sheet_info.py` | checks first that the sheet and the scan are there and belong together |
| `tifxyz_smooth.py` | smooths the traced surface |
| `tifxyz_direct.py` | cuts one square: a point and a normal for every pixel of the published picture |
| **`depth_sweep.sh`** | reads one square at many depths, in both layer orders |
| `restack.py` | draws the layers of a square out of the scan, one voxel apart |
| `train_predict.py` | runs Reader V3, or another 17-layer checkpoint, on the graphics card |
| `prize0211_ink.py` | runs the PHerc0211 prize model |
| `depth_table.py` | one square's table and picture by depth; also holds the score (AUC) |
| `sheet_compose.py` | puts the squares together on the grid of the published picture |

One square by hand, with a score against known ink:

```bash
.venv/bin/python -I tools/tifxyz_smooth.py <tifxyz dir> <smoothed dir> sigma=24
.venv/bin/python -I -u tools/tifxyz_direct.py <smoothed dir> <row0> <col0> 1157 out/sq [umbilicus=<centre line json>]
bash tools/depth_sweep.sh out/sq <scan> data/chunks out/sq/sweep model=reader-v3 truth=<picture> valid=<picture>
```

1,157 pixels are about 1 cm on a 9 um scan. This writes `out/sq/sweep/reader-v3/depth.tsv` (share lit and score for every
depth and order), `depth.jpg` and one picture per depth.

## Check a depth against another traced sheet

| tool | what it does |
|---|---|
| **`beside_check.py`** | finds where a second traced sheet runs beside the one that was read, and scores the reading at that depth against the second sheet's own picture. A check of the depth that needs no sharper scan and no second model |

```bash
.venv/bin/python -I tools/beside_check.py out/my_sheet <the second sheet> <its picture> out/beside
```

The depth comes from the two surfaces alone. The scores of the reading at the trace, of the other layer order and of the other side
stand beside it as controls. A picture made from the same scan by the same model confirms the depth, not the ink, because both see the same
voxels; one from a sharper scan or by another model says something about the ink as well. The picture has to show the whole sheet; its
scale does not matter, and 8 and 16 bits both work. For a picture that the organisers drew on a sharper scan, add `drawn_on=copy`.

## Check a depth against a sharper scan

`examples/pherc0814/sharp_check.sh` and `examples/pherc0841/sharp_check.sh` run these in this order.

| tool | what it does |
|---|---|
| `sharp_from9.py` | carries a square's surface from the 9 um scan into the sharper scan of the same scroll |
| `sharp_render.py` | draws its layers there |
| `sharp_layer.py` | finds the papyrus layer the surface runs in, and the next one toward the core, by brightness alone |
| `sharp_hecate.py` | reads both with the organisers' sharp-scan model |
| `sharp_confirm.py` | compares the pictures of every depth with the two layers |

## A sheet that passes beneath itself

| tool | what it does |
|---|---|
| `sheet_turns.py` | says where the layer below is the same sheet again, one turn further on |
| `sheet_turn_check.py` | checks there that the deeper read shows what the sheet's own picture shows one turn further on |
| `sheet_coverage.py` | says where the published picture has data and the published surface has points |

## Side projects

| what | tools |
|---|---|
| 8,201 public patches on sixteen scrolls ([docs/ATLAS_SCREEN.md](../docs/ATLAS_SCREEN.md)) | `atlas_run.sh` and the other `atlas_*`, `deep_cut.py` |
| judging pictures blind ([docs/BLIND_PROTOCOL.md](../docs/BLIND_PROTOCOL.md)) | `blind_sheets.py`, `pass_sheets2.sh`, `blind_score2.py`, `crack_flag.py` |
| changing a finished scan's filters ([docs/REFILTER.md](../docs/REFILTER.md)) | `vctomo_refilter.py`, `vctomo_square.py`, `vctomo_band.py`, `recon_compare.py` |
| small checks | `true_view.py` (is a picture mirrored?), `facing.py`, `control_compare.py`, `eye_features.py`, `sharp_match.py`, `depth_compose.py` (one square's depths in one picture) |

## Used by the others

`fetch_level.py`, `sheet_fullres.py` and `scan_cache.py` (pieces of the scan), `window_render.py` and `tifxyz_render.py` (drawing layers),
`window_ink.py`, `ink_infer.py`, `window_ink_lossshim.py`, `train_common.py` and `v8in_common.py` (running models),
`sharp_common.py`.

`restack.py` and `window_render.py` fall back to the scan of PHerc1218, the scroll this project began on, when no scan is
given (`SCROLL_ID` and `SCROLL_SCAN` in `sheet_fullres.py`). `depth_sweep.sh` and `read_sheet.sh` always give it.
