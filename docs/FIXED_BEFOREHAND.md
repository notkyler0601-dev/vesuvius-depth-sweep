# What was fixed before the results, and what was changed after

*Where this file says "the README", read `docs/REPORT.md`: until December 26, 2026 that report was the README. The text
of December 24 below is unchanged.*

The README says of several expectations and marks that they were "fixed beforehand". They were written into the
project's notebook before the numbers they concern existed. The notebook and its history are not public, so the
order of events rests on our word. This file gives the entries, so that at least their content can be checked
against what the README reports.

The entries for the second and the third scroll, PHerc0841 and PHerc0139, are of December 27, 2026 and stand at the end
([PHerc0841](#the-second-scroll-december-27-2026), [PHerc0139](#the-third-scroll-december-27-2026)).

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

## The second scroll, December 27, 2026

PHerc0841; section 6 of `docs/REPORT.md`. The quotes are the notebook's own words, shortened where "[...]" stands.

**16:46, before any picture, map or number of PHerc0841 had been seen (only names, sizes and headers of files).**

> *Squares.* The lattice of `tools/read_sheet.sh` (1,157 px a side, step 1,024) over all three sheets. Every square with surface on 50% or more counts. No other selection.
>
> *Before and after.* Before = the organisers' published Reader V3 picture. After = Reader V3 on the same surface (smoothed over 24 voxels, as on PHerc0814) at the tool's nine depths, -16 to +16 in steps of 4, both layer orders.
>
> *Check of the chain first.* Our own reading at depth 0 has to give the published Reader V3 picture back at a correlation of +0.80 or more on each sheet, in one layer order. If not, nothing is judged until the cause is known.
>
> *Known ink.* The organisers' 2.403 um picture of the same sheet, brought to the 9.366 um grid; ink = above 127, bare sheet = under 64 [...]. A square is scored if at least 2% of its surface is known ink. This picture was drawn at the traced surface, so it can only show the writing of the layer the trace runs in. It favours depth 0: a layer of writing beside the trace would count against the sweep.
>
> *Choosing a depth without flattering it.* The best depth is chosen on the squares of the left half of each sheet and scored on those of the right half. Both are reported.
>
> *Verdict per sheet, on the right half:* gain if the median AUC at the chosen depth beats the published picture's by 0.05 or more and does so on two thirds of the squares; no gain if the medians are within 0.05; loss otherwise. If the chosen depth is within 4 voxels of 0, the text says that the trace lies on the writing and the sweep adds nothing there.
>
> *Where the known ink cannot judge.* If a depth 8 or more voxels from 0 lights at least twice the share that depth 0 lights, and at least three times what the other layer order lights at the same depth, on three squares or more, then the sharper scan is read at both layers as in `examples/pherc0814/sharp_check.sh`, on four squares with surface on 90% or more: the two with the largest difference in lit share, at least 1,024 px apart, and two drawn from the rest with `random.Random(2412)`. Confirmed on a square if the deep reading correlates more with the neighbouring layer's sharp map than the reading at 0 does, and the reading at 0 more with its own layer's.
>
> *Pictures for the public page.* The before/after square is the one with the median gain, not the best one.
>
> *All of it is published whichever way it comes out* [...].

**16:52, after the numbers of one square had been seen.** On that square our reading at depth 0 scored 0.73 where the published
picture, drawn from the surface as it was traced, scores 0.80. So a second arm was added, the same on the surface exactly as
published (`smooth=0`), judged by the same rules. The first arm stays the main result, because its rule was written first.

**17:40, when the first sheet had been read and showed no gain, before any score of the question below was computed.** The
question of the neighbouring sheets was not part of the plan of 16:46.

> Can the writing of a neighbouring layer be read from a trace that does not run in it? [...]
>
> *Unit.* An ordered pair of sheets, A read and B known. At every pixel of A where B lies at a distance d along A's normal (surfaces smoothed as in the first arm, sideways miss under 5 voxels), B's known ink [...] is laid on A's grid.
>
> *The reading tested.* The sweep of A at the depth nearest to d, order `rev`. The depth comes from the geometry alone and no ink is used to choose it. First range: 10 to 18 voxels away, which the nine depths already read cover. Second range: 18 to 30 voxels, which needs six more depths (-28, -24, -20, +20, +24, +28); reported separately.
>
> *Compared with.* (1) A's published Reader V3 picture [...]. (2) A read at depth 0. (3) The same matched depth in the other layer order. (4) The same distance on the other side of A. (5) B's own published Reader V3 picture, carried over the same way: the ceiling.
>
> *Mark for a pair* (pairs with 0.5 cm2 or more in the range): AUC of the matched depth 0.70 or more, at least 0.10 above A's published picture, and both controls (3) and (4) under 0.60. *Mark for the scroll:* the same on the pixels of all pairs together, and on two thirds of the pairs.
>
> *Also reported:* the same on the pixels where A's own sharp picture is bare, so that ink which A's trace shows by itself does not count.

**17:43, after the first scores of that test, before any window had been looked for.** How the square of the picture is chosen:

> Reader sheet 1, known sheet 2 (the pair with the largest area). The square of 1,157 pixels, corner on a lattice of 64, with the largest share of pixels in the 10 to 18 voxel zone; geometry only, no ink picture is used to choose it. [...] If the pair fails its mark once all sheets are read, no such picture is shown.

**17:49, with two sheets read and the third at 2 of 20 squares.** Three squares had met the condition for the sharper scan. What the
rule of 16:46 had left open was fixed:

> D of a square = the largest lit share among the depths 8 or more voxels from 0, order `rev`, minus the lit share at 0. Of all squares of the three sheets with surface on 90% or more: the largest D; then the next largest that lies on another sheet or at least 1,024 px away; then two drawn from the rest, listed by sheet, row and column and shuffled with `random.Random(2412)`. A square's "deep reading" is the depth that gave its D, its "neighbouring layer" the next bright layer on that side of the trace.

**18:16 to 18:19, two corrections, with all three sheets read at the first nine depths.** Neither came from a score, and no mark, rule or
choice was changed.

- *The known ink had been laid 7 pixels (0.07 mm) off.* The organisers' pictures of the sharper scan are drawn on a copy of the
  sheet's grid that is 3.9 times finer and begins almost half a step before it: with that shift the two grids agree to 0.8 voxels,
  without it to 10.4. Their own two pictures say the same: their Reader V3 picture fits their sharp picture best when that is moved by
  4 to 7 pixels. All scores were computed again. The correction raises most of them by up to 0.02, those of the published pictures as well
  as ours. `tools/beside_check.py` has an option for such pictures now (`drawn_on=copy`). PHerc0814 is not affected: its known ink
  was carried over point by point in space, from a sheet traced on the sharp scan.
- *A weakness stated in advance is not there.* The entry of 16:46 also said that Reader V3 may have been trained on PHerc0841. Its
  author writes that it was not, and that the organisers keep the whole scroll for validation; its published training file names no
  sheet of it.

**18:34, after the scores of all three sheets at the first nine depths.** Two additions, neither of them part of a mark:

- *Chance.* The reading at the neighbour's depth is also scored against known ink taken from eight other places of that sheet, 500 pixels
  (4.7 mm) or more away. The lowest and the highest of the eight scores are given, to show what a pair of its size can say.
- *PHerc0814 and the training of Reader V3.* The same training file names the sheet of section 1 of the report, at its traced surface, and
  a sheet with the number of the one whose sharp picture is the known ink there. The report had said that the models may know that scroll.
  It now says that they do.

## The third scroll, December 27, 2026

PHerc0139; section 7 of `docs/REPORT.md`.

**18:21, before any ink picture of the sheets named here had been fetched or opened (names, sizes, surfaces and the model's training
file were known).** One other sheet of this scroll, w043, had been used to test the set-up earlier in the project; it is not used here.

> *What the scroll offers.* 37 neighbouring turns, traced on its 2.399 um scan and carried to the 9.362 um scan [...] by the organisers, each with a picture drawn from the sharp scan. No 9 um picture of them is published, so "before" is the same model read at the trace. [...]
>
> *Which turns.* Reader V3 was trained on 28 turns of this scroll, by its training file. The ink to be found has to lie on turns that are not in that list: w023, w024, w034, w036, w037, w038, w046, w047, w049, w051, w053. Not w046: 78% of it is the same papyrus as w045, which is in the list. Five traces have such a turn on both sides (w035, w037, w048, w050, w052). Read are the two of them with the largest area where both neighbours lie 10 to 18 voxels away inside a window of 3 by 3 squares (3,205 pixels), and that window, by the surfaces alone: w037 (not in the list either), rows 440 to 3645, columns 3340 to 6545, with w036 on the inner and w038 on the outer side; and w052 (in the list; only its neighbours count), rows 540 to 3745, columns 2680 to 5885, with w051 and w053.
>
> *Surfaces.* Those carried with the newer link (revision 2). Their normals point away from the core on all points of both windows, so minus is toward the core.
>
> *Known ink.* The organisers' 2.399 um pictures, four times reduced and laid with the half step [...]; ink above 127, bare sheet under 64, as before. Places where the known turn lies within 6 voxels of a turn of the training list are left out (geometry).
>
> *Reading.* As on the other two scrolls: `tools/read_sheet.sh` with its defaults (Reader V3, surface smoothed over 24 voxels, depths -16 to +16 in steps of 4, both orders). Order `rev`, because the layer numbers grow outward as on PHerc0814. If the trace's own ink scores higher in `fwd` on both windows, that was wrong, is said so, and `fwd` is used.
>
> *The trace's own writing.* Median AUC by depth over the squares with 2% or more known ink. Check of the chain: on w037 the best depth within 4 voxels of the trace has a median of 0.70 or more; if not, nothing is judged until the cause is known. No verdict of gain or loss, since there is no published picture to beat.
>
> *The turns beside it (the test).* Four pairs: w037 for w036, w037 for w038, w052 for w051, w052 for w053. As on PHerc0841: the depth comes from the two surfaces, 10 to 18 voxels away. Mark for a pair: AUC 0.70 or more, at least 0.10 above the reading at the trace, and both controls (the other layer order at the same depth; the same distance on the other side) under 0.60. Mark for the scroll: the same on the pixels of all four pairs together, and on three of the four pairs or more.
>
> *Also reported:* the same where the trace's own picture is bare.
>
> *Picture.* The whole window of w037, because none of its three turns is in the training list: the readings at -12, 0 and +12 above the three turns' own sharp pictures. Nothing is chosen after seeing. If the scroll misses its mark, the picture is shown with that said.
>
> *Weakness, stated in advance.* The model knows this scroll from 28 other turns: its papyrus, its ink, its hand. So this is a test on unseen turns, not on an unseen scroll. PHerc0841 is that.
>
> *All of it is published whichever way it comes out* [...].

**18:41, after the first of the two windows (w037) had been read, scored and looked at.** The picture was drawn anew. At first the known ink was
pale where it is not scored, which hid most of it. Now it is drawn wherever it is known, and only the papyrus is paler there. Window,
depths and scores are the ones fixed at 18:21.

**20:00, after a separate review of the scoring code, with both new scrolls read and scored.** No mark, rule or choice was changed. The
tables of this scroll were computed again.

- *Places near trained turns had been left out only in part.* The rule of 18:21 leaves out every place where a known turn passes within 6
  voxels of a turn of the training list. The script had compared with six of those turns only, and on too coarse a grid. It now compares
  with all 26 that are among the 37, and leaves out 2.1 cm2 instead of 1.7. The score at the neighbour's depth went from 0.817 to 0.814 for
  w036 and moved by less than 0.001 for the other three. All four pairs meet the mark, as before.
- *The area over which two neighbouring turns are both traced was given too small*, for the same reason: it is 1,075 cm2, not 770. The
  shares of the distances moved by 1.2 points at most.
