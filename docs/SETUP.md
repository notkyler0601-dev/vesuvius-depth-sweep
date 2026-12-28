# Set-up

Everything runs from the repository's root. Downloads and results go to `data/`, `out/`, `other/`, `models/` and
`vendor/`, which git ignores. Tested on Linux with one RTX 5080 (16 GB): a square of a centimetre at five depths takes
about 20 seconds there. The readers also run on Apple silicon (`mps`), more slowly: the same square at nine depths took
three and a half minutes on a MacBook Pro (M5 Pro) that was busy with other work. Putting the squares of a whole sheet
together takes about 41 bytes of memory per pixel at nine depths: about 12 GB for a sheet as large as ours (51,780 by 5,400
pixels), estimated from a smaller piece.

| you want to | steps |
|---|---|
| run the one-minute check (`bash tests/run.sh`) | 1, and of that only `.venv` |
| read a sheet with Reader V3 (`tools/read_sheet.sh`, `examples/pherc0814/run.sh reader-v3`, `run.sh` of the other two scrolls) | 1, 2, and the first download of 3 |
| use the PHerc0211 prize model too | 1, 2, 3 |
| check against the sharper scan (`sharp_check.sh` in `examples/pherc0814/` and `examples/pherc0841/`) | 1, 2, 3, 5 |

## 1. Two Python environments

```bash
# cutting, tables and pictures (no graphics card): Python 3.12
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt

# the ink models: Python 3.12 with PyTorch
python3.12 -m venv .venv-ink
.venv-ink/bin/pip install -r requirements-ink.txt
```

The two lists hold the versions the results in this repository were made with (torch 2.16.0 with CUDA 13.2). We made ours
with [uv](https://docs.astral.sh/uv/) (`uv venv --python 3.12 .venv` and `uv pip install --python .venv/bin/python ...`).
A test from nothing on December 24, 2026, with the same packages at the versions of that day (numcodecs 0.18.0 and zarr
3.5.0 were newer than ours), gave the table of step 4 back digit for digit.

Every tool is run with `-I` (isolated mode), for example `.venv/bin/python -I -u tools/restack.py ...`, so that a
downloaded file can never be picked up as a module. The tools add their own folder to the path themselves.

## 2. The organisers' code (imported by the Reader V3 runner)

```bash
git clone --filter=blob:none --sparse https://github.com/ScrollPrize/villa.git vendor/villa
git -C vendor/villa sparse-checkout set vesuvius
git -C vendor/villa checkout 0991f268273b6b59cf621bb70ff7d5771a1c925a
```

`tools/ink_infer.py` puts `vendor/villa/vesuvius/src` on the path; nothing is installed from it.

## 3. The weights

```bash
mkdir -p models/reader-v3 models/prize0211
# Reader V3 (Domenico Russo), 138 MB; SHA-256 ea405417450abd8ace1b8ff79ebce3adb646c5e48ab95da46844d77efe984d8a
curl -L -o models/reader-v3/reader-v3.pth \
  https://huggingface.co/domenicor046/reader-v3/resolve/aee1d64bced4eb35546348f3d276b9e2a0b99c46/reader-v3.pth
# the PHerc0211 prize model (Priyank Aranke), 893 MB, CC BY-NC 4.0;
# SHA-256 96b326286e38de99047f7cab36170c53749a18d5f43e5fde0c7c20f2980b0e90 (checked by the tool before loading)
curl -L -o models/prize0211/studio-softloss-20261023-ema.safetensors \
  https://github.com/priyankaranke/vesuvius-studio-multiscroll-cpt/releases/download/studio-softloss-20261023/studio-softloss-20261023-ema.safetensors
```

`reader-v3.pth` is a PyTorch checkpoint; `tools/train_common.py` loads it with `torch.load(..., weights_only=True)`.
The prize model's file is read by a small safetensors reader of our own (`tools/v8in_common.py`: a JSON header and raw
numbers), every tensor matched by name and shape.

## 4. Check

```bash
bash tests/run.sh                          # the tools, on a made-up scroll: under a minute, no graphics card
bash examples/pherc0814/run.sh reader-v3   # the tools and the model, on the real scan
```

The second one cuts four squares of about a centimetre from a public traced sheet of PHerc0814, reads each at thirteen
depths and writes `out/pherc0814/<square>/sweep/reader-v3/depth.jpg`. The numbers it prints should match
`results/pherc0814/depth_by_offset.tsv`: on our machine a run from freshly made environments gave the same table
digit for digit; on other hardware expect the third decimal to move. It downloads about 1.1 GB (scan chunks and the
organisers' four published pictures) and takes about five minutes.

## 5. The sharp-scan model (only for the two `sharp_check.sh`)

```bash
mkdir -p models/hecate vendor/hecate
# Hecate 2.4 um, the organisers' model for their 2.4 um scans, 523 MB, MIT;
# SHA-256 fa2de3827ebd247ff2d33df1b6f899ea79d5269036cf16765997c62f0e9988c7
curl -L -o models/hecate/hecate_2.4um.pth \
  https://huggingface.co/scrollprize/hecate/resolve/9cb86e500e944b11a06a7020403cde5dffb5bcb2/hecate_2.4um.pth
# its own single-file runtime (network, loader, tiling), 22 kB;
# SHA-256 c232c18a1a86cfb91257a00db13288202bb8ae33732ba26f7291a9b8adb8da59
curl -L -o vendor/hecate/hecate.py \
  https://huggingface.co/scrollprize/hecate/resolve/9cb86e500e944b11a06a7020403cde5dffb5bcb2/hecate.py
```

`tools/sharp_hecate.py` compares both checksums before it opens either file. The runtime is imported from where it
lies, not installed; it loads the checkpoint with `torch.load(..., weights_only=True)` and needs torch and numpy only.
