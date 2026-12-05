# Clipify: finishing plan, vertical review and loopholes (3 December 2026)

Supervisor's rule for the evaluation of 7–11 December: features must work **vertically**, meaning end to end across the user interface, the
logic and the data. This page is the check of that rule against the real system, the loopholes found while checking, and what to do next.
Everything marked "verified" was run on the deployed server on 3 December (backend 328 tests; live smoke test 36 checks without a render on 3 December and 58 with a full
render on 2 December; `deploy/verify_live.sh` 14 of 14).

## 1. Vertical review: does each feature work UI → logic → data?

| Feature | UI | Logic | Data | Verdict |
|---|---|---|---|---|
| Sign in with Google, 2FA, logout | Login, Settings | `routers/auth.py`, JWT + blocklist | `users`, `token_blocklist` | **Complete.** Now also: expired login sends you to sign in again; sign-up cap; delete my account and data |
| Topic → script → hooks | Input, Script | `routers/script.py`, `consistency.py`, `hooks.py`, `topic_safety.py` | artifacts (script, hooks) | **Complete** |
| Voice and music | Voice | `routers/voice.py`, Edge-TTS, optional Kokoro | voice artifact + metadata | **Complete** (English Kokoro only; voice step about 40 s for a minute of speech) |
| Video assembly and captions | Video | `tasks.assemble_video`, `scene_render.py`, `encode.py` | video artifact, quality record | **Complete** (66 s video in about 111 s on this server) |
| Thumbnails | Export | `thumbnail_brief/_frames/_relevance/_rank.py` | thumbnail artifacts with scores | **Complete.** Agreement with a person's choice not measured yet |
| Publish to YouTube | Publish | `tasks.publish_video`, `youtube_publish.py` | `publish_jobs` (+ inputs snapshot, visibility) | **Complete and tested from a phone.** Visibility is now chosen (default unlisted) |
| Publish to Facebook | Accounts, Publish | `facebook_publish.py` | `publish_jobs` | **Verified 4 Dec 2026:** app created, Page `Clipifydemo` connected, one Reel published (Facebook reports it public/published/ready). Reel was invisible to other people until the Meta app was switched from Development to Live |
| YouTube analytics | Analytics, Previous videos | `analytics.py` (Data API), `insights.py` | `video_metrics`, `video_insights` | **Complete for YouTube**; shares and watch time lag 1–2 days (Analytics API) |
| Performance prediction | Publish page line | `performance_model.py` (boosted trees, YouNiverse) | model file + `publish_jobs.features` | **Partly vertical.** Prediction works; the stored inputs are not yet compared with the real results (see 3.1) |
| Templates, brand kit, share link, repurpose, studio | own pages | own routers | own tables | **Complete** (Wav2Lip presenter is slow and non-commercial licensed) |
| Delete my data | Settings | `account_erasure.py` | all user tables, stored files | **Complete (new)**, verified live |

Honest reading: nine of the eleven rows are complete end to end. Facebook is the one real gap, and the prediction model's learning loop is the one half-gap.

## 2. Loopholes found, and what was done

### Fixed on 3 December
| # | Problem a person could hit | Fix |
|---|---|---|
| 1 | Disconnecting a YouTube channel that had a published video crashed ("Request failed") because stats pointed at it | stats and analyses are removed first; tested live |
| 2 | A login lasts 24 hours; after that every page said "Request failed" until the browser was cleared by hand | any 401 now sends you to sign in again with a plain note |
| 3 | A valid token for a deleted account **recreated the account silently** | refused with "This account no longer exists" |
| 4 | No way to delete your data, although the Privacy page promises it | Settings → Delete my account and data (typed email to confirm); also revokes the Google permission |
| 5 | Anyone with a Google account could sign up and spend the free AI quotas | `MAX_USERS` cap (set to 40 on the server); existing users still sign in |
| 6 | Captions overlapped YouTube's channel name on a real phone | caption margin 480 px (YouTube) and 560 px (Facebook) |
| 7 | Every video went out Unlisted with no choice | Unlisted / Public / Private control; the page warns that YouTube may keep videos from unreviewed apps private |
| 8 | Publish record saved the newest thumbnail candidate, not the chosen one | now the chosen one |
| 9 | Queued jobs and scheduled posts lived only in Redis memory with no volume | Redis volume + append-only mode |
| 10 | Disk at 68 % (6 GB of old build cache) | cache cleared, 58 %; the HTTPS certificate is valid to 15 Jan 2027 and renews itself |

### Open: know these before the evaluation
| # | Risk | What happens | What to do |
|---|---|---|---|
| A | **No backup language model configured** | when Groq's daily free token cap is reached, scripts fail for everyone (it happened once on a heavy test day) | add a second provider key (step in `docs/YOUR_STEPS.md`, Gemini is free); do not run extra tests on demo day |
| B | **YouTube daily quota** (10,000 units by default; an upload is the most expensive call, 1,600 units when last checked, re-check the official table) | after a handful of uploads in a day the API refuses | publish only what you must in front of the examiners; keep one finished video ready |
| C | Google shows "unverified app" | examiners must click Advanced → Go to Clipify. Real verification needs a domain you own; `nip.io` cannot be verified | warn the examiners; a real domain (about 10 USD a year) is the long-term fix |
| D | Facebook never run | Connect Facebook says it is not switched on | create the Facebook app (steps in `docs/YOUR_STEPS.md`), then test once |
| E | One render at a time (worker concurrency 1) | a second person's render waits; the page shows "queued" but no position or time | do not run two renders in front of examiners; improvement 3.3 |
| F | Server size | the free AWS plan refuses larger servers ("not available for free plan accounts"); the voice step alone is about 40 s | upgrading the AWS plan is your decision; otherwise keep videos at 30–45 s for the demo |
| G | Backups sit on the same disk | a lost disk loses the backups too; the nightly job only runs if the server is on at 02:15 UTC | before the evaluation copy one to your Mac (command in `docs/YOUR_STEPS.md`) |
| H | Scheduled posts do nothing while the server is stopped | they run when it starts again, late | keep the server on from the evening before a scheduled post |
| I | `nip.io` is a free DNS service | if it is down the site cannot be reached by name | accept; mention in limits |
| J | Wav2Lip presenter licence is research / non-commercial | cannot be sold as is | say so; faceless reels are the default |

## 3. What would make the project better, in order of value for the evaluation

1. **Close the prediction loop (about half a day).** The publish record already stores title size, length, hour, thumbnail scores and the
   opening line. Add to the Analytics page a table: *what the model predicted* against *what the video actually earned*, for the person's own
   videos. It turns "a model" into "a system that checks itself" (UI + logic + data in one feature), and it is honest when the answer is "too
   few videos yet". Do not train on it before about 20 videos.
2. **Facebook end to end (about 2 hours once the app exists).** Create the app, connect a Page, publish one Reel, and show its numbers.
3. **Queue position and time estimate on the Video page (about 2 hours).** Removes the "is it stuck?" moment.
4. **A quota panel (about 3 hours):** YouTube uploads left today, whether the backup language model is on, disk left. Prevents demo-day surprises.
5. **Off-server backups to S3 (about 2 hours)** and one practised restore.
6. **A browser test of the whole flow (about 4 hours, Playwright)** that signs in with a test account and goes topic → published-as-private, run before every demo.
7. **A real domain and Google verification (money and weeks):** removes the "unverified" screen. Not before 11 December.
8. **Bigger server (needs the AWS plan upgrade):** the render would be about 2.5× faster; not measured.

Not recommended before the evaluation: new AI features. Every new feature adds something to explain and defend; the evaluation rewards
explaining what exists, tracing it in code and showing it was verified.


## Speed and quality pass, 4 December 2026 (measured on the server, not estimated)

| What the owner reported | What was found | What was changed |
|---|---|---|
| Trending ideas slow | 3.4-8 s: Google Trends is refused from the server and was retried after a 2.5 s sleep; five suggestion lookups ran one after another; the tool-choosing model call used full reasoning | One try only, then skipped for 30 min; suggestions fetched together; Google Trends may take at most 6 s; low reasoning for the two routing calls. Cold 4.6 s, repeat 3.1 s, same query within 30 min instant |
| Voice about a minute | The free Microsoft speech service is intermittently throttled (1-2 s normally; 30-100 s about one request in four: requests queue ~5 s apart or audio trickles at real-time speed) | Stalled requests are cut at 15 s; after 6 s the script is also requested in parallel sentence pieces and the first to finish wins. Cannot be removed: it is the service, not the server |
| Thumbnails slow and unrelated (screaming man for "Study like orchestra") | The thumbnail planner asked gpt-oss-120b for JSON with a 250-token limit; the model spent all of it thinking and returned an empty reply every time, so the planner silently used generic defaults ("excited young person", "colorful abstract background") | `llm_provider.budget_reasoning` (low effort for small budgets, fixes every such call); new default style "Topic scene" (a picture of the video's subject with the headline); stock-photo downloads in parallel; AI background started while frames render; topic-match model preloaded at start-up |
| Render could be faster | 69 s video: listen 8 s, scenes ~61 s, final caption encode ~30 s (one serial pass) | Not changed before evaluation. Option: burn captions into each scene in the parallel phase and join with stream copy (about -15 s, moderate risk to caption timing at scene joins) |

## Innovation pass (supervisor's request of 4 December 2026: "add something that makes the product stand out")

Rule used: each addition must work vertically (screen, logic, stored data), be checkable by a program, and be explainable in a minute.
Nothing here claims to predict clicks; each page says what it can and cannot judge.

| # | Feature | Screen | Logic | Data | Status |
|---|---|---|---|---|---|
| 1 | **Thumbnail coach** inside the Image Studio: score, plain-language fixes (text too small for a phone, too many words, dark, soft, face cut, busy length-badge corner, off-topic) and a real-size phone-feed preview | Studio | `services/thumbnail_coach.py` over `thumbnail_checks.py` (OpenCV/NumPy rules) + CLIP topic match; `POST /studio/coach` | `/studio/save` recomputes the score and stores `technical`, `relevance`, `score` on the thumbnail artifact, which the publish snapshot then reads | built, deployed, 9 unit tests + live smoke |
| 2 | **Picture adjustments and one-click looks** (brightness, contrast, colour, blur; Punchy, Cinematic, Bright and soft, Black and white) | Studio, image layers | Konva filters in the browser, so the saved PNG equals what is seen | the numbers are saved inside the design JSON, so a reopened design keeps them | built, deployed (type-checked; click-through is the owner's check) |
| 3 | **"Did the prediction come true?"** table | Analytics | `services/prediction_check.py`: recomputes the estimate from the saved publish inputs and compares it with the views against the person's own median video; says "too early" under 48 h, "needs more videos" under 3, shows a rate only from 8 compared videos | `publish_jobs.features` + `video_metrics` | built, deployed, 6 unit tests + live smoke |
| 4 | Facebook Reels end to end | Accounts, Publish | `facebook_publish.py` | `publish_jobs`, `accounts` | built, deployed, **verified with a real Reel** (4 Dec) |

Candidates not built (cost against the days left): comment-reply assistant (needs a new Google permission, so re-verification), queue
position and time estimate, quota panel, Playwright run of the whole flow.


## Standing out: ranked plan for the days left (written 4 December 2026, evening)

State: all required modules work; YouTube and Facebook both published for real. The evaluation is 7–11 December, so there are **two build days (5 and 6 December)**
and then a freeze. Each item below has to pass the same test as before: screen + logic + stored data, a program can check it, and it can be explained in a minute.
Effort figures are my estimates, not measurements.

### Tier A: build on 5 December (low risk, each one removes a demo-day worry or shows a real result)

| # | Feature | Why it helps | Screen / logic / data | Effort |
|---|---|---|---|---|
| A1 | **Ready-to-publish check** (one verdict before the Publish button) | Joins checks that exist separately today (platform length and size rules, caption safe margins, thumbnail coach score, title length, visibility choice) into one list: fix / warn / good. Stops a failed upload in front of the committee | Publish page; reuses `platform_rules.py`, `thumbnail_coach.py`, `compliance.py`; nothing new stored (reads the project) | 3 h |
| A2 | **Queue position and time estimate** on the Video page | Removes the "is it stuck?" moment; estimate comes from the person's own past render times, not a guess | Video page; Celery queue length + median of past `assemble_video` durations; reads existing task records | 2–3 h |
| A3 | **Status panel**: uploads left today, whether the backup language model is on, disk left, last error | Prevents surprises on demo day; also shows the committee the system watches itself | Settings or sidebar; extends `health.py`; no new table | 3 h |
| A4 | **YouTube against Facebook on Analytics** (same video, both platforms, one table) | Now that both platforms work this is the multi-platform story. Needs Facebook Reel insights (`read_insights` may need an extra permission: check on the Page first; if refused, show views only and say so) | Analytics; `facebook_publish.py` metrics pull; `video_metrics` rows with `platform` | 3–4 h |

### Tier B: the one headline feature (pick one, build on 6 December only if A1–A3 are done and tested)

**Content calendar ("what should I post this week?")**: from the person's trending ideas and their audience insights, the AI proposes 5–7 topics with a
suggested day and time; the person accepts the ones they like; accepted ideas become draft projects and scheduled slots that the existing scheduler
already understands. It is the clearest answer to the supervisor's "make it more useful and competitive", because it moves Clipify from "make one video" to "run a channel".
Honest limits: suggestions are ideas, not predictions; times come from the person's own published history and say "not enough videos yet" below about 8.
Screen: new Calendar page. Logic: `topic_suggest.py` + `trends.py` + `insights.py` + scheduler. Data: one new table `content_plan` (migration 0019). Effort about 1 day. Risk: medium (new table, new page).

### Tier C: not before 11 December (reason in brackets)

- Comment-reply assistant (needs a new Google permission, which means re-verification).
- Best-time-to-post model (needs about 20 published videos; we have a handful).
- Real domain and Google verification (money and weeks).
- Bigger server (needs the AWS plan upgrade).
- Voice cloning, more AI video models (more to defend, licence questions).

### Reliability work that matters more than any feature (6 December afternoon)

1. Run `deploy/verify_live.sh` and `backend/scripts/smoke_e2e.py` once after the last deploy.
2. Copy one database backup to the Mac and practise restoring it (Tier "S3 backups" is optional).
3. Rehearse the demo path twice on the phone and the laptop: topic → script → voice → video → thumbnail in Studio → publish unlisted to YouTube and a Reel to the Page → Analytics.
4. Freeze at the end of 6 December: no deploys on 7–11 December unless something is broken.

### What to say about the tools used (for the viva)

Coding assistance: Claude Code (this repository's history shows the commits). Runtime models: Groq `gpt-oss-120b` with Gemini `gemini-3.5-flash-lite` as backup (scripts, hooks, ideas),
Edge-TTS and Kokoro (voice), CLIP (picture-to-topic match), Flux on a Hugging Face Space and Pexels (pictures), a boosted-tree model trained on YouNiverse (view estimate).
How output was checked: unit tests per module, a live smoke test, `verify_live.sh`, measured timings on the server, and the prediction-vs-actual table in Analytics.
