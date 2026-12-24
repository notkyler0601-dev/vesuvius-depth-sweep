# Set-up

Everything runs from the repository's root. Downloads and results go to `data/`, `out/`, `other/`, `models/` and
`vendor/`, which git ignores. Tested on Linux with one RTX 5080 (16 GB); the readers also run on Apple silicon (`mps`),
more slowly.

## 1. Two Python environments

```bash
# rendering and tables (no GPU): Python 3.12
python3.12 -m venv .venv
.venv/bin/pip install numpy scipy pillow tifffile requests numcodecs pyarrow

# the ink models: Python 3.12 with PyTorch
python3.12 -m venv .venv-ink
.venv-ink/bin/pip install torch torchvision timm einops numpy scipy scikit-image pillow tifffile zarr numcodecs \
    safetensors huggingface_hub pyyaml tqdm psutil imageio
```

We made ours with [uv](https://docs.astral.sh/uv/), which is the form that was tested from nothing on December 24,
2026 (`uv venv --python 3.12 .venv` and `uv pip install --python .venv/bin/python ...` with the same package lists):
the check of step 4 then gave the same table as before, digit for digit.

Versions the results in this repository were made with: numpy 2.5.5, scipy 1.18.1, pillow 13.0.0, tifffile
2026.12.12, numcodecs 0.17.1 (0.18.0 in the test from nothing), requests 2.34.2, pyarrow 27.0.0; torch 2.16.0
(CUDA 13.2), torchvision 0.29.2, timm 1.0.32, einops 0.8.2, zarr 3.4.2 (3.5.0 in the test from nothing).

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
bash examples/pherc0814/run.sh reader-v3
```

cuts four squares of about a centimetre from a public traced sheet of PHerc0814, reads each at thirteen depths and writes
`out/pherc0814/<square>/sweep/reader-v3/depth.jpg`. The numbers it prints should match
`results/pherc0814/depth_by_offset.tsv`: on our machine a run from freshly made environments gave the same table
digit for digit; on other hardware expect the third decimal to move. It downloads about 1.1 GB (scan chunks and the
organisers' four published pictures) and takes about five minutes.

## 5. The sharp-scan model (only for `examples/pherc0814/sharp_check.sh`)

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
