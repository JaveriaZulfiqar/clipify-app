# Footage benchmark — what it measures, how to run it, what it found

Everything below was run on 2026-10-17. Raw files are in [`docs/evidence/`](evidence/). Labels: **Measured** = produced by code
in this repo and stored; **Not measured** = no data yet.

## 1. In plain words

- A **benchmark** is a fixed test you can repeat, with a score, comparing the current system to a simple baseline.
- This one asks: *when Clipify picks stock footage for a sentence, does the picture match the sentence?*
- **CLIP** (`openai/clip-vit-base-patch32`, and the larger `clip-vit-large-patch14`) is a pretrained model that turns text and
  pictures into vectors in one space; a sentence and a picture with similar meaning get a high cosine similarity (typically
  0.20 for unrelated pairs up to ~0.30+ for good matches). We use it as an automatic judge.
- **Similarity is not human relevance.** CLIP rewards literal matches ("ocean" → an ocean) and can undervalue a fitting
  metaphorical shot, which matters for poems. That is why a person also rated pictures.
- The Pexels key is only needed to *fetch* candidates. Scoring needs only the saved pictures, so fetching and scoring are
  separate steps and the scoring step runs anywhere (laptop, Kaggle) without any key.

## 2. The test

| Part | Choice |
|---|---|
| Scripts | 14 fixed scripts (`backend/scripts/data/footage_eval_scripts.json`): 12 explainers written with the Groq model, plus one **poem** and one **story** written by hand. 119 scenes (9-word chunks ≈ 3.5 s) |
| Candidates | for each scene, top 10 Pexels videos' preview pictures for two queries: **baseline** = the scene's own keywords (old behaviour), **planned** = the LLM scene plan (`scene_plan.py`, version 2). 1,882 distinct pictures, saved ("frozen") so a re-run does not depend on Pexels |
| Strategies compared | `baseline_first` (first keyword result), `planned_first` (first planned result), `clip_pick` (highest CLIP similarity among both queries' candidates) |
| Automatic metric | CLIP similarity between the scene sentence and the picture; 95 % confidence ranges are bootstrapped |
| Human metric | one rater scored each picture 0 (no match) / 1 (acceptable) / 2 (clearly fits), blind to which strategy chose it: 40 scenes, 111 pictures (all 15 poem and story scenes + 25 explainer scenes) |

## 3. Results

### 3.1 Automatic (CLIP), **Measured**
| Question | Result |
|---|---|
| Is the LLM footage plan better than keywords? | **No.** Planned minus baseline first result: −0.005 (95 % CI −0.010 to +0.001), 119 scenes, base model. Earlier smaller runs agreed (v1 −0.008; v2 +0.001; Kaggle 49 scenes +0.001 base / +0.006 large, both CIs include 0) |
| Does picking the best of 10 by CLIP raise the CLIP score? | Yes (+0.027 / +0.023), but this is circular: CLIP picks what CLIP likes |
| Non-circular check: pick with the base model, judge with the large model | keyword pool: +0.020 (CI +0.012 to +0.028; 35 wins / 8 losses); planned pool: +0.003 (CI −0.005 to +0.011); both pools vs planned first: +0.014 (CI +0.005 to +0.024). 49 scenes. Both models are CLIP, so this shows robustness, not human judgement |
| Do GPU and CPU agree? | Yes: largest score difference 0.0000 |
| Speed (783 pictures) | T4 GPU base 127 pictures/s; Kaggle CPU base 19.5/s; **Clipify server CPU base 12/s** (1,882 pictures in 157 s); T4 GPU large 21/s |

### 3.2 Human ratings, **Measured** (one rater, 40 scenes)
| Strategy | Mean rating (0–2) |
|---|---|
| `planned_first` | 0.60 |
| `baseline_first` | 0.73 |
| `clip_pick` | **1.05** |

- `clip_pick` minus `planned_first`: **+0.45** (95 % CI +0.15 to +0.75; 16 wins, 6 losses, 18 ties).
- `clip_pick` minus `baseline_first`: +0.33 (CI +0.08 to +0.58; 14 wins, 5 losses).
- `planned_first` minus `baseline_first`: −0.13 (CI −0.35 to +0.10): again no benefit from the LLM plan.
- Spearman correlation between CLIP similarity and the human rating over the 111 pictures: **0.38** (a real but moderate
  relationship: CLIP is a useful, imperfect proxy).
- By type: explainers (25 scenes) 0.48 planned / 0.72 keyword / **1.28** CLIP pick. **Poem (7 scenes) 0.86 / 0.43 / 0.71 and story (8
  scenes) 0.75 / 1.00 / 0.62: CLIP re-ranking did not help there** (very small samples, but it fits the literal-match caveat).

### 3.3 What can honestly be claimed
- We built a repeatable, key-free benchmark and ran it on CPU, a server CPU and a Kaggle T4 GPU.
- The LLM scene plan gave **no measurable improvement** in picture–sentence match; this was measured four times.
- Re-ranking the candidates with CLIP was **rated better by a person** on explainer-style scenes (one rater, 40 scenes).
- **Not claimed:** that it helps poems or stories, that it improves viewer retention or clicks, or that the result holds for
  other raters. Two more raters are needed (the rating page can be sent to anyone: `rating_bundle.zip`) and the analysis
  command takes several files: `python backend/scripts/footage_rating.py analyze --freeze … r1.json r2.json r3.json`.

## 4. What changed in the code because of this
- `services/clip_rerank.py`: optional CLIP re-ranker, **off by default** (`FOOTAGE_RERANK=clip`). Needs torch (not in the
  default image: `requirements-rerank.txt`). Any failure keeps Pexels' order. Expected cost ≈ 1.5–2 s per scene on the
  server CPU (measured picture rate), model resident ≈ 600 MB.
- Duplicate clips: in the 14 scripts the first pick repeated an earlier scene's clip in 3 % (keyword) to 7 % (planned) of scenes, and a fresh
  alternative always existed. `assemble_scenes` now prefers clips not yet used in the same video
  (`stock_footage.prefer_unused`); a repeat is still allowed as a last resort so a scene never becomes a plain colour card.
- Neither change is deployed (the server was stopped by request).

## 5. Reproduce
```bash
# 1. fetch + freeze candidates (server, needs PEXELS_API_KEY and GROQ_API_KEY; resumes after Pexels' 200/hour limit)
docker compose exec -T -e PYTHONPATH=/app -w /app worker python3 -u scripts/footage_freeze.py --out /tmp/freeze
# 2. score (no keys; CPU or GPU; models download from Hugging Face)
python backend/scripts/footage_score.py --freeze DIR --out score.json --models b32,l14      # --device cpu to time the CPU
# 3. non-circular check
python backend/scripts/footage_crosscheck.py --freeze DIR --scores score.json --picker b32 --judge l14
# 4. human ratings: make a blind page, rate, analyse
python backend/scripts/footage_rating.py make --freeze DIR --scores score.json --scenes 40
python backend/scripts/footage_rating.py analyze --freeze DIR --out report.json ratings_*.json
```
Kaggle: `docs/kaggle/footage_score_kaggle.ipynb` (Accelerator GPU T4 ×2, Internet On, dataset attached).

## 6. Known limits
One rater; 40 rated scenes; 12 of 14 scripts are explainers; only preview pictures (not whole clips) are judged; scenes are
9-word chunks rather than real audio-aligned scenes; Pexels results change over time (hence the frozen set); the planned
queries come from an LLM, so a re-run differs a little (every query is saved).
