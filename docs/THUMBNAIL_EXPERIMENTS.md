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

## 7. "The thumbnail is not attached to the YouTube video" — diagnosis and fixes (2026-10-18)
**What the server showed** (publish jobs and accounts read from the database): 4 videos had been published and **all 4** reported "Video
published, but thumbnail could not be attached". The error from YouTube was `403 forbidden: The authenticated user doesn't have permissions
to upload and set custom video thumbnails` (three of them already rewritten into "needs a phone-verified channel"). The connected YouTube account
had **no refresh token** stored.
**Cause:** YouTube only allows custom thumbnails on channels that have verified a phone number (youtube.com/verify, "intermediate features",
which can take up to a day to switch on). That is a YouTube account requirement. **No code change can attach a thumbnail to an unverified channel.**
**What the person has to do:** verify the channel's phone number, reconnect YouTube once in Accounts (this stores the refresh token), publish,
and press "Retry thumbnail" if the first attempt came before verification took effect.
**Code problems found and fixed** (they would have failed even on a verified channel):
- The upload was hard-coded as PNG; some candidates were 1.86 MB and the API limit is 2 MB. Now every thumbnail is converted to an RGB JPEG under
  2 MB (16:9 images above 1280 px are scaled to 1280×720) before upload (`youtube_publish.prepare_thumbnail`), and server-side errors (5xx) are retried.
- The "real frame" candidates were 1080×1080 squares and the three layout templates were squares too; YouTube lists 16:9 (videos) and 9:16 (Shorts).
  Both are now 1280×720 (a vertical frame over a blurred copy of itself).
- A pre-flight check (`GET /accounts/youtube/thumbnail-status`, using the channel's `longUploadsStatus`, the same verification) lets the Publish page
  warn **before** publishing: "Your channel can't take custom thumbnails yet". The mapping from `longUploadsStatus` to custom-thumbnail eligibility is
  an inference (both depend on verification) and has not been tried on a real verified / unverified pair; "unknown" is shown when unsure.
- Error messages now distinguish verification, size/format, and expired permission.
- Tests: 8 new tests (conversion under 2 MB, shapes kept, retry on 503 but not on 403, status mapping, error texts) and live checks that every
  generated candidate passes the validator and converts to an uploadable JPEG.
**Outcome (2026-10-17):** after phone verification and a YouTube reconnect (the connect flow had also been failing to request a refresh token; fixed), a new publish attached its thumbnail with no error. See `TEST_EVIDENCE.md` §P.
**Open caveat:** the YouTube help page lists 9:16 thumbnails for Shorts; whether the Shorts feed displays a custom thumbnail set through the API is not verified.

## 8. Can we "train a model" to produce top-rated thumbnails? Decision
**No, not today, and not responsibly without three things we do not have:**
1. **A licensed dataset.** Public thumbnails of specific creators are copyrighted; collecting them in bulk is restricted by YouTube's terms, and
   a model tuned to one creator's look drifts toward imitating that person. Allowed sources: our own thumbnails, licensed stock photos, and creators' own
   files with permission.
2. **Labels.** "Highly rated" means clicks, and only real impressions on a channel produce click-through data. Without them we cannot say a model's
   output is closer to "top" thumbnails; a model can only be made to look like its training images.
3. **A held-out evaluation.** Any fine-tune (for example a LoRA on an image model, which needs a larger GPU than Kaggle's T4 for FLUX-class models) needs
   a rating test against the current system, as the footage and voice work had.
**What was done instead (inference, no training):** category-aware looks added to the image prompts (educational, gaming, entertainment, commentary,
storytelling, business, lifestyle: lighting, palette and mood chosen by hand), the automatic validator, and valid 16:9 shapes. These are design rules, not a
learned model, and **their effect on clicks or on human ratings has not been measured**.
**Cheapest meaningful next experiment:** generate the same 20 topics with the old and the category-aware prompts on a GPU or the FLUX Space, have 3 people
rate them blind (relevance, readability at phone size, composition), keep what wins; later collect real click data per thumbnail through YouTube's own
"Test & compare" on a verified channel, and only then consider fine-tuning on our own winners.

## 9. Blind rating result (2026-10-17, SDXL on a Kaggle T4, 10 topics, 1 rater)
Today's prompts ("baseline") against the category-aware prompts, same seed and headline, rated blind 1-5 (`docs/evidence/ratings_thumb_aseela.json`, key in `key_thumb.json`):
| Measure | baseline | category-aware |
|---|---|---|
| Would click | 2.5 | 2.3 (baseline won 5 topics, category 4, 1 tie) |
| Fits the topic | 3.0 | 3.4 |
| Automatic CLIP topic match | 0.263 | 0.263 |
| Passed the validator | 10/10 | 10/10 |
**Reading:** no measurable click difference; a small, one-rater lead for the category prompts on topic fit. The category prompts were cut off by SDXL's 77-token limit on several topics, so this tests a weakened version of them. Both arms scored low in absolute terms (about 2.4/5 for "would click"): plain SDXL backgrounds with a headline are not strong thumbnails by this rater's judgement.
**Decision:** do not claim the category looks improve clicks. Keep them as an optional prompt style (they cost nothing); the thumbnail quality gain, if any, has to come from the real-photo styles and layouts, which were not part of this test. One rater is an opinion, not a statistic.
