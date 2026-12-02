# Analytics model: results (2 Dec 2026)

Two training runs. The first failed and was not shipped; the second works modestly and is deployed with its limits stated in the app.

## Run 1: trending-videos table (negative, not shipped)
Kaggle "YouTube Trending Videos Dataset": 40,727 videos from 2,304 channels, every video already a trending winner, no length or hour.
Held-out-channel result: rank correlation **0.034**, error 0.349 = baseline 0.349, bucket accuracy 66.7% = baseline. The ridge model answered "near the usual" for everything.
Reason: a sample of winners only has small differences between a channel's videos, and the features had no length or time.

## Run 2: YouNiverse (shipped)
- **Data:** YouNiverse (Ribeiro, Horta, West et al., EPFL; https://zenodo.org/records/4650046; **CC BY 4.0, credit required**): every video of each channel (flops included), crawled 2019-10-31, with title, duration, upload date, view count. A 150 MB slice of `yt_metadata_en.jsonl.gz` gave **231,249 videos from 2,328 channels** (at most 120 random videos per channel, channels with 20+ videos).
- **Target:** log10 views minus what that channel's videos *of the same age* usually get (a per-channel line of views against age; older videos have simply had longer).
- **Features:** title length, words, number, question, exclamation, capitals, separators, year, "how to", "vs", opening word, 128 hashed title words, duration, weekday (the hour is not in this data).
- **Models:** ridge regression (plain), and gradient-boosted decision trees (depth 4, 300 rounds). Evaluation: 5-fold cross-validation **grouped by channel** (no channel in both train and test).

| held-out channels | ridge | boosted trees | always "the usual" |
|---|---|---|---|
| Spearman rank correlation | 0.090 | **0.158** | 0 |
| RMSE (log10 views) | 0.630 | **0.624** | 0.632 |

The boosted trees were shipped (`backend/app/assets/performance_model.json`, 310 KB, evaluated in plain numpy on the server).

## How to read it, honestly
- It is a **modest** signal. A rank correlation of 0.16 means titles the model likes do better on average than titles it does not, but it will often be wrong for one video. Three-way "below / near / above" accuracy is barely above a plain guess, so the app shows a **percentile of title strength**, not a prediction of views.
- The data is from 2019 and has almost no vertical short-form video, so what it learned about **length does not transfer**; the app sets length to neutral and compares titles (and the posting day, once scheduled) only.
- It cannot see the picture, the first seconds, the voice or the topic's timing, which matter more than the title.
- Percentile = share of held-out videos that scored lower than this title.

## What would raise it (next steps, in order of value)
1. **Personalise per channel:** a creator's own upload history (their authorised YouTube account) shows what works for that channel; blending it with this population model is the usual cold-start answer. Not built: with fewer than about 20 of a creator's own videos with numbers, a per-creator adjustment would be fitted on noise.
2. **Add inputs the pipeline already has:** opening line, thumbnail on-topic score, video length for Shorts, posting hour. Since 2 December 2026 every publish stores these in `publish_jobs.features` (`services/publish_features.py`), beside the numbers the video later earns, so the table grows with use. Not stored yet: a scored hook strength (it is only computed on request). Nothing trains on this table until it holds enough videos.
3. **Topic meaning:** sentence embeddings of the title (not tried yet) would add what hashed words only approximate.

## Reproduce
```
curl -L -r 0-200000000 -o yn_head.gz "https://zenodo.org/api/records/4650046/files/yt_metadata_en.jsonl.gz/content"
python backend/scripts/prepare_youniverse.py yn_head.gz --per-channel 120 --out videos.csv
python backend/scripts/train_performance_model.py videos.csv      # needs scikit-learn locally; the server does not
```
