# What changed

## December 27, 2026

**New measurements.** The first release measured one sheet of PHerc0814. Two more scrolls are added, by rules written down beforehand
([docs/FIXED_BEFOREHAND.md](docs/FIXED_BEFOREHAND.md#the-second-scroll-december-27-2026)). The numbers of PHerc0814 have not changed.

- PHerc0841, a scroll that Reader V3 was not trained on: three neighbouring sheets, read whole, and four squares of them on the scroll's
  sharper scan ([docs/REPORT.md, section 6](docs/REPORT.md#6-a-second-scroll-pherc0841)).
- PHerc0139: the turns on both sides of two traces ([section 7](docs/REPORT.md#7-a-third-scroll-pherc0139)).

**New tools**

- `tools/beside_check.py` checks the depth of a reading against the published picture of a sheet that is traced beside it. It needs no sharper
  scan and no second model.
- `examples/pherc0841/` and `examples/pherc0139/` reproduce the two new measurements.

**Corrected**

- The report said that the models may know PHerc0814. Reader V3's training file names the very sheet that was measured, and the README and the
  report now say so.

## December 26, 2026

The measurements, the tables in `results/` and the pictures attached to the release are the ones of the first release.

**New**

- The README now opens with what the tool does and its key results. The full text of the measurements moved to
  [docs/REPORT.md](docs/REPORT.md).
- `tools/read_sheet.sh` reads a whole traced sheet, or a part of one, with one command.
- `tests/run.sh` checks the whole chain on a small made-up scroll, without a graphics card or a model.
- `requirements.txt` and `requirements-ink.txt` hold the exact versions; `tools/README.md` says which tool is which.

**Faults that are fixed**

- A scan whose pieces are packed with blosc (the organisers' newest) gave black pictures without a word unless a setting was
  given. The tools now ask the scan how it is packed. (The scan of the published case is not packed.)
- A damaged piece of a scan counted as "no papyrus here". Now it stops the run.
- Two scans that shared one folder of kept pieces were mixed without a word. Now that stops too. (Our own runs kept a folder
  for every scan.)
- A run stopped at a bad moment (while the layers of a square were being saved, or between the two maps of the prize model)
  left a square that no restart could finish or repair.
- `tools/depth_sweep.sh` ignored depths that were asked for later in a finished folder.
- `tools/sheet_compose.py` failed on very tall sheets, misread published pictures of 16 bits, and needed far more memory
  than it had to.
- Spaces in the names of folders and files.

**How we know that the results stay the same**

- On 37 squares of the published sheet, today's `sheet_compose.py` writes the same pictures and tables, byte for byte, as the
  one of the first release (apart from one reworded caption and one added field).
- Reader V3, run through the new command on the layers of a known square, gives back its 18 scores to within 0.0001
  ([docs/REPORT.md](docs/REPORT.md#5-what-was-run-from-a-clean-copy)).

## December 24, 2026

First release (v1.0).
