# Reading the public patch set ATLAS-15k on all sixteen First Letters volumes: a negative result

[ATLAS-15k](https://huggingface.co/datasets/Qualzz20/ATLAS-15k) (MIT, traced by another team) holds small traced
patches of papyrus sheets, about 4 mm across, with one grid point every 2 voxels. 8,201 of them lie on the sixteen
scan volumes of the First Letters Prize, about 1,284 cm2. We read them with two public ink models, at the traced
surface and one layer to either side. **No writing was found.** This page says what was done, what had to be
repaired first, and how much the "nothing" is worth.

## The chain

```bash
.venv/bin/pip install pyarrow==27.0.0      # these tools need it, the others do not
# the dataset: 18 parquet files, data only, into data/atlas15k/
.venv/bin/python -I tools/atlas_index.py data/atlas15k out/atlas/index.tsv

# draw: every patch of a list, from its surface smoothed over 24 voxels, 49 layers deep
ATLAS_SMOOTH=24 ATLAS_HALF=24 bash tools/atlas_run.sh render ids.txt 6
# read: Reader V3 at the surface, and at -14,-12,-10 and +10,+12,+14
ATLAS_SMOOTH=24 ATLAS_HALF=24 bash tools/atlas_run.sh read ids.txt reader-v3
ATLAS_SMOOTH=24 ATLAS_HALF=24 bash tools/atlas_run.sh table ids.txt out/atlas/table.tsv reader-v3

# which side of each patch faces the core, and the four readings (toward the core / outward, each layer order)
.venv/bin/python -I tools/atlas_deep_table.py out/atlas/ps24h24 <scroll> - <centre line json> out/atlas/deep_<scroll>.tsv
.venv/bin/python -I tools/atlas_deep_pick.py out/atlas/deep_<scroll>.tsv <scroll>
```

The patch stacks of the sixteen volumes are 151 GB. Rendering is CPU work; reading one volume's patches at one depth
takes minutes on one GPU.

## Two repairs without which the patches read dim

Measured on PHerc1447, whose ink is known:

1. **Smooth the grids** (`tools/tifxyz_smooth.py`, 24 voxels). The grids step 2 voxels and wobble about one voxel in
   height and 5 to 6 degrees in their normals; a surface rendered straight from them carries that roughness into
   every layer.
2. **Keep the best run of three neighbouring depths** instead of the mean over all depths, because the ink does not
   lie at the same depth under every patch.

With both, known ink of PHerc1447 is read at 0.97 of the level of the organisers' own picture.

Even so a patch decides nothing by itself. On scrolls with known letters 21 to 55% of the patches light up on 5% of
their area or more; the unread volumes lie in or near the same range (11 to 64%). And a blind reader cannot recognise
even verified ink in a picture 4 mm across. Patches can only name places; a place then has to be drawn as a square
centimetre and judged.

## What was read, and what came of it

| screen | read | followed up | outcome |
|---|---|---|---|
| at the traced surface | the patches of all sixteen volumes | 58 squares of a centimetre grown at the most lit patches, 116 pictures | one square of interest to both models; six neighbours on its sheet were not, so it is not a find |
| one layer away (10 to 14 voxels), both sides | 8,176 patches at -14,-12,-10 and +10,+12,+14 | 39 squares of a centimetre on fifteen volumes, cut at the depth the patch pointed to | no picture reached the line in either model (highest 5 and 5; known letters scored up to 10) |

The second screen came from the depth finding of `docs/REPORT.md`: if the writing can lie one layer from a traced
surface, read there. A written face shows in one layer order only, and which order follows from which way the
face looks. So of the four readings of a patch (toward the core or outward, each order) two can fit a written face and
two cannot. Over all volumes the two that can fit put 1,082 patches into the band the picks were taken from, the two
that cannot 1,167 (`results/atlas_screen/counts.tsv`). **There is no excess where writing would have to be.** The 39
cuts are listed in `results/atlas_screen/cuts.tsv`.

## How much the "nothing" is worth

Four squares of PHerc0814 with known letters (a centimetre a side, overlapping), cut the same way as the 39, were
hidden in the blind batch.
The reader gave their Reader V3 pictures 8, 4, 2 and 7 (line: 6) and their prize-model pictures 2 and 2. So the rule
"both models at the line" would have missed all four, and Reader V3 alone sees about one known square in two. The
screen was a real test, but a weak one: it would have caught bold writing like PHerc0211's, not faint writing like
PHerc0814's on its 9.362 um scan. See `docs/BLIND_PROTOCOL.md`.

We publish the method and the counts. Places that were of interest but did not hold up are not listed here.
