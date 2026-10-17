# GPU and hosted-inference platforms — comparison and recommendation

Checked 2026-10-17. **Verified** = read on the vendor's own page or measured by us. **Reported** = only seen on third-party
pages; confirm in the vendor's console before relying on it. Prices and free quotas change; nothing here is a quote.

## 1. What we actually need
| Workload | Needs a GPU? | Where it stands |
|---|---|---|
| CLIP footage evaluation | No (base model: 12 pictures/s on the 2-vCPU server); a GPU helps the larger judge | done, see `BENCHMARK_GUIDE.md` |
| Thumbnail experiments / image generation | Yes for diffusion-class models (FLUX / SDXL) | uses Pollinations and Hugging Face Spaces today |
| Animation / avatar experiments | Yes for neural talking-head or image-to-video | Wav2Lip ONNX runs on CPU (slow) |
| Video generation | Yes, large GPUs | free Hugging Face Space (LTX-Video) with a small daily quota |

## 2. Platforms
| | Free access | GPU | Limits | Can it serve a live API? | Facts |
|---|---|---|---|---|---|
| **Kaggle Notebooks** | free | P100 or 2 × T4 (we got 2 × Tesla T4, 15 GB each, **verified**) | about 30 h/week GPU quota and 12 h sessions (**reported**; the quota floats and is shown in the account); phone verification needed for GPU and internet; secrets via Add-ons → Secrets | **No** (sessions end, no stable address) | Used for the footage benchmark |
| **Google Colab** | free tier | GPU not guaranteed, type varies | sessions ≤ 12 h, idle timeout, unpublished usage limits; **hosting web services is disallowed** (official FAQ, **verified**). Paid: Pro ≈ $9.99/month for 100 compute units, pay-as-you-go $9.99 per 100 units (**reported**) | **No** | Fine as a backup notebook |
| **Lightning AI Studios** | free plan, reported ≈ 15 monthly credits (≈ 80 spot GPU hours) with phone verification | T4 / L4 … (**reported**) | **Unverified: the official pages refused our request** | Possible (paid) | Check the pricing page before using |
| **Modal** | Starter plan: **$30/month free compute** (**verified** on modal.com/pricing); pay-as-you-go beyond; a workspace budget can cap spend | T4 $0.000164/s (≈ $0.59/h), L4 $0.000222/s, A10 $0.000306/s, A100-40GB $0.000583/s (**verified**) | 10 concurrent GPUs on Starter; card requirement not stated on the page | **Yes** (built for web endpoints and functions) | The only one of the four built to host inference |
| *Hugging Face Spaces (already used)* | free | ZeroGPU quota (≈ 4 min/day in our tests) | tiny quota, queues | Yes, but unreliable on the free tier | Current provider for FLUX and LTX |

## 3. Recommendation (two separate goals)
1. **Research and evaluation → Kaggle.** Free, reproducible notebook with secrets support; already used successfully. Keep
   Colab as a backup. A notebook is never part of the live application.
2. **Application integration → none yet.** The one measured need (CLIP re-ranking) runs on the existing server CPU at an
   acceptable cost, so no GPU service is justified today. If a GPU model later proves necessary (thumbnail diffusion,
   avatar animation), **Modal** is the candidate: our backend would call it over HTTPS with a timeout, a spend cap and a
   fallback to the current pipeline. Do not migrate before an experiment shows a quality gain worth the cost.

## 4. Likely costs if we ever used Modal (arithmetic, not a quote)
A T4 at $0.000164/s costs about $0.0098/minute. A 5-second GPU job ≈ $0.0008. The free $30/month would cover roughly
50 GPU-hours of T4 time, far more than a demo needs; the risk is a loop or an unbounded user action, so a budget limit and a
per-user rate limit are required before any public use.

## 5. Kaggle set-up that worked (for the next person)
1. kaggle.com → sign up → Settings → verify phone.
2. Datasets → New Dataset → upload `clipify-freeze.zip` as **Private** (it holds photographers' pictures).
3. New Notebook → import `docs/kaggle/footage_score_kaggle.ipynb` → right panel: *Add Input* → Datasets filter → add the
   dataset; Session options: Accelerator **GPU T4 ×2**, Internet **On**.
4. Run all, download the JSON from the Output tab. No tokens are needed; if a key is ever needed, put it in Add-ons →
   Secrets and never in the notebook text, chat or Git.
Gotcha met on the way: the *Add Input* window defaults to "Your Work" (notebooks); switch the filter to **Datasets**.
