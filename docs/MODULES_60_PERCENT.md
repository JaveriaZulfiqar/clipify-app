# Clipify — Modules and features as built (60 % evaluation)

This replaces the wording of the requirements with **what the system really does today**. Where the original text promised something
different (LangGraph, a "Video LLM Agent", AWS Polly, no lip-sync), the "as built" column says what exists instead, so nothing is
claimed that cannot be shown. Evidence references are sections of [`TEST_EVIDENCE.md`](TEST_EVIDENCE.md) (§A–O) and other files in `docs/`.

**Legend.** ✅ built and checked on the deployed server · 🟡 built, but with a stated limit or only partly checked · ⬜ not built.
A module counts as *complete* here only if every feature is ✅. Percentages of "progress" are deliberately not quoted: the scorecard in §2
is the honest summary, and §3 lists what is not finished.

## 1. Modules and features

### Module 1 — User authentication and workspace management
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | One Google sign-in (OAuth 2, JWT, logout blocklist, optional TOTP 2FA). YouTube and Facebook are linked afterwards through their own OAuth consent on the Accounts page. | ✅ | used daily; Facebook link never exercised (§D) |
| 2 | Several accounts per user are stored and listed; each carries platform, display name, scopes and a "reconnect needed" flag. | 🟡 | only one YouTube account tested; a connected account lacked a refresh token and must be reconnected |
| 3 | Projects hold the whole pipeline for one video; a project belongs to a platform (YouTube, Facebook or both). | ✅ | §B2 |
| 4 | Every stage output is a versioned artifact (script, voice, video, thumbnail); a Versions page lists and downloads each version. | ✅ | §B2 |
| 5 | Preferences dialog stores default language, style, voice and **default presenter**, and the Script, Voice and Video pages now start from them. | ✅ | migration 0013 applied on the server; §O |

### Module 2 — Multimedia input ingestion
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | Topic or idea typed into the Input page. **New:** trending ideas for the topic appear when the person finishes a thought (sentence end, leaving the box, or the "Suggest ideas" button), not on every keystroke; the instant-autocomplete dropdown was removed on request. | ✅ | §K; the page change was type-checked and built, not clicked through by a person |
| 2 | URLs of articles or pages can be added as reference. **New:** fetch is restricted to public addresses (SSRF guard). | ✅ | 9/9 live checks, §K |
| 3 | A scraper (BeautifulSoup) extracts the page text, which becomes the topic text handed to the script generator. Creator/own-video style references are read into a style profile (structure, tone, pacing) that guides the script. | ✅ | style channel lookup needs a reconnected YouTube account |
| 4 | Speed (0.75×, 1×, 1.25×, 1.5×) and tone preset (formal, casual, energetic) are chosen before voice generation. | ✅ | live voice runs |
| 5 | The platform is tagged on the input and carried through script, voice, video and publish. | ✅ | |

### Module 3 — Script generation engine
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | Script from a topic through Groq (`gpt-oss-120b`). **New:** a safety gate runs first (rules + model) and refuses topics YouTube's rules do not allow. | ✅ | §I/§K, 36/36 on a labelled set |
| 2 | Reference text and style references steer the script, with a stated priority order and a strength control; a copy guard forces a rewrite if wording is reused. | ✅ | |
| 3 | Six styles: storytelling, listicle, news, cash-cow, educational, motivational. | ✅ | |
| 4 | The prompt targets Shorts or Reels length and pacing (word range per duration, plain-code check, retry naming the problem). | ✅ | §B1: median length ratio 1.05 |
| 5 | Tone and language are chosen per script (15 languages). **New:** an optional *persona* line (who is speaking) is added to the prompt. It is kept in the browser, not per channel in the database. | ✅ | persona and languages: prompt-level, non-English only partly tested; §O |
| 6 | Regenerate or refine with feedback text; "enhance" keeps the existing script as the base. | ✅ | |
| 7 | Three alternative hooks per script, presented for selection before production. **New:** hook craft rules, a cliché and invented-claim check, and one rewrite when a hook fails. | ✅ | 36 % weak hooks → 0 % (rule-following, not quality), §L |
| 8 | Trending ideas from Google Trends (through an MCP tool, `get_trends`) plus LLM-written hashtags and angles. | 🟡 | Google Trends is an unofficial source and slow (a subprocess per call); not re-run today |

### Module 4 — Voice and audio production
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | Voiceover with **Edge-TTS** (AWS Polly is not used). 15 languages. **New:** Ava replaces Jenny as the casual female voice after a blind test. | ✅ | §M |
| 2 | Voice and script are synchronised by Whisper word timings, corrected from the spoken script text. | ✅ | caption match 0.87–0.99 |
| 3 | Speed and pitch are user controls; tone selects a voice persona. **New:** an optional open-source *Natural (Kokoro)* English female voice on the server CPU (1.64x real time), rated 4.0 vs 2.7 for Edge Ava in a blind test. The expressive mode stays experimental (rated worse). | 🟡 | one listener; Kokoro has no pitch control; Edge still cannot change real pitch or emotion; §Q |
| 4 | Loudness normalisation (EBU R128) and clean-up. **New:** short pauses are kept (blind test 3.3 vs 1.3 out of 5). | ✅ | |
| 5 | Background music from nine original, generated tracks (the requirement says "music or effects"). A sound-effects library is not built. | ✅ | live render with music |
| 6 | Long silences are shortened. **New:** spoken filler words (um, uh, you know …) are removed from English scripts before voice generation. | ✅ | English only; tests plus live voice run, §O |
| 7 | Music volume slider, 0–100 %, mixed under the voice. | ✅ | live render with music |

### Module 5 — Avatar and reel creation
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | Faceless reels (default), a cartoon presenter, and a photoreal talking head with Wav2Lip. The requirements said lip-sync is out of scope; it exists on CPU and is slow. | 🟡 | 8–10 min per video minute; **Wav2Lip is research / non-commercial licensed** |
| 2 | Word-by-word captions burned in, 5 fonts, 3 positions, editable SRT. | ✅ | |
| 3 | Multi-scene video: one stock or AI clip per scene, cut at sentence boundaries, with a slow zoom effect on each clip. **New:** optional 0.2 s cross-fade between scenes (ffmpeg `xfade`, voice length unchanged); hard cuts remain the default. | ✅ | live: validation passes, drift 0.081 s, render +16 s (+14 %), §O |
| 4 | Assembly is a deterministic pipeline (one LLM call writes footage queries for all scenes), not a conversational "Video LLM agent". | ✅ | live render 170–220 s, 0 plain-colour scenes |
| 5 | Scene cuts, pacing and captions follow Whisper timestamps through MoviePy and FFmpeg with no manual editing. **New:** duplicate clips are avoided and an output validator checks every render. | ✅ | §K, validator on live renders |

### Module 6 — Visual improvement
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | Brightness, contrast and saturation grading (adjustable) is applied in the render pass (`eq` filter). | ✅ | visually checked earlier |
| 2 | A mild sharpen (`unsharp`) is part of the same pass. | ✅ | |
| 3 | Caption style, font and position are adjustable, with readable outlines. | ✅ | |
| 4 | Export to 9:16, 1:1 and 16:9. | ✅ | |
| 5 | Quality parameters are fixed settings and a validator, not instructions to a model. | 🟡 | |

### Module 7 — Video editing (agent)
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | Scene cuts follow word and sentence boundaries from Whisper. | ✅ | |
| 2 | Target scene length by style: listicle 2.5 s, storytelling 5 s, others between. | ✅ | |
| 3 | The spoken word is highlighted in the caption in time with the audio. | ✅ | caption match 0.98 in the latest run |
| 4 | Platform output is 1080×1920, 24 fps, h264/aac; the validator rejects anything else. | ✅ | §K |
| 5 | Quality metadata (counts, caption match, length gap, validation) is stored with the render and shown as "Render check". | ✅ | |

### Module 8 — Iterative reel refinement
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | The *Pipeline* page runs the project stage by stage; the stage and status are stored in PostgreSQL (`PipelineJob`), and the person approves and moves on or goes back. **LangGraph is not used, by decision:** a LangGraph version with review pauses was built and tested live, then removed on request (2026-10-19); it is in git history (commit `40fef62`). | 🟡 | the requirement text names LangGraph; this is a database state machine instead |
| 2 | Regenerate the script with refined input or feedback. | ✅ | |
| 3 | Re-render a new variation with changed voice, caption or style settings. | ✅ | |
| 4 | Edit the script text before it moves on; "change a section" regenerates one time range with checks. | ✅ | audio unchanged, outside range identical |
| 5 | The pipeline page shows the current stage and lets the user approve and advance or go back. | ✅ | |

### Module 9 — Export and publishing
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | Video export in 9:16, 1:1 and 16:9. | ✅ | |
| 2 | Audio exported separately. | ✅ | |
| 3 | Script downloaded as text, and as PDF through the browser's print dialog (works for Urdu and other scripts). | ✅ | tests for the print page; opens the browser's Save-as-PDF |
| 4 | Read-only share link: script, hooks and the latest video for 14 days, revocable, token stored only as a hash, nothing else exposed. | ✅ | live checks in §O |
| 5 | Publishing to YouTube with OAuth, now or scheduled, defaulting to *unlisted*. **New:** a duplicate-publish guard. Facebook Reels code exists but was never run. Pinterest and Reddit are manual. | 🟡 | YouTube published earlier; Facebook untested |
| 6 | Watermark and brand kit (logo, intro, outro) can be switched on per video. | ✅ | |
| 7 | Aspect ratio, caption style and thumbnail follow the platform; length and captions are platform-aware only partly. | 🟡 | |

### Module 10 — Analytics and recommendations
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | Hook strength is scored by a language-model reading plus plain heuristics (not a trained model). | 🟡 | |
| 2 | Pacing and readability are measured (words per second, caption match). Retention needs platform data. | 🟡 | |
| 3 | Title, thumbnail and hashtag suggestions come from the model. | 🟡 | |
| 4 | Trending topics are monitored through the trends tool. | 🟡 | |
| 5 | Suggestions for upcoming scripts use the user's own best-performing videos (plain SQL ranking, no embeddings). | ✅ | |
| 6 | Post-performance numbers are shown for connected channels. | 🟡 | needs a connected channel; not re-run |
| 7 | Numbers come from the YouTube Data API and feed back into script suggestions. | 🟡 | |

### Module 11 — Templates and asset library
| FE | As built | | Evidence / limit |
|---|---|---|---|
| 1 | Six ready-made built-in templates (storytelling, listicle, news, cash-cow, educational, motivational) plus the user's own saved bundles; one click starts a project from a template. | ✅ | seeded by migration, listed on the Templates page |
| 2 | Caption styles and fonts. | ✅ | |
| 3 | Thumbnail layouts and styles (real frame, split, big number, before/after, reaction, duo, banner, AI background) plus a layered Studio editor. **New:** category-aware looks and an automatic validator. | ✅ | live: a published video got its custom thumbnail on a verified channel (2026-10-17, §P); category-look effect on ratings not yet measured |
| 4 | A cartoon avatar presenter. Character packs are not built. | 🟡 | |
| 5 | Nine original music tracks. Sound effects are not built. | 🟡 | |
| 6 | Built-in templates are badged "Built-in" on the Templates page. There is no trending or featured ranking, and no highlight on other pages. | 🟡 | |

## 2. Scorecard (computed from the tables above)
| # | Module | Features | ✅ | 🟡 | ⬜ | Module status |
|---|---|---|---|---|---|---|
| 1 | User authentication and workspace management | 5 | 4 | 1 | 0 | nearly (≥ 75 % ✅) |
| 2 | Multimedia input ingestion | 5 | 5 | 0 | 0 | **complete** |
| 3 | Script generation engine | 8 | 7 | 1 | 0 | nearly (≥ 75 % ✅) |
| 4 | Voice and audio production | 7 | 6 | 1 | 0 | nearly (≥ 75 % ✅) |
| 5 | Avatar and reel creation | 5 | 4 | 1 | 0 | nearly (≥ 75 % ✅) |
| 6 | Visual improvement | 5 | 4 | 1 | 0 | nearly (≥ 75 % ✅) |
| 7 | Video editing (agent) | 5 | 5 | 0 | 0 | **complete** |
| 8 | Iterative reel refinement | 5 | 4 | 1 | 0 | nearly (≥ 75 % ✅) |
| 9 | Export and publishing | 7 | 5 | 2 | 0 |  |
| 10 | Analytics and recommendations | 7 | 1 | 6 | 0 |  |
| 11 | Templates and asset library | 6 | 3 | 3 | 0 |  |
| | **All modules** | **65** | **48** | **17** | **0** | |

- Modules with **every** feature ✅: **2 of 11**.
- Modules with every feature at least built (✅ or 🟡, none missing): **11 of 11**.
- Features fully ✅: **48 of 65**; built with a stated limit 🟡: **17**; not built ⬜: **0**.

## 3. What is not finished (so it is not a surprise)
- Not built: sound-effects library, character packs, persona stored per channel in the database, trending / featured ranking of templates.
- Built but unproven: YouTube analytics numbers; non-English voices end to end; Google Trends ideas.
- Custom thumbnail attach: works since the channel was phone-verified and YouTube was reconnected (see `TEST_EVIDENCE.md` §P); needs a verified channel for any other user too.
- GPU experiments were run on Kaggle (2026-10-17): Kokoro adopted as an opt-in voice; Chatterbox and Wan video rejected (speed / quality); SDXL thumbnails showed no click gain over today's prompts (`TEST_EVIDENCE.md` §Q, `THUMBNAIL_EXPERIMENTS.md` §9).
- Licence risk: the photoreal presenter uses Wav2Lip, whose own README limits it to research / non-commercial use.
- Infrastructure: packages installed by hand in the running containers (edge-tts 7.3.1, youtube-transcript-api, the Kokoro stack: torch CPU, kokoro, espeak-ng) are in `requirements.txt` but the images have not been rebuilt.

## 4. Extra work beyond the requirements (what else was done)
**Reliability and correctness**
- Consistency system at every stage: fixed priority order, plain-code checks, retry only with the exact problem named (script length range, hooks, language, copy guard).
- Whisper corrections from the spoken text, recovery of a dropped final sentence, last scene stretched to the audio.
- Output validator (ffprobe) on every render: size, fps, codecs, audio/video drift, length against voice. Live results: drift 0.017 s.
- Found and fixed live: Edge-TTS 7.2.8 refused with 403 (pinned 7.3.1); narration cut 2.7 s short; a bad rsync that copied a 358 MB virtualenv.

**Security**
- Stored YouTube tokens and the 2FA secret are encrypted in the database (Fernet); per-user rate limits on every endpoint that spends quota or CPU (Redis-backed).
- SSRF guard on URL input (public addresses only, redirects re-checked, 1 MB cap); private `SECRET_KEY` required; atomic publish claim so a job cannot upload twice; 7-day task visibility timeout.
- Topic safety gate before any script is written: hard rules plus a model judgement, refusal with a plain reason and a safer angle, sensitive topics handled with safe-handling instructions, output re-checked, suggestions filtered.

**Evidence and evaluation**
- 189+ automatic backend tests; a live smoke test of 40+ checks (SSRF, publish claim, autocomplete, safety gate, voice, a full render, thumbnails).
- A key-free footage benchmark (119 scenes, 1,882 pictures) run on CPU, a server CPU and a Kaggle T4 GPU; blind human ratings; a non-circular two-model check. Result: the AI scene plan gave no gain; a CLIP re-ranker was rated better on explainers (one rater).
- Two blind voice listening tests, which reverted a change that sounded worse and adopted two that sounded better.
- A hook evaluation (36 % → 0 % weak hooks) that also caught an invented-testimonial problem.

**Orchestration and product features**
- Read-only share links; script as PDF; optional Kokoro voice; cross-fade between scenes.

**Product features not in the requirements**
- Instant topic suggestions; "check before you publish" list of numbers the AI wrote; sensitive-topic notices.
- Thumbnail validator, 16:9 frame thumbnails, JPEG ≤ 2 MB upload preparation with retries, a pre-flight check for custom-thumbnail eligibility.
- Optional CLIP footage re-ranker and duplicate-clip avoidance.

**Added 2026-11 (written and unit-tested; not yet run on the deployed server, see `TEST_EVIDENCE.md` §S)**
- Second language-model provider as a fallback when Groq's quota is used up; sound effects on scene cuts (a synthesised set of eight); "Most used" badge on templates;
  narrator persona stored per connected channel; length cap and caption placement per platform; thumbnail quality ranking with a count of manual picks;
  six fixed cartoon presenters; ideas still written when the Google Trends tool fails; `/health/deep`, nightly database backup, restore script, monitor with alerts.
- Still not done: a trained thumbnail model (no licensed data), character packs beyond six drawn looks, a trending ranking by recent use rather than total use, Facebook publishing run live.

**Decisions documented**
- GPU and platform comparison (Kaggle, Colab, Lightning, Modal) from official pages; AWS Elastic Beanstalk evaluated and rejected; LangGraph (built, tested, then removed on request) and embeddings deliberately not used; audit of the whole repository.
