# Third-party code, models and data

The code in this repository is under the MIT licence (`LICENSE`). It builds on the work listed here. Nothing below is
copied into the repository except where it says so.

## Code

**`tools/prize0211_ink.py` contains a re-implementation of a network by Priyank Aranke.** The class of the network
was written after `studio-multiscroll-cpt-20261023/hf/model.py` (class `DeepResidualUNet`) and the inference recipe
after `hf/inference.py` of the repository
[priyankaranke/vesuvius-studio-multiscroll-cpt](https://github.com/priyankaranke/vesuvius-studio-multiscroll-cpt),
commit `bf66f753176792a966bca17822629fb8821f20c8`, so that the published weights load by name. That repository is
under the MIT licence:

> MIT License
>
> Copyright (c) 2026 Priyank Aranke
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
> documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
> rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
> permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
> Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
> WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
> COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
> OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

**The organisers' code ([ScrollPrize/villa](https://github.com/ScrollPrize/villa), MIT, copyright 2024 Vesuvius
Challenge) is imported, not copied.** `tools/ink_infer.py` and `tools/train_common.py` import the network builder and
the settings reader of its `vesuvius` package from a checkout at `vendor/villa` (see `docs/SETUP.md`).
`tools/vctomo_refilter.py` re-states two filter formulas of its `vc_tomography` in its own code.

**The organisers' sharp-scan model is run through its own runtime, which is fetched, not copied.**
`tools/sharp_hecate.py` imports the single file `hecate.py` of the model page
[scrollprize/hecate](https://huggingface.co/scrollprize/hecate) (MIT) at revision
`9cb86e500e944b11a06a7020403cde5dffb5bcb2` from `vendor/hecate/` (see `docs/SETUP.md`) and calls its `load_model`
and `predict`.

**`tools/crack_flag.py` implements a test that another participant described** in the public write-up of the
repository `vesuvius-fl-followup` (MIT): the share of ink a model shows, by distance to the nearest dark pixel of the
surface layer. The code here is our own, written from that description.

## Model weights (not in this repository; fetched by the user)

| Model | Where | Licence |
|---|---|---|
| Reader V3, by Domenico Russo | https://huggingface.co/domenicor046/reader-v3 , file `reader-v3.pth` | MIT (its model card) |
| The PHerc0211 prize model, by Priyank Aranke | release `studio-softloss-20261023` of the repository above | CC BY-NC 4.0 |
| Hecate 2.4 um, by the Vesuvius Challenge team | https://huggingface.co/scrollprize/hecate , file `hecate_2.4um.pth` | MIT |

## Data

**Scans, traced sheets and ink pictures of the Vesuvius Challenge** (the public bucket `vesuvius-challenge-open-data`)
are under CC BY-NC 4.0 unless noted otherwise for a specific asset. Every picture in `docs/figures/`,
`examples/pherc0814/known/` and `results/`, and every picture attached to this repository's release, is derived from them
and carries the same licence, not the MIT licence of the code:

- PHerc0814, scan `20250804134230-9.362um-1.2m-113keV-masked.zarr`;
- the organisers' sheet `20250926051122-auto_grown_20250926051122829` and their four published ink pictures of it on
  that scan (`reader-v3`, `reader-v4`, `argus-v3`, `ink9um`);
- the organisers' ink picture of their sheet `20260226000000-46527_2um_try2` on the 2.399 um scan `20260309142202`
  (`...-new_canon_autoresearch_recipe-tile256-stride128.tif`): the "known ink" of the depth test;
- PHerc0814, scan `20260309142202-2.399um-0.2m-78keV-masked.zarr`, read by `examples/pherc0814/sharp_check.sh`;
- the organisers' registration of those two scans, copied into `examples/pherc0814/registration_2p399_to_9p362.json`
  from their catalogue (`metadata.json` in the bucket's root, sample PHerc0814, `volume_transforms`, revision 2);
- PHerc0841, scans `20250821151531-9.366um-1.2m-113keV-masked.zarr` and `20260319124803-2.403um-0.2m-77keV-masked.zarr`, and the
  organisers' registration of the two (`examples/pherc0841/registration_2p403_to_9p366.json`, copied as above, revision 2);
- the organisers' sheets `20260220213127`, `20260220214732` and `20260221022814` of PHerc0841, their four published ink pictures of each
  on the 9.366 um scan, and their picture of each on the 2.403 um scan (the "known ink" there);
- PHerc0139, scan `20250728140407-9.362um-1.2m-113keV-masked.zarr`, the organisers' traced turns w023 to w059 of it, and their pictures of
  six of these (w036 to w038, w051 to w053) on the 2.399 um scan `20260102150214`.

`examples/pherc0814/centre_line.json` is our own: the scroll's centre line in the 9.362 um scan, fitted to the turns
of the sheet (it only tells the tools which side of the sheet faces outward).

Please cite the dataset that corresponds to the scans you use, as the challenge's data page asks
(https://scrollprize.org/data).

**ATLAS-15k** ([Qualzz20/ATLAS-15k](https://huggingface.co/datasets/Qualzz20/ATLAS-15k), MIT): the traced patches the
screen of `docs/ATLAS_SCREEN.md` reads. The tables in `results/atlas_screen/` name its patches by their ids.
