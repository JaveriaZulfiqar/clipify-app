"""A default shape for each script style. Videos made from a template came out clearer and better paced than videos made from a
plain topic, and the difference was this: a template tells the script writer how to lay the script out (see the 0022 migration's
script_format), while a plain topic only said "Style: listicle". These are the same kind of instructions, written to work at any
length, used only when the person gave no instructions of their own."""

SHAPES = {
    "listicle": "A numbered list. Open with a one-line hook that says how many points are coming, give each point a number and one or two "
                "short sentences, put the most surprising point last, and end with a question that invites comments.",
    "storytelling": "One short story told in order: the situation, the problem, the turning point, and a twist or lesson in the last line. "
                    "Simple spoken words, one idea per sentence.",
    "news": "News-bulletin style: the headline in the first sentence, then who, what, where and when in plain words, then why it matters, "
            "then one line on what happens next. No opinions and no invented numbers.",
    "educational": "Teach one thing clearly: open with the question the video answers, explain it in short numbered steps or parts "
                   "(one sentence each), give one everyday example, and finish with a one-line summary the viewer can remember.",
    "motivational": "One motivating idea only. Start with a bold one-line statement, explain it in a few short sentences with one concrete "
                    "example, and finish with one sentence the viewer can repeat to themselves.",
    "cash-cow": "Curiosity-driven explainer: open with a surprising claim or question, reveal the answer step by step with one fact per "
                "sentence, keep a reason to watch until the end, and close with a short line that invites a follow.",
}

# Every sentence becomes one scene with its own clip, so concrete, picturable sentences give the clip search something to find.
VISUAL_RULE = ("Write sentences that can each be shown with one picture: name concrete things, places, people or actions "
               "(\"a nurse checks a chart\") rather than abstract ideas (\"healthcare is changing\").")


def instructions(style: str, user_prompt: str) -> str:
    """What the script writer is told about the layout. The person's own instructions win; otherwise the style's shape."""
    if user_prompt.strip():
        return f"Additional instructions from user: {user_prompt.strip()}"
    shape = SHAPES.get((style or "").strip().lower())
    return f"Structure: {shape} {VISUAL_RULE}" if shape else VISUAL_RULE
