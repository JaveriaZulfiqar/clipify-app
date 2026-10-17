# Kaggle GPU proof of concept

**Status: superseded and run.** The notebook that was actually run is `footage_score_kaggle.ipynb` (keyless scoring of a frozen candidate set on a Kaggle T4 GPU and CPU); results are in `docs/BENCHMARK_GUIDE.md`. The older end-to-end notebook below was never run.

## What it is for
The supervisor asked whether a GPU can help. The honest answer for this app: the deployed pipeline runs on a CPU server and
must not depend on a notebook (Kaggle/Colab sessions end, have no stable public address, and the free tiers' terms
discourage using them as hosted services). A notebook *is* a good place for **offline experiments**. The experiment chosen
after reading the code is the one measurement the project lacks: *does the footage match the narration?*
(`backend/scripts/footage_relevance_eval.py`, CLIP similarity, keyword baseline vs LLM scene plan).

## Exact steps
1. `bash docs/kaggle/make_dataset.sh` → `docs/kaggle/clipify-eval.zip` (6 files, no secrets).
2. kaggle.com → Datasets → New dataset → upload the zip, name it `clipify-eval`.
3. New notebook → File → Import → `footage_relevance_kaggle.ipynb`.
4. Right panel: **Accelerator = GPU T4/P100**, **Internet = On**; Add-ons → Secrets → add `GROQ_API_KEY` and `PEXELS_API_KEY`.
5. Add data → `clipify-eval`. Run all cells. Download `footage_relevance_gpu.json`.
6. Repeat with Accelerator = None; save as `footage_relevance_cpu.json`.
7. Put both files in `docs/evidence/` and fill in the table below.

## Dependencies and versions
`torch` (preinstalled on Kaggle), `transformers`, `pillow`, `httpx` (installed by the notebook); model `openai/clip-vit-base-patch32`.
The notebook prints the exact torch/Python versions and the GPU name, and the output file stores them.

## Results table (fill in after running — leave blank until then)
| Run | Device | Scenes | Mean sim. baseline | Mean sim. planned | Floor | Paired diff (95 % CI) | Images/s | Model load (s) |
|---|---|---|---|---|---|---|---|---|
| GPU | | | | | | | | |
| CPU | | | | | | | | |
