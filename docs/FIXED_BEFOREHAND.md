# What was fixed before the results, and what was changed after

*Where this file says "the README", read `docs/REPORT.md`: until December 26, 2026 that report was the README. The text
below is unchanged.*

The README says of several expectations and marks that they were "fixed beforehand". They were written into the
project's notebook before the numbers they concern existed. The notebook and its history are not public, so the
order of events rests on our word. This file gives the entries, so that at least their content can be checked
against what the README reports.

Times are local, on December 24, 2026. Square names are those of `examples/pherc0814/sharp_places.txt` (the notebook
wrote `r2048_c20480` for `sq_r2048_c20480`). "S" is the sharp picture of both layers: per pixel the larger of the
two layers' maps. "Composite" is a square's five depths in one picture: per pixel the largest value. Words in square
brackets are added here.

## Before

**10:25, before `sq_r2048_c20480` had been read on the sharp scan.** The square itself was picked by eye from its
9.362 um pictures, so it is not a random square. Two of the four known squares had gone through the same route the
day before.

> (1) The next layer's map shows the left half's strokes and the own layer's map the right half's: the 9 um map at
> -12 correlates more with the next layer's map than the 9 um map at 0 does, and the other way round for the own
> layer. (2) Confirmed if the AUC of the composite against the sharp ink is 0.70 or more and at least 0.10 above the
> published picture's.

> Further squares, by a rule fixed now: when the whole sheet is read, the two squares with data on 90% or more that
> have the largest (composite lit minus published lit), at least 2,000 columns away from this square and from the
> known squares, go through the same check.

**10:27, from the four known squares, before the numbers of `sq_r2048_c20480` existed.** The correlation mark:

> Confirmed if the composite's correlation with S is +0.30 or more and exceeds the published picture's by +0.12 or
> more (half the smallest margin on the known squares), and expectation (1) holds.

At that time a mistake in our own tool, found at 10:32, had made the "sharp ink" of mark (2) meaningless (maps
stored as 0 to 255 were read as 0 to 1). Mark (2) was withdrawn for some minutes and then restored as first written.
The correlations were not touched by the mistake. We had seen the correlations of `sq_r2048_c20480` before its
corrected AUC.

**10:34, while the whole sheet was being read and before its table of squares existed.** The rule for the two
further squares was made exact:

> The two squares must also lie 2,000 columns or more from each other (neighbours on the lattice overlap).

> Added now: three squares drawn at random, because the two with the largest gain are picked by the composite itself
> and say nothing about a typical square: the squares with data on 90% or more, in order of row and column, shuffled
> with Python's `random.Random(2412)`; taken in that order, skipping any within 2,000 columns of a known square, of
> `r2048_c20480`, of the two gain squares or of a random square already taken.

**10:45, before the whole sheet had been read to the end and before any further square existed on the sharp scan.**
The choice between the two ways to put the depths into one picture:

> The composite with the higher median [correlation with S] over the five squares is the one shown in the figures
> and named first; if the medians differ by less than 0.02, [`pixmax`] stays, as the rule that was fixed first.
> [...] `r2048_c20480` is not counted in this choice (its sharp picture was seen before the rule).

**10:47, before the control existed.** The surface as published, not smoothed:

> Expected, fixed now: the same pattern: at 0 the AUC stays under 0.62 on all four squares, and the best depth in
> `rev` lies between -8 and -20 with an AUC of 0.70 or more on all four. [...] If not, the depth finding depends on
> the smoothing and the public text says so.

**11:00, when the whole sheet had been read on the 9.362 um scan and the result of `sq_r2048_c20480` on the sharp
scan was known, before any other square outside the known region existed on the sharp scan.** The sheet has only
seven squares with data on 90% or more:

> With only seven full squares the rule gives four squares, not five: by gain `r2048_c6144` and `r2048_c13312`
> (`r2048_c5120` lies within 2,000 columns of the first; `r2048_c28672` is in the region of the known squares), and
> the "random" draw can only take the two that are left, `r2048_c35840` and `r1024_c48128`.

Among the squares the rule could take, `r2048_c5120` is second by gain (the table of squares in
`results/pherc0814_sheet/`), so
the spacing sentence of 10:34 decides which square is called "largest gain": without it `r2048_c5120` would stand in
the place of `r2048_c13312`. Both were read in the end. Two additions, written at 11:00 and so with the 9.362 um
pictures of the whole sheet in hand:

> Addition 1: the two full squares the rule leaves out, `r2048_c5120` and `r2048_c28672`, are read as well, so that
> every full square of the sheet is checked and nothing is selected; they are reported and not counted in the
> choice. Addition 2, because full squares are the exception on this sheet: four squares with surface on 50 to 90%,
> drawn at random: those squares in order of row and column, shuffled with `random.Random(2412)`, taken in that
> order, skipping any within 2,000 columns of a known square, of a full square or of one already taken.

**11:14, before the measurement of `tools/sheet_turns.py`.** What the deeper ink may be called:

> if, among the points that have an own turn within 60 voxels toward the core, the median distance is under 22
> voxels, the deeper layer is taken to be the next wrap and the public text must say [so]; if the median is over 30
> voxels, the wording "behind the writing of the same sheet" may stay [...]; in between it is called undecided.

It came out in between: 24.8 voxels by the first version of the measurement, 27.5 by the tool in this repository.
So the README leaves open whose ink the deeper layer is.

**13:07, before `tools/sheet_turn_check.py` existed.** After the third review (below) had pointed out that the
sentences on ink standing "in the published picture one turn further on" rested on the surface file alone. In the
quote, p is a grid point of the surface, q the point 12 voxels beneath it and p' the matching place on another turn:

> *The test (`tools/sheet_turn_check.py`, to be written).* For every grid point p of the surface that was read (the smoothed copy, as in `examples/pherc0814/sheet.sh`): q = p moved 12 voxels along the grid's own normal toward the core (where the stack of the read at -12 is centred). p' = the place on the published surface, on another turn (more than 3,000 pixels along the sheet or 1,200 across it from p, the rule of `tools/sheet_turns.py`), whose surface passes within 3 voxels of q; its place in the grid is taken from the nearest grid point and that point's tangents, and it must lie within one grid step of that point. Compared: the mean over a window of 48 pixels of our whole-sheet picture at -12 round p, and of the organisers' published Reader V3 picture round p'; only where both windows have data on 90% or more.
>
> *Expected, fixed now:* the correlation over all such points, r1, is +0.30 or more and exceeds each of three controls by 0.15 or more: (a) our picture at -12 round p against the published picture round p itself (the same place: the surface's own layer); (b) our read at the surface round p against the published picture round p'; (c) our picture at -12 round p against the published picture round p' moved 400 columns along the sheet, in either direction (the larger of the two). *If r1 misses:* the public text says that the sheet's own next turn could not be confirmed in the pictures, and the sentences that this ink stands in the published picture one turn further on are taken out. *Reported whatever comes:* the number of points, r1, the three controls, and r1 by the distance of the next turn's surface from q in bins of one voxel.
>
> *While the tool is written only counts of matched points are looked at, no picture value.*

It held: r1 is +0.84 over 13,676 windows, and the controls are +0.12 (a), +0.07 (b) and +0.18 and +0.12 (c);
by distance r1 is +0.81 to +0.89 (`results/pherc0814_sheet/turn_check.txt`). Two things about the tool that the entry does not say. Its
first version moved the point outward of the surface instead of toward the core (it formed the normal with the
coordinates in another order than `tools/tifxyz_direct.py` does); the tool's own comparison with the centre line
showed that in the first run, which only counted matched points, and it was corrected before any picture value had
been read. And "data" in a window is taken from one mask for both pictures, the mask of where the sheet was read,
because the published picture has values off the surface too.

## After

Changes made after results had been seen. None of them changes a mark that was fixed beforehand. They change what
is counted and how it is described.

- **Two layers, not one.** The sheet was first described as one layer of writing that the traced surface follows in
  some stretches and misses by one layer in others, and the picture to show was to be the composite. When the sharp
  scan showed ink in both layers of `sq_r2048_c20480`, the description became "two layers", and the single depths
  became the pictures to read.
- **After a review of the draft by a reader who had not seen the work (about 12:00):**
  - The count of blocks by layer uses one deeper depth (-12) where it had used the larger of two (-12 and -16),
    which favoured "deeper". The same count is made in the other layer order as a control. And
    `tools/sharp_confirm.py` counts, block by block, how often a lit block is lit on the sharper scan, and gives the
    correlations of the other layer order. None of these three existed before the review.
  - `sq_r2048_c28672`, one of the two squares of Addition 1, lies 99% inside the known squares. It is listed with
    them and not counted as a test.
  - The four known squares, which were read on the sharp scan first and from which the correlation mark was set,
    are not counted in the tallies of the expectation and the marks. A draft had counted them.
  - The "four square centimetres" of known ink turned out to be four overlapping squares that cover 2.8 cm2.
- **After a second review, of the text as it stood at 12:42 (about 12:45):**
  - This file had left out the spacing sentence of 10:34, so the choice of the two "largest gain" squares could not
    be followed from it. It is quoted above now, with what it decides.
  - The README now says when each rule was written, separates the squares where the sheet's own next turn lies
    beneath most of the square from the others (seen afterwards: the agreement is higher on the first kind), gives
    the measured distance of the two layers, and defines what is scored as ink. No count changed.
- **After a third review, of the text as it stood at 13:00 (13:02 to 13:05):**
  - The sentences that the deeper ink "stands in the published picture one turn further on" were an inference from
    the surface file. The check fixed at 13:07 (above) measures it; the README now gives that measurement.
  - The README said of all four published pictures that they show the layer the surface runs in. Only the published
    Reader V3 picture was compared with the sharper scan; the text says so now.
  - The split of the 10 squares by the sheet's own next turn (seen afterwards) now gives the base rates. Block by
    block the deeper read is no better on the squares that lie over the next turn; those squares hold more ink, and
    the two things seen afterwards are not separated.
  - "Use it on another sheet" had named, as what to look for where no ink is known, a pattern that was seen with
    the known ink in hand. By the share lit alone, the other layer order lights as much outward of the surface on 2
    of the 4 known squares; the text says so now.
  - Smaller: the blind readings now give the prize model's scores, the line and the missed mark; "a scroll is
    written on one side" became "as a rule"; the next layer's depth is also given from the traced surface;
    `sq_r2048_c5120` is no longer called "second by gain" without saying among which squares; the README points to
    the history of the AUC mark of `sq_r2048_c20480`; and `docs/REFILTER.md` no longer says more than its two squares
    show. No count changed.
