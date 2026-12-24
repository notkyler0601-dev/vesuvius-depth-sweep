# vesuvius-depth-sweep

**Read a traced surface at more than one depth.**

The ink picture of a traced sheet is made from a stack of layers centred on the traced surface. We read 15 squares
of the organisers' auto-grown sheet `20250926051122` of PHerc0814 a second time on the scroll's sharper scan. There
the organisers' sharp-scan model responds in the papyrus layer the surface runs in and also in the next layer toward
the core, 109 to 143 um away. The organisers' published Reader V3 picture of the sheet shows the first layer. In the
2.8 square centimetres of this sheet where the ink is known from the sharper scan, the known writing is in the
second layer and the layer the surface runs in is almost blank. So all four published pictures of the sheet are near
chance against the known ink there, and the same public model on the same surface, read 12 voxels deeper, shows it.

This repository holds

- `tools/depth_sweep.sh`: reads a piece of a traced sheet with a public ink model at many depths in both layer
  orders, and scores every depth against known ink where there is some;
- `tools/sheet_compose.py`: does that for a whole sheet and lays every depth onto the grid of the published flat
  picture, one picture per depth;
- `tools/sharp_confirm.py` with `examples/pherc0814/sharp_check.sh`: where a scroll also has a sharper scan, reads
  the same square there, layer by layer, and says how far the picture at each depth agrees with the sharper scan's
  picture of each layer;
- `tools/sheet_turns.py` and `tools/sheet_turn_check.py`: say where a traced sheet passes beneath itself, so that
  what is found one layer down can be told from what the sheet's own picture already shows one turn further on, and
  check there that the read one layer down and that picture agree;
- the evidence, made from public data only, and the scripts that reproduce it.

No model was trained. Everything here is on PHerc0814, a scroll that is already being read, because that is where
the ground truth is: the organisers' 2.4 um scan shows letters that their 9.362 um scan of the same scroll can be
tested against. It is a measured case and a set of tools. It is not a new reading of any text.

In numbers:

- **Where the ink is known: four overlapping squares, 2.8 cm2 together.** The four published pictures of the sheet score AUC 0.50 to 0.59 against the known ink (the layer the surface runs in is almost blank there). Reader V3 on the same surface, 12 voxels deeper: 0.78 to 0.88; the PHerc0211 prize model there: 0.82 to 0.88.
- **The sharper scan, 10 squares outside the known region (1 picked by eye, 9 by rule).** Expected beforehand: each sharp layer agrees better with the 9.362 um read at its own depth than with the read at the other depth. It holds on 9 of the 10. The read 12 voxels deeper correlates with the sharp scan's next layer at +0.05 to +0.60 (median +0.40; +0.54 on the 3 squares that lie over the sheet's own next turn, +0.26 on the other 7); the published picture at -0.06 to +0.18; the other layer order, a control, at -0.11 to +0.24. The stricter marks set beforehand for one picture of all depths were both met on 4 of the 10.
- **The whole sheet, 77 cm2 of traced surface.** In 1.2 mm blocks Reader V3 lights 33% of the blocks at the surface and 24% 12 voxels deeper (the other layer order, a control: 16% and 17%). On the 10 squares read on the sharper scan, the sharp model lights the next layer in 58% of the blocks the deeper read lights and in 9% of those it does not. A lit block is a place to look, not a count of ink. Where the sheet passes beneath itself at that depth (7% of its points), the deeper read correlates with the organisers' published picture one turn further on at +0.84; four controls give +0.07 to +0.18.

## 1. Where the ink is known

![Known ink, the published picture, and the same model at three depths](docs/figures/pherc0814_side_by_side.jpg)

Left: ink as the organisers' own picture of their natively traced 2.4 um sheet shows it, laid onto four squares of
their auto-grown sheet on the 9.362 um scan. Next to it: their published Reader V3 picture of that sheet, then the
same model (Reader V3, by Domenico Russo), on the same scan and the same published surface, read by this repository
at the surface and 12 and 16 voxels toward the core of the scroll.

The four squares are 1.08 cm a side and overlap (4 of the 6 pairs share 44 to 53% of a square). Together they cover 2.8 cm2,
and the ink picture is known on 2.4 cm2 of that, so the four rows of the tables below are not four
independent tests. They were chosen earlier in this project as places where the sharp scan's picture shows clear
letters. They say at which depth the ink is there, not how common this is on the sheet; section 2 is about that.

How things are scored, here and below. "Ink" is where the reference picture is above one half of its range and
"bare" where it is below a quarter; pixels in between are not scored, which as a rule makes an AUC come out higher
than it would with every pixel counted (by how much was not measured). An AUC is the chance that a pixel of ink is brighter in the picture under test than
a bare pixel (0.5 is chance, 1 is perfect). "Lit" means a model's answer above one half.

Agreement with the known ink (AUC):

| square | published Reader V3 | published Reader V4 | published Argus V3 | published ink9um | Reader V3 here, at 0 | at -12 | at -16 | prize model here, at 0 | at -12 | at -16 |
|---|---|---|---|---|---|---|---|---|---|---|
| `sq_r2082_c28262` | 0.57 | 0.56 | 0.54 | 0.59 | 0.58 | **0.88** | **0.89** | 0.53 | **0.88** | **0.88** |
| `sq_r2162_c29342` | 0.54 | 0.52 | 0.52 | 0.51 | 0.53 | **0.78** | **0.75** | 0.50 | **0.82** | **0.78** |
| `sq_r2122_c28822` | 0.54 | 0.54 | 0.52 | 0.57 | 0.51 | **0.85** | **0.83** | 0.45 | **0.86** | **0.83** |
| `sq_r1682_c29162` | 0.52 | 0.50 | 0.52 | 0.51 | 0.53 | **0.84** | **0.79** | 0.45 | **0.85** | **0.83** |

All four pictures published for this sheet on the 9.362 um scan stay between 0.50 and 0.59. That is no fault of those
pictures: the published Reader V3 picture shows the layer the surface runs in (section 2; the other three were not
compared with the sharper scan), section 2 finds that layer almost blank here, and the known ink is the next layer's. Reader V3 read 12 voxels toward the core reaches 0.78 to 0.88, and a second public model with a
different network (the PHerc0211 prize model, by Priyank Aranke) reaches 0.82 to 0.88 at the same depth. Read
at the surface, both stay near chance like the published pictures, and our surface read of Reader V3 is close to the
published Reader V3 picture (they correlate at +0.77 to +0.82). So depth accounts for the difference; the smoothing
of the surface does not (the control at the end of this section).

Two cautions about these scores. The depth of 12 voxels was found on these squares, by the sweep below, so they do
not test that choice; the squares of section 2 do. And the models may know this scroll: the prize model's author
lists PHerc0814 among the scrolls it was trained on, and Reader V3's model card does not name its training scrolls.
We did not check whether either model saw labels of this region. The scores say at which depth the ink is. They do
not say how well a model reads a scroll it has never seen.

The window is narrow. Reader V3 by offset from the traced surface (in voxels; negative is toward the core), in both
layer orders:

| square | order | -24 | -20 | -16 | -12 | -8 | -4 | +0 | +4 | +8 | +12 | +16 | +20 | +24 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `sq_r2082_c28262` | rev | 0.68 | 0.84 | 0.89 | 0.88 | 0.81 | 0.70 | 0.58 | 0.55 | 0.50 | 0.51 | 0.53 | 0.48 | 0.48 |
| `sq_r2082_c28262` | fwd | 0.50 | 0.49 | 0.41 | 0.42 | 0.44 | 0.51 | 0.55 | 0.55 | 0.52 | 0.55 | 0.54 | 0.52 | 0.51 |
| `sq_r2162_c29342` | rev | 0.55 | 0.66 | 0.75 | 0.78 | 0.64 | 0.53 | 0.53 | 0.58 | 0.61 | 0.61 | 0.61 | 0.55 | 0.50 |
| `sq_r2162_c29342` | fwd | 0.52 | 0.53 | 0.57 | 0.49 | 0.43 | 0.42 | 0.44 | 0.42 | 0.42 | 0.48 | 0.51 | 0.53 | 0.50 |
| `sq_r2122_c28822` | rev | 0.59 | 0.77 | 0.83 | 0.85 | 0.76 | 0.60 | 0.51 | 0.54 | 0.52 | 0.57 | 0.56 | 0.53 | 0.54 |
| `sq_r2122_c28822` | fwd | 0.57 | 0.57 | 0.49 | 0.47 | 0.41 | 0.40 | 0.43 | 0.46 | 0.55 | 0.67 | 0.67 | 0.65 | 0.58 |
| `sq_r1682_c29162` | rev | 0.60 | 0.66 | 0.79 | 0.84 | 0.72 | 0.56 | 0.53 | 0.45 | 0.48 | 0.57 | 0.62 | 0.59 | 0.58 |
| `sq_r1682_c29162` | fwd | 0.65 | 0.65 | 0.59 | 0.60 | 0.46 | 0.41 | 0.47 | 0.48 | 0.60 | 0.65 | 0.68 | 0.67 | 0.54 |

The agreement is confined to a band about 16 voxels (150 um) deep. It is highest at -12 to -16; toward the surface
it is down to 0.53 to 0.70 at -4 and gone at 0; on the far side it falls more slowly (0.66 to 0.84 at -20,
0.55 to 0.68 at -24). In the other layer order (`fwd`) the scores lie between 0.40 and 0.68. The highest of them, 0.65 to 0.68, are on 2 of the 4 squares at +12 to +20 (outward of the surface) and at -24 to -20; we did not look into what the model responds to there. At the depth of the known writing (-12 and -16) that order stays at 0.41 to 0.60. The known writing shows in one order only, and which one follows from
which way the written face looks (here toward the core, with the layer numbers growing outward).

![Reader V3 at thirteen depths, both orders](docs/figures/pherc0814_reader-v3_by_depth.jpg)

The surface is smoothed before it is read (`tools/tifxyz_smooth.py`, over 24 voxels). That moves its points by 1.7 voxels at the median and 13 at the 95th percentile. On these four squares the smoothing is not what makes the difference (the whole-sheet read of section 2 was made on the smoothed surface only). On the surface exactly as published (`examples/pherc0814/unsmoothed.sh`) Reader V3 scores 0.51 to 0.58 at the surface and 0.78 to 0.91 at its best depth:

| square | surface as published, at 0 | at -12 | best depth | smoothed (the table above), at 0 | at -12 |
|---|---|---|---|---|---|
| `sq_r2082_c28262` | 0.58 | 0.88 | **0.91** at -16 | 0.58 | 0.88 |
| `sq_r2162_c29342` | 0.54 | 0.78 | **0.78** at -12 | 0.53 | 0.78 |
| `sq_r2122_c28822` | 0.51 | 0.85 | **0.85** at -12 | 0.51 | 0.85 |
| `sq_r1682_c29162` | 0.52 | 0.84 | **0.84** at -12 | 0.53 | 0.84 |

In the other layer order the read on the surface as published stays at or below 0.67 on 3 of the squares and reaches 0.74, at -24, on `sq_r1682_c29162` (`results/pherc0814/unsmoothed_by_offset.tsv`).

## 2. The whole sheet

`examples/pherc0814/sheet.sh` reads the sheet in squares of one centimetre, each at five depths (0, 4, 8, 12 and 16
voxels from the traced surface toward the core) and in both layer orders, and `tools/sheet_compose.py` lays every
depth onto the grid of the published flat picture: 161 squares, 77 cm2 of traced surface,
48 minutes on one RTX 5080. Six of the whole-sheet pictures of our run, in full size (TIFF, 51,780 by 5,400
pixels), are attached to [this repository's release](../../releases).

![The sheet, first half: the published picture, the same surface read 12 voxels deeper, and where the model lights a block](docs/figures/sheet_overview_1.jpg)
![The sheet, second half](docs/figures/sheet_overview_2.jpg)

Top row: the organisers' published Reader V3 picture, made at the traced surface. Middle row: the same model on the
same surface, read 12 voxels deeper. Bottom row: where the model lights a tenth or more of a 1.2 mm block, at the
surface, 12 voxels deeper, or both. (Black in the middle row: the published surface file has no points there. It has points on 34% of its grid, while the published picture covers 61% of the same grid; where the file has no points the published picture is flat grey, with 0.5% of its pixels lit against 13.8% where there is surface: `tools/sheet_coverage.py`. Squares with surface on under 15% of them were not read, so a little of the black has surface.)

Of the 4,057 blocks of 128 pixels (1.2 mm) that have traced surface on 90% or more of them (58 of the 77 cm2), Reader V3 lights a tenth or more of the block only at the surface in 23%, only 12 voxels deeper in 14%, at both depths in 10% and at neither in 53%. A lit block is not always ink. In the other layer order (`fwd`), in which the known writing does not show, the same count gives 11%, 12%, 5% and 73%, on other blocks (between the two orders the blocks' lit shares correlate at +0.03 at the surface and 0.00 deeper). On the 10 squares read on the sharper scan (below), the blocks that order lights are lit on the sharper scan about as often as any block is (31% against 26% of all blocks 12 voxels deeper, 36% against 39% at the surface). So what it lights is taken to be the model's false response, and the proper order may hold a like amount of it beside the ink. How far a lit block can be trusted is measured on the sharper scan, below.

The sheet runs round the scroll several times, so the layer beneath it can be the sheet itself, one turn further on; what the deeper read shows there, the published picture then shows too, at another place. `tools/sheet_turns.py` measures where that is, on the surface file alone: beneath 29% of the blocks lit 12 voxels deeper it finds the sheet's own next turn 6 to 22 voxels toward the core (25% of those lit deeper only, 34% of those lit at both; 19% of all blocks, 14% of those lit at neither depth). Beneath the rest it finds no turn of this sheet at that depth, so this sheet's picture is not expected to show the deeper layer at another place; the known squares are of that kind (0% of their points).

`tools/sheet_turn_check.py` tests that in the pictures, and it is a check of the deeper read that needs no sharper scan and no second model. At 17,096 of the 236,234 grid points of the surface (7.2%) another turn of the sheet passes within 3 voxels of the point 12 voxels beneath. There the read 12 voxels deeper is compared with the organisers' published picture at the matching place of that other turn, as means over windows of 48 pixels (0.45 mm; one every 20 pixels, so they overlap). Over 13,676 windows the two correlate at +0.84 (+0.81 to +0.89 by how far that turn's surface lies from the point, in bins of one voxel). The controls: the deeper read against the published picture at its own place, +0.12; our read at the surface against the published picture one turn further on, +0.07; the published picture one turn further on, moved 400 columns along the sheet, against the deeper read, +0.18 one way and +0.12 the other. What was expected (+0.30 or more, and 0.15 or more above every control) was written down before the tool existed (`docs/FIXED_BEFOREHAND.md`), and it holds. Both pictures are made by the same model from the same scan, so this shows that the deeper read looks where we say it does and gives what a surface traced there gives. It does not show that what the model lights is ink.

![A window where both reads show strokes](docs/figures/sheet_crop_checked.jpg)

A window of 1.9 by 2.6 cm where both reads show strokes. The read 12 voxels deeper shows other strokes than the
published picture. The square `sq_r2048_c20480`, which lies in this window, is one of those read on the sharper scan
below: there the sharp-scan model finds ink in both layers.

![The region of the four known squares](docs/figures/sheet_crop_known.jpg)

The window of 1.9 by 2.6 cm that holds the four known squares of section 1. The published picture shows little
there; the read 12 voxels deeper shows letter-sized strokes, some of them in rows. Cut out of the whole-sheet
pictures, the four squares score:

| picture of the whole sheet | lit share of the traced surface | AUC `sq_r2082_c28262` | AUC `sq_r2162_c29342` | AUC `sq_r2122_c28822` | AUC `sq_r1682_c29162` |
|---|---|---|---|---|---|
| published by the organisers (Reader V3, at the traced surface) | 13.8% | 0.57 | 0.54 | 0.54 | 0.52 |
| Reader V3 here, at the traced surface | 12.1% | 0.56 | 0.54 | 0.52 | 0.53 |
| Reader V3 here, 12 voxels deeper | 8.4% | **0.90** | **0.80** | **0.88** | **0.83** |
| the five depths in one picture, `region` | 14.8% | 0.90 | 0.78 | 0.84 | 0.80 |
| the five depths in one picture, `pixmax` | 23.8% | 0.89 | 0.77 | 0.84 | 0.75 |

`pixmax` and `region` are two ways `tools/sheet_compose.py` offers to put the five depths into one picture: every
pixel takes the largest value over the depths, or every pixel takes the depth that lights most of the centimetre
round it. They show what the model lights at any of the depths, and where both layers carry ink they show two
layers of writing over each other, so the pictures to read are the single depths. On the 6 squares with surface on 90% or more of them where the published picture is lit on 15% or more, `pixmax` keeps 87% of the published picture's lit pixels at the median (81% at the least) and `region` 70% (59%); our own read at the surface keeps 78% (74%).

### Both layers on the sharper scan

There is no known ink outside the known squares. But the scroll's 2.399 um scan covers the whole scroll, so any
square of the sheet can be read a second time, four times sharper and by a different model.
`examples/pherc0814/sharp_check.sh` carries a square's surface into that scan with the organisers' registration of
the two scans, finds the papyrus layer the surface runs in and the next layer toward the core from brightness alone,
and reads each from its own stack with the organisers' sharp-scan model (Hecate 2.4 um). Measured in the sharper scan, the middles of the two layers lie 46 to 60 of its voxels apart (by square, between the median middles): 109 to 143 um, or 12 to 15 voxels of the 9.362 um scan. The middle of the layer the surface runs in lies 1 to 10 of the sharper scan's voxels (2 to 24 um) outward of the traced surface, as the registration of the two scans carries that surface into the sharper scan. So from the traced surface the middle of the next layer lies 10.4 to 14.1 voxels of the 9.362 um scan toward the core (11.1 to 11.4 on the 4 known squares), which is close to the depth the read of section 1 found. The layers are found in blocks of 128 pixels of the sharper scan (0.3 mm): the surface's own layer in 92 to 99% of a square's blocks and a next layer in 74 to 89%; a block without one takes its neighbours' value (`results/pherc0814_sharp/<square>_layer.json`).

On the 10 squares outside the known region the sharp model lights 3 to 16% of a square in the surface's layer and 2 to 16% in the next, and 0.2 to 3.5% in both at the same pixel (pictures that had nothing to do with each other would give 0.05 to 1.59%). The overlap is above that on 7 of the 10 squares (1.7 times at the median, 4.5 at the most), so the two pictures are not fully independent of each other: some of one layer's ink may show in the other layer's stack.

![One of the known squares on both scans](results/pherc0814_sharp/sq_r2082_c28262.jpg)

One of the four known squares. From the left: the published picture; then two pairs: Reader V3 here at the surface,
beside the sharp scan's picture of the layer the surface runs in; and Reader V3 here 12 voxels deeper, beside the
sharp scan's picture of the next layer toward the core; last, the known ink. The surface's own layer is nearly empty
on both scans. The read 12 voxels deeper shows, coarsely, the strokes that the sharp scan and the known ink show one
layer down.

![A square where the sharp scan shows ink in both layers](results/pherc0814_sharp/sq_r2048_c20480.jpg)

A square where the sharp-scan model finds ink in both layers (the same panels, without known ink). The published
picture shows strokes, and many of them are strokes the sharp scan shows in the layer the surface runs in. The
strokes of the deeper read are other strokes, and many of them coincide with what the sharp scan shows one layer
down.

Which squares. The four known squares of section 1, read first. Then every square of the whole-sheet run that has
surface on 90% or more of it, seven in all:

- one picked by eye from its 9.362 um pictures before any rule existed (`sq_r2048_c20480`);
- two by a rule written before the whole sheet had been read: the largest gain (what the five depths together light
  beyond the published picture), 2,000 columns or more from the square picked by eye, from the known squares and
  from each other. The spacing matters: among the squares the rule could take, `sq_r2048_c5120` is second by gain
  and a neighbour of the first, so the rule passed over it and took `sq_r2048_c13312`;
- two that were the only ones left for a random draw of three, planned while the sheet was being read; so nothing
  was drawn;
- two that those rules had left out, added so that none of the seven is selected away. One of them lies almost
  wholly inside the known squares and is counted with them.

And four drawn at random, with a fixed seed, among the squares with surface on 50 to 90%. The last two additions
were written when the whole sheet had been read on the 9.362 um scan and the result of the square picked by eye was
known; no other square outside the known region had been read on the sharp scan then. That leaves 10
squares outside the known region, and they are the test.

15 squares went through it (`examples/pherc0814/sharp_places.txt`). The 4 known squares were read first, because there the sharp read can itself be checked. Against the organisers' own picture of the sharp scan, our read of the next layer scores AUC 0.78 to 0.91 and our read of the layer the surface runs in 0.49 to 0.55; the sharp model lights 1 to 2% of the surface's layer there and 9 to 18% of the next. So in these squares the surface runs in a layer that carries almost no ink, and the known writing is in the layer beneath it.

What was expected of the 10 squares outside the known region (1 picked by eye, 9 by rule) was written down before any of them had been read on the sharp scan (`docs/FIXED_BEFOREHAND.md`; which rule chose which square, and when, is in "Which squares" above): each sharp layer agrees better with the 9.362 um read at its own depth than with the read at the other depth. That is, the read 12 voxels deeper correlates more with the sharp scan's next layer than the read at the surface does, and the read at the surface more with the layer the surface runs in than the deeper read does. It holds on 9 of the 10 (not on `sq_r1024_c38912`, where the sharp model lights 3% of the surface's layer and 2% of the next); the smallest of the differences is -0.07 for the next layer and +0.13 for the surface's layer. It is a comparison, not a clean split: the deeper read still agrees with the surface's layer at -0.03 to +0.33. On those 10 squares the read 12 voxels deeper correlates with the next layer at +0.05 to +0.60 (median +0.40), the read at the surface at -0.08 to +0.18 and the published picture at -0.06 to +0.18; the other layer order read at -12, a control, at -0.11 to +0.24. The control is not below the deeper read on `sq_r1024_c38912` (+0.15 against +0.05). Every square:

| square | how it was chosen | surface on | sharp scan lit: surface's layer, next layer | correlation with the sharp scan's picture of the surface's layer: published, here at 0, here at -12 | correlation with its picture of the next layer: published, here at 0, here at -12 | control: the other layer order at -12, with the next layer | the sheet's own next turn beneath |
|---|---|---|---|---|---|---|---|
| `sq_r2082_c28262` | known ink (a square of section 1) | 100% | 1%, 18% | +0.06, **+0.10**, +0.09 | +0.10, +0.12, **+0.66** | -0.06 | 0% of the square |
| `sq_r2162_c29342` | known ink (a square of section 1) | 93% | 2%, 9% | +0.39, **+0.38**, +0.06 | -0.05, -0.02, **+0.50** | +0.09 | 0% of the square |
| `sq_r2122_c28822` | known ink (a square of section 1) | 99% | 2%, 13% | +0.23, **+0.24**, +0.02 | 0.00, +0.05, **+0.58** | -0.06 | 0% of the square |
| `sq_r1682_c29162` | known ink (a square of section 1) | 86% | 2%, 9% | +0.42, **+0.39**, +0.03 | +0.02, +0.03, **+0.45** | -0.03 | 0% of the square |
| `sq_r2048_c28672` | left out by the rule; lies inside the known squares | 100% | 1%, 12% | +0.06, **+0.13**, 0.00 | +0.05, +0.01, **+0.66** | -0.02 | 0% of the square |
| `sq_r2048_c20480` | by eye, before any rule | 97% | 10%, 13% | +0.53, **+0.52**, +0.33 | +0.07, +0.07, **+0.60** | -0.11 | 24% of the square |
| `sq_r2048_c6144` | largest gain | 93% | 13%, 10% | +0.56, **+0.58**, +0.13 | +0.02, +0.01, **+0.47** | +0.16 | 6% of the square |
| `sq_r2048_c13312` | largest gain | 95% | 9%, 10% | +0.51, **+0.49**, -0.02 | -0.01, 0.00, **+0.57** | -0.02 | 81% of the square |
| `sq_r2048_c35840` | left for the random draw | 99% | 16%, 5% | +0.61, **+0.59**, -0.03 | -0.04, -0.05, **+0.26** | -0.04 | 2% of the square |
| `sq_r1024_c48128` | left for the random draw | 91% | 12%, 4% | +0.53, **+0.54**, +0.22 | +0.11, +0.10, **+0.33** | +0.15 | 0% of the square |
| `sq_r2048_c5120` | left out by the rule (a neighbour of the first by gain) | 97% | 10%, 4% | +0.39, **+0.40**, -0.02 | -0.02, -0.03, **+0.15** | +0.04 | 3% of the square |
| `sq_r1024_c38912` | at random, surface on 50 to 90% | 54% | 3%, 2% | +0.15, **+0.15**, +0.03 | +0.09, +0.12, **+0.05** | +0.15 | 2% of the square |
| `sq_r3072_c32768` | at random, surface on 50 to 90% | 72% | 5%, 5% | +0.35, **+0.35**, +0.05 | -0.06, -0.08, **+0.24** | +0.04 | 0% of the square |
| `sq_r1024_c22528` | at random, surface on 50 to 90% | 84% | 7%, 6% | +0.51, **+0.50**, +0.19 | +0.07, +0.09, **+0.54** | -0.06 | 62% of the square |
| `sq_r1024_c9216` | at random, surface on 50 to 90% | 69% | 10%, 16% | +0.51, **+0.45**, +0.13 | +0.18, +0.18, **+0.50** | +0.24 | 63% of the square |

Seen afterwards, and not a test: how well the deeper read agrees with the next layer goes with how much ink the sharp scan finds there (rank correlation +0.82 over the 10 squares), from +0.50 where the sharp model lights 16% of the next layer to +0.05 where it lights 2%. Also seen afterwards: on 3 of the squares (`sq_r2048_c13312`, `sq_r1024_c22528`, `sq_r1024_c9216`) the sheet's own next turn lies beneath half or more of the square, so most of the next layer there is this sheet again, one turn further on, where the published picture shows it (the check on the whole sheet, above). On those the median correlation of the deeper read with the next layer is +0.54; on the other 7, where it lies beneath 24% of the square at the most, it is +0.26. (On the known squares, where it lies beneath none of the square, the correlations are +0.45 to +0.66; those squares were chosen for their clear letters.) Block by block (the count below), on the first kind the sharp model lights the next layer in 63% of the blocks the deeper read lights (47 of 75) and in 12% of those it does not light (11 of 91); on the second kind in 55% (72 of 131) and 8% (26 of 310). So block by block the deeper read is no better on the first kind. The squares of the first kind hold more next-layer ink (the sharp model lights the next layer in 35% of their blocks against 22%), and over the 10 squares the share of a square that lies over the sheet's own next turn goes with the share of the next layer the sharp model lights (rank correlation +0.77). With 10 squares these two things seen afterwards cannot be told apart.

Block by block, in the 1.2 mm blocks of the whole-sheet count (607 blocks on these 10 squares): the sharp scan lights a tenth or more of the block in the next layer in 26% of them. Of the 206 blocks the read 12 voxels deeper lights, it does so in 58%; of the 401 it does not light, in 9%. For the layer the surface runs in: 39% of all blocks, 61% of the 278 the read at the surface lights, 20% of the others. The control, the other layer order: 31% of the 122 blocks its read at -12 lights, and 36% of the 86 its read at the surface lights. So a lit block in the proper order marks a place where the sharp model finds ink in that layer about 6 times as often as elsewhere for the deeper read, and about 3 times as often for the read at the surface; and it is wrong often enough (the sharp scan does not light 42% of the blocks lit deeper) that the map above is a guide to where to look, not a count of ink. These 10 squares are not a random sample of the sheet (one was picked by eye and two for their gain), so the shares need not hold elsewhere.

The five depths in one picture, against both sharp layers taken together (per pixel the larger of the two), with
two marks fixed before those 10 squares were read: the correlation at least +0.30 and at least 0.12 above the
published picture's (a margin set from the four known squares: half the smallest found there), and the AUC at least
0.70 and at least 0.10 above the published picture's. The squares of the known region are listed and not counted.
For the square picked by eye, `sq_r2048_c20480`, "before" means before its numbers existed: its AUC mark was
withdrawn for some minutes over a mistake in our own tool and restored as first written, and its correlations were
seen before its corrected AUC (`docs/FIXED_BEFOREHAND.md`).

| square | correlation with both sharp layers: published, here at 0, here at -12, five depths in one | AUC against the sharp scan's ink: published, five depths in one | marks met: correlation, AUC |
|---|---|---|---|
| `sq_r2082_c28262` | +0.11, +0.14, +0.65, **+0.67** | 0.58, **0.89** | (known region: not counted) |
| `sq_r2162_c29342` | +0.11, +0.14, +0.48, **+0.53** | 0.55, **0.86** | (known region: not counted) |
| `sq_r2122_c28822` | +0.08, +0.13, +0.55, **+0.56** | 0.56, **0.86** | (known region: not counted) |
| `sq_r1682_c29162` | +0.19, +0.19, +0.42, **+0.44** | 0.61, **0.80** | (known region: not counted) |
| `sq_r2048_c28672` | +0.06, +0.04, +0.64, **+0.59** | 0.56, **0.85** | (known region: not counted) |
| `sq_r2048_c20480` | +0.36, +0.36, +0.57, **+0.60** | 0.69, **0.86** | yes, yes |
| `sq_r2048_c6144` | +0.42, +0.44, +0.38, **+0.54** | 0.74, **0.83** | yes, no |
| `sq_r2048_c13312` | +0.34, +0.33, +0.40, **+0.55** | 0.70, **0.84** | yes, yes |
| `sq_r2048_c35840` | +0.52, +0.50, +0.10, **+0.52** | 0.80, **0.82** | no, no |
| `sq_r1024_c48128` | +0.48, +0.49, +0.32, **+0.51** | 0.76, **0.79** | no, no |
| `sq_r2048_c5120` | +0.31, +0.32, +0.06, **+0.30** | 0.72, **0.71** | no, no |
| `sq_r1024_c38912` | +0.16, +0.18, +0.05, **+0.14** | 0.68, **0.67** | no, no |
| `sq_r3072_c32768` | +0.19, +0.19, +0.20, **+0.34** | 0.57, **0.77** | yes, yes |
| `sq_r1024_c22528` | +0.39, +0.41, +0.48, **+0.56** | 0.74, **0.86** | yes, yes |
| `sq_r1024_c9216` | +0.39, +0.37, +0.45, **+0.45** | 0.73, **0.82** | no, no |

Both marks are met on 4 of the 10 squares, the correlation mark on 5 and the AUC mark on 4. By how the squares were chosen: by eye, before any rule, both marks on 1 of 1; largest gain, both marks on 1 of 2; left for the random draw, both marks on 0 of 2; left out by the rule (a neighbour of the first by gain), both marks on 0 of 1; at random, surface on 50 to 90%, both marks on 2 of 4. Without the margins: the five depths in one picture agree with the two sharp layers more than the published picture does, by both measures, on 8 of the 10. Of the two ways to put the depths into one picture, the rule fixed beforehand (the higher median correlation with both sharp layers over the 4 squares first chosen by rule, cut from the whole-sheet pictures; `pixmax` if they are within 0.02) gives `pixmax`: `pixmax` +0.52, `region` +0.48. The marks ask how much one picture of all depths gains over the published one; whether the deeper read shows the next layer is the question of the table before.

## What this does not show

- **It is one sheet of one scroll.** How a traced surface lies to the writing depends on the tracer and on the
  sheet, and other teams sweep depth for their own segments. What is shown here is a measured case where the
  published pictures of a sheet do not show what the sharper scan shows one layer away, and tools that find it on
  the 9.362 um scan.
- **Whose ink the deeper layer is, is not decided here.** Scrolls are as a rule written on one side, so where both
  layers really carry ink they are most simply two neighbouring wraps of the roll in contact. (The sharp scan's
  pictures of the two layers overlap more than chance on most squares, so a response in both is not always two
  layers of writing: section 2.) Where only the deeper one carries ink, the surface may run in a neighbouring wrap
  that is blank there, or in a part that has split off the written sheet; the scans as read here do not tell these
  apart. What `tools/sheet_turns.py` can tell is where the same traced sheet passes through that layer on another
  turn, and that is the minority of it. Where it does, the deeper read is not new: `tools/sheet_turn_check.py` finds
  it in the published picture one turn further on (section 2). Among the 10 squares tested on the sharper scan, the median agreement of the deeper read with the next layer is higher on the 3 of that kind (+0.54 against +0.26), though the best single square is not one of them; those squares also hold more ink, so this is not a clean comparison (section 2).
- **Other traced sheets may show the same ink.** A scroll has many traced sheets, and one that runs in the deeper
  layer shows that layer's ink, as the organisers' natively traced 2.4 um sheet does in the known squares. Which
  other published sheets cover the rest was not checked.
- **The models may know this scroll.** See the cautions in section 1. The check on the sharper scan compares two
  models' pictures; neither is ink seen by eye. The sharp-scan model's card names one other scroll and unnamed
  "other scrolls" as its training data, so it may know this scroll too.
- **The known ink is itself a model's picture** (the organisers' ink picture of the 2.4 um scan), carried onto the
  9.362 um sheet through the published registration of the two scans. It is known on 86 to 95% of each square.
- **A lit block is not a finding.** The whole-sheet map counts where a model responds. The control in the other
  layer order and the block count on the sharper scan (section 2) say how often that is ink.
- **It does not make the 9.362 um scan readable.** A blind reader (a language model that is shown pictures without
  their origin; `docs/BLIND_PROTOCOL.md`) who was shown the single-depth pictures of the four known squares among
  other pictures, and asked to score "ink of handwriting", gave them 5, 5, 3 and 2 out of 10, all under the line of
  6 from which a picture counted as of interest. Another reader, in another batch, gave their Reader V3 pictures 8,
  4, 2 and 7 (line: 6) and their prize-model pictures 2 and 2. The mark set for these controls, two of the four at
  the line in every model used, was missed in both batches. The strokes are in the right places; at this resolution
  they are blocky. The use is in knowing where the ink is: for tracing, for labels, for deciding where a sharper
  scan should be read.
- **Only depths toward the core were read on the whole sheet** (0 to 16 voxels). On the known squares the reads
  outward of the surface score 0.45 to 0.62 against the known ink in the order that shows it and up to
  0.68 in the other order (section 1). Whether other ink lies there was not tested (in the other order the
  models do light there: "Use it on another sheet", below), and neither was anything deeper than the next layer.
- **Which way round the deeper layer's letters stand was not checked.** Every picture here is on the grid of the
  sheet's published flat picture, both layers seen from the same side. Whether the strokes of the deeper layer read
  as letters that way round or mirrored, we did not judge.
- **`pixmax` lights more than the ink.** It takes the brightest answer of five readings, so it also takes the fog of
  each.
- **"Fixed beforehand" rests on our word.** The expectations and marks were written into the project's notebook
  before the results existed; `docs/FIXED_BEFOREHAND.md` gives them with their times, and says what was changed
  afterwards and why. The notebook's history is not public.
- **The same sweep found nothing on PHerc0800**, the only scroll of the First Letters Prize that has organisers'
  sheets (`results/pherc0800/`), and a wider screen of all sixteen prize volumes found nothing either
  (`docs/ATLAS_SCREEN.md`). In both, the known letters hidden in the batch as a control were missed as well, so
  each "nothing" is worth less than it sounds (`docs/BLIND_PROTOCOL.md`). Depth is one reason an ink picture can be
  empty; it is not the only one.

## Reproduce

Set-up (two Python environments, the public models, the organisers' code): `docs/SETUP.md`. Then

```bash
bash examples/pherc0814/run.sh          # section 1: the four known squares, both models (20 min, 1.1 GB)
bash examples/pherc0814/unsmoothed.sh   # section 1: the control on the surface as published (5 min)
bash examples/pherc0814/sheet.sh        # section 2: the whole sheet at five depths, the pictures, the figures
bash examples/pherc0814/sharp_check.sh  # section 2: the squares of sharp_places.txt on the 2.4 um scan
```

Times are for one RTX 5080. The whole sheet took 48 minutes, with other jobs of ours running on the
same machine; a square on the sharp scan takes about
7 minutes and 7.5 GB of download, which is deleted afterwards.

What was run from a clean copy of this repository before publication: `run.sh`, with Python environments built from
nothing, and it gave its table back; `unsmoothed.sh`; `sharp_check.sh`, for every square of its list; and `sheet.sh`
for one column of the sheet, whose squares came out identical to those of our run, and for the composing, the
figures, the tables and the check where the sheet passes beneath itself. The 161 squares of the whole-sheet pictures were read once, by the same commands, before
they were packaged.

## Use it on another sheet

```bash
# a square of a published surface (tifxyz), cut exactly as published: 1,157 pixels are about 1 cm on a 9 um scan
.venv/bin/python -I tools/tifxyz_smooth.py <tifxyz dir> <smoothed dir> sigma=24
.venv/bin/python -I -u tools/tifxyz_direct.py <smoothed dir> <row0> <col0> 1157 out/sq [umbilicus=<centre line json>]

# thirteen depths, both layer orders; add truth=<picture> valid=<picture> to score against known ink
bash tools/depth_sweep.sh out/sq <volume zarr url> data/chunks out/sq/sweep model=reader-v3
```

`depth_sweep.sh` writes `depth.tsv` (share lit and, with truth, AUC for every depth and order), `depth.jpg` and one
picture per depth. Any checkpoint of the organisers' 17-layer network can be given with `weights=`; `model=prize0211`
runs the 16-layer network of the PHerc0211 prize. Rows and columns are pixels of the segment's published flat
picture, so every output lies on that picture's grid. With `umbilicus=` the layer numbers grow outward from the
scroll's centre line; without it they grow along the grid's own normal. For a whole sheet,
`examples/pherc0814/sheet.sh` is fifty lines to copy: it needs the surface, the volume's address and the size of the
flat picture. Two lower-level tools, `tools/restack.py` and `tools/window_render.py`, fall back to the scan of
PHerc1218, the scroll this project began on, when no volume is given (`SCROLL_ID` and `SCROLL_SCAN` in
`tools/sheet_fullres.py`); `depth_sweep.sh` always gives it.

Here the depth was found with known ink to score against. Where there is none, nothing chooses a depth except the sweep itself, and on the known squares the sweep alone would not have settled it. Scored against the known ink, one layer order shows it in a band of depths about 16 voxels deep and the other does not (section 1). But the share of a square that a model lights, which is all there is to go by without known ink, does not single that band out: on 2 of the 4 squares the other order lights as much, or more, +16 to +20 voxels outward of the surface, in both models (`sq_r2162_c29342`: Reader V3 14% at +20 against 12% at -16, the prize model 29% at +16 against 27% at -12; `sq_r1682_c29162`: Reader V3 14% at +16 against 12% at -8, the prize model 28% at +16 against 25% at -12). Against the known ink the reads at those outward peaks score 0.49 to 0.68, so they do not show the known writing; what the models respond to there was not tested. So a sweep without known ink names depths at which to look again: with a second model, with a sharper scan, or, where the sheet passes beneath itself, with the sheet's own picture one turn further on (section 2). It does not say where there is ink.

## Also in this repository

Three things we did on the way, kept because the negative results and the method may save others time:

- `docs/ATLAS_SCREEN.md`: the public patch set ATLAS-15k read on all sixteen First Letters volumes, at the traced
  surface and one layer to either side, with two repairs that the patches need. No writing was found.
- `docs/BLIND_PROTOCOL.md`: how pictures were judged: blind readers, known letters for the pass line, and hidden
  controls, which showed that a clean "nothing" from such a screen is worth less than it looks.
- `docs/REFILTER.md`: `tools/vctomo_refilter.py` changes the phase filter and the unsharp mask of a finished
  reconstruction without the raw X-ray frames (checked against six real rebuilds, +0.989 to +0.999), and what that
  showed: on the two squares scored, where the published chain is already near the top of the scale, no other
  phase strength gave the ink models we ran a clearly better score.

## Credits and licences

Code: MIT (`LICENSE`). The scans, traced sheets and ink pictures are the Vesuvius Challenge's (CC BY-NC 4.0), and
so is every picture here that is derived from them. Models: Reader V3 by Domenico Russo; the PHerc0211 prize model
by Priyank Aranke (weights CC BY-NC 4.0), whose network `tools/prize0211_ink.py` re-implements; Hecate 2.4 um by the
Vesuvius Challenge team, run through its own runtime. The organisers' code is imported from a checkout, not copied.
Details: `THIRD_PARTY_NOTICES.md`.

The code and the experiments were written and run with Claude (Anthropic's AI model) under the direction of the
repository's owner. The project's lab notebook is not part of this repository; what matters from it is in `docs/`.
