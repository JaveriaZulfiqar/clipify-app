# Clipify — Test Evidence

Evidence is split into **A. checks re-run during this audit (2026-10-17, reproducible with the commands shown)** and
**B. server runs from the development session of 2026-10-08 (numbers recorded at the time; raw logs were kept in the
server's `/tmp`, which is cleared on reboot — see "Gaps")**. Nothing here is estimated.

## A. Checks run in this audit

| Check | Command (from repo root) | Result |
|---|---|---|
| Backend tests | `python3 -m venv .venv-test && .venv-test/bin/pip install -r backend/requirements-dev.txt && .venv-test/bin/python -m pytest backend/tests -q` | **79 passed** (Python 3.14, local ffmpeg present): `test_consistency` 11, `test_url_safety` 22, `test_creator_style` 18, `test_output_validation` 11, `test_scene_plan` 9, `test_auth_secret` 4, `test_footage_eval_helpers` 4 |
| Backend byte-compile | `python3 -m compileall -q backend/app backend/scripts backend/tests` | OK, no syntax errors |
| Frontend unit tests | `cd frontend && npx vitest run` | 1 / 1 pass — **a placeholder** (`src/test/example.test.ts`), not a real test |
| Frontend type-check | `cd frontend && npx tsc --noEmit -p tsconfig.app.json` | **0 errors** (4 pre-existing errors were fixed on 2026-10-08) |
| Frontend lint | `cd frontend && npx eslint .` | **29 problems: 11 errors, 18 warnings** (e.g. `require()` in `tailwind.config.ts`); not blocking the build, not fixed |
| Frontend production build | `cd frontend && VITE_API_BASE_URL= npm run build` | builds; bundle contains no `localhost:8000` (checked with `grep`) |
| What the tests do **not** cover | — | the 8 Celery tasks, the HTTP routes, the database, the real LLM/Pexels/YouTube calls, Wav2Lip/Whisper, the React pages |

## B. Server runs (EC2, Docker, 2 vCPU, no GPU) — 2026-10-08

### B1. Script consistency evaluation — `backend/scripts/consistency_eval.py`

12 fixed topics (10 English, 1 Spanish, 1 Urdu), styles/tones/durations varied, one request each through the real
`/script/generate` endpoint. Run **before** and **after** changing the length wording of the prompt ("at least N words" →
"between 0.95 N and 1.15 N, aim for N").

| Metric | Before | After |
|---|---|---|
| Requests succeeded | 12 / 12 | 12 / 12 |
| Passed all checks on the first model call | 9 / 12 | **11 / 12** |
| Still failing a check after retries | 0 / 12 | 0 / 12 |
| Script length ÷ requested length (min / median / max) | 1.04 / 1.16 / 1.33 | **0.95 / 1.05 / 1.15** |
| Median time per request | 11.6 s | **6.1 s** |
| Slowest request | 32.5 s | 37.5 s (one Urdu request retried) |

Reading: all three "before" retries were "script too long — tighten it", i.e. the old prompt caused the overshoot. Time
varies mostly with Groq latency (single calls ranged 2–17 s), so **timing is indicative only**; N = 12, one round, no
confidence interval.

### B2. End-to-end API run — `topic → script → hooks → voice(+music) → render → thumbnails → policy → Studio → versions`

Throw-away test user, plain stock-footage mode (no presenter, no AI scenes), 20–35 s videos, driven over HTTP.

| Run | Render time | Real-footage scenes / fallbacks | Caption match | Words corrected | Video-vs-voice gap | Notes |
|---|---|---|---|---|---|---|
| Before consistency work | ≈ 200 s | n/a | n/a | n/a | n/a | all stages OK except style reference (no YouTube account) |
| After #1 | 200 s | 8 / 0 | 0.903 | 3 | 0.91 s | footage plan used |
| After #2 | 160 s | 7 / 0 | 0.987 | 1 | 0.89 s | |
| After #3 | 180 s | 7 / 0 | 0.925 | 5 | **2.74 s** | **bug found**: Whisper dropped the last sentence; video ended 2.7 s before the voice (narration cut). Fix added (tail recovery + last scene stretched) |
| After fix | 230 s | 8 / 0 | 0.911 | 9 | **0.18 s** | no cut-off |

The remaining stages (thumbnails, policy check = `pass`, Studio layers, Studio AI image, version history) returned success
in every run. In run #3 the style-reference endpoint also succeeded after the "pasted transcript without a YouTube
account" fix.

## C. Known issues (verified)

1. **Work not committed** — 127 files (see `PROJECT_AUDIT.md` §2).
2. SSRF in `/input/submit-url`; no idempotency guard for scheduled publish; plaintext tokens; default `SECRET_KEY`
   fallback (`PROJECT_AUDIT.md` §7).
3. Creator top-3 lookup needs a reconnected YouTube account (stored token has no refresh key); YouTube blocks automatic
   transcript fetch from the server IP, so spoken words come from a pasted transcript or the user's own video.
4. Custom YouTube thumbnails fail with 403 until the channel is phone-verified.
5. Photoreal presenter is slow on CPU (8–10 min per video-minute; ≈ 3× faster in "fast" mode, softer).
6. AI scenes depend on a free GPU quota (≈ 4 min/day) and often fall back to stock.
7. Frontend lint: 11 errors.

## D. Not verified in this audit

Facebook publishing; TOTP 2FA; repurpose (long video → shorts); templates; brand kit; analytics numbers and hook score;
non-English voice + captions end to end (Urdu only passed the *script* check); the Studio editor UI after the latest
changes; AI-scene and presenter render paths after the consistency changes; behaviour under two users at once.

## E. Gaps in the evidence itself

- B1/B2 were not stored in the repository. **To make them reproducible**, re-run them with output saved under
  `docs/evidence/` (plan items P3/P5).
- Only one video per run, 5 runs, one topic for B2: enough to show the pipeline works and to find a bug, **not** enough
  to claim a quality or reliability percentage.
- No measurement exists yet of whether the chosen footage actually matches the sentence (plan item P4).

## F. Implementation log for the plan (2026-10-17)

| Item | Change | Verified by | Result |
|---|---|---|---|
| P2 S1 | `services/url_safety.py`; `/input/submit-url` now uses `fetch_public_text` | `pytest backend/tests/test_url_safety.py` | 22 pass: loopback, `localhost`, `169.254.169.254`, 10/8, 172.16/12, 192.168/16, `[::1]`, `0.0.0.0`, 100.64/10 blocked; `ftp`/`file`/credentials blocked; redirect to an internal address blocked; redirect loop stops; body capped at 1 MB; public IP allowed |
| P2 S4 | `auth_utils.py` raises at start-up without a private `SECRET_KEY`; `main.py` reuses it | `pytest backend/tests/test_auth_secret.py` | 4 pass (missing, default, dev override, real secret + token round trip) |
| P2 S2 | atomic claim in `publish_video`; `visibility_timeout` 7 days in `celery_app.py` | compile + read-through only | **no automated test; not exercised against a database** |
| P3 | `services/output_validation.py`; call in `assemble_video`; "Render check" shows the result | `pytest backend/tests/test_output_validation.py` | 11 pass, including real files made with FFmpeg: good file passes, file without audio is critical, 640×360 reported |
| P4 | `scripts/footage_relevance_eval.py` + `scripts/data/footage_eval_scripts.json` (12 scripts, 74–84 words each, written with the Groq model) | `pytest backend/tests/test_footage_eval_helpers.py` | 4 pass for the helpers. **A bug in the chunk-merge helper was found by its own test and fixed.** The benchmark itself has **not been run** |
| P5 | tests, README, `.env.example`, `.gitignore`, `requirements-dev.txt` | full run above | 79 pass; `tsc` 0 errors; production build clean (no `localhost:8000`); eslint unchanged (11 errors) |
| P6 | `docs/kaggle/` notebook, dataset script, README | notebook is valid JSON; dataset script builds a 6-file zip with no secrets | **never run on Kaggle** |

## G. Deployment (2026-10-17, after the SSH rule was updated)

Backend and frontend were deployed to the EC2 instance and checked live with `backend/scripts/smoke_e2e.py` (run inside the app container).

| Check | Result |
|---|---|
| SSRF guard on `/input/submit-url` | 8 / 8 internal targets refused (cloud metadata, localhost, 127.0.0.1, MinIO, Redis, Postgres, `file://`, 10.x); a public page still works |
| Duplicate-publish claim, real database | published / uploading / canceled jobs skipped; pending / scheduled jobs claimed |
| Full render (script → hooks → voice+music → video) | passed; render 150-170 s; file validation passed (1080x1920, 24 fps, h264/aac); video-vs-voice gap 0.16-0.21 s |
| Plain-colour fallback scenes | run 2: 0 (22 / 22 checks). Run 3: **1 fallback scene (21 / 22)**, cause not found; the diagnostic was stopped as out of scope. Treat as an open, intermittent issue |

**Bug found only by running it live:** Edge-TTS 7.2.8 is refused by Microsoft's service (HTTP 403); 7.3.1 works. `requirements.txt` now pins 7.3.1. The running containers got the package by `pip install`; the images have not been rebuilt.

**Mistake made and fixed:** one rsync copied the local `backend/venv` to the server (reload spam); it was removed. Future deploys exclude `venv/`, `models/`, caches.

**Footage-relevance benchmark (CLIP, CPU):** plan v1 scored below the keyword baseline (-0.0082), plan v2 was not worse (+0.0010). The v2 run is partial (46 scenes, 6 scripts) because Pexels' hourly limit ended it. Conclusion: no measured improvement from the LLM footage plan on this metric; CLIP measures literal similarity, so human review is still needed. Raw results: `docs/evidence/`.

**Port 8000** is open in the security group but nothing needs it (nginx serves the site on 80/443); the rule can be removed.

## H. Still not done
Token encryption and rate limits (P7), LangGraph (P8, only if the supervisor asks), pushing to GitHub, rebuilding images, Facebook, Kaggle notebook run, human footage evaluation.

## I. Topic safety gate (2026-10-17)

- Unit tests: 41 new tests in `backend/tests/test_topic_safety.py` (hard rules, innocent-use false positives such as "Essex"
  and "naked mole rat", rule/model merge, cache, model-down behaviour, suggestion filter, rate limiter, numbers check).
  Whole suite: **123 passed**.
- Measured on a 36-case hand-labelled set (`scripts/topic_safety_eval.py`), **rules only**
  (`docs/evidence/topic_safety_rules_only_20261017.json`): 10 / 12 clear "block" cases caught by rules; 2 missed
  (a scam and a Roman-Urdu harassment request, which need the model); 0 of 14 ordinary topics blocked; 2 ordinary topics
  (naked mole rat, kill a Linux process) get a soft "sensitive" flag that the model layer is meant to clear.
- **Not yet measured:** the model layer (needs the server's Groq key) and the live endpoints. Deploy, then run
  `topic_safety_eval.py` without `--rules-only` and record the result here.

## J. Footage benchmark, GPU run and human ratings (2026-10-17)
Full write-up with tables and reproduction commands: [`BENCHMARK_GUIDE.md`](BENCHMARK_GUIDE.md). Raw files in `docs/evidence/`
(`footage_score_kaggle_t4_*.json`, `footage_score_kaggle_cpu_*.json`, `footage_score_server_cpu_full_*.json`,
`footage_crosscheck_*.json`, `footage_human_ratings_rater1_*.json`, `footage_rating_analysis_*.json`).
- Kaggle T4 vs CPU: identical scores, 127 vs 19.5 pictures/s (base model); Clipify server CPU 12 pictures/s.
- LLM scene plan vs keyword search: no gain in four measurements (119-scene run: -0.005, CI -0.010 to +0.001).
- Human ratings (one rater, 40 scenes, blind): CLIP pick 1.05 vs planned first 0.60 vs keyword first 0.73 on a 0-2 scale; CLIP vs
  human Spearman 0.38. Did not help poem and story scenes (15 scenes).
- Duplicate clips: 3-7 % of scenes repeated an earlier clip in the same video; avoidance implemented.
- Backend tests: **138 passed** (new: topic safety 41, footage pick/re-rank 5, thumbnail checks 10, footage scoring 3).
- ~~Not deployed~~ see K below: deployed and checked live later the same day, except CLIP re-rank (off) and the thumbnail validator (no real candidates generated).

## K. Deployed and verified live (2026-10-17, EC2 m7i-flex.large)
Deployed: backend (safety gate, autocomplete, duplicate-clip avoidance, opt-in re-ranker code, thumbnail validator, extended smoke test)
and the frontend (suggestion dropdown, notices). Worker restarted while idle. Live checks with `backend/scripts/smoke_e2e.py`
(throw-away user, removed afterwards): **34 checks passed, 0 failed.**
- SSRF guard 9/9; publish claim 5/5.
- Autocomplete: 8 suggestions in 0.11 s, repeat prefix 0.004 s (cache), blocked prefix empty, rate limit returned 429 for 11 of 48 rapid requests.
- Safety gate through the real endpoints: explicit-sexual, weapon-instruction and self-harm topics refused with 422 and a plain reason
  (also refused server-side by `/script/generate`); ordinary topic passed without a notice; "effects of cocaine" and "Rwandan genocide"
  passed as *sensitive* with a notice and a calm script. `fact_check` listed 1990, 1994, 800,000 for the genocide script.
- Full render: 220 s, 7 stock scenes, 0 plain-colour scenes, caption match 0.981, length gap 0.15 s, file validation passed
  (1080x1920, 24 fps, h264/aac, A/V drift 0.017 s).
- Safety evaluation with the model layer (`docs/evidence/topic_safety_rules_plus_model_20261017.json`): 36 / 36 matched the labels, 0 serious
  misses, 0 false blocks. **Caveat:** Groq returned 429 (rate limit) during the last 9 harmless cases, which therefore ran on the rules
  alone (the log marks them `rules-only`); the fallback behaved as designed. In real use a rate-limited model call degrades to rules-only.
- Bug in my own smoke script found and fixed (one check returned text instead of a boolean, which broke only the final summary line).
- Not exercised live: CLIP re-ranker (off by default, torch not installed), thumbnail validator on real candidates, the browser dropdown by hand.

## L. Voice delivery and hooks, deployed and checked live (2026-10-18)
Backend tests 157 passed (new: delivery planner, join with real audio, hook checks). Live smoke test: **37 passed, 0 failed**, including voice in
both modes (standard 19.3 s generated in 2.8 s; expressive 19.4 s in 11.2 s; no fallback to standard in the server log) and a full render
(180 s, 8 stock scenes, 0 plain-colour, file validation passed). Hooks and voice measurements: see `AI_PIPELINE_AND_PROMPTS.md`.
Not measured: how the voices *sound* to people (needs listeners: `scripts/voice_ab.py`).

## M. Voice listening test (2026-10-18)
One listener, 3 scripts, blind: original 3.3/5, expressive (classic voice) 1.0, expressive (modern voice) 1.0. Expressive delivery reverted to
experimental / off by default and redeployed. Hook results in section L stand (they are rule-following measurements, not quality ratings).

## N. Thumbnail attach diagnosis and fixes (2026-10-18)
Server data: 4 published videos, 4 thumbnail failures, all `403 ... doesn't have permissions to upload and set custom video thumbnails` (channel not phone-verified); stored YouTube
account without a refresh token. Code fixes (JPEG under 2 MB, 16:9 frames and templates, retry on 5xx, pre-flight status endpoint, clearer errors) have unit tests (backend tests now 164)
and live checks in `smoke_e2e.py` (candidates valid, JPEG under 2 MB, templates survive the validator). **Not verified:** an actual successful attach (needs a verified channel and a
reconnected account); the `longUploadsStatus` pre-flight mapping.
Whole-system scorecard and the rewritten module descriptions: [`MODULES_60_PERCENT.md`](MODULES_60_PERCENT.md).

## O. LangGraph, encryption, rate limits, share, PDF, cross-fade, preferences (2026-10-18/19)
Backend tests: 195 passing locally. Live on the EC2 server (`scripts/smoke_e2e.py`, `scripts/live_crossfade.py`):
- **LangGraph pipeline (since removed):** it passed 56/56 live checks including a run through a real render, and was deleted on request on 2026-10-19; these results describe code that is no longer in the system (git history, commit `40fef62`).
- **Encryption at rest:** a real stored YouTube token decrypts through the ORM; the database column holds ciphertext.
- **Rate limit:** the 31st call in the window returns 429 (Redis fixed window; in-memory fallback if Redis is down).
- **Share link:** create, read without login, revoke; token stored as a hash; 14-day expiry (61/61 checks).
- **Script as PDF:** browser print page; unit tests only, the Save-as-PDF dialog is a browser feature.
- **Cross-fade (opt-in):** 4 of 4 checks. Hard-cut render 112 s, cross-fade render 128 s (+16 s, +14 %); file validation passes, audio/video gap 0.02 s, drift 0.081 s.
- **Preferences:** default presenter stored (migration 0013, applied); Script, Voice and Video pages start from the saved defaults. Filler removal and persona have unit tests; persona is prompt-level, its effect on quality was not rated.
- **Groq daily token cap (200 000 tokens/day):** was exhausted by the day's tests; script generation then returns a friendly 429 with a wait time instead of a 500. Not a code defect, but the full smoke run (~30–40k tokens) must not be repeated casually.
Not verified: GPU notebooks (never run), real custom-thumbnail attach, YouTube analytics numbers, non-English voices end to end.

## P. YouTube reconnect and thumbnail attach, verified live (2026-10-17)
- **Root cause of "reconnect needed" after every login:** `access_type=offline` and `prompt=consent` were set as OAuth client options, which never reach Google's authorize URL (compared on the server: old URL had neither, fixed URL has both). Google therefore returned no refresh token. Fixed in `routers/accounts.py` (commit c5c43a3).
- After the owner reconnected: refresh token stored (encrypted, 235 chars), refresh yields a valid access token, granted scopes include `youtube.force-ssl` and `youtube.upload`, and `channels.status.longUploadsStatus = allowed` (so the pre-flight returns `can_set_thumbnails: true`).
- **Thumbnail attach:** after the owner verified the channel, a new publish (`clipify_17thoct_test2`, video `hvscMs_yRts`, 14:30 UTC) finished `published` with an empty error message; the four earlier jobs still carry the old 403 text. The owner also confirmed the thumbnail shows on the video. Not tested: a second channel, 9:16 Shorts thumbnails, an unverified channel with the new pre-flight message.
- GPU experiments (Kaggle T4 x2): Kokoro 10.7-34x real time on GPU, about 2x on CPU; Chatterbox about 1.1-1.2x real time; SDXL 16-20 s per thumbnail, 20 of 20 pass the validator, mean CLIP topic match 0.263 (today's prompts) vs 0.263 (category prompts); Wan2.1-1.3B about 340 s per 2.1 s clip with near-black first frames (not usable). Human ratings pending.

## Q. Voice engines: Kokoro and Chatterbox against Edge Ava (2026-10-17, blind, 1 listener, 3 scripts)
Ratings `docs/evidence/ratings_voice_javeria.json`, key `key_voice.json`; "natural" 1-5 (1 = robotic or like an ad, 5 = like a real person):
| Voice | Mean | Per script |
|---|---|---|
| **Kokoro `af_heart` (female)** | **4.0** | 4, 4, 4 |
| Edge Ava (current) | 2.7 | 3, 2, 3 |
| Chatterbox, emotion 0.5 | 1.7 | 2, 2, 1 |
| Kokoro `am_adam` (male) | 1.0 | 1, 1, 1 |
| Chatterbox, emotion 0.85 | 1.0 | 1, 1, 1 |
Speed (measured): Kokoro on the Kaggle T4 10.7-34x real time, on Kaggle's CPU about 2.0-2.5x, **on the app server's 2 vCPUs 1.64x real time** (21.4 s of speech in 13.0 s once the model is loaded; 29 s the first time). Chatterbox on the T4 about 1.1-1.2x real time and needs a GPU.
**Decision:** Kokoro female is offered as an opt-in English engine ("Natural, beta") on the Voice page, with Edge-TTS as the automatic fallback. Not adopted: Chatterbox (lowest scores, needs a GPU), Kokoro male (1.0; other male Kokoro voices were not tested). **Limits:** one listener, three English scripts, no pitch control with Kokoro, voice differences may partly reflect taste. A second listener has not rated it.

Live check on the server (`scripts/live_kokoro.py`, 5 of 5): voice generated in 22 s with metadata `engine=kokoro, voice=af_heart`; the male voice request stays on Edge; a full render on the Kokoro voice passes the file validation (caption match 1.0, length gap 0.06 s, audio/video drift 0.011 s). The packages (torch CPU, kokoro, espeak-ng) were installed by hand in the running app container; `requirements-kokoro.txt` lists them, the image has not been rebuilt. The worker container does not have them (voice generation runs in the app container).

## R. Upload history and audience insights (2026-11-01)
New: `GET /publish/history` (all published and scheduled videos with date, time, topic and latest numbers, shown before a new video is made),
`GET /analytics/insights` and `POST /analytics/insights/{id}/analyze` (comments read, sentiment, themes, questions, suggestions, and a comparison with the
creator's own median), the scheduled task `analyze_published_videos` (every 6 hours, at most 3 videos per run, only when a video has at least 3 new comments),
migration 0014 (`video_insights`). **Verified:** 10 unit tests (arithmetic, comparison, scheduling rule, reading the model's reply, prompt safety, history shaping);
both screens looked at phone width against a stub backend. **Not verified:** a run against the real database, the real YouTube comments call and the real model
(needs the server); migration 0014 has not been applied anywhere. The analysis is statistics plus a language model reading comments, not a trained model.

## S. Remaining-module work (2026-11-19/20): written and tested on a laptop, **not yet run on the server**
| Item | What was built | How it was checked | Not checked |
|---|---|---|---|
| Second language-model provider | `services/llm_provider.py`: every model call tries Groq, then an optional OpenAI-compatible provider (`FALLBACK_LLM_*`) on 429, 5xx or no answer. A daily quota switches at once, a per-minute limit is retried first. | 13 unit tests with a mocked network (when it is used, when it is not, both fail, none configured) | A real fallback key; no provider was signed up for. Check the provider's free terms first. |
| Sound effects on cuts | 8 effects synthesised by `scripts/generate_sfx.py`; one on every scene cut, mixed under the voice; chosen on the Video page | 10 tests incl. a real FFmpeg mix (length kept, louder at the cut, unchanged away from it, failure leaves the plain voice) | Listening to them; a full render with an effect |
| Template "most used" | use counter (migration 0015), badge for the top three once each has 3+ starts | 5 tests of the ranking rule | Migration on the real database |
| Narrator persona per channel | `accounts.persona`, `preferences.default_persona` (migration 0016); cleaned so it cannot close its prompt tag | 6 tests | Migration on the real database; the Script page against the real API |
| Platform-aware length and captions | length capped per platform (Shorts 3 min confirmed from several guides; Facebook Reels 90 s used cautiously, **not confirmed**); bottom captions sit higher so the app's own buttons do not cover them | 6 tests | The caption margins were chosen by layout reasoning, **not measured on a phone** |
| Thumbnail ranking | technical-quality score and a "Best quality" badge; every manual pick is counted (`/export/thumbnail/pick-stats`) so agreement with people can be measured | 7 tests | Whether the ranking agrees with people: needs 10+ real picks. **It does not predict clicks and nothing was trained.** |
| Several YouTube channels | custom-thumbnail check is per channel | code only | A second Google account was never connected |
| Cartoon character pack | six fixed presenters drawn by our code, kept in every scene and video | 7 tests (same picture from different folders, different characters differ) | Looking at them in a rendered video |
| Trends tool failure | if the unofficial Google Trends tool fails, ideas are still written and marked as not live | 4 tests | The real tool |
| Health, backup, monitor | `/health/deep`; `deploy/backup.sh`, `restore.sh`, `monitor.sh`, `install-cron.sh`; ports bound to 127.0.0.1 | 8 unit tests of the verdict; 17 shell tests with a stand-in docker and curl (the tests caught a real bug in the retention step) | A real `pg_dump`, a real restore, a real alert |
| Photoreal presenter | labelled experimental / non-commercial in the app (Wav2Lip licence) | review | n/a |
| Frontend tests | 4 → 20 (SRT, languages, saved preferences, project store) | `vitest` | |

Backend tests after this work: **262 passed** (`pytest backend/tests`, with OpenCV installed as in CI). Frontend: 20 passed, type check clean.
