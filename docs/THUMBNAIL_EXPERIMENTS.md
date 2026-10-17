# Thumbnails — current state, what OpenCV can and cannot do, and the experiment plan

Labels: **Implemented** (in the repo, tested), **Proposed** (a plan, nothing run), **Not claimed**. No thumbnail here has been
tested for clicks: click-through rate can only come from real viewers.

## 1. What already exists (read from the code)
`services/thumbnail.py`, `thumbnail_styles.py`, `thumbnail_layers.py`, `photo_cutout.py`, `image_gen.py`:
real frames from the video with title text; three FFmpeg layout templates (split, big number, before/after); a genuinely
AI-generated background (Pollinations FLUX, optional Replicate); real-photo styles (reaction, duo, banner, big number) built
from a Pexels photo + person cut-out (u2net) + OpenCV Haar face detection; a layered Studio editor; an LLM that writes the
short title and a shot plan. Candidates are shown to the user, who picks one.

## 2. Deterministic image processing vs a model
| Problem | Plain code (OpenCV / Pillow / NumPy) | Needs a trained or generative model |
|---|---|---|
| Right size, shape (16:9; 9:16 for Shorts), file type and size | **yes** | no |
| Blank, too dark, washed out, flat, blurry | **yes** (thresholds) | no |
| Still readable at phone-feed size | **partly**: contrast after shrinking; real readability of text needs OCR or a person | OCR model for text |
| Is there a face, is it large, is it cut off | **yes** for frontal faces (Haar); weak for profiles, cartoons, small faces | a modern face detector for hard cases |
| Keep text off YouTube's duration badge corner | **partly**: detect a busy corner; knowing where the text is needs a text detector | text detector |
| Crop / resize / contrast / vignette / outline | **yes** (already used) | no |
| Cut a person out of a photo | no | **yes** (u2net, already used) |
| Make a new image of a topic | no | **yes** (diffusion model) |
| Is the picture on-topic, striking, emotionally strong | no | CLIP can score topic match; "strong" needs people or click data |
OpenCV is an image-processing library, not a thumbnail generator.

## 3. Implemented now: automatic validation and fallback
`services/thumbnail_checks.py` (`check_thumbnail`, `filter_candidates`), called when candidates are built:
- **Critical** (candidate dropped): unreadable file, not JPG/PNG, smaller than 640 px on the short side, not 16:9 or 9:16, almost one
  flat colour, over 50 MB.
- **Warnings** (kept, reported): over 2 MB (mobile limit), very dark, washed out, low contrast, soft/blurry, weak contrast at feed
  size (168 px wide), a face touching the edge, a busy bottom-right corner.
- It never removes every candidate and never raises: a failure leaves the list as before.
- Rules were checked against YouTube's thumbnail help page on 2026-10-17 (JPG/PNG; 16:9 for videos, 9:16 for Shorts; min 640 px;
  2 MB on mobile, 50 MB desktop). Thresholds (contrast 28, sharpness 60, corner 0.22 …) are hand-chosen heuristics, not tuned on data.
- **Tests:** 10 tests on synthetic images (good, blank, tiny, wrong shape, unreadable, GIF, blurred, dark, busy corner, oversized) pass.
- **Not measured:** how these thresholds behave on the real candidates the app produces. First task after deployment: run
  `check_thumbnail` over ~20 real candidates and adjust thresholds.
- Open question: whether the YouTube API accepts 9:16 custom thumbnails for Shorts; the help page lists it, our upload path has only been tested at 16:9.

## 4. Approaches compared
| # | Approach | Strength | Weakness | Cost | Verdict |
|---|---|---|---|---|---|
| 1 | Rule-based layouts + OpenCV checks (current + validator) | Predictable, free, instant, testable | Looks templated; no new imagery | $0 | **Keep as the base and the safety net** |
| 2 | Prompt-engineered image generation (Pollinations / FLUX) | New imagery per topic | Unreliable text and faces, variable quality, queues | free tier, quota | **Keep optional; add CLIP topic score and the validator as gates** |
| 3 | Pretrained model + lightweight fine-tune (LoRA/adapters) | Consistent house style | Needs a licensed dataset, GPU time, evaluation; risk of imitating real creators | GPU hours | **Only after 4 and a baseline exist** |
| 4 | Curated, licensed dataset + proper evaluation | The foundation for 3 and for any claim about quality | Slow to build; rights must be clear | time | **Start here (small)** |
Training from scratch is not needed and not feasible on free resources.

## 5. Reference creators (MrBeast, Shaveer Jaffry) — what we do and do not do
- **Not done:** no thumbnails of either creator were collected, scraped or used. Their thumbnails are copyrighted, YouTube's terms
  restrict automated collection, and imitating a real person's identity is something YouTube and common sense both rule out.
- **Hypotheses to test (from general observation, not from collected data):** large clear subject, high-contrast background,
  expressive face, very few words, one focal point, saturated colour. These become *our own measurable criteria* (face width
  ratio, text word count, contrast, colour spread) applied to **our own** candidates.
- Any dataset must pass a written licence check first: allowed sources are our own generated thumbnails, photos with a licence
  that permits this use (Pexels licence terms to be re-read for ML use), and channel owners' own thumbnails with permission.

## 6. Proposed experiment (cheapest meaningful first step) — **Proposed, not run**
- **Evaluation set:** 20 topics, 4 each for educational, gaming, entertainment, commentary, storytelling.
- **Arms:** (A) current frame + text; (B) current layout templates; (C) AI background + text; (D) real-photo style. Same title text per topic.
- **Automatic measures:** validator pass rate; CLIP similarity between topic and image; face width ratio; word count; generation
  success rate; latency; cost.
- **Human measures:** 1–5 for relevance, readability at 168 px, composition, and "would I click" from 3 raters, blind to the arm.
- **Report:** a table per arm; no claim about clicks. A real click test needs published videos and YouTube's own
  thumbnail A/B ("Test & compare") on a verified channel.
- **Cost / time:** $0 and about one evening of rating.
