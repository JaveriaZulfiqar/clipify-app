# Clipify — the models we used, how each one works, and what we built ourselves

How to use this file: it is the answer to *"you used models, so what did you do?"*. Part 1 is the one-minute version. Part 2 goes model by
model (how it works inside, why we chose it, what we built around it, what we measured). Part 3 lists what was written from scratch.
Part 4 is the evidence. Part 5 gives straight answers to the questions a panel is likely to ask. Every number below is measured and has a
source file; anything that is only an opinion or a single rater is labelled as such.

## 1. The short answer
Clipify is not "a model". It is a system of about 12 existing models and services joined by roughly **13,000 lines of backend code, 13,000 lines
of frontend code, 18 test files (186 backend tests), 13 database migrations and 70 commits**. The models are the *engines*; the product is
everything that decides **what each engine is asked, checks what it returns, repairs it when it is wrong, falls back when it is down, measures whether
it is any good, and delivers the result to YouTube**. We did not train a foundation model: no lab-scale data or GPUs, and no labelled
"good video" data exist for a student project. What we did instead is what most real products do: choose models by experiment, wrap them in
engineering that makes them reliable, and evaluate them honestly.

```
topic ──► safety gate ──► script (LLM) ──► checks + repair ──► voice (TTS) ──► word timings (Whisper) ──► corrected against the script
   ▲            │                │                                                      │
 ideas        refuse /         hooks                                         scene cuts on word boundaries
(autocomplete   safe angle     (3 options,                                            │
 + trends)                      craft rules)               footage plan (LLM) ► stock search (Pexels) ► optional CLIP re-rank
                                                                                      │
                                       FFmpeg: grade, sharpen, zoom, captions, cross-fade ► validator ► thumbnail (layers + checks)
                                                                                      │
                                                    compliance check ► YouTube upload (OAuth, encrypted tokens) ► thumbnail attach ► analytics
```

## 2. Model by model

### 2.1 Large language model — `openai/gpt-oss-120b` (served by Groq)
- **What it is.** An open-weight reasoning model from OpenAI: a *mixture-of-experts* transformer with about 117 billion parameters of which only about 5 billion are
  used for any one token (a router picks a few "expert" sub-networks per token), so it is far cheaper to run than its size suggests. It is a
  *reasoning* model: before the visible answer it spends hidden "thinking" tokens, which is why the code gives it a large token budget (`analytics.py` documents this).
  Groq runs it on its own inference chips, which is why answers arrive in seconds.
- **Where we use it (8 places).** Script writing, three hooks, trending ideas, the safety classifier, the footage plan, thumbnail title and shot plan, subtitle translation,
  policy read of the script, performance suggestions, creator style profiles.
- **What we built around it (none of this is in the model).**
  - *A brief with a priority order* (`consistency.py`): rules about length, language, style and reference use are ranked so the model knows which wins in a conflict.
  - *Plain-code checks after every answer*: parse, clean, measure word count against the target range, detect the wrong language, detect copied wording
    (a word-for-word overlap guard against the reference). A failed check triggers a retry that **names the exact problem**; a passing run costs no extra model call.
  - *Hook craft rules* (`hooks.py`): banned clichés, first-person claims, invented testimonials; 36 % weak hooks fell to 0 % on our test set (this measures rule-following, not quality).
  - *A safety gate before generation* (`topic_safety.py`, 256 lines): hard rules that can never be overridden, soft rules, then a model classifier (allow / sensitive / block) with caching, an output re-check, and
    filtering of suggestions. **36 of 36** on a labelled test set.
  - *Hallucination handling*: unverified numbers in a script are detected and flagged (`unverified_specifics`); references are text the user supplied, the model is told to treat them as style, not facts.
  - *Provider limits*: Groq's free tier has a shared per-minute limit and a daily token cap (200,000, which we exhausted once). The code turns a 429 into a friendly message with a wait time.
- **Honest limits.** Free tier, no vision input, reasoning tokens eat quota.

### 2.2 Speech recognition — Whisper (via `faster-whisper`, CTranslate2, int8)
- **What it is.** OpenAI's encoder–decoder transformer trained on about 680,000 hours of labelled audio. Audio is cut into 30-second windows, converted to a log-mel spectrogram,
  encoded, and the decoder writes tokens. *Word timestamps* are derived from the cross-attention between decoder tokens and audio frames, aligned with dynamic time warping.
  We run the multilingual `base` model on the CPU through CTranslate2 with 8-bit weights (faster on a CPU than the reference implementation). For uploaded reference videos
  the larger `whisper-large-v3-turbo` runs on Groq.
- **Why it is in the pipeline.** The voiceover is generated first; Whisper then tells us *when each word was spoken*, which drives captions, highlighting and scene cuts.
- **What we built on top.**
  - Whisper mis-hears words, so we **correct its words from the script the voice actually read** (sequence alignment with `difflib`) while keeping its timings: caption match **0.87–0.99** on live renders.
  - Recovery of a dropped final sentence; the last scene is stretched to the end of the audio.
  - Scene cuts always land on a word boundary and follow a per-style pacing rule (`video_editing.py`: listicle 2.5 s per scene, storytelling about 5 s).
  - The English-only `base.en` variant was rejected after it silently turned other languages into garbled English; this was found and fixed when multi-language dubbing was added.

### 2.3 Text to speech — Edge-TTS (Microsoft neural voices) and Kokoro-82M
- **How neural TTS works (both).** Text is converted to phonemes, an *acoustic model* predicts a spectrogram (pitch, duration, energy) for them, and a *vocoder* turns that into a waveform.
  **Edge-TTS** is a client for Microsoft's cloud voices (the model inside is not public; we use it as a service). **Kokoro-82M** is an open model (Apache-2.0) with 82 million parameters built on
  the StyleTTS 2 design with an ISTFTNet decoder; text is converted to phonemes by a rules front end (`misaki`) with espeak-ng as fallback; small enough to run on a CPU.
- **What we built on top.**
  - *Text cleaning for speech* (emoji, markdown, stage directions removed); three attempts with cleaning from the second try; English *filler-word removal* before synthesis.
  - *Voice map* by tone and gender for English and 15 languages; loudness normalisation to EBU R128 (−16 LUFS); long silences shortened to 0.3 s instead of deleted.
  - *Blind listening tests that changed the product* (not opinions): keeping short pauses scored 3.3 vs 1.3 out of 5; a female voice Ava beat Jenny; **an expressive sentence-by-sentence delivery we built was rated worse (1.0 vs 3.3) and was turned off**, which shows the tests are honest.
  - *Kokoro integration*: in a blind test (3 scripts, 1 listener) **Kokoro female 4.0 vs Edge Ava 2.7**; Kokoro male 1.0 and Chatterbox 1.0–1.7. We run Kokoro on the server CPU at **1.64× real time (measured)**, offer it as an opt-in engine for English female voices, and fall back to Edge automatically.
- **Evaluated and rejected (with numbers).** Chatterbox (emotion control, needs a GPU: lowest scores). Edge-TTS cannot change real pitch or emotion; its rate/pitch are just stretching, which the blind tests exposed.

### 2.4 Image–text matching — CLIP ViT-B/32 (and ViT-L/14 as an independent judge)
- **What it is.** Two encoders (image and text) trained on about 400 million picture–caption pairs so that matching pairs land close together in a shared 512-dimension space. Similarity is the cosine of the two vectors.
- **Where it is used.** (a) An optional re-ranker for stock footage; (b) the *measuring stick* in our footage benchmark; (c) a topic-match score for thumbnails.
- **What we built.** A benchmark (`scripts/footage_*.py`): **1,882 candidate pictures frozen** so every strategy sees identical options, three strategies compared, **bootstrapped 95 % confidence intervals**, a non-circular check
  (pick with the base model, judge with the large one), GPU vs CPU agreement (largest difference 0.0000), and **blind human ratings** of 111 pictures.
- **Findings, reported as found.** The LLM footage plan gave **no measurable gain** over keywords (−0.005, CI −0.010 to +0.001, measured four times). CLIP-based picking beat both by **+0.45** (CI +0.15 to +0.75) in human ratings, with Spearman 0.38 between CLIP score and human rating. Because that was one rater, CLIP re-ranking stays opt-in.

### 2.5 Person cut-out — U²-Net (human segmentation, ONNX)
A *nested U-shaped* convolutional network (U-blocks inside a U-net) that predicts a per-pixel person mask. It runs through ONNX Runtime on the CPU in a few seconds per photo.
We built the layered thumbnail system around it (`thumbnail_layers.py`, `thumbnail_styles.py`, 800+ lines): a JSON design format (background, people, badges, headline text) rendered in a browser editor, "magic layers" that split any picture into background and subject, and real-photo layouts (reaction, duo, banner, big number).

### 2.6 Face detection — OpenCV Haar cascades (classical, no neural network)
The Viola–Jones method: Haar-like rectangle features computed fast with an *integral image*, selected by AdaBoost and arranged in a cascade that rejects non-faces early. We use it only inside our **thumbnail validator** (`thumbnail_checks.py`): file shape and type, flat/blank, dark, low contrast, blur (Laplacian variance), busy corner where YouTube draws the duration, face size and cut-off.
We measured its limits too: it fails on profiles and cartoons, and OpenCV's cascade was missing in one environment, so the check reports "n/a" instead of failing.

### 2.7 Lip-sync — Wav2Lip (ONNX), implemented by us on the server CPU
Wav2Lip is a GAN trained against an expert lip-sync discriminator (SyncNet); given a mel-spectrogram window and a half-masked face it redraws a **96×96 mouth patch** per frame. Hosted versions we tried were broken, slow or quota-limited,
so `lipsync.py` (262 lines) **re-implements the audio front end in NumPy** to match the original, runs the network through ONNX Runtime on the CPU, pastes the patch back with a feathered mask, and encodes with FFmpeg. It takes **8–10 minutes per video minute** on 2 vCPUs; the model's licence is research / non-commercial, which we state as a risk.

### 2.8 Image and video generators — FLUX.1-schnell, Pollinations, Wan2.1 / LTX, SDXL
- **FLUX.1-schnell**: a 12-billion-parameter *rectified-flow* transformer distilled to produce an image in 1–4 steps; used for AI thumbnail backgrounds and presenter portraits through a Hugging Face Space or Pollinations.
- **Wan2.1 / LTX** (image-to-video, via free Spaces): optional AI scenes. Every output passes `clip_checks.py` (black, frozen, smeared clips rejected) and falls back to stock footage.
- **What the GPU experiments told us (Kaggle T4 ×2).** Wan2.1-1.3B took **about 340 s per 2.1-second clip**: not usable in the product. SDXL thumbnails: 16–20 s per image, all 20 passed the validator, but **no click-rating gain** from our category-aware prompts (2.3 vs 2.5, one rater). These are negative results we kept, because they stopped us from claiming things we could not support.

### 2.9 What we ran on Kaggle GPUs (evaluation and inference, not training)
Kaggle's free **2 × NVIDIA T4 (15 GB each)** sessions were used as an experiment bench. Every run loaded a published model, ran it on our inputs, and measured the output. **No weights were trained or fine-tuned**; the GPU was used to *test and compare* models we could not run on the 2-vCPU app server.
| Notebook | What ran on the GPU | What we got | Decision it drove |
|---|---|---|---|
| Footage scoring | CLIP ViT-B/32 and ViT-L/14 scoring 1,882 frozen candidate pictures; GPU and CPU runs compared | Largest GPU/CPU score difference 0.0000; CLIP-pick beat keywords in human ratings | CLIP re-rank kept as opt-in; the LLM footage plan was not adopted |
| Voice | Kokoro-82M (GPU and CPU) and Chatterbox on 3 scripts, speed measured | Kokoro 10.7–34× real time on T4, about 2× on CPU; Chatterbox about 1.1–1.2× | Blind test chose Kokoro; adopted as an opt-in CPU engine; Chatterbox rejected |
| Video | Wan2.1-1.3B text-to-video, 3 clips | About 340 s per 2.1 s clip (first run ran out of memory; fixed with fp16 and a smaller fallback size) | AI scenes rejected as too slow; stock footage stays |
| Thumbnails | SDXL base generating 20 images (today's prompts vs category-aware prompts), scored by our validator and CLIP | 16–20 s per image, 20/20 valid; mean CLIP match 0.263 vs 0.263; human click rating 2.5 vs 2.3 | No claim that the category prompts improve clicks |
What we did build for this: the **GPU kit** (`backend/scripts/gpu_kit/`): isolated Python 3.11 environments per model (their dependencies clash), install and input files, a notebook, a rating-page generator that **shuffles labels so raters are blind**, a key file, and an analyzer. We also fixed four real environment failures along the way (spaCy model in the wrong Python, a missing `setuptools` module for Chatterbox's watermarker, an fp16/bf16 memory problem on T4, an unsupported VAE call in Wan).

### 2.10 Services that are not models but are part of the design
Pexels (stock footage; free, chosen over paid text-to-video), YouTube autocomplete (instant related searches), Google Trends through an MCP tool, YouTube Data API (creator lookup, publish, thumbnails, analytics), Google OAuth.

## 3. What we built from scratch (no model does this)
| Area | What exists | Size |
|---|---|---|
| Consistency system | Fixed brief, priority order, plain-code checks and targeted retries at script, voice, timing, footage and render stages | `consistency.py` 265 lines + `hooks.py`, `topic_safety.py` 256 |
| Video assembly | MoviePy for scene orchestration, then **FFmpeg passes** for grade, sharpen, zoom and aspect ratio (a per-frame MoviePy zoom was measured at 317 s of a 460 s render and replaced with FFmpeg `zoompan`), and a second FFmpeg pass that burns in the captions (the caption-free copy is kept for later edits) | `video_assembly.py` 339, `visual_effects.py` 212 |
| Cross-fade | Scene tails extended so `xfade` keeps the total length equal to the voice; measured +16 s (+14 %), drift 0.081 s | `transitions.py` |
| Output validator | ffprobe check of every render: size, fps, codecs, audio/video drift, length against voice | `output_validation.py` |
| Music | **Nine tracks composed by our own script**: additive synthesis, chord progressions, drum patterns and a seeded melody; no samples, so nothing for Content ID to match | `scripts/generate_music.py` 276 |
| Thumbnails | Layer-based editor format, layouts, validator, publish-time JPEG conversion under 2 MB, 16:9 frames | about 1,400 lines |
| Publishing | OAuth with refresh, atomic claim so a job cannot upload twice, scheduling, thumbnail retry, pre-flight channel check, compliance read | `youtube_publish.py`, `compliance.py`, `token_refresh.py` |
| Security | Fernet encryption of tokens at rest, per-user rate limits in Redis, SSRF guard, hashed expiring share links, 2FA | `secret_box.py`, `rate_limit.py`, `url_safety.py` |
| Platform | FastAPI, Celery worker, PostgreSQL with migrations, S3-compatible storage, WebSocket progress, Docker Compose, host nginx with HTTPS on AWS EC2 | 4,508 lines of routers |
| Repurpose | Transcribe a long video, ask the model for self-contained segments, cut captioned shorts | `highlight_detection.py` |
| Performance feedback | Plain-SQL ranking of the user's own best videos used as context for new scripts (deliberately no vector database) | `feedback.py` |
| **Evaluation harness** | Frozen-candidate benchmark, bootstrap CIs, blind rating pages, analyzer, GPU kit for Kaggle, voice and hook tests | `scripts/`, `docs/evidence/` |

## 4. Evidence at a glance (all in `docs/TEST_EVIDENCE.md` and `docs/evidence/`)
| Claim | Measured value | Caveat |
|---|---|---|
| Safety gate | 36/36 on a labelled set | small set |
| Weak hooks | 36 % → 0 % | rule-following, not quality |
| Render check | file validation passes; drift 0.011–0.081 s | |
| Caption match | 0.87–0.99 | |
| Footage: CLIP pick vs keywords | +0.33 (CI +0.08 to +0.58) human rating | one rater |
| LLM footage plan vs keywords | no gain (−0.005) | measured four times |
| Voice: Kokoro vs Edge Ava | 4.0 vs 2.7 | one listener, 3 English scripts |
| Kokoro on server CPU | 1.64× real time | after first load |
| Thumbnail attach | works on a verified channel (live, 2026-10-17) | one channel |
| Cross-fade | +16 s on a 112 s render | |
| Tests | 186 backend + 4 frontend pass | no CI yet |
| AI video (Wan) | about 340 s per 2 s clip | rejected |

## 5. Questions a panel may ask, and straight answers
- **"Did you train any model?"** No model was trained or fine-tuned, and we say so plainly. We did use GPUs: Kaggle T4s to *run and compare* published models (CLIP scoring of 1,882 pictures, Kokoro and Chatterbox voices, Wan video, SDXL thumbnails), measuring speed, quality and agreement with human ratings, and those measurements decided what went into the product. Training a useful video, voice or image model would need much more data and compute, and "good video" has no labelled dataset. The one place a custom model would help, predicting thumbnail clicks, we explain exactly what is missing: licensed images, real click labels and a held-out test.
- **"Then what is original?"** The consistency and repair system, the safety gate, the timing-correction and scene-cut logic, the FFmpeg render passes (grade, then captions), the generated music, the layered thumbnail format and validator, the encrypted publishing path, and the evaluation harness that produced the numbers above. About 26,000 lines, none of it in any model.
- **"What happens when the model is wrong or makes things up?"** Plain code checks every output (length, language, copying, unverified numbers); a failed check retries with the exact problem named; unsafe topics are refused before generation; the model's footage plan was measured and found not to help, so it is not trusted blindly.
- **"Why not LangChain or LangGraph?"** The pipeline is linear with a user review at each stage, and stage state already lives in PostgreSQL, so an orchestration library adds dependencies without adding capability. We did build and test a LangGraph version with resumable review pauses, then removed it (it is in git history, commit `40fef62`).
- **"Why Kokoro and not a bigger voice model?"** We tested Chatterbox and Kokoro on a T4 in a blind test; Kokoro was rated best, is Apache-2.0, and runs on our CPU server at 1.64× real time, so it adds no GPU cost.
- **"How do you know it is good?"** Where we could measure, we did (blind ratings, confidence intervals, a second model as an independent judge), and where the result was negative we kept it (LLM plan, expressive voice, Wan video, thumbnail prompts). Where we could not (click-through, long-term retention), we say so.
- **"Can it scale?"** One render per worker takes 112–128 s, so about 25–30 videos an hour per worker (arithmetic from two runs, not a load test); the real ceiling is the language-model quota. Details in `QUALITY_ATTRIBUTES.md`.
- **"What are the limits?"** Single server, CPU only, free-tier LLM quota, one-rater evaluations, Wav2Lip licence, no CI, no monitoring, Facebook publishing never run.
