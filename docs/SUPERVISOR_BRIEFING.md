# Clipify: briefing for the supervisor (plain language, 4 December 2026)

Say it in this order: **what it does → what is smart in it → what we built ourselves → how we checked it → what it cannot do.**
Everything below is true of the running system today. Where a number is given, it was measured, and the source is named.

## 1. One sentence

Clipify turns an idea into a finished short video (script, voice, pictures, captions, thumbnail), publishes it to **YouTube Shorts and Facebook Reels**, then reads
the numbers and the viewers' comments and tells the creator what to do next.

## 2. What a person can do, in the order they do it

1. **Sign in** with Google (with optional two-step verification). They can delete their account and all data themselves.
2. **Pick an idea.** Type a topic, or get 20 trending ideas for **their own country** (new: Pakistan, US, UK, India and others). Unsafe topics are refused.
3. **Script and hooks.** The system writes the script in the style they choose and offers three opening lines.
4. **Voice and music.** Many voices, speed control, background music and sound effects.
5. **Video.** Matching clips are found, cut to the speech, captions are added in time with the words. A one-minute video takes about two minutes.
6. **Thumbnail.** Several designs are made, each one checked for readability and for matching the topic. They can be edited in the **Image Studio**.
7. **Publish** to YouTube and to a Facebook Page, now or scheduled, with the visibility they choose.
8. **Analytics.** Views, likes and comments for each platform side by side, what viewers say (in English, Urdu or Roman Urdu), and what to change next time.

Also: templates, brand kit (colours, logo), share links, "repurpose" (cut a long video into clips), a phone-installable app.

## 3. The models and what we did to each one

We did not build a language model from nothing, and nobody expects a student project to. What matters is **which tool was chosen, why, what we added around it, and how we know it works.**

| Job | Model or tool | Where it comes from | What we did on top |
|---|---|---|---|
| Writing: scripts, hooks, ideas, captions, translations, reading comments | A large language model (Groq-hosted open model, with Google Gemini as automatic backup) | Used as supplied | Wrote and tuned the instructions for each task; added safety rules and a topic filter; made it fall back to the second model when the first is busy; fixed a case where it returned nothing; added checks on every answer |
| Voice | Free Microsoft neural voices, and an offline open-source voice (Kokoro) | Used as supplied | Added retry and a "race two requests" method because the free service sometimes stalls; measured it |
| Subtitles timing | Whisper speech-to-text (base size, runs on our own server) | Open source | Used to time every word so captions follow the voice |
| Pictures for thumbnails | An image model (Flux) and Pexels stock photos | Used as supplied | Built the "topic scene" design; added a **picture-to-topic check (CLIP)** so a thumbnail about "oceans" is not a random face |
| Picture-to-topic check | CLIP (OpenAI's open model) | Used as supplied | Wrote the scoring and ranking rules around it |
| Talking presenter (optional) | Wav2Lip lip-sync | Open source (non-commercial licence, stated) | Wired it in, slowed-down mode, fallback when no face is found |
| **Title-strength score before publishing** | **A model we trained ourselves** (decision trees) | **Trained by us** on the public YouNiverse research dataset: details and credit in section 9 | Trained and tested it on channels it had never seen. The result is modest (rank correlation 0.158), so the app shows "Title strength: Nth percentile", never "you will get X views", and later compares its guess with what really happened |
| **Reading viewer comments** | The language model, with a method we designed | Used as supplied | Rebuilt this week (section 4) |

Short version for the supervisor: **one model trained by us, several open models chosen and combined, and the rest of the work is the engineering around them: instructions, checks, speed, fallbacks and measurement.**

## 4. The audience analysis, and why it is now trustworthy

**Problem we found ourselves:** pressing "Analyze" twice gave two different answers, and Urdu and Roman Urdu comments (Urdu typed in English letters, very common) were misread.
**Cause:** the model was doing everything in one go, with some randomness, and nobody had told it about those languages.
**What we did:**

1. The model reads **each comment separately** and labels it: language, positive / neutral / negative, topic, what the viewer asks for.
2. **Ordinary code does the counting**, not the model, so the totals always add up.
3. Every comment's label is **remembered**, so the same comment is never judged twice. The same comments give the same analysis every time.
4. The advice is written only from those counts. Any made-up figure is thrown away. The model is told it never saw the video, so it cannot invent what the video looked like.
5. A Facebook Reel is **never compared with YouTube numbers** (the platforms count differently). Each is compared with the person's own earlier videos on the same platform.

**How we checked:** 37 comments labelled by hand (English, Urdu script, Roman Urdu, Hindi, emoji, spam, and one comment that tried to give the system orders), run three times on the real model.
**Result:** 98–99 % correct, 96–100 % on language, a hidden instruction was ignored 3 times out of 3. Write-up: `docs/INSIGHT_EVAL.md`.
**Honest limit:** 37 comments is a small test, and we left out sarcasm on purpose. It works on clear cases in these languages; it does not prove perfection on every comment.

**Why the Facebook numbers were zero earlier (a good story, it shows real debugging):** Clipify had never asked Facebook for permission to read statistics and comments, and a Disconnect button used to delete the video's records. Both fixed and verified on a real Reel (18 views, 3 likes, 7 comments, average watch time 61 seconds).

## 5. What makes Clipify different from the many similar tools

- **Both platforms in one place, with honest side-by-side numbers.**
- **Local trends**: ideas follow the creator's own country, using YouTube's own "most popular" chart for that country.
- **It checks itself**: a table of "what we predicted" against "what happened", and it says "too early" or "not enough videos" instead of pretending.
- **Thumbnail coach**: plain-language advice (text too small for a phone, too many words, face cut off, off-topic) with a real-size phone preview.
- **Understands how Pakistani audiences write**: Urdu, Roman Urdu and mixed comments.
- **Safe by design**: topic filter, comments treated as data and never as instructions, delete-my-data.

## 6. The image-editing question

**First, a correction you can use:** we **do** have image editing. The **Image Studio** is a layered editor: text, shapes and pictures on layers; brightness, contrast, colour and blur; four one-click looks; automatic person cut-out for thumbnails; and the coach that scores the result. **New (4 December): a Magic Editor inside the Studio.** Select a picture layer, press "Magic edit", then **click an object** (or paint over it) and either **remove it** (the gap is filled in to match the background), **pull it out to its own layer** (so it can be moved or resized, with the gap filled), or **copy it to its own layer**. It uses two open models running on our own server: **MobileSAM** (finds the edges of what you clicked) and **LaMa** (fills the gap). Each result can be undone.
What we did **not** build is a full Canva-style design suite (poster and brand-page templates, drag-and-drop for every format). Clipify does have ready-made **video** templates (section 6b), and we do not paint new things **into** the picture the way Canva's generative fill does (that needs a large model on a GPU). Instead, **Add an object** asks the image model for the object on a plain background, cuts it out automatically and adds it as its own layer, which you can move, resize and adjust to match. (Built on 4 December; check it on the live server before showing it.)

**The honest reasons, which are strong enough on their own:**

1. **Different product.** Clipify's job is video from an idea to published, plus learning from the results. A general design suite is a separate, huge product (Canva has thousands of staff); copying it would give a worse Canva and a weaker Clipify.
2. **Where the value is.** In short video, the thumbnail is one small step. We put the effort into what a general editor cannot do: it **knows the video's topic, checks the picture against it, scores readability and shows the phone-size view.**
3. **Evaluation rule.** The supervisor's rule is that each feature must work end to end and be explainable and defensible. A half-finished design suite would break that rule; a smaller editor that fully works does not.
4. **Time and risk.** With a fixed deadline, adding a large editor would have meant less testing of the parts that publish real videos to real accounts.
5. **Future work, honestly stated:** true generative fill (painting new things into the scene with matching light and shadow), more shapes and templates.

**How well the Magic Editor works (measured on our own thumbnails and frames, 30 test edits, looked at by eye, not a formal score):** small or medium objects on walls, floors, glass, blurred or plain backgrounds come out clean; faces, hands and text are filled poorly; very large areas come out soft or dark; one click sometimes selects only part of an object (add another click). The screen says this. Edits take 5 to 9 seconds each. Use a clean example in the demo (for example removing the instrument on the wall, or the person behind the speaker).

Do **not** say anything bigger than this (for example claims about patents, legal problems or the impossibility of the feature). They are not true, the committee can ask to see the code, and the evaluation asks students to state honestly what was built and how. A plain, true answer is also the one that ends the question.

## 6b. The three things asked for on 4 December (templates, several accounts, edit and reuse)

Built on 4 December. Checked with the automated tests and on screen against fake data. **Not yet run on the live server** (it was stopped to save cost), so try each one there before showing it.

1. **Ready-made video templates (like Canva's, for Shorts and Reels).** The Templates page now opens with eight ready-made formats: six for YouTube Shorts (5 Facts Countdown, Story Time, Daily Motivation, Breaking News, How-To in 30 Seconds, Mystery Files) and two for Facebook Reels (Did You Know?, Product Spotlight). Each one fixes the script shape, voice, music, colour look, caption font and position, cut style and sound effect. Hovering a card plays a small preview of the look. Press "Use this template", type a topic (an example is filled in), press "Make my video", and Clipify writes the script, records the voice and builds the video in one go (about 3 to 4 minutes). Then the video can be published, have a scene changed, or get a thumbnail. *Honest limit:* the hover preview imitates the look (colours, caption font and pacing) with sample words. It is not a rendered sample video.
2. **Several YouTube channels and Facebook Pages, kept apart.** The Accounts page lists channels and Pages separately, each with how many videos went to it and when the last one did. "Add another channel" opens Google's account chooser. On Facebook, the user ticks the extra Page on Facebook's own screen. Every published video now shows the channel or Page it went to (in History and in Analytics). Analytics has a filter to see one account at a time. Each video is compared only with earlier videos **on the same channel or Page**, because different accounts have different audiences.
3. **Edit an earlier video and reuse it.** Every finished video has an "Edit & reuse" button (in History, Analytics, Projects and the project's version page). It reopens the video in Video Assembly with a note saying where it was already published. The user can change any scene, then publish to the same account again or to a different channel or Page. The version that was published before is kept.

**Also added the same night, so the parts fit together as one loop (idea → video → publish → learn → next idea):**

- **"Make this next" (Analytics).** Next to each thing viewers asked for, and under the tips for the next video, one click starts a new video. The topic is filled in, and the viewer request or tips are placed in the Script Engine's instructions box. Both can be edited.
- **"Ready to publish?" (Publish page).** The existing policy check now also says whether there is a finished video and whether a thumbnail was chosen. It is one list of problems, warnings and good points, in one place.
- **Templates behave the same everywhere.** A video template picked through "Go step by step" or through New Project keeps its script shape and its caption and cut look, the same as "Make my video".
- **Sidebar regrouped in the order the work happens:** Start (Templates, Repurpose), Make a video (the six steps in order), Design (Thumbnail Studio, Brand Kit), Manage.

## 7. Questions she may ask, with short true answers

- **"Did you train a model?"** Yes, one: a title-strength model, trained on 231,249 videos from a public research dataset and tested on channels it had never seen. It is modest, and the app says so. The others are open models we chose and engineered around.
- **"Which AI tools did you use to build it?"** Claude Code helped write code; every change was tested (373 automated tests) and checked on the live server.
- **"How do you know the comment analysis is right?"** Hand-labelled test set, three runs, 98–99 %; and the same comments always give the same answer now.
- **"Does it really publish?"** Yes: real videos on a real YouTube channel and a real Facebook Page; the Reel link opens for other people.
- **"What does it cost to run?"** One small cloud server, free tiers of the AI services; the app has limits (for example uploads per day) and shows them.
- **"What are the weaknesses?"** The view estimate is modest; the free voice service sometimes slows down; the Google sign-in shows an "unverified" screen until a custom domain is bought; Facebook posts from an app need Meta review before strangers can use the permissions, so for the demo it runs under the owner's own accounts.

## 8. Her standing comment ("add something innovative, make it stand out") and the answer

**Say this (about 45 seconds):**

"Ma'am, all eleven modules of the SRS are complete and working end to end, and we have tested them on a live server with a real YouTube channel and a real Facebook Page.
Since you asked us to go beyond that, we added things the requirements did not ask for. First, a model we trained ourselves on a public research dataset of 231,249 YouTube videos that scores how strong
a title is before publishing, and a table that later checks its guess against what really happened. Second, trending ideas for the user's own country. Third, an audience
analysis that reads viewers' comments in English, Urdu and Roman Urdu and gives the same answer every time, measured at 98 to 99 percent on our test set. Fourth, YouTube and Facebook results
side by side for the same video. Fifth, a thumbnail coach inside the image studio. We also found and fixed our own problems, for example the Facebook numbers showing zero, and we
are using the remaining days on a controlled set of instructions for every AI step and one more trained model. We are happy to show any of it live."

**Beyond the SRS (all built, deployed and checked):** self-trained title-strength model and its prediction-against-actual table; country-based trends (YouTube's own most-popular chart);
Urdu / Roman Urdu comment analysis with remembered labels; both platforms side by side with same-platform comparison; thumbnail coach and picture adjustments in the Studio;
topic-matched thumbnail design with a picture-to-topic check; YouTube visibility choice; phone-installable app; delete-my-data; speed work (render 348 s to about 111 s on a 66 s video).

**Still to be improved (say "next", not "done"):** one shared, tested instruction set for every AI step; a second trained model (title scorer and a fast hook scorer);
a weekly content calendar; queue-time estimate and a status panel; later: reply-to-comments assistant, a custom domain (removes the "unverified" Google screen), Meta app review so
other people can connect Facebook, more languages and A/B thumbnail testing.

**Do not claim:** that every SRS line was re-tested today (the last full vertical review was 3 December; Facebook and the analytics loop were closed on 4 December); that the title
model is accurate (it is modest and the app says so), or that it predicts views; that Clipify beats other products (say it is more useful for local audiences and checks itself).


## 9. The "231,249 videos" claim, explained so it can be defended line by line

- **What it is:** metadata of 231,249 real YouTube videos (title, length, upload date, view count), from **2,328 channels**. We did not collect it ourselves. It is the public research dataset **YouNiverse** (EPFL, Ribeiro, Horta, West and others; Zenodo record 4650046), licence **CC BY 4.0**: free to use if credited, and the Publish page credits it.
- **How we chose 231,249:** the file holds many more. We kept up to 120 random videos per channel and only channels with at least 20 videos, so no giant channel dominates.
- **What "real" means:** these are real videos with the views they really earned (flops included). It does **not** mean our own videos or Shorts. The data was collected in October 2019, before Shorts existed.
- **What the model learns:** whether a title (length, a number, a question, "how to", opening word, common words) and the upload weekday go with **more or fewer views than that same channel usually gets for a video of that age**. Comparing a channel with itself removes the biggest unknown, how large the channel is.
- **How we tested honestly:** five rounds where **whole channels** were kept out of training and used only for testing, so the model is judged on channels it never saw. We also compare against a "do nothing, always say the usual" guess.
- **Result:** rank correlation **0.158** (0 = guessing, 1 = perfect) and a small error improvement over guessing. That is a **weak but real signal**: titles the model likes do better on average, but for one video it is often wrong. This is why the app shows "title strength percentile", not a views forecast.
- **What it cannot do:** see the picture, the first seconds, the voice, or the moment; and what it learned about video length does not transfer to Shorts (the app ignores length).
- **A first attempt failed and was not shipped:** a 40,727-video "trending" dataset gave no signal (0.034), because every video in it was already a winner. We kept that result as evidence that we test before we claim.
- **How it will improve:** each publish now stores the video's inputs next to the views it later earns, so Clipify builds its own small, correct dataset (Shorts, our own audience). We will not train on it until it holds enough videos.
- **If asked "is that a lot?":** it is a respectable amount for a student project, but the honest point is the careful testing, not the size.
