# Clipify — AI Pipeline, Model Inventory and Prompts

Everything here was read from the code on 2026-10-17. "Verified" means the path was executed on the server during
development (see [`TEST_EVIDENCE.md`](TEST_EVIDENCE.md)); otherwise it is only read in code.

## 1. Pipeline — what is a model, what is an API, what is plain code

```mermaid
flowchart TD
  A[Topic / URL / reference] -->|LLM: style profile| B[Brief + priority rules]
  B -->|LLM: script + 3 hooks| C{Code checks<br/>length · hooks · language · overlap}
  C -- fail, max 2 retries --> B
  C -- pass --> D[Clean text for speech<br/>plain code]
  D -->|Edge-TTS + FFmpeg loudnorm, silenceremove, music mix| E[Voice MP3]
  E -->|faster-whisper base, CPU| F[Word timings]
  F -->|plain code: snap to script, fill dropped tail| G[Corrected words]
  G -->|plain code: pacing rules| H[Scenes]
  H -->|1 LLM call for all scenes| I[Footage query per scene]
  I -->|Pexels API| J[Stock clips]
  I -.optional.->|FLUX image + LTX-Video, HF Spaces| K[AI clips]
  E -.optional.->|Wav2Lip ONNX or drawn avatar, local| L[Presenter card]
  J --> M[MoviePy compose + FFmpeg grade/captions]
  K --> M
  L --> M
  M --> N[final.mp4 + graded.mp4 + quality record]
  N -->|LLM policy read + rules| O[Policy check]
  O -->|YouTube / Facebook API| P[Published]
```

| Step | Kind | Notes |
|---|---|---|
| Style profile, script, hooks, footage plan, policy read, thumbnail headline, translation, highlight picking, hook score, suggestions | **Generative model (LLM)** via API | all use one model, see §2 |
| Voice | Cloud neural TTS + **FFmpeg** (loudness normalise, silence removal, music mix) | |
| Word timings | **Speech-recognition model**, local | |
| Scene planning, caption snapping, tail recovery, validators, overlap guard | **Deterministic code** | `consistency.py`, `video_editing.py`, `clip_checks.py` |
| Stock footage | **External API** (search) + deterministic fitting | |
| AI scenes | **Generative image + image-to-video** on free community GPUs | best-effort |
| Photoreal presenter | **Lip-sync model**, local CPU | |
| Cartoon presenter | **Deterministic drawing code**, no model | |
| Thumbnails | Stock photo search + person cut-out model + PIL compositing; LLM only picks words/queries | |
| Assembly | **MoviePy + FFmpeg** | |

## 2. Model and service inventory

| Service / model | Exact ID | Role | Inference location | Why chosen | Validation | Limits / alternatives |
|---|---|---|---|---|---|---|
| **Groq LLM** | `openai/gpt-oss-120b` | every text-generation task | Groq cloud API (free tier) | free, fast, JSON-capable | per-task, see §3 | shared tokens-per-minute limit; it is a *reasoning* model so hidden reasoning consumes `max_tokens` (code comment in `analytics.py`); no vision input. Alternative: any OpenAI-compatible model |
| **Groq Whisper** | `whisper-large-v3-turbo` | transcribe a user's reference video | Groq API | accurate, fast | length check only | only used in `/input/reference/media` |
| **faster-whisper** | `base` (int8, env `WHISPER_MODEL_SIZE`) | word timestamps for scenes and captions; highlight detection | local CPU (worker) | runs on 2 CPUs; multilingual (the `.en` variant silently garbles other languages) | captions compared with the script (`caption_match`) | mishears rare words; bigger model is slower. Alternatives: `small`, Groq Whisper |
| **Edge-TTS** | e.g. `en-US-JennyNeural`, `en-US-GuyNeural`; 14 other languages in `LANGUAGE_VOICE_MAP` | voiceover | Microsoft cloud (unofficial endpoint) | free, many voices | `speech_pace_warning` (words/s) | no uptime guarantee; non-English voices not tested end to end |
| **Wav2Lip GAN (ONNX)** | weights `bluefoxcreation/Wav2lip-Onnx → wav2lip_gan.onnx` | lip-synced presenter | local CPU, `onnxruntime` | free, no GPU quota | face must be detected, else falls back | 96×96 mouth patch → soft; 8–10 min per video-minute. Alternatives: SadTalker, a GPU |
| **OpenCV Haar cascade** | `haarcascade_frontalface_default.xml` | face box for lip-sync / cut-outs | local | deterministic | none | frontal faces only |
| **U²-Net human seg (ONNX)** | `u2net_human_seg.onnx` (rembg release) | person cut-out for thumbnails and Studio "magic layers" | local CPU | free | visual check | edges can be rough |
| **FLUX.1-schnell** | `black-forest-labs/FLUX.1-schnell` (HF Space); Pollinations Flux if key set | still images (AI scenes, Studio, avatars) | HF Space / Pollinations | free | non-empty image | ZeroGPU quota ≈ 4 min/day; keyless Pollinations is blocked from AWS IPs |
| **LTX-Video (distilled)** | HF Space (`HF_VIDEO_SPACE=ltx`); fallback Wan2.2 `zerogpu-aoti/wan2-2-fp8da-aoti-faster` | image → ~2 s clip | HF Space | free, working in Oct 2026 | `clip_checks.check_generated_clip` (black/frozen/smeared) | same quota; community-hosted |
| **SadTalker** | `John6666/SadTalker` (HF Space) | alternative lip-sync | HF Space | — | — | **dormant**: used only if `PRESENTER_MODE=lipsync`; all free Spaces tested were broken or too slow |
| **Replicate FLUX** | `black-forest-labs/flux-schnell` | optional paid thumbnail image | Replicate | — | — | **off** (no `REPLICATE_API_TOKEN` in `.env`) |
| **Pexels API** | videos + photos search | stock footage, thumbnail photos | Pexels cloud | free, licence allows reuse | clip chosen must not be black/blank (`consistency.frame_problem`) | search quality depends on the query |
| **Google Trends** | `pytrends` | trending queries (MCP tool) | Google | free | — | rate-limited |
| **YouTube Data API v3** | upload, thumbnails.set, stats, comments, channel top videos | publishing and analytics | Google | official | error explained to user | thumbnails need a phone-verified channel; stored token must be reconnected to get a refresh token |
| **Facebook Graph API** | Reels resumable upload | publishing | Meta | official | — | ❔ never run live |

No model is trained or fine-tuned in this project. All models are used as published.

## 3. Prompt inventory

| # | File · function | Purpose | Variables | Expected output | Validation / repair | Status |
|---|---|---|---|---|---|---|
| 1 | `routers/script.py · call_groq` (system) | "Script Director" rules, **priority order** (rules > topic > user instructions > style reference > past examples), `<topic>` is data not instructions | — | — | — | ✅ |
| 2 | `script.py · generate_script` (fresh) | script + 3 hooks | topic (wrapped in `<topic>`), style, tone, language, duration + **word range**, platform, past-performance excerpts, style block, user instructions | `SCRIPT:` … `HOOK_1..3:` text | `consistency.parse_labelled` → `speakable` → `check_script` (length 0.85–1.35× target, 3 hooks, no preamble, language script) + overlap ≤ 10 %; up to **2 rewrites** that name the exact problem; best attempt kept | ✅ eval: 11/12 first-try |
| 3 | `script.py · generate_script` (enhance) | rewrite an existing script with user notes | current script, instructions, same settings | same | same loop | 🟡 not in eval |
| 4 | `script.py · regenerate_hooks` | 3 new hooks, optional "style of creator X", excludes seen hooks | topic, script[:1500], creator name (data only), seen hooks | `HOOK_n:` | `_parse_hooks`; error if < 3 | ✅ |
| 5 | `script.py · get_trending_topics` (+ `mcp_server.py` tools) | 20 topic ideas using real trend data via tool calling | query, platform | list | 3-round tool flow (model → MCP tool → model); 40 s timeout | 🟡 (comment in code still says "Llama") |
| 6 | `creator_style.py · PROFILE_PROMPT` | describe **how** a creator writes (hooks, structure, tone, pacing, CTA) | transcript / titles / description (≤14 000 chars) | JSON | regex JSON extract, 3 tries, never quote > 5 consecutive words | ✅ (pasted-transcript path) |
| 7 | `scene_plan.py · SYSTEM` | one call: stock query + image prompt per scene + shared "look" | scene texts (≤ 220 chars each), topic hint | JSON `{look, scenes:[{i,query,image}]}` | index mapping, empty-query check (< half → reject), 2 attempts, `None` → keyword fallback; closing CTA scenes get a calm wide shot, never icons | ✅ |
| 8 | `stock_footage.py · query_from_description` | turn the user's "describe the scene" text into a stock query | description | 2–5 words | falls back to the text itself | ✅ |
| 9 | `compliance.py · REVIEW_PROMPT` | YouTube policy read of title + script | title, script[:6000] | JSON risk / issues | degrades to a "could not run" notice | ✅ |
| 10 | `thumbnail.py · generate_thumbnail_title` | ≤ 6-word thumbnail title | script[:1500] | one line | falls back to first 6 words | ✅ |
| 11 | `thumbnail.py · generate_thumbnail_image_prompt` | concrete visual scene for AI background | script[:1500] | one sentence | generic fallback | ✅ |
| 12 | `thumbnail_styles.py · plan` | headline, person, emotion, photo/bg queries | title, script[:1200] | JSON | key-wise sanitising, defaults | ✅ |
| 13 | `translation.py · translate_lines` | translate captions | numbered lines | same numbered list | count check; falls back to originals | ❔ |
| 14 | `highlight_detection.py · pick_highlight_segments` | choose clips from a long video's transcript | timestamped transcript | JSON array | `_parse_segments` clamps and filters | ❔ |
| 15 | `analytics.py · score_hook_strength` | 0–100 hook rating | hook, topic | a number | digits only, 50 on failure | ❔ |
| 16 | `analytics.py · generate_content_suggestions` | next-video suggestions from stats + comments | title, trend, comments | numbered list | parsed by regex | ❔ |
| 17 | `mcp_server.py · get_hashtags / get_competitor_topics` | hashtags; "competitor angle ideas" | topic | text | none | 🟡 *LLM ideas, not real competitor data* |

## 4. Consistency and quality guards (all deterministic, no extra model call)

| Stage | Guard | File | Evidence |
|---|---|---|---|
| Script | word-range prompt + length/hook/language/preamble checks, bounded rewrite | `consistency.py`, `script.py` | 12-topic eval (§TEST_EVIDENCE) |
| Script | overlap guard vs style references (6-word runs ≤ 10 %) | `creator_style.py` | server run, 0 % overlap in sample |
| Voice | text cleaned for speech (markdown, stage directions, emoji, links, odd dashes) | `consistency.speakable` | unit tests |
| Voice | words-per-second sanity check recorded with the audio | `consistency.speech_pace_warning` | unit tests |
| Timings | Whisper words corrected from the script; dropped last sentence recovered; last scene stretched to audio end | `consistency.snap_to_script`, `fill_missing_tail`, `tasks.py` | unit tests; one real render exposed the 2.7 s cut-off before the fix |
| Footage | black/blank clips skipped; used clip ids tracked; AI clips gated | `consistency.frame_problem`, `clip_checks.py` | server runs |
| Edit | audio MD5 identical, length ±0.25 s, outside-range diff, novelty vs old clip | `clip_checks.py` | server runs (earlier) |
| Render | quality record (sources, fallbacks, caption match, length gap) shown on the Video page | `tasks.py`, `Video.tsx` | e2e runs |
| Render | **file integrity check** (video + audio streams, 1080×1920, 24 fps, H.264/AAC, yuv420p, length vs voice, A/V drift); unusable file fails the render | `output_validation.py` | 11 tests; **not yet run on a real render** |
| Input | URL fetch only to public addresses (SSRF guard) | `url_safety.py` | 22 tests; not yet deployed |
| Publish | atomic job claim so a repeated delivery cannot upload twice | `tasks.py` | code only |

## 5. Fallback chains (what happens when a free service fails)

- **Script LLM** → 429 backoff (3 tries) → error to user.
- **Footage** → AI clip (if enabled) → Pexels query from scene plan → Pexels query from scene words → solid colour.
- **Presenter** → Wav2Lip → loudness-reactive animation; cartoon avatar needs no model.
- **Images** → FLUX Space → Pollinations (needs key) → none (callers skip).
- **Voice** → no fallback voice engine (single point of failure).

## Topic suggestions, safety gate and fact notices (added 2026-10-17)

**Instant suggestions.** `GET /script/autocomplete` (`services/topic_suggest.py`) returns up to 8 completions in well under a
second by asking the same autocomplete service the YouTube search box uses; repeated prefixes come from a 1-hour cache.
It is not a model, because a model cannot answer in 100 ms. The AI "viral ideas" list (`/script/trending`) stays as a slower
second step, now cached 30 minutes and ignoring stale answers. The upstream endpoint is unofficial: on failure the list is
simply empty.

**Safety gate** (`services/topic_safety.py`). Runs in `/input/submit-text` (before the topic moves to the script engine) and
at the start of `/script/generate`, on the topic plus the user's instructions:
1. *Rules* (plain code): hard rules block (explicit sexual content, anything sexual involving minors, instructions for
   weapons / drugs / self-harm, calls to kill a group, gore). The model cannot override a hard rule. Soft rules only mark a
   topic for a closer look.
2. *Model* (one Groq call, cached 1 h): allow / sensitive / block against YouTube's Community Guidelines categories, with a
   one-sentence reason and a safer angle. If the model is down the rules still apply.
3. *Sensitive* topics are allowed; the script prompt gets safe-handling instructions and the person sees a notice.
4. *Output check*: hard rules are applied again to the script and hooks (a clean topic can still produce bad text); a hit
   triggers a rewrite, and a second hit refuses the script.
5. Suggestions (autocomplete and AI ideas) hide sexual, minor-related, self-harm, hate, extremism, dangerous and scam items.
Limits: rules are English-only; other languages and spelling tricks rely on the model; both layers can be wrong. The
pre-publish policy check (`compliance.py`) still runs afterwards. Only YouTube's rules are modelled (the only connected platform).

**Fewer invented facts.** The prompt tells the model not to invent statistics, dates, quotes, names or sources. This cannot
guarantee truth: a language model can still state wrong facts confidently. As a cheap safeguard, `consistency.unverified_specifics`
lists numbers and years in the script that nobody supplied, and the Script page shows them as "check before you publish".

**References are priorities, not percentages.** The prompt states an order (rules > topic > user instructions > style
reference > past examples) and a strength (`light` / `balanced` / `strong`) for a style reference. A model cannot follow "30 %
of this, 70 % of that" reliably, so no such number is promised; the copy guard (`creator_style.overlap_ratio`) is what actually
limits how close the result may be.

**MCP and LangGraph.** MCP *is* used: `mcp_server.py` exposes `get_trends`, `get_hashtags` and `get_competitor_topics` over
stdio and `routers/script.py` lets the model call `get_trends` while generating ideas (one subprocess per call, which is part
of why that list is slow). LangGraph is not used; see `PROJECT_AUDIT.md` §6 (P8) for where it would earn a place.

## Voice delivery and hook craft (added 2026-10-18)
Feedback from a first viewer: the voice felt flat and the hooks like a low-value ad. Causes found in the code and what changed:
- **Flat delivery.** The whole script went to Edge-TTS in one call at one speed and pitch, and a clean-up step deleted every pause
  over 0.5 s. Now (`services/delivery.py`, `routers/voice.py`, `delivery: "expressive"` default): the script is split into sentences,
  each sentence gets a delivery from its job (hook slower and emphatic, question lifts then a beat, exclamation faster and louder,
  a number slowed so it lands, "But/Until…" preceded by a pause, closing line slower and warmer; plain sentences vary slightly), each
  is spoken separately (3 at a time), trimmed and joined with planned pauses. Ranges are capped (speed -15..+12 %, pitch ±10 Hz, volume
  ±8 %). Standard delivery now keeps a 0.3 s pause instead of deleting long silences. English uses Microsoft's newer multilingual voices
  (Ava "Expressive", Andrew "Warm / Confident"). Any failure falls back to standard delivery.
- **Hooks.** The prompt only said "strong in the first 3 seconds". `services/hooks.py` now gives a craft brief (concrete fact, claim
  against assumption, vivid image or direct question; under 14 words; no ad clichés; no invented personal claims or numbers) and a
  plain-code check that triggers one rewrite naming the problem. Numbers in the hooks are included in the "check before you publish" list.
- **Measured** (`docs/evidence/hooks_eval_20261018.json`, 12 topics x 3 hooks, live Groq): hooks flagged weak by the checker 13/36 (36 %)
  with the old prompt, 0/36 with the new one; mean length 15.4 → 11.2 words; 0/36 invented first-person claims (an earlier draft of the
  rules, which asked for "a first-person moment", produced fake testimonials like "I learned French in a month": removed).
  Limit: the new prompt is told about the habits the checker looks for, so this shows rule-following, not better hooks.
- **Voice, measured and not measured** (`voice_delivery_tuning_20261018.json`, 3 scripts): phrase-to-phrase pitch spread 1.76 semitones
  (old) vs 2.63 at intensity 2 (+49 %), loudness spread 0.76 vs 2.07 dB; intensity 1 was barely different from flat, 3 was no better
  than 2. These are proxies from noisy measurements, **not evidence that it sounds human**; a blind listening page is `scripts/voice_ab.py`.
  Cost: an expressive voiceover takes about 11 s to generate against 2.8 s for standard (eight short requests plus joining).
- **Ceiling of this approach:** the free Edge-TTS endpoint offers no emotion styles or per-word emphasis, so the "emotion" here is
  sentence-level speed, pitch, loudness and pauses. A model that is told an emotion (e.g. an open-source expressive TTS on a GPU) is
  the next experiment: proposed, not run, licences unverified.

### Listening-test result and revert (2026-10-18)
First blind listening test (`scripts/voice_ab.py`, 3 scripts, **one listener**, 1 = robotic / ad-like, 5 = natural):
original delivery **3.3** (3, 3, 4), expressive + classic voice **1.0** (1, 1, 1), expressive + modern voice **1.0** (1, 1, 1)
(`docs/evidence/voice_ratings_rater1_20261018.json`). The sentence-by-sentence delivery sounded **worse** than what existed, so it is
now **experimental and off by default** (`delivery: "standard"`), and the untested pause-keeping change to standard delivery was
reverted. Likely causes (not proven): each sentence is spoken as a separate request, so the intonation restarts at every join, and
the pitch / speed / loudness offsets are applied as steps rather than as natural movement. The test also could not separate the
effect of the modern voices because they were only tried together with the splicing. A second test (`scripts/voice_ab2.py`) changes one thing
at a time as a single request: modern vs classic voice, female voices, and pause handling.
The measurable proxies (between-phrase pitch and loudness spread) went up while the listener's rating went down: **those proxies do not
measure "sounds human"** and should not be used to claim quality.

### Second listening test and what shipped (2026-10-18)
Blind, 3 scripts, one listener, single request per clip (`scripts/voice_ab2.py`, ratings in `docs/evidence/voice_ratings_test2_rater1_20261018.json`):
Andrew with pauses kept **3.33**, Ava (modern female) **3.00**, Andrew original **1.33**, Jenny **1.00**, Andrew multilingual **1.00**.
- Keeping a 0.3 s pause instead of deleting long silences moved the *same voice* from 1.33 to 3.33: adopted for all voices (`stop_silence=0.3`).
- Ava replaces Jenny as the casual female voice (3.0 vs 1.0). Male casual stays Andrew (classic); formal and energetic voices were not tested and are unchanged.
- The listener's observation: the speed/pitch offsets mostly *stretch* words (time-stretching) rather than change the voice's real pitch,
  which sounds artificial. That is a limit of the free endpoint's prosody controls, and the reason expressive delivery stays experimental
  (backend flag only, no longer in the UI).
- Caution on reading the numbers: ratings are relative within a page. The same "original" recipe scored 3.3 beside the expressive versions and
  1.3 beside the pause-kept and Ava versions. One listener, three scripts: treat the ranking as a direction, not a measurement.

## LangGraph pipeline, secrets and limits (added 2026-10-18)
- **LangGraph** (`services/pipeline_graph.py`): nodes `run_<stage>` and `review_<stage>` for script, voice and assembly. A review node calls `interrupt()` with the stage output and
  the allowed actions (approve, revise, goto an earlier stage, stop); the API resumes it with `Command(resume=...)`. Each stage is split into a run node and a review node because LangGraph restarts
  the interrupted node from its beginning on resume, and the expensive work must not repeat. Going back discards the outputs of the stages after the target and keeps them as `previous`, so a revision
  can start from the old text. State is saved after every step by `PostgresSaver` (in-memory fallback, reported in every response). The stages themselves are adapters over the existing
  `generate_script`, `generate_voice` and `assemble` code (`services/graph_runners.py`); the render is queued as before and approval is refused (409) until it has completed.
  Honest scope: this gives one resumable, inspectable run with a history, and satisfies the "LangGraph" wording of Module 8; the older Pipeline page keeps working beside it.
- **Encryption at rest** (`services/secret_box.py`): OAuth access / refresh tokens and the 2FA secret are Fernet-encrypted by a column type; existing rows were encrypted by
  `scripts/encrypt_tokens.py` after a backup. **Rate limits** (`services/rate_limit.py`): per user and bucket in Redis, with an in-process fallback.
- **Share links** (`routers/share.py`, migration 0012): random token shown once, SHA-256 stored, 14-day expiry, read-only, public routes rate-limited per IP.
