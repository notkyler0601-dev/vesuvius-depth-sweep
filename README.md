# vesuvius-depth-sweep

**Shows ink that the usual picture of a Vesuvius scroll can miss, by reading the papyrus at many depths instead of one.**

**What it does.** The scrolls buried by Vesuvius are too fragile to unroll, so the [Vesuvius Challenge](https://scrollprize.org)
reads them from X-ray scans: a sheet of papyrus is traced through the scan, and an AI model looks for ink along the trace. If
the writing is one papyrus layer further in, that picture comes out nearly blank. This tool runs the same public model along
the same trace at many depths and gives you one picture for each.

**Key results.** On four squares of our test sheet, a sharper scan shows where the ink is. Measured against it, the four
published pictures score 0.50 to 0.59, little better than chance (0.5 is chance, 1 is a perfect match). One of the same
models, read 0.11 mm deeper, scores **0.78 to 0.88**. No training is required, and the whole sheet took 48 minutes on a
single consumer graphics card.

![Three pictures of the same square centimetre of papyrus. The published picture is almost blank and scores 0.57. The same model read 0.11 mm deeper shows letters and scores 0.88. The third shows the ink that is known from a sharper scan.](docs/figures/opening.png)

This is the clearest of the four squares. We found the depth on these four, so we checked it on ten others:
[what was measured](#what-was-measured).

**What it is not:** new text. The test sheet belongs to PHerc0814, a scroll that is already being read, because there the
answer can be checked. The strokes are in the right places, but at this resolution they are blocky and often hard to read. On
a sheet where no ink is known, the tool shows you where to look; it cannot say by itself which depth is right.
[All limits](#limits)

## Try it in a minute

No graphics card, no model and no download of scans, only Python 3.12:

```bash
git clone https://github.com/notkyler0601-dev/vesuvius-depth-sweep
cd vesuvius-depth-sweep
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
bash tests/run.sh
```

This makes a tiny scroll with one word written on the traced layer and another hidden on the layer below, runs the whole
chain on it and checks what comes out. Then open `out/tests/read/tiny_part1.jpg`: the hidden word cannot be seen at the
trace and is plain to read 12 voxels deeper. (A simple stand-in takes the place of the ink model here.)

## Use it on your own sheet

First the set-up in [docs/SETUP.md](docs/SETUP.md): two Python environments, the public ink model and the organisers'
code. It needs a graphics card with 16 GB, or a Mac with Apple silicon, and for a whole sheet as large as ours about 12 GB
of memory. Then it is one command:

```bash
bash tools/read_sheet.sh <sheet> <scan> out/my_sheet
```

`<sheet>` is a traced sheet (a tifxyz folder or its web address) and `<scan>` the scan it was traced on (the address of
the zarr). Both models were made for scans with voxels of about 9 µm. For example, the square centimetre in the picture above
(it downloads about 0.4 GB of the scan):

```bash
DATA=https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHerc0814
SCAN=$DATA/volumes/20250804134230-9.362um-1.2m-113keV-masked.zarr
SHEET=$DATA/segments/20250926051122-auto_grown_20250926051122829/mesh/20250926051122-on-20250804134230-9.362um.tifxyz

bash tools/read_sheet.sh $SHEET $SCAN out/first_try rows=2082-3239 cols=28262-29419
```

You get one overview with all the depths side by side (its name ends in `_part1.jpg`; for a long sheet there are several
parts) and one full-size TIFF per depth. The TIFFs lie on the grid of the sheet's published flat picture, so they can be laid over it pixel by pixel. A run that was
stopped goes on where it was when you give the same command again.

| option | what it does |
|---|---|
| `rows=0-2000 cols=500-3000` | read only this part, in pixels of the flat picture |
| `centres=-16,-12,-8,-4,0` | the depths, in voxels from the trace (default: -16 to 16 in steps of 4) |
| `core=<json>` | the scroll's centre line, so that minus always means "toward the core"; the organisers publish one for some scrolls, under `<scroll>/representations/umbilicus/` in the same bucket |
| `order=fwd` | draw the other layer order (both are always read, so this takes seconds) |
| `published=<tif>` | put the published picture on top, to compare |
| `model=prize0211` | the PHerc0211 prize model instead of Reader V3 |
| `weights=<file>` | your own checkpoint of the network behind Reader V3 (17 layers) |

**How to read the result.** Look for strokes that hold over a few neighbouring depths (on our test squares the letters show
over about 16 voxels) and in one layer order only. Which order that is depends on which way the sheet's grid faces, so
without `core=` look at both. Then check the depth in a second way: with the other model, with a sharper scan, or with a
sheet traced through that layer. The share of a picture that lights up is not enough to pick a depth; on two of our four
test squares the wrong side lit up as much as the right one ([why](docs/REPORT.md#4-where-no-ink-is-known)).

## How it works

The same square centimetre again. The orange line is the depth being read, the band round it is all the model gets to see:

![The depth being read moves down from the trace, layer by layer. At the trace the picture is almost blank. About 8 voxels deeper letters appear, the score peaks 12 to 16 voxels down, and further down they fade again.](docs/figures/depth_sweep.gif)

1. The traced surface is smoothed a little, and the scan is cut into thin layers along it, one voxel (0.009 mm) apart.
2. The ink model looks at 17 layers at a time. Its window is centred on the trace, then 4 voxels deeper, then 8, and so
   on, on both sides.
3. Every depth is read twice, the second time with the layers upside down. Ink sits on one face of the papyrus, so the
   writing shows in one order only. The other order is the control: what lights up there is something else.
4. The squares are put back together on the grid of the published picture, one picture per depth.

## What was measured

Everything here is from public data and public models, on one sheet of PHerc0814. A score (AUC) says how well a picture tells
the known ink from bare papyrus: 0.5 is guessing, 1 is perfect. A correlation says how alike two pictures are: 0 is not at
all, +1 is the same.

| test | at the trace | read deeper |
|---|---|---|
| Four squares where the ink is known, Reader V3 | 0.50 to 0.59 (four published pictures) | **0.78 to 0.88** |
| The same squares, a second public model | 0.45 to 0.53 | **0.82 to 0.88** |
| Ten other squares, compared with the next layer on a sharper scan (correlation) | -0.06 to +0.18 (published picture) | **+0.05 to +0.60**, median +0.40 |
| The same ten squares, layers in the wrong order (control) | | -0.11 to +0.24 |
| Where the sheet passes beneath itself, compared with its own published picture there (correlation) | +0.07 | **+0.84** |

- **The four squares are not a test of the depth.** They overlap (2.8 cm² together), were chosen for their clear letters, and
  the depth of 12 voxels was found on them.
- **The ten others are.** What to expect of them was written down before they were read on the sharper scan: that each
  papyrus layer is matched better by the picture read at its own depth than by the other picture. It held on 9.
- **The published pictures are not wrong.** They show the layer the trace runs in, and match it on the sharper scan (+0.15 to
  +0.61 on the ten squares). The deeper read shows the next one.

The part of the sheet that holds the four squares, 1.9 by 2.6 cm:

![The same 1.9 by 2.6 cm of the sheet twice. Left, the published picture: a few faint spots. Right, read 12 voxels deeper: rows of letter-sized strokes.](docs/figures/window.jpg)

[docs/REPORT.md](docs/REPORT.md) has every number, how it was measured, and what was expected beforehand.

## Limits

- **One sheet of one scroll**, and one that is already being read. How a trace lies to the writing differs from sheet to
  sheet. Other teams sweep depth on their own sheets too; what is new here is the measured case and the tool.
- **It does not make the scan easy to read.** Shown blind among other pictures, 8 of 10 pictures of the four squares scored
  under our mark for handwriting (the judges were AI models).
- **It does not pick the depth for you.** The right depth was found with known ink to compare with.
- **A bright spot is not proof of ink.** On the sharper scan, 42% of the 1.2 mm blocks that the deeper read lights up are
  not lit.
- **Stricter marks, set beforehand** for one picture that combines all depths, were met on only 4 of the 10 squares.
  "Beforehand" rests on our word; [docs/FIXED_BEFOREHAND.md](docs/FIXED_BEFOREHAND.md) gives the entries.
- **The "known ink" is itself a model's picture**, the organisers' own of a sharper scan of the same scroll.
- **The models may know this scroll.** The prize model's author lists PHerc0814 among its training scrolls; the other
  models may have seen it too.
- **Whose ink the deeper layer is, is not decided:** a neighbouring turn of the roll, or a part of the sheet that split
  off.
- **It found nothing on unread scrolls so far.** The same sweep on PHerc0800 and a screen of all sixteen First Letters
  volumes came up empty. Our controls show that such a "nothing" is weak evidence
  ([docs/ATLAS_SCREEN.md](docs/ATLAS_SCREEN.md), [docs/BLIND_PROTOCOL.md](docs/BLIND_PROTOCOL.md)).

The long version is in [the report](docs/REPORT.md#3-what-this-does-not-show).

## Reproduce the measurements

After the set-up in [docs/SETUP.md](docs/SETUP.md):

| command | what it makes | on one RTX 5080 |
|---|---|---|
| `bash examples/pherc0814/run.sh` | the four squares with known ink, both models | 20 min, 1.1 GB of download |
| `bash examples/pherc0814/unsmoothed.sh` | the same on the surface exactly as published | 5 min |
| `bash examples/pherc0814/sheet.sh` | the whole sheet at five depths, with its pictures | 48 min |
| `bash examples/pherc0814/sharp_check.sh` | 15 squares on the sharper scan | 7 min and 7.5 GB a square (deleted afterwards) |
| `.venv/bin/python -I examples/pherc0814/front_page.py` | the pictures of this page, after `run.sh` and `sheet.sh` | seconds |

The whole-sheet pictures in full size (51,780 by 5,400 pixels) are attached to the
[release](https://github.com/notkyler0601-dev/vesuvius-depth-sweep/releases/tag/v1.0).

## What is in here

| where | what |
|---|---|
| [`tools/`](tools) | the tools, with a [map](tools/README.md) of which is which |
| [`examples/pherc0814/`](examples/pherc0814) | the scripts that made every number and picture |
| [`results/`](results) | the tables they wrote |
| [`tests/`](tests) | the one-minute check on a made-up scroll |
| [`docs/REPORT.md`](docs/REPORT.md) | the measurements, in full |
| [`docs/FIXED_BEFOREHAND.md`](docs/FIXED_BEFOREHAND.md) | what was expected before each result, and what was changed after |
| [`docs/ATLAS_SCREEN.md`](docs/ATLAS_SCREEN.md) | a public set of 8,201 small traced patches, read on all sixteen First Letters volumes: nothing found |
| [`docs/BLIND_PROTOCOL.md`](docs/BLIND_PROTOCOL.md) | how pictures were judged blind, with hidden controls |
| [`docs/REFILTER.md`](docs/REFILTER.md) | changing the filters of a finished scan without its raw X-ray frames |
| [`CHANGELOG.md`](CHANGELOG.md) | what changed since the first release |

## Credits and licences

The code is under the MIT licence. The scans, traced sheets and ink pictures are the Vesuvius Challenge's (CC BY-NC
4.0), and so is every picture here that is made from them. The models are Reader V3 by Domenico Russo, the PHerc0211
prize model by Priyank Aranke, and Hecate 2.4 um by the Vesuvius Challenge team. Details:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

The code and the experiments were written and run with Claude (Anthropic's AI model) under the direction of the
repository's owner. The project's lab notebook is not part of this repository; what matters from it is in `docs/`.
