"""Compare the OLD hook prompt with the NEW one (craft rules) on the 12 fixed explainer scripts. Run inside the app container:

    docker compose exec -T -e PYTHONPATH=/app -w /app app python3 -u scripts/hooks_eval.py [--out file.json]

Metric: share of hooks that plain code flags as weak (ad clichés, filler start, shouting, too long) and mean hook length in words.
LIMIT: the new prompt is told about the same habits the check looks for, so a lower weak rate shows the model follows the
rules, NOT that the hooks are better. Whether a hook is good needs people (or retention data). The hooks are saved so they
can be read and rated.
"""
import argparse
import asyncio
import json
import statistics
import sys
import time

sys.path.insert(0, ".")
from app.routers import script as sc  # noqa: E402
from app.services import consistency, hooks as hk  # noqa: E402

DATA = "scripts/data/footage_eval_scripts.json"
TAIL = """
Write exactly 3 alternative opening hooks (each 1-2 spoken sentences, strong in the first 3 seconds) that could replace the script's opening.
{rules}
Respond in this EXACT format and nothing else:

HOOK_1:
[first hook]

HOOK_2:
[second hook]

HOOK_3:
[third hook]"""


def prompt(topic: str, script: str, rules: str) -> str:
    return (f"You are an expert short-form video hook writer.\n\nTopic: {topic}\nPlatform: YouTube Shorts\nTone: casual\nLanguage: English\n\n"
            f"The video script (for context — do not rewrite it):\n{script[:1500]}\n" + TAIL.format(rules=rules))


async def main(out):
    rows = [r for r in json.loads(open(DATA).read()) if r.get("kind", "explainer") == "explainer"][:12]
    res = {"old": [], "new": [], "new_with_retry": []}
    for r in rows:
        for arm in ("old", "new"):
            rules = "" if arm == "old" else "\n" + hk.HOOK_RULES + "\n" + hk.SPOKEN_STYLE + "\n"
            p = prompt(r["topic"], r["script"], rules)
            raw = await sc.call_groq(p)
            hooks = [consistency.speakable(h) for h in sc._parse_hooks(raw)]
            res[arm].append({"topic": r["topic"], "hooks": hooks, "weak": [hk.weak_hook(h) for h in hooks]})
            if arm == "new":
                weak = hk.problems(hooks)
                final = hooks
                if weak and len(hooks) == 3:
                    retry = await sc.call_groq(p + "\n\nIMPORTANT — fix these problems from your previous attempt: " + "; ".join(weak) + ".", temperature=0.6)
                    better = [consistency.speakable(h) for h in sc._parse_hooks(retry)]
                    if len(better) == 3 and len(hk.problems(better)) <= len(weak):
                        final = better
                res["new_with_retry"].append({"topic": r["topic"], "hooks": final, "weak": [hk.weak_hook(h) for h in final]})
            await asyncio.sleep(2)
        print("done", r["topic"], flush=True)
    summary = {}
    for arm, items in res.items():
        hs = [(h, w) for it in items for h, w in zip(it["hooks"], it["weak"])]
        summary[arm] = {"hooks": len(hs), "weak": sum(1 for _, w in hs if w), "weak_rate": round(sum(1 for _, w in hs if w) / max(len(hs), 1), 3),
                        "mean_words": round(statistics.fmean(len(h.split()) for h, _ in hs), 1) if hs else None}
    print(json.dumps(summary, indent=1))
    if out:
        open(out, "w").write(json.dumps({"summary": summary, "results": res, "date": time.strftime("%Y-%m-%d")}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out")
    asyncio.run(main(ap.parse_args().out))
