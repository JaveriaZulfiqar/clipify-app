# Video quality — audit, improvements, evaluation set, and avatar options

Labels: **Measured** (numbers from stored runs), **Implemented**, **Proposed**, **Unverified**.

## 1. What NotebookLM produces (and what we can copy)
- **Unverified beyond secondary reports** (no Google page was readable): NotebookLM's "Video Overviews" turn the user's sources into
  *narrated slide-style presentations* with AI-made visuals, diagrams, quotes and numbers from the documents, not generated
  video footage; Google said it would expand the format later. Its internal implementation is not public and we do not assume it.
- Qualities that seem to make it feel smooth, and that Clipify can aim for: one consistent visual style for the whole video;
  a visual change that follows the narration; simple text or diagram cards for ideas that have no filmable picture; calm,
  even pacing.
- Not reproducible by us: its grounding in uploaded sources and the quality of its generated imagery.
- **Proposed experiment (not built):** a "card mode" for poems and abstract explainers that shows short key-phrase cards over a soft
  background in one style, instead of literal stock clips. Rationale: see the poem/story results below. Test it with the evaluation set
  in §4 against stock footage before building more.

## 2. Audit of current output: causes of poor quality
| Symptom | Evidence | Status |
|---|---|---|
| Visuals do not match the narration | CLIP + one human rater: the first Pexels result averages 0.60–0.73 on a 0–2 scale (`BENCHMARK_GUIDE.md`) | **Measured.** Optional CLIP re-ranker scores 1.05 on explainer scenes (**Implemented, off by default**); it did not help the poem/story scenes |
| LLM footage plan was meant to help | no improvement in four measurements | **Measured**; kept (harmless) but not credited with a gain |
| Repeated clips in one video | first pick repeated an earlier scene's clip in 3 % (keyword) – 7 % (planned) of scenes over 14 scripts; a fresh alternative always existed | **Measured and Implemented** (`stock_footage.prefer_unused`, tested; not deployed) |
| Narration cut off at the end | Whisper dropped the last sentence; video ended 2.7 s early | **Found and fixed** earlier (tail recovery, last scene stretched) |
| Caption / narration mismatch | caption-vs-script match 0.87–0.99 over live runs, with mismatching words corrected from the script | **Measured**, fixed by `snap_to_script` |
| Video length vs voice, A/V drift | validator: gap 0.16–0.21 s in live runs | **Measured** (`output_validation.py`) |
| Wrong size / frame rate / codec | validator checks 1080×1920, 24 fps, h264/aac, yuv420p; failures abort the render | **Implemented**, passed on live renders |
| Plain-colour card instead of footage | 0 of 7 scenes in one live run, 1 scene in another; cause not found (rate limit, no result, or the black-frame filter) | **Open** |
| Abrupt scene changes / awkward durations | scene length follows sentence timing (about 3–6 s); no transitions between clips | **Not measured**; no cross-fade today |
| Inconsistent framing | every clip is cropped to 1080×1920 by one function | **Believed fine, not measured** per clip |

## 3. Plan, in order of value (no new service needed for 1–3)
1. Deploy and observe the duplicate-avoidance fix; count repeats on real renders.
2. Turn on `FOOTAGE_RERANK=clip` on a test project after installing `requirements-rerank.txt`; get two more raters first.
3. Find the plain-colour cause: log, per scene, whether the query returned nothing, a clip was rejected as black, or the download
   failed (one line per scene in the render's quality record).
4. Measure scene durations from real renders and test a short cross-fade (visual smoothness), judged blind by raters.
5. Only then consider the card mode (§1) or any generated video.

## 4. Evaluation set
14 scripts: 12 explainers (volcanoes, sleep, Titanic, focus, black holes, morning routine, Library of Alexandria, phone battery,
languages, octopuses, ocean salt, vaccines), **1 poem** ("the harbour at dusk") and **1 story** ("the brass key"). Compare baseline
(keyword first result) with each change on: human rating of picture–sentence fit, repeat count, plain-colour scenes, caption match,
A/V gap, render time. Poem and story have only 15 scenes in total; add more before drawing conclusions about them.

## 5. Generated video (text-to-video / image-to-video)
- Today: `ai_video.py` calls a free Hugging Face Space (LTX-Video) per scene, falls back to stock on failure, and is limited by a small
  daily quota. It is already an optional extra provider, not a replacement.
- **Not researched or priced:** commercial video APIs and their per-second cost, licence terms and consistency between clips. Until a
  measured quality gain per scene is shown, stock footage stays the default. Any hosted provider must have a timeout, a spend limit and the
  fallback described in `PLATFORM_COMPARISON.md`.

## 6. Avatars, cartoons and anime characters
**Animated vs merely moved.** A *genuinely animated* character changes shape in time with the voice (mouth, blink, head or body motion).
A still image with zoom or pan only moves the camera. Inside an exported video nothing is interactive; interactivity belongs on the
website (a character that follows the cursor, reacts to clicks or plays states live: Canvas / Lottie / Rive), while the video stays a
fixed render.

| Approach | Syncs to our voice | Non-photoreal | Practical for short video | Licence / risk |
|---|---|---|---|---|
| Layered 2D character with audio-driven mouth shapes (from our word timings) composited with FFmpeg/Pillow | yes (timings already exist) | yes (any art we make or license) | yes, CPU, fast | no model licence; needs original artwork |
| Wav2Lip (current photoreal presenter) | yes | poor on cartoons | slow on CPU (8–10 min per video minute) | **non-commercial / research use only** per its README (**reported**); the "HD" model has separate terms. Fine for an FYP demo; must be replaced or licensed for any commercial use |
| SadTalker (single image + audio) | yes | works on some stylised faces | needs a GPU | reported Apache 2.0; check bundled components |
| MuseTalk (lip-sync on video) | yes | real faces mainly | GPU | reported MIT code; check weights |
| LivePortrait (animate a still) | not audio-driven by itself | partly | GPU | code MIT, but its InsightFace face models are non-commercial (**reported**) |
| Image-to-video diffusion models | no | yes | slow, inconsistent | model-specific |
Licence rows come from search results and mirrors, not from reading each LICENSE file: **verify in the official repositories before any use**.

**Recommended proof of concept (one, small):** the layered 2D character. Steps: draw or license one character with open-mouth/closed-mouth/blink
layers; map word timings to mouth open/close; render with FFmpeg over the existing background; compare with a static zoom/pan in a blind
rating of "does it look alive". Keep it an optional presenter style; the stock-footage path is untouched. Cost $0, no GPU, no
licence problem. Do not deploy a GPU model until this baseline exists.
