# Changing the reconstruction filter on a finished volume

`tools/vctomo_refilter.py` moves a stack of layers that is already reconstructed from one phase-filter strength to
another, and puts the unsharp mask on or takes it off, without the raw X-ray frames.

## Why

The organisers' second reconstructions (volumes named `...-vctomo-pag1000-masked.zarr`) apply two filters to every
projection: a Paganin phase filter (delta/beta 1000) and an unsharp mask (coefficient 4, sigma 1.2 pixels). Whether a
different strength would show ink better is a fair question, and answering it the direct way is expensive: the raw
frames of one scroll are 355 GB, and one rebuild of the small region around a single square with the organisers'
`vc_tomography` took us 86 minutes (52 of them download).

Both filters are fixed blurs. The phase filter is `H = 1 / (1 + pfact (2 - cos f0 - cos f1))`, the same for every
projection, and the steps after it are linear for an object that takes little out of the beam. So a volume made with
one strength should be a filtered copy of a volume made with another: multiply the spectrum of the finished layers by
`H_to / H_from`. The unsharp mask works the same way. That is a first-order statement, so we measured it.

## How well it holds

Layers one voxel apart along a surface of PHerc0306B (8.64 um scan, known letters), on two squares. "Real rebuild"
is the same place reconstructed from the frames with the organisers' tool at that setting. The number is the
correlation of the grey values over the piece, for the sheet's own layer and for the layers from -8 to +8.

| refiltered here | against the real rebuild | sheet layer | layers -8 to +8: mean (lowest) |
|---|---|---|---|
| published picture, sharpened to delta/beta 0 | at 0 | +0.991 | +0.989 (+0.987) |
| published picture, sharpened to 60 | at 60 | +0.999 | +0.998 (+0.997) |
| published picture, sharpened to 250 | at 250 | +0.999 | +0.998 (+0.998) |
| rebuild at 0, blurred to 1000 | at 1000 | +0.998 | +0.996 (+0.990) |
| published picture, unsharp mask taken off | without the mask | +0.997 | +0.997 (+0.994) |
| a second square, sharpened to 60 | at 60 | +0.999 | +0.999 (+0.998) |

For scale, the same pairs without the refilter step agree at +0.74 (phase filter) and +0.91 (mask). Two of the
comparisons were predictions written down before their rebuilds existed, with a pass mark of +0.98; both held.
The correlations of this table were computed when the rebuilds existed and are given as we noted them; their raw
output is not among the records of this repository, and the rebuilds were deleted with the frames.

## What it showed about ink

On these squares no setting gave the two ink models a clearly better score than the published chain: by AUC
against the known ink no setting is more than 0.001 above it (`results/refilter/t1_report_rev_all_settings.txt`).
The test has little room to show a gain. The published chain already scores 0.998 and 0.997 for Reader V3 and 0.999
and 0.997 for Argus V3 on the two squares, and the strengths between 0 and 1000 were scored on the first square only
(9.0 mm2 of ink, 4.1 mm2 of bare papyrus); the second square has strength 0 alone.

With the grey levels matched to the published picture, the strengths from 60 to 500 change the share of the known
ink that Reader V3 lights by -1.7 to +3.5 points. No phase filter at all changes it by -5.7 points on the first
square and +4.4 on the second, and by AUC both models lose without the phase filter on both squares. One setting
stands apart and was not followed up: with the unsharp mask taken off, Reader V3 lights 34 points more of the known
ink (14 with the levels matched) and still none of the bare papyrus, at an AUC 0.013 lower. That was scored on one
square only.

A measure of ink that uses no model (the brightest grey value through the sheet's layers) scores higher against the
known ink after sharpening on both squares. Is that ink? On the second square it rises as much on masks pushed off
the ink (0.55 to 0.60 on the ink; the pushed masks from 0.40-0.54 to 0.50-0.64). On the first it rises more on the
ink than on them (0.65 to 0.80; the pushed masks from 0.30-0.57 to 0.31-0.69). Two squares do not settle that, and
we do not rely on it (`results/refilter/aside_control_t1_t3.txt`).

So for the question we asked, whether another phase strength shows the readers of today more ink, we saw no gain on
these squares. A reader trained on re-reconstructed scans could still differ.

## Use

```bash
.venv/bin/python -I tools/vctomo_refilter.py <composite folder> <out folder> <from delta/beta> <to delta/beta> \
    [energy_kev=116] [distance_m=1.1919883738942316] [pixel_um=8.64] [us_from=4] [us_to=0] [us_sigma=1.2]
```

`<composite folder>` is what the organisers' `vc_tomography_composite` writes: `layers/NN_offset+O.tif` (float32, one
file a layer along the surface), `mask.png` and `composite.json`. Energy, distance and pixel size are those of the
scan (the defaults are the 8.64 um session's). Going to a stronger filter is unreliable within about a dozen pixels
of the piece's edge and in the outermost layers; going to a weaker one reaches only a pixel or two.
`tools/vctomo_square.py` and `tools/vctomo_band.py` read such a folder and score it against known ink.

The reports of the ink scores are in `results/refilter/`.
