# Your steps, one at a time (updated 3 December)

Do one step, send me the answer, stop. **Send me** says the only thing I need back.
Evaluation is **7 to 11 December**. The order below is the order of importance.

## Already done
- Google login set to **In production** (project CLIPIFY Auth, account javeriazulfiqar45@gmail.com)
- YouTube reconnected, and a video published from your phone

---

## Step 1. Your supervisor's requirements (30 minutes, no server)
Dr. Najmun Nisa's message asks for four things from **each** student. Open
`/Users/macair/Desktop/Clipify-FYP-Documents/CLIPIFY_Evaluation_Pack.md` and:

1. **Submit your CV** on the FYP Portal. It is mandatory and goes into the Graduate Directory. (Ahsan too.)
2. **Part 3 of the pack, "Use of LLMs".** Fill every **[FILL IN]** with the truth: which tools you each used, for what. Do not guess.
3. **Part 6, question 13, "Who did what?"** Write down your own parts and Ahsan's parts. Git shows only your name as author, so be ready to explain how the work was shared.
4. Pick **two features** and trace each one from the screen to the data using the table in Part 5, with the code open. Do it once out loud.

**Send me:** the filled-in Part 3 text if you want me to check the wording (I will not change facts).

---

## Step 2. Backup AI key, so scripts cannot fail on demo day (5 minutes)
**Why:** the free AI service has a daily limit. When it runs out, script writing fails for everybody. A second free provider takes over automatically.

1. Open https://aistudio.google.com/apikey in Chrome (any Google account).
2. Click **Create API key**, then copy it.
3. On your Mac, open **TextEdit**, paste the key as the only thing in the file, and save it as `gemini_key.txt` on your Desktop. Plain text format.
4. Tell me **"key saved"**. I will read the file, put the key on the server, test it, and then you can delete the file.

Do **not** paste the key into this chat.

**Send me:** "key saved".

---

## Step 3. Phone check of the new captions (10 minutes, server is on)
1. On your phone open https://65.2.157.71.nip.io, make a new 30-second video on any topic.
2. Check: the caption sits **above** YouTube's channel name and title (it was on top of them before); buttons stay at the bottom; "Your previous videos" starts closed; the thumbnails show "Best match" and "On topic".
3. On the Publish page you can now choose **Unlisted, Public or Private**. Leave it on Unlisted.

**Send me:** one screenshot of the finished video playing, or "fine".

---

## Step 4. Facebook (40 minutes, optional but it is the one gap)
Facebook publishing is built but has never been run, because no Facebook app exists. If you skip this, say "implemented, not verified" in the evaluation.

1. Open https://developers.facebook.com and sign in. Accept the developer terms if asked.
2. **My Apps → Create app.** Name: `Clipify`. Contact email: javeriazulfiqar45@gmail.com.
3. Choose the use case **"Manage everything on your Page"** (or the closest option named for Pages). Create the app.
4. In the app dashboard go to **Facebook Login → Settings** and add this under **Valid OAuth Redirect URIs**:
   `https://65.2.157.71.nip.io/accounts/facebook/callback`
   Then save.
5. **App settings → Basic:** note the **App ID** and click **Show** beside **App Secret**.
6. **App roles:** your own Facebook account should be an **Administrator**. While the app is in Development mode only people with a role can use it, which is fine for the demo.
7. You need a Facebook **Page** (not a personal profile) to post Reels to. If you do not have one: Facebook menu → Pages → Create new Page.
8. Save the **App ID** on the first line and the **App Secret** on the second line of a plain text file `facebook_keys.txt` on your Desktop. Tell me **"facebook saved"**. Do not paste them into this chat.
9. I put them on the server, restart, and we connect your Page and publish one Reel together.

If a screen looks different from what I describe (Meta changes its menus often), send me a screenshot of that screen.

**Send me:** "facebook saved", or a screenshot of the screen where you got stuck.

---

## Step 5. Quick checks (5 minutes each, server on)
- **Analytics against YouTube Studio:** write down views, likes, comments for the video you posted, in both places. **Send me:** both sets of numbers.
- **Voice:** listen to three voices on the Voice page. **Send me:** the name you prefer.
- **Thumbnails:** on the next 10 videos, tap the thumbnail you would really post, ignoring the "Best match" badge. The app counts how often you agree. **Send me:** "done".

---

## Step 6. Decisions (30 seconds each)
- **Bigger AWS server:** AWS refused because your account is on the **free plan**; bigger servers need you to upgrade the plan, and that costs real money. My advice is to **skip it** and keep demo videos to 30 to 45 seconds. **Send me:** "skip" or "upgrade".
- **GitHub:** 32 commits are only on your Mac. Say **"push to GitHub"** whenever you want them uploaded (it is a private repo). Nothing is pushed until you say so.
- **Second YouTube account** (optional): connect a different channel and publish one test video. **Send me:** "worked".

---

## Before the evaluation (day before)
- [ ] Server running from the evening before; one finished video ready as a fallback
- [ ] CV submitted; Part 3 and question 13 filled in by each of you
- [ ] Rehearse the 10-minute demo once with a timer (script is at the end of the pack)
- [ ] No extra test videos on the day (they use the free AI limit)
- [ ] Tell the examiners: on Google's sign-in screen click **Advanced → Go to Clipify**

A fresh database backup is saved at `/Users/macair/Desktop/Clipify-FYP-Documents/backups/`.

When you are completely finished: tell me **"stop the server"**.
