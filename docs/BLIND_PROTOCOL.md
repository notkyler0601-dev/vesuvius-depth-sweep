# How pictures were judged: blind readers, known letters for the line, hidden controls

An ink model's picture of bare papyrus is never empty: fog, blobs, bright bands along fibres and tears. Someone who
knows which square came from which scroll will see letters where they hope for them. Every "writing found" or
"no writing found" about a scroll that has not been read (the screen of `docs/ATLAS_SCREEN.md` and the sweep of
PHerc0800) was therefore decided by a reader who did not know what the pictures were. The findings on
PHerc0814 (`docs/REPORT.md`) are numbers (AUC and correlation against known ink and against a sharper scan), not readings.

## The recipe

1. **Sheets.** `tools/blind_sheets.py` puts the pictures under test, shuffled, six to a sheet, each with a number
   only. Mixed in are pictures of known letters made by the same chain (seven squares of a centimetre from PHerc0211).
2. **Reader.** A fresh reader (here: a language model with vision, started with no context about the project) gets
   only the folder of sheets and this text:

   > Each picture is about 1 cm by 1 cm of a carbonised papyrus scroll as drawn by a model that looks for ink (white =
   > ink seen, black = no data). Real writing would be a Greek book hand, capitals 2 to 3 mm tall in level lines 4 to
   > 6 mm apart, thin even strokes that join into letters. Lines may run slanted in some pictures. Many pictures hold
   > no writing (fog, blobs, speckle, masses). A tear, a fold or a fibre bundle can make a band that is not writing.
   > Any number of pictures, none included, may hold writing. Score every picture 0 to 10 for "this is ink of
   > handwriting". Judge by eye only.

3. **The line.** The lowest score the reader gave a known picture, but at least 6. A picture under test at or above
   the line is *of interest*: a place to follow up (second model, neighbours on the same sheet), never a find.
4. **Two models.** A place counts only if it is of interest in the pictures of both ink models
   (`tools/pass_sheets2.sh` builds the second stage from the first; `tools/blind_score2.py` scores).
5. **Hidden controls.** Since December 23 every batch also hides pictures of known letters from a *different* scroll,
   cut exactly as the pictures under test. Their pass mark is written down before the batch is judged.

Marks and expectations were fixed before each result existed; a rule added after seeing a result is labelled so.

## What the hidden controls showed

| batch | under test | highest score under test | known letters (PHerc0211) | hidden controls (the four known squares of PHerc0814) |
|---|---|---|---|---|
| 39 cuts one layer behind ATLAS-15k patches | 78 pictures | 5 (Reader V3), 5 (prize model) | 3 to 9, and 5 to 10 | Reader V3: 8, 4, 2, 7. Prize model: 2, 2 |
| the organisers' six pieces of PHerc0800, depth sweep | 71 pictures | 3 | 4 to 10 | Reader V3 at -12: 5, 5, 3, 2 |

Both times the mark for the controls (two of four at the line in every model used) was missed. The known ink of
PHerc0814 is there in the maps: they agree with it at an AUC of 0.75 to 0.89 (`docs/REPORT.md`). But what the 9.362 um scan
gives is strokes in the right places, "bright, angular, letter-sized strokes, but blocky and not in clear lines" in
one reader's words, and a reader asked for handwriting passes over half of it.

So a clean "nothing" from these screens means: no writing as bold as PHerc0211's. It does not rule out writing as
faint as PHerc0814's. We would rather say that than report a screen as stronger than it is.

`tools/crack_flag.py` is a small companion: it flags pictures whose bright shapes follow a crack or tear in the scan
rather than the sheet, the most common false friend in these pictures.
