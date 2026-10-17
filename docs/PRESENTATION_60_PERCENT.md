# Clipify — 60 % FYP Presentation Outline

Everything claimed here is backed by [`PROJECT_AUDIT.md`](PROJECT_AUDIT.md), [`AI_PIPELINE_AND_PROMPTS.md`](AI_PIPELINE_AND_PROMPTS.md)
and [`TEST_EVIDENCE.md`](TEST_EVIDENCE.md). If a slide would need a claim those files cannot support, drop the claim.

## 1. One-sentence pitch
Clipify turns a topic into a finished, captioned short video with voice, music, footage and thumbnail, checks it against
YouTube's rules, and publishes it — with the user in control of every stage and able to change any section of the video.

## 2. What is implemented (module view)

Do **not** quote a percentage complete; show the table and let the evidence speak.

| Module (as numbered in the code) | What works today | Evidence | Open items |
|---|---|---|---|
| 1 Auth & workspace | Google sign-in, JWT, logout blocklist, 2FA, projects, version history | ✅ sign-in and projects used daily | tokens stored unencrypted; 2FA not re-tested |
| 2 Input | topic, URL, own reference video/image, creator-style reference | ✅ text; ✅ URL (SSRF fix deployed, 8/8 live checks); 🟡 creator lookup needs reconnected YouTube | image reference = colours only |
| 3 Script | style/tone/language/length, 3 hooks, trending ideas, style matching with copy guard, consistency checks | ✅ 12-topic eval | no fact-checking |
| 4 Voice & audio | 15 languages (Edge-TTS), loudness normalising, silence removal, 9 original music tracks | ✅ English | other languages untested end to end |
| 5–7 Captions, scenes, assembly | Whisper word timings → scenes → footage → word-by-word captions → FFmpeg render | ✅ 5 server runs, 160–230 s | relevance of footage not yet measured |
| 8 Iterative refinement | "Change a section" with checks, version history, regenerate hooks/script | ✅ | one section at a time |
| Presenter (extra) | cartoon avatar; photoreal lip-sync (Wav2Lip, CPU) | ✅ rendered earlier | slow, soft mouth |
| Thumbnails + Studio (extra) | real-photo styles, layered editor, AI image | ✅ API · ❔ editor UI | YouTube needs verified channel |
| Policy check (extra) | rules + LLM read before publish | ✅ | cannot guarantee no strike |
| 9 Publishing | YouTube upload, schedule, thumbnail; Facebook code | ✅ YouTube · ❔ Facebook | idempotency fix deployed and checked |
| 10 Analytics | stats poll, hook score, suggestions | ❔ | not re-run |
| 11 Templates / Brand kit | CRUD + watermark/intro/outro | ❔ | not re-run |

## 3. Suggested slide sequence (≈ 15 min + demo)

1. Problem and users (creators lack time/tools; short-form needs consistency).
2. Scope of the prototype and constraints (free tiers, 2-CPU server — explains design choices).
3. Architecture diagram (`PROJECT_AUDIT.md` §3).
4. End-to-end pipeline diagram (`AI_PIPELINE_AND_PROMPTS.md` §1), colour-coded: model / API / plain code.
5. Model inventory in one table (names, where they run). State clearly: *no model was trained; we integrate pretrained models and engineer the system around them*.
6. **Our own engineering**: scene planning from word timings, caption-from-script correction, section regeneration with
   proofs (audio identical, length, untouched regions), copy guard, policy check, original music, cartoon avatar, Wav2Lip pipeline.
7. Consistency work: problem → fix → measured result (eval table: first-try 9/12 → 11/12; length overshoot 1.16× → 1.05×).
8. A real bug found by checking (narration cut off by 2.7 s) and how it was fixed.
9. Quality and safety: tests, checks, known security findings and the plan (be candid).
10. Limits (free GPU quota, CPU speed, YouTube thumbnail verification).
11. Next 40 %: footage-relevance evaluation (CLIP), GPU proof of concept, test suite, security fixes, Facebook.

## 4. Live demo script (≈ 6 min; use a 20–30 s script)

| Min | Step | What to point out |
|---|---|---|
| 0:00 | Sign in → New project → topic | project/version model |
| 0:45 | Script page; pick Strength under a style reference (if reconnected) | hooks, priority order |
| 1:30 | Voice with "suspense" music | original music, 15 languages |
| 2:00 | Start render (plain stock) — talk through the pipeline diagram while it runs (≈ 3 min) | live status text |
| 5:00 | Video page: **Render check** line, captions, "Change a section" | evidence it self-checks |
| — | Skip photoreal presenter live (8–10 min); show a pre-rendered clip | honest about CPU limit |
| 6:00 | Thumbnail picker, Policy check, Publish (only if YouTube is reconnected and channel verified) | publish celebration |

Before recording: start the server, reconnect YouTube, verify the channel's phone number, do one dry run, **do not restart
the worker during the demo**.

## 5. Evidence to show on screen
- `TEST_EVIDENCE.md` tables B1/B2 (before/after numbers).
- The "Render check" line from a real render.
- `docs/` folder and the 79 passing backend tests (`.venv-test/bin/python -m pytest backend/tests`).
- Git history (after P1 commits) so progress is visible.

## 6. Risks and honest answers

| Likely question | Honest answer |
|---|---|
| Did you train a model? | No. Pretrained models only; our work is the pipeline, checks and integration. |
| Why no LangGraph / LangChain / RAG? | Stage state already lives in Postgres; there is no retrieval problem yet. We would add LangGraph only for an automatic "autopilot" mode (`PROJECT_AUDIT.md` §6, P8). |
| Is the video quality good? | We measure structure (timing, captions, fallbacks) and footage relevance. Measured: the AI scene plan gave no gain over keywords; a CLIP re-ranker was rated better by one person on 40 scenes (not on poems/stories). One rater only: say so. |
| Why so slow for the avatar? | CPU only; free GPU quota ≈ 4 min/day. Kaggle/Colab notebooks give a GPU but cannot host a live service. |
| Can it guarantee no YouTube strike? | No; the policy check lowers risk only. |
| Is it secure? | Known gaps listed (SSRF, token storage); fixes are planned/started. |
| "Exactly 100 % similar to a creator's script"? | Deliberately not done: copyright and YouTube's reused-content rules. We match style and use an overlap guard. |

## 7. Honest next steps (the other 40 %)
1. Commit and tag the current state; keep a clean history.
2. Deploy and verify the security/reliability fixes already written (S1 SSRF, S2 duplicate publish, S4 secret key) — code and unit tests exist, server check pending.
3. Run the output validator on real renders and store the evidence (validator code and tests exist).
4. Done: footage-relevance benchmark run on CPU and a Kaggle T4 GPU; next: two more human raters, then enable and measure the CLIP re-ranker live.
5. Real test suite; refreshed README and `.env.example`.
6. Facebook Reels end to end; encrypted tokens; rate limits.
7. Optional: LangGraph "autopilot" if the supervisor wants automatic runs.
