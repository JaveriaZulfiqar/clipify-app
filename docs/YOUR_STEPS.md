# Your steps, one at a time

Do one step, send me the answer, stop. You never need to do two things at once.
Everything marked **Send me** is the only thing I need back. Steps 1 to 6 are the ones that matter for your demo. Steps 7 to 10 can wait.

---

## Step 0. Wake the server (only when you are about to do steps 2 to 5)

The server is stopped so it costs nothing. Steps 2 to 5 need it on.

1. Tell me: **"start the server"**.
2. I start it and reply when the site opens (about 2 minutes).

When you are completely finished: tell me **"stop the server"**.

---

## Step 1. Google: set the login to "In production" (5 minutes, no server needed)

**Why:** while Google calls the app a "Testing" app, YouTube logins expire after 7 days and you have to reconnect. Production stops that.

1. Open this in Chrome, signed in as the Google account that owns your projects:
   https://console.cloud.google.com/auth/audience?authuser=1&project=project-cc0a3157-4ece-4118-869
2. Look at the page:
   - It shows **Publishing status** → this is the right project. Go to 3.
   - It says **"not configured yet"** → wrong project. Open the second link instead and look again:
     https://console.cloud.google.com/auth/audience?authuser=1&project=project-24ace2b0-d9f5-4146-b48
   - Neither works → send me what you see. Do not click "Get started": that would create an empty setup in the wrong place.
3. If the status says **Testing**: click **Publish app**, then **Confirm**.
4. If it already says **In production**: nothing to do.
5. Next time you connect YouTube in Clipify, Google may show "Google hasn't verified this app". That is normal. Click **Advanced**, then **Go to Clipify (unsafe)**, then allow.

**Send me:** which of the two links worked, and whether the status says Testing or In production.

---

## Step 2. Phone check (10 minutes, needs the server)

**Why:** I can test everything except how it looks and feels in your hand.

1. On your phone open https://65.2.157.71.nip.io and sign in.
2. Make a new video: type any topic, choose about 30 seconds, and go through the steps to the video.
3. While you do, look at these five things:
   1. The big buttons (Next, Generate) stay at the **bottom** of the screen. You do not scroll up to find them.
   2. On the topic page, **"Your previous videos"** starts closed.
   3. In the finished video, the captions are **above** the YouTube buttons, not touching them.
   4. The video and the voice are in step (words match the mouth of the sound).
   5. On the Export page, the thumbnails show a **"Best match"** badge and an **"On topic"** number.
4. Take a screenshot of anything that looks wrong.

**Send me:** the screenshots, or the words "all five fine".

---

## Step 3. Thumbnails: pick by hand 10 times (10 minutes, needs the server)

**Why:** this gives the real accuracy number for "the app recommends the best thumbnail". I can only measure it from your choices.

1. Make or reuse videos so that you reach the thumbnail picker 10 times (a new set of candidates each time counts).
2. Each time, **ignore the "Best match" badge**: tap the thumbnail you would really post.
3. Do not overthink it. Your first instinct is what I want.

The app counts by itself how often your choice was the recommended one. I read it from the server.

**Send me:** just "done". I will read the count.

---

## Step 4. Analytics: compare with YouTube (5 minutes, needs the server)

**Why:** to prove the numbers in Clipify are the real ones.

1. Open YouTube Studio for the video you already posted. Write down: views, likes, comments.
2. Open Clipify, the Analytics page, for the same video. Write down the same three numbers.
3. They can differ by a few minutes of delay. The shares and watch time numbers lag 1 to 2 days, that is normal.

**Send me:** both sets of numbers, for example "Studio: 12 / 2 / 0. Clipify: 12 / 2 / 0".

---

## Step 5. Pick the default voice (5 minutes, needs the server)

1. On the voice step, play a short sample of each voice (try at least three).
2. Pick the one you would want to listen to every day.

**Send me:** the name of the voice.

---

## Step 6. Decision: try the bigger server? (30 seconds)

Right now a 66-second video takes about 111 seconds to render, plus about 40 seconds for the voice. That is over your 2-minute goal.
A bigger server (8 CPUs, about $0.36 per hour) should be about twice as fast. I have not measured it.

If yes: I stop the server, change its size, measure for about 30 minutes, then change it back. The address and the firewall stay as they are. Cost is well under a dollar.

**Send me:** "yes, try it" or "no".

---

## Step 7. YouTube: verify the channel phone number (5 minutes, optional but needed for thumbnails)

**Why:** YouTube only accepts custom thumbnails from channels with a verified phone number.

1. Open https://www.youtube.com/verify while signed in to the channel you publish to.
2. Enter your phone number, get the code by SMS, enter it.

**Send me:** "verified".

---

## Step 8. Second YouTube account (10 minutes, needs the server, do after Step 1)

**Why:** proves Clipify works for someone who is not you.

1. In Clipify, Accounts page, click connect YouTube while signed in to a **different** Google account with its own channel.
2. Publish one short video to it, with the title "test".
3. Open YouTube and check it arrived. Delete it afterwards if you like.

**Send me:** "worked" or a screenshot of the error.

---

## Step 9. Facebook (30 to 40 minutes, optional, do last)

Facebook publishing has never been tested because the app does not exist yet. If your viva does not need it, skip this and say in the report that only YouTube was tested.

1. Open https://developers.facebook.com and sign in with your Facebook account. Accept the developer terms if asked.
2. **My Apps**, **Create App**. Name it "Clipify". Choose the use case **Other**, then the type **Business**.
3. In the app, **Add product**: **Facebook Login for Business** (or **Facebook Login**).
4. In its settings, add this as a valid redirect URI:
   `https://65.2.157.71.nip.io/accounts/facebook/callback`
5. **App settings, Basic**: copy the **App ID** and the **App Secret** (click Show).
6. **App roles**: make sure your own Facebook account is Administrator. While the app is in Development mode only people with a role can use it, which is fine for a demo.
7. You need a Facebook **Page** (not a profile) to post Reels to. If you do not have one, create it from the Facebook menu, Pages.

**Send me:** only "app created". Do **not** paste the secret into chat. I will tell you the exact file on the server where it goes, and you or I add it there.

---

## Step 10. GitHub (when you decide)

22 commits are saved only on your Mac. They are safe, but not on GitHub.
When you want them pushed, say **"push to GitHub"**. I will not do it before that.

---

## Order if you only have an hour

Step 1, Step 2, Step 6, then stop. Everything else can wait for another day.
