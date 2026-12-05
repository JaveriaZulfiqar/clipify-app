# How Clipify works

Clipify turns an idea, a link or a long video into a short vertical video (YouTube Shorts / Facebook Reels) with a script, a
voiceover, footage, captions and a thumbnail, and publishes it. This page explains every part, how the parts talk to each other,
and which AI models do what. Everything here was checked against the code and the live server on 5 December 2026.

---

## 1. The system at a glance

```
 Browser (React app)  ──HTTPS──►  nginx  ──►  FastAPI "app" container  ──►  PostgreSQL   (projects, versions, accounts, metrics)
   65.2.157.71.nip.io               │                │                    ──►  MinIO / S3   (audio, video, thumbnails, pictures)
                                    │                │                    ──►  Redis        (job queue, rate limits, live progress)
                                    │                ▼
                                    │          Celery "worker" container  (long jobs: video renders, publishing, metric polling)
                                    │                │
                                    └── WebSocket ◄──┘  live progress of a render (Redis pub/sub → /ws/pipeline/...)

 Outside services: Groq (language model) · Google Gemini (backup language model) · Pexels (stock video and photos)
                   Hugging Face Spaces (FLUX images, LTX/Wan video clips) · Edge-TTS (voices) · YouTube & Facebook APIs
```

| Piece | What it is | Where |
|---|---|---|
| Frontend | React 18 + TypeScript + Vite + Tailwind, installable as a phone app (PWA) | `frontend/` |
| API | FastAPI (Python), one router per module | `backend/app/routers/` |
| Business logic | One service file per job (script, voice, footage, thumbnail…) | `backend/app/services/` |
| Background jobs | Celery worker + Celery beat (hourly metric polling) | `backend/app/tasks.py`, `celery_app.py` |
| Database | PostgreSQL 15, schema managed by Alembic migrations | `backend/alembic/` |
| File storage | MinIO (S3-compatible) on the server | `services/storage.py` |
| Queue / cache | Redis 7 | |
| Hosting | One AWS EC2 instance (ap-south-1) running everything in Docker Compose, nginx in front with HTTPS | `docker-compose.yml`, `deploy/` |

**Security basics:** login with Google (JWT afterwards), optional 2-factor, OAuth tokens encrypted at rest (Fernet,
`secret_box.py`), per-user rate limits on everything that costs quota (`rate_limit.py`), a guard against fetching internal
addresses from user links (`url_safety.py`), and only ports 80/443 open to the internet (database, Redis, MinIO and the API port
are closed; `deploy/verify_live.sh` checks this).

**Versions:** every script, voice, video and thumbnail is saved as a numbered *version* (an `Artifact` row pointing at a file in
storage), so nothing is overwritten and any version can be watched, downloaded or reused.

---

## 2. The journey of one video (the six steps)

### Step 1: Idea (Input page, `routers/input.py`)
* Type a topic, paste a link, or start from a trending idea.
* **Links:** the page's article text is extracted without menus and ads (`article_extract.py`) and turned into a brief; internal
  addresses are refused (`url_safety.py`).
* **Ideas as you type:** YouTube's own search suggestions, which are instant and need no AI (`topic_suggest.py`).
* **Trending ideas:** YouTube search suggestions plus Google Trends for the chosen country (`trends.py`, `regions.py`).
* **Safety gate:** a topic that YouTube's community guidelines would not allow is stopped before any work is done
  (`topic_safety.py`: a language-model check plus word lists).

### Step 2: Script (`routers/script.py`)
* The language model writes the script in one of 6 styles, with tone and length chosen by the user.
* **Your past results:** the user's own best-performing past videos are given to the model as examples, retrieved with plain SQL
  (`feedback.py`).
* **Style references:** a creator's channel can be used as a style reference (`creator_style.py`).
* **Persona:** a narrator persona can be set (`persona.py`).
* **Hooks:** the opening line is generated in several variations, then checked by plain code for "ad-like" habits (`hooks.py`).
* **Checks before it is accepted:** length, language and structure are checked by code (`consistency.py`), and a failed check
  triggers one targeted retry.

### Step 3: Voice (`routers/voice.py`)
* **Edge-TTS** (Microsoft's neural voices, free) is the default.
* **Kokoro-82M**, an open model, is an option for English female voices and runs on the server's CPU (`tts_kokoro.py`).
* **Natural delivery:** sentences get their own speed and pitch, and pauses go at punctuation, so the voice rises, falls and
  breathes like a person (`delivery.py`).
* **Background music** and **sound effects** on scene cuts are optional (`sfx.py`). The effects are synthesised by our own
  script, not recordings.

### Step 4: Video (`routers/video.py`, worker task in `tasks.py`)
1. **Word timing.** The voiceover is transcribed with **faster-whisper** to get the time of every word (`transcription.py`).
2. **Scene cuts.** Cuts land between words, never mid-word, with pacing rules per script style (`video_editing.py`).
3. **Scene plan.** One language-model call reads the whole script and plans what each scene should show, with a search phrase per
   scene (`scene_plan.py`). Real people's names are taken out of stock searches, because stock footage cannot show a real person.
4. **Footage for each scene** comes from one of:
   * **Pexels** stock video (`stock_footage.py`), the default;
   * a real photo of a named, well-known person from Wikimedia Commons, used in at most 3 scenes, never the first, never two
     in a row (`named_images.py`, `video_assembly.photo_slots`);
   * optionally, short AI-generated clips (**LTX-Video** or **Wan 2.2** on free Hugging Face Spaces, `ai_video.py`);
   * optionally, a talking presenter (**Wav2Lip** lip-sync on our own CPU, `lipsync.py`, `presenter.py`).
5. **Rendering.** FFmpeg builds the scenes, and the final video is made in **one** encode: colour, zoom, captions, transitions,
   music and effects together (`scene_render.py`, `encode.py`, `visual_effects.py`, `transitions.py`). Captions can be in another
   language than the voice (`translation.py`).
6. **Checks on the result.** A blank, frozen or smeared AI clip is rejected (`clip_checks.py`). The finished file is checked with
   ffprobe for sound, size and length (`output_validation.py`).
7. **Live progress.** Progress streams to the browser over a WebSocket (`ws_events.py`, `routers/ws.py`).

### Step 5: Export and thumbnail (`routers/export.py`, `routers/studio.py`)
* Other aspect ratios, captions-only edits, and downloads of the script (PDF), audio and video.
* Thumbnails: see section 3.
* Read-only share links for reviewers (`routers/share.py`).

### Step 6: Publish (`routers/publish.py`, `tasks.publish_video`)
* **Platform rule check first** (`compliance.py`, `platform_rules.py`): length caps, title and description rules, and the
  synthetic-media disclosure.
* **YouTube:** uploaded with the official Google client (resumable upload). The chosen thumbnail is attached when the channel is
  phone-verified (YouTube's rule).
* **Facebook:** Reels go through the Graph API `video_reels` endpoint. Facebook offers apps no custom-cover call for Reels, so the
  thumbnail applies to YouTube only.
* **Scheduling:** publishing now or at a scheduled time.
* **Prediction:** a small model estimates, before publishing, whether the video will beat the channel's usual numbers
  (`performance_model.py`).

### After publishing: analytics (`routers/analytics.py`)
* **Hourly polling.** Celery beat pulls views, likes and comments every hour, and the history is kept for the trend lines
  (`video_history.py`).
* **Audience insights** (`insights.py`) combine:
  * engagement compared with the creator's own history (plain arithmetic);
  * what commenters say (a language-model summary).
* **Prediction vs. actual:** the earlier prediction is compared with what the video really earned (`prediction_check.py`).

---

## 3. Thumbnails in detail (rebuilt 5 December 2026)

There are two places to make a thumbnail.

**Export page** (needs the project's video):
* **Generate Thumbnail** gives you:
  * the best frames of your video, picked by image measurements (`thumbnail_frames.py`);
  * 3 designed layouts built from those frames;
  * one AI picture.
* **Pick a style** (topic scene, reaction, duo, banner, big number, real photo cut-out) gives 2 pictures in that layout
  (`thumbnail_styles.py`).
* **Ranking.** Candidates are ranked by technical quality (sharp, readable at phone size; `thumbnail_rank.py`) and by how well the
  picture matches the topic (CLIP, `thumbnail_relevance.py`). The page says plainly that this is not a click prediction.
* **Saving.** Tapping a candidate saves it immediately; the page shows "Thumbnail saved for this project".

**Thumbnail Studio** (no video needed): a Canva-style layered editor (Konva in the browser).
* **Start from:**
  * a topic (real photos laid out as editable layers);
  * an uploaded picture split into person and background;
  * frames of an uploaded video;
  * an AI image;
  * a blank canvas.
* **Editing:**
  * drag to move, corners to resize, the round handle to rotate, Delete to remove;
  * text, shapes, uploaded pictures, AI pictures and cut-out objects as layers;
  * picture adjustments; undo and redo.
* **Magic eraser:** brush over anything in a photo and let go; it disappears and the gap is filled in (LaMa).
* **Move an object:** click something in a photo, and it is cut out (MobileSAM) onto its own layer with the gap behind it filled
  (LaMa); then drag it anywhere. Double-clicking a photo opens this too.
* **Thumbnail coach:** checks readability at phone-feed size, word count and topic match (`thumbnail_coach.py`).
* **Use as my thumbnail** saves the design as the project's thumbnail.

**How a typed prompt becomes a picture** (`image_prompt.py`). This was fixed after "simple jerrycan" produced a tank, then a cartoon.
1. **The typed words go first, unchanged**, inside a request for a real photo at true real-world size with the whole object in view.
   If the person asks for a look ("cartoon", "3D", "watercolor"…), their wording is kept instead.
2. **Literal rewrite.** The language model rewrites the request in plain words, keeping every detail, and says what any model
   number or special term *is*: "m1919 browning machine gun during world war 1" becomes "Browning M1919, an American belt-fed
   machine gun on a low tripod, during World War I". It also names the one thing that must be visible ("machine gun"). A rewrite
   that loses the person's own words is thrown away. Asked for shapes and sizes the model guessed, so it is not asked for them.
3. **Image model:** FLUX.1-schnell on its free Hugging Face Space. When the account's daily allowance is used up, the same request
   is tried anonymously, then on Pollinations.
4. **Picture check.** CLIP compares the picture with the requested thing and with what image models draw instead (a tank, a car, a
   person, a battlefield, a cartoon…). If it is not the requested thing, the picture is drawn once more with a stricter prompt and the
   better one is kept; if both miss, the page says the picture may not show it. Tested on the server: the tank drawn for "machine
   gun" scored 1.5% (recognised as a tank) and was rejected; the redrawn machine gun scored 99.9%.
5. **Stock fallback.** If every AI service is down, a Pexels photo is used **only if its own description names what was asked
   for**. Otherwise the person gets a clear message instead of a wrong picture. On the live server, 2 of 14 Pexels results for
   "jerrycan" passed this check; the unrelated containers and street photos were rejected.
6. **Thumbnail step.** On the Export page, the planner may not swap the request for something else (`keep_request`).

**Which thumbnail goes out** (`artifacts.chosen_thumbnail`): the last one the person picked or saved, from any run of the
project. Publishing, the retry button, the Export page and the Publish page all use this one rule. The Publish page shows it
before you publish.

---

## 4. AI models used

| Model | Kind | Used for | Runs where |
|---|---|---|---|
| **gpt-oss-120b** (OpenAI open-weight) via **Groq** | Language model | Scripts, hooks, scene plans, thumbnail plans, safety gate, insights, translation, ideas | Groq cloud (free tier) |
| **Gemini 3.5 Flash-Lite** | Language model | Automatic backup when Groq's daily quota is used up (`llm_provider.py`) | Google cloud |
| **whisper-large-v3-turbo** via Groq | Speech-to-text | Transcribing uploaded long videos for repurposing | Groq cloud |
| **faster-whisper "base"** | Speech-to-text | Word timings of the voiceover for captions and cuts | Our server CPU |
| **Edge-TTS** neural voices | Text-to-speech | Default voiceover | Microsoft (free) |
| **Kokoro-82M** | Text-to-speech | Optional English female voice | Our server CPU |
| **FLUX.1-schnell** | Text-to-image | AI pictures for thumbnails and Studio | Hugging Face Space (free GPU allowance) |
| **LTX-Video distilled / Wan 2.2** | Image-to-video | Optional AI scene clips | Hugging Face Spaces |
| **Wav2Lip (GAN, ONNX)** | Lip-sync | Optional talking presenter | Our server CPU |
| **U²-Net human segmentation** | Segmentation | Cutting people out of photos | Our server CPU |
| **MobileSAM** | Click-to-segment | Selecting an object with a click (Magic tools) | Our server CPU |
| **LaMa (big-lama)** | Inpainting | Filling the gap after erasing or moving something | Our server CPU |
| **CLIP ViT-B/32** | Image-text matching | Scoring how well a thumbnail matches the topic | Our server CPU |
| **OpenCV face detector** | Face detection | Framing faces in thumbnails, choosing single-person photos | Our server CPU |
| **Our performance model** (gradient-boosted trees, ridge as baseline) | Tabular regression | Pre-publish estimate vs. the channel's usual numbers | Our server CPU; trained offline (`docs/kaggle`) |

**What we built ourselves (not a model):**
* **The pipeline:** the order of the steps, the versioning, and the checks between steps.
* **Rule-based checks:** all the plain-code quality checks (scripts, clips, final file, thumbnails, platform rules).
* **Prompt handling:** the prompt rules and request guards described above.
* **Rendering:** the single-encode FFmpeg render.
* **The Studio editor.**
* **The prediction model:** its training and evaluation.

Nothing runs on a paid AI API. Every model is either free-tier hosted or open and run on our own CPU.

---

## 5. Limits to know before a demo

* **Free image quota:** the free FLUX GPU allowance is small (a handful of pictures a day per account, plus a small anonymous
  allowance). When both are used up and no Pollinations key is set, typed prompts fall back to matching stock photos or say
  plainly that none was found. A free Pollinations key (`POLLINATIONS_API_KEY`) or Hugging Face PRO removes this limit.
* **Free language-model quota:** Groq's free tier has a daily token limit; Gemini takes over automatically when it runs out.
* **YouTube custom thumbnails** need a phone-verified channel.
* **Render time:** about 1 to 3 minutes per video on the 2-CPU server; AI video clips add more.
* **Running cost:** the server costs money while it is running. Stop the EC2 instance when it is not needed.
