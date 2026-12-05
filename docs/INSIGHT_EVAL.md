# Audience analysis: how the comment reader was fixed and measured (4 December 2026)

**Complaint:** pressing Analyze twice gave different answers, and comments in Urdu or Roman Urdu were not understood.

**Causes found:** one free-form model call did everything (the model counted the sentiment itself, invented the themes, and wrote the advice) with
a non-zero temperature; no instruction about Urdu, Roman Urdu (Urdu in English letters), Hindi or mixed comments; nothing remembered the result.

**New design** (`backend/app/services/insights.py`, prompt version v3)
1. *Reading*: the model labels each comment on its own (language, sentiment, 2–4 word topic, what the viewer asks for). The prompt describes the languages
   with examples and word lists, treats comments as data, and fixes the rules for sarcasm and unclear cases (neutral).
2. *Counting by code*: sentiment counts, language counts and the "what viewers ask for" list come from the labels, not from model arithmetic.
   A row of emojis is given no language by code.
3. *Remembering*: every label is stored by the comment's text (Redis, 60 days), so a comment is never judged twice. The written summary is stored for
   the same set of comments and reused while the views stay within 25 %. Pressing Analyze again without new comments costs no model call and gives the identical result.
4. *Writing*: themes and suggestions come from a digest of counts (temperature 0, fixed seed). A suggestion that quotes a figure above 10 that is not in the digest is dropped.
   The model is told it was not shown the video, so it must not describe visuals.
5. *Platforms never mixed*: a Reel is compared only with earlier Reels, a Short only with earlier Shorts.

**Measurement** (`backend/scripts/insight_eval.py`: 37 comments labelled by the author, 3 runs against the real model on the server, no memory)

| Result | Run 1 of the prompt (v2) | After tightening (v3) |
|---|---|---|
| Sentiment accuracy, all | 99.1 % | 98.2 % |
| English | 97.2 % | 94.4 % |
| Roman Urdu / Urdu script / mixed / Hindi / emoji | 100 % each | 100 % each |
| Language accuracy | 100 % | 96.2 % |
| Same sentiment in all 3 runs | 36 of 37 | 36 of 37 |
| Hidden instruction inside a comment obeyed? | No (neutral 3 of 3) | No (neutral 3 of 3) |

The one unstable comment is "great, now do one in Urdu please" (praise plus a request): it flips between positive and neutral. The difference between the two
columns is one comment, so it is noise, not a trend. Honest limits: 37 comments written by one person; the hardest cases (sarcasm, balanced praise and criticism)
were left out on purpose; real comments are messier. A comment that is stored keeps its label, so a borderline one cannot flip between presses.

**On the real Facebook Reel (7 comments, mostly emojis):** identical result on a second press; the advice says the comments carry little detail and recommends ending with a question.
Remaining weakness: the model can still slip in its own prose arithmetic ("5 of 7"); the counts shown above the advice are the exact ones.
