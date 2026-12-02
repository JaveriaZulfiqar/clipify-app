# Analytics model: first training run (2 Dec 2026)

**Result: negative. The model was NOT deployed.** The Publish page keeps saying "not available until a model has been trained".

## What was run
- Data: the Kaggle table "YouTube Trending Videos Dataset" (The Devastator), `youtube.csv`: 161,470 rows, 2017–2018, US/GB/CA trending lists. Licence was to be checked by the team on the dataset page.
- Reshaped with `backend/scripts/prepare_training_csv.py`: a video listed on several days is kept once with its highest views, giving 55,886 videos from 12,248 channels. The trainer kept the 2,304 channels with 5 or more videos: **40,727 videos**.
- Target: log10(views+1) minus the channel's own median, i.e. better or worse than that channel's usual video.
- Features: title length and words, number / question / exclamation, capitals, hashtags, emoji, opening word, 64 hashed title words, weekday. No duration or posting hour exist in this file.
- Model: ridge regression (numpy), six regularisation strengths, 5-fold cross-validation **grouped by channel** (no channel in both train and test).

## Numbers (held-out channels)
| | Model | Always answers "usual" |
|---|---|---|
| Spearman rank correlation | **0.034** | 0 |
| RMSE (log10 views) | 0.349 | 0.349 |
| Bucket accuracy (below / near / above) | 0.667 | 0.667 |

All six regularisation strengths gave the same picture. The model's answer was "near the usual" for essentially every video.

## What this means
- Titles, their wording and the weekday carry almost no information about which of a channel's videos does better, **in this data**.
- Caveats that limit what the data can say, not proof that title cannot matter: every video here already reached the trending page (the sample is only winners, so differences between a channel's videos are small and dominated by news timing); there is no duration, hour, thumbnail or first-seconds information; the data is from 2017–2018 and contains no Shorts.
- A model that says "near your usual" for everything would mislead on the Publish page, so it is not shipped.

## What would be needed for a model that might work
Data that is not only winners and that includes length and posting time: for example a channel's complete upload list, with Shorts. The trainer, converter and `/analytics/predict` page line are ready; once such a table exists, run `prepare_training_csv.py` then `train_performance_model.py` and it will print the same table. The descriptive layer (engagement rate, views per day, comparison with your own earlier videos, comment reading) is unaffected and works today.
