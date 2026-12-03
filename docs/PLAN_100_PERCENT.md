# Clipify: plan to 100 %

Written 2 Dec 2026, at the end of the day. The AWS server is **stopped** (nothing is being billed except the 40 GB disk and the Elastic IP).
Everything below is ordered so tomorrow can start with step 1 without any decisions to make first.

Who does what: **YOU** = needs your hands (your accounts, consoles, ears, decisions). **ME** = I write, test and deploy it.

---

## Progress, 2 Dec (afternoon): what is now built and measured

| Item | State | Evidence |
|---|---|---|
| Render speed | **111 s** for the 66 s video step (was 253 s on the same project this morning, 348 s originally); picture 64.92 s = sound 64.90 s. Scenes are colour-graded and zoomed inside their own parallel encode, `graded.mp4` is a copy, only the caption encode is full size (33 s), clips are cached, scenes render in parallel | `profile6` run, `render_profile.py` |
| What is left in the time | CPU: 101 s of scene encoding (sharpening costs about 1.5 s per 5 s scene, zoom 0.3 s) on 2 vCPU. The 8-vCPU estimate (about 40 s) is still **not measured** | `bench_filters.py` |
| Voice (separate step) | about 42 s for 66 s of speech with Kokoro; not changed today. Whisper timing from the voice engine was **not** done: the voice file is mixed and joined after synthesis, so engine timings would not match it | code reading |
| Thumbnails | checked brief (headline max 4 words), best-frame choice (24 sampled frames scored), layouts use the best frames, **topic score with CLIP** measured on text-free pictures (CLIP reads burned-in words, found and fixed), larger headline clear of the edge, shown as "On topic N" in the picker | ran on a real video on the server: skeleton-costume frame 100, rain-only frames 7 and 24 against a description naming a child |
| Analytics model | **trained and deployed** on YouNiverse (CC BY 4.0, 231,249 videos, 2,328 channels): boosted trees, held-out-channel rank correlation 0.158, percentile output, the evaluation text is shown in the app. Modest on purpose: it sees only title, length and posting time. Details and the negative first run: `docs/ANALYTICS_MODEL_RESULT.md` | `test_performance_model.py`, `performance_model.json` |
| YouTube stats | now from the Data API (minutes, not 1-2 days); poll failures are logged; analysis says "nothing to analyse yet" instead of a failure | server run: 2 videos polled, 0 failed |
| Captions | bottom margin 320 px (YouTube) / 340 px (Facebook), was 210 / 260: they touched the player bar | needs a new render to see |

### Also done on 2 Dec (evening)
- Every publish now saves the video's inputs (length, posting hour, title size, the chosen thumbnail's scores, the opening line) in `publish_jobs.features`, so the model can later learn from this app's own uploads. A scored hook strength is **not** stored (it is computed only on request).
- **Full flow on the live server: 58 of 58 checks pass** (`backend/scripts/smoke_e2e.py`: safety gates, voice, 30 s render in about 62 s with picture and sound 0.02 s apart, six valid thumbnail candidates, scheduled publish snapshot then cancel, share link, encryption, rate limit). Nothing was uploaded to YouTube.
- Not built, on purpose: per-channel personalisation (needs about 20 of one creator's own videos with numbers; fitting it on fewer is noise), a faster voice engine, a 720p fast mode. What is waiting on you is in `docs/YOUR_STEPS.md`.

### What still needs YOU
The numbered, one-at-a-time version is `docs/YOUR_STEPS.md`.
1. ~~Training data for the analytics model~~ done: YouNiverse dataset chosen and used (credit shown). Your own videos' numbers can be added once there are 200+ (`scripts/export_own_videos.py`).
2. **Rate 30 thumbnails blind** (1 hour) to test whether the new ranking agrees with people. Until then "On topic" is a measurement of match, not proof the ranking is better.
3. **Server size decision** for the 2-minute target including voice (see 2.2). On the current 2 vCPU box the video step alone is 111 s and the voice about 42 s more.
4. OAuth consent screen to "In production", Facebook developer app, a real-phone check, push to GitHub when you want it.

---

## 0. Where things stand

| Area | State | Evidence |
|---|---|---|
| Deploy (AWS, nginx, HTTPS, Docker) | working, stopped for now | https://65.2.157.71.nip.io when running |
| Render speed | 348 s → about 112 s on a 66 s video (2 vCPU) | `backend/scripts/render_profile.py`, runs `profile4` |
| "Picture ends before the voice" bug | **fixed and verified**: picture 64.92 s, sound 64.90 s | last profile run, today |
| Slow run today (253 s) | not a regression: Pexels downloads took 150 s instead of 16 s (network); the zoom costs about 10 s more | profile log |
| Trends in the topic box | fixed (YouTube suggestions work from the server; Google Trends is blocked from cloud IPs and skipped) | `services/trends.py`, tests |
| YouTube `invalid_grant` | handled in code (clear "Reconnect" message, no retry loop). **Cause is not fixed until you reconnect**, see step 1 | `token_refresh.py` |
| Phone layout | redone and **deployed**: bottom action bar + tab bar, "Step N of 6", visible sliders. Not yet seen on a real phone | previewed at 375 px |
| GitHub | 20+ commits **not pushed** (you said not yet) | `git log origin/main..` |

Google OAuth consent screen: set to In production on 3 Dec (project CLIPIFY Auth, <GCP_PROJECT_NUMBER>; the YouTube account must be reconnected once to get a long-lived token). Not verified yet (do not claim these in the viva until checked): a second YouTube account, Facebook publishing,
analytics numbers against YouTube Studio, the phone layout on a real phone.

---

## 1. Tomorrow morning: first 30 minutes

1. **YOU**: check your Mac clock is right (System Settings → Date & Time → set automatically). A clock off by more than 5 minutes breaks every AWS call.
2. **YOU** (or I do it if you tell me): start the server
   ```bash
   aws ec2 start-instances --instance-ids <EC2_INSTANCE_ID> --region ap-south-1
   ```
   The Elastic IP stays 65.2.157.71. Wait about 1 minute, then check https://65.2.157.71.nip.io.
3. **YOU**: if SSH or the site does not answer, your home IP changed. Tell me the new one from https://checkip.amazonaws.com and I give you the one command to allow it (that firewall change is yours to approve).
4. **ME**: deploy the new phone layout: `SSH_KEY=~/.ssh/clipify/<DEPLOY_KEY_NAME>.pem deploy/ship.sh`. Then open the site on your phone and tell me what is still bad.
5. **YOU**: fix YouTube publishing for good (10 minutes, in a browser):
   1. Google Cloud Console → APIs & Services → OAuth consent screen. If "Publishing status" says **Testing**, click **Publish app** → **In production**.
      In Testing mode Google expires refresh tokens after 7 days; that is the most likely cause of `invalid_grant`.
   2. In Clipify → Accounts → disconnect YouTube, connect it again, approve all permissions.
   3. Publish a test video as **Private**. Tell me the result.
   If production mode asks for verification of sensitive scopes, say so; the Privacy and Terms pages are already live at `/privacy` and `/terms` for that form.
6. **YOU**: decide the server size for the demo (see 2.2). My recommendation: keep the small server for development and switch to the big one only for the demo and for timing runs.

---

## 2. Video generation in 2 minutes or less

### 2.1 Where the time goes today (66 s video, 13 scenes, 2 vCPU)

| Step | Seconds | Notes |
|---|---|---|
| Voice (Kokoro, CPU) | about 42 | measured earlier, not in the profile script |
| Speech timing (Whisper) | 7.7 | could be skipped (see B3) |
| Footage planning (LLM) | 3.8 | |
| Footage download + scenes | 40 (fast network) to 170 (slow Pexels day) | network is the unstable part |
| Colour grade + captions | 61 to 70 | x264 on 2 CPUs: this is pure CPU |
| **Total** | **about 155 s with voice** | 2 min needs about 25 % less, or 4x more CPU |

x264 encoding scales almost linearly with cores. That is the cheapest and surest lever.

### 2.2 Three levers, in the order I would pull them

**A. More CPU (measured by me, decided by you).** Move from 2 vCPU to 8 vCPU (for example a `c7i.2xlarge`: 8 vCPU, 16 GiB).
Expected, not measured: grade+captions 61 s → about 20 s, scenes 40 s → about 15 s, voice 42 s → about 15 s, so about 70 s total.
Cost: charged per hour only while running; **look up the ap-south-1 hourly price in the AWS pricing page before choosing** (I do not want to give you a number from memory).
Run it only for demos and benchmarks, stop it afterwards (the disk and IP keep everything).
- ME: add `--bench` mode to `render_profile.py` so the same project is timed on both sizes.
- YOU: stop the instance, change instance type in the console (Actions → Instance settings → Change instance type), start it. Takes 5 minutes. The EBS disk and data stay.

**B. Software, free (me, about one day).**
1. Render the 13 scenes in parallel processes instead of one after another (each scene is independent).
2. Start the footage downloads as soon as the script is planned, while the voice is still being generated (the downloads do not need the audio).
3. Take word timings from Kokoro itself instead of running Whisper on the finished audio (saves 7.7 s). Keep Whisper as fallback.
4. Cache Pexels clips on the server by clip id; repeat topics become instant, and a slow Pexels day stops hurting.
5. "Fast" quality switch: 720 × 1280 internal render, upscaled on export. 2.25x fewer pixels. The user chooses; default stays 1080 × 1920.

**C. GPU (only if A and B are not enough).**
- A GPU instance (for example `g4dn.xlarge`, one T4) can encode with NVENC in a few seconds and run Kokoro in about 5 s.
  It costs clearly more per hour than a CPU instance and the 4 vCPUs are not more than today's box ×2, so I would only do it if A + B land above 2 minutes.
- **Kaggle cannot serve live requests** (sessions end, no public address). It is the right place for experiments (`docs/GPU_EXPERIMENTS.md`: Kokoro/Chatterbox voice, Wan 2.1 clips, SDXL thumbnails) and for training the analytics model (section 4), not for the production render.

### 2.3 Definition of done
- A 45 s script produces a finished, validated video in **≤ 120 s** (voice included) on the demo server size, three times in a row.
- A 60 s script in **≤ 150 s**. If you want 2 minutes for 60 s too, that is the 8 vCPU box plus B1–B4.
- The log shows `quality["timings_s"]` for every run, so the number is in the app, not only in my terminal.

---

## 3. Thumbnails that are accurate

**What "accurate" means here (so we can test it):** (1) it shows the topic of this video, not a generic picture; (2) the headline is short and readable on a phone; (3) it meets the platform's file rules; (4) the best of several candidates is on top.

### 3.1 What exists already
`thumbnail.py` (frames from the video, layout templates, optional AI background), `thumbnail_checks.py` (technical checks: size, blur, contrast at feed size, face, duration-badge corner),
`thumbnail_rank.py` (technical score and "recommended"), `pick_stats` (counts how often you override the recommendation).
What is missing: nothing checks that the picture is **about** the topic, and the frame is taken at a fixed 15 % point.

### 3.2 Build, in order
1. **Brief** (ME, 0.5 day): one LLM call turns the script into `{headline (max 4 words), subject, emotion, colour mood, 3 different concepts}`. Output is validated; if it fails the old title path is used.
2. **Smart frame choice** (ME, 0.5 day): sample about 20 frames, drop dark/blurry ones, prefer a face or clear subject near the centre, prefer frames from the scene that carries the hook. Replaces the fixed 15 % seek.
3. **Relevance score** (ME, 1 day): CLIP (ViT-B/32, about 150 MB, runs on CPU) compares each candidate with the headline and the topic. Score is cosine similarity, shown next to the technical score. This is the missing "is it about the topic" check.
4. **AI background only when needed** (ME, 0.5 day): if no frame scores above a threshold for relevance, generate one background (Pollinations/Flux today; SDXL after the Kaggle run decides).
5. **Final rank** = relevance 50 % + technical 50 %; show 3 candidates, the top one marked. Thresholds are hand-set and will be written as such.
6. **Upload rule check** (ME, 0.25 day): JPG/PNG, 16:9 1280 × 720 target, under 2 MB, before calling YouTube's thumbnail endpoint. Re-check the current YouTube help page when I implement it; the rules page changes.
7. **YOU** (1 hour, once): rate 30 thumbnails blind (page generated by the existing pack tool). That is the only honest way to say whether the new ranking beats the old one.

### 3.3 Done when
- On 30 test topics, the top-ranked thumbnail is judged "on topic" in at least 27 (90 %), by you, blind.
- Tests for brief parsing, frame choice, and the rank formula pass. The report says "on topic" is a human judgement and "clicks" is not measured.

---

## 4. A model for analytics

Be careful with the word "model". With one or two channels there is far too little click data to train a model that predicts views. So it is built in three layers, each honest about what it is.

### 4.1 Layer 1: already built (describe)
Engagement rate, views per day, comparison with the creator's own median (`insights.py`), plus an LLM reading of comments that must cite evidence. Needs: verify the numbers against YouTube Studio once (YOU, 15 minutes).

### 4.2 Layer 2: new, a trained model (predict) — 3 to 4 days
**Question it answers:** before publishing, will this title + hook + length + posting time land below, near, or above this channel's usual performance?
1. **Data (ME, YOU for keys):** needs a YouTube Data API key (YOU: Google Cloud → Credentials → API key, restricted to YouTube Data API v3). Collect about 5,000 public Shorts across 10–15 niches: title, duration, publish time, views, channel subscribers. Quota is 10,000 units/day and one search costs 100 units, so collection runs over several days; start it tomorrow.
   **Before training on API data, check the YouTube API Services Developer Policies and Terms** (storage limits, and whether training a model on API data is allowed). If it is not clear, train only on (a) your own channels' data, and (b) a public Kaggle dataset of YouTube video statistics, and say so in the report.
2. **Target:** log(views ÷ subscribers), bucketed into below / near / above the channel's median.
3. **Features:** title text embedding (small sentence model), title length, number/question in title, duration, hour and weekday, the existing hook score.
4. **Model:** gradient boosting (LightGBM) and a ridge regression baseline. Train on Kaggle, export a small file, load it on the CPU server. No GPU needed at serving time.
5. **Evaluation (this is what a supervisor will ask):** split **by channel** (never the same channel in train and test), report Spearman correlation and bucket accuracy against the "always predict near" baseline. If it does not beat the baseline, we say so and show the feature importances anyway.
6. **In the app:** a "Predicted performance" chip on the Publish page with the reason ("title has a number, duration 38 s, evening slot"), always labelled *estimate*. Every prediction is stored with the real result a week later, so the model is checked on live data.

### 4.3 Layer 3: optional (understand audience)
Retention curve and traffic-source charts from the YouTube Analytics API (scopes already granted), plus fine-tuning a small sentiment classifier on Kaggle if time remains. Skip if Layer 2 takes longer than planned; the LLM comment reading already covers the use.

### 4.4 Done when
Layer 2 has a written evaluation table (model vs baseline), the chip is live, and predictions are being logged.

---

## 5. Day-by-day path (about 8 days)

| Day | YOU | ME |
|---|---|---|
| **1** (tomorrow) | Start server, OAuth to production, reconnect YouTube, test publish as Private, open the site on your phone | Deploy phone layout, fix what you report, add `--bench` to the profiler, B1 parallel scenes, B2 early downloads |
| **2** | Decide instance size from the benchmark; start the Data API collection (key) | B3 Kokoro timings, B4 clip cache, B5 fast mode; benchmark on the chosen size; stop server |
| **3** | Rate 30 thumbnails blind (1 h) | Thumbnail steps 1–3 (brief, frame choice, CLIP relevance) |
| **4** | Facebook developer app (Page + permissions) if you want Facebook in the demo | Thumbnail steps 4–6, tests; Facebook publish wiring if the app exists |
| **5** | Run the Kaggle notebook for analytics training (60–90 min) | Analytics data cleaning, features, baseline, LightGBM; evaluation table |
| **6** | Listening test of the voices (15 min) | Analytics chip in the Publish page, prediction log; end-to-end test of the whole pipeline on the real server |
| **7** | Full dry run of the demo, phone and laptop, as if marking | Fix list from the dry run; update docs and the guide; update the memory notes |
| **8** | Decide: push to GitHub, final submission files | Final clean run of all tests, a recorded timing run, tag the release |

Rules I will keep: the server is stopped whenever we are not testing on it; nothing is pushed to GitHub without your yes; every number in the docs comes from a run, with the run named.

---

## 6. Risks and what I would do

- **Pexels slow day** (150 s of downloads): cache (B4), early start (B2); fallback colour scenes already exist.
- **Google OAuth review** can take days if Google asks for verification: do step 1.5 first thing tomorrow, it is the longest wait that is not in our control.
- **Model not better than baseline** (Layer 2): report it as a negative result with the evaluation; the descriptive layer still stands.
- **Free LLM quota** (Groq) shared by script, hooks, thumbnails brief, comments: the brief and relevance calls add load. A fallback provider key (optional, yours) removes this risk.
- **Instance cost**: a bigger server left running by mistake. I will stop it after every session and say so each time.
