# GPU experiments (Kaggle T4): voice, video, thumbnails

**Status: prepared and unit-tested on a laptop; not yet run on a GPU.** Nothing below is a result. Run it with
`docs/kaggle/clipify_gpu_experiments.ipynb` and the dataset `backend/scripts/gpu_kit/` (zip: `clipify-gpu-kit.zip`).
Why a GPU at all: the free speech endpoint stretches audio instead of changing real pitch (two blind listening tests), video generation and
image generation are GPU models, and the supervisor wants "model-level" work. Why Kaggle: free, reproducible, no live service needed
(`PLATFORM_COMPARISON.md`). Each model lives in its own isolated Python 3.11 environment (`bootstrap.sh`, uv), so dependency conflicts with Kaggle's
Python 3.13 cannot break a run.

## What is run
| Section | Models (licence as reported by third-party sources; confirm on the model pages) | Question it answers |
|---|---|---|
| A. Voice | **Kokoro-82M** (Apache-2.0), **Chatterbox** (MIT; has an emotion "exaggeration" control), against the app's current voice (Edge, Ava with pauses kept) | Does an open model sound more human than the free service? Can the small one run on the app server's CPU (timing run included)? |
| B. Video | **Wan2.1 T2V 1.3B** (Apache-2.0, about 8 GB of GPU memory) generating 3 vertical scene clips of 2 seconds | What do AI-generated scenes cost in seconds on a free GPU, and are they usable? |
| C. Thumbnails | **Stable Diffusion XL base 1.0** (CreativeML OpenRAIL++-M): today's prompt style against the category-aware prompt, 10 topics, same seeds, same headline overlay | Do the category looks help? Scored by the validator, CLIP topic similarity and face size, then rated blind |
Avoided on licence grounds: SDXL-Turbo (non-commercial), LTX-Video (licence varies by version), XTTS and F5-TTS weights (non-commercial), Wav2Lip.

## How to run (about 60-90 minutes, mostly downloads)
1. Kaggle: Datasets → New Dataset → upload `clipify-gpu-kit.zip` (private) → name it `clipify-gpu-kit`.
2. New Notebook → import `clipify_gpu_experiments.ipynb` → Add Input: the dataset (use the *Datasets* filter) → Accelerator **GPU T4 x2**, Internet **On**.
3. Run the cells top to bottom. A cell that prints `FAILED` can be skipped; the next section is independent.
4. Output tab → download `packs.zip`. Unzip: `pack_voice/index.html`, `pack_video/index.html`, `pack_thumb/index.html` are blind rating pages
   (labels are shuffled; `key_*.json` says which is which, do not open before rating).
5. Rate (1-5), press *Download ratings*, then `python backend/scripts/gpu_kit/make_packs.py analyze key_voice.json ratings_voice_*.json`.

## What the results will decide (set in advance)
- **Voice:** if Kokoro or Chatterbox is clearly above Edge-Ava in blind ratings, add it as an optional voice provider. Kokoro only if its CPU speed is at
  least real time (so the existing server can run it); Chatterbox needs a GPU service (Modal is the candidate in `PLATFORM_COMPARISON.md`), with a timeout, a spend cap
  and a fallback to Edge. If neither wins, the current voice stays and this is reported as a negative result.
- **Video:** the measured seconds per 2-second clip says whether AI scenes can ever be the default (on a T4 they almost certainly cannot). They stay an optional provider with fallback.
- **Thumbnails:** if the category prompts do not beat today's, they are removed again. The automatic scores are reported next to the human ones, never instead of them.
