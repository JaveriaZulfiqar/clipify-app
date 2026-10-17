"""Hook craft: what the first line of a video should do, and a plain-code check for the habits that make it sound like an ad.

Feedback on the first demos: "the hooks miss the mark" and "low-value scammer ad vibe". The prompt used to say only "strong
in the first 3 seconds", with no definition of strong and no check on the result. This module gives the model a concrete
craft brief (HOOK_RULES, SPOKEN_STYLE) and gives the code a way to catch the clichés and rewrite once, naming the problem.
A passing check means "free of the common ad habits", not "a great hook": whether it is great still needs people.
"""
import re

BANNED = [
    "you won't believe", "you wont believe", "stop scrolling", "game changer", "game-changer", "mind-blowing", "mind blowing",
    "blow your mind", "shocking truth", "secret they", "secrets they", "doctors hate", "this one trick", "one weird trick",
    "what if i told you", "are you ready", "in this video", "in today's video", "today we", "today i'm going to", "let me tell you",
    "did you know that", "hey guys", "what's up guys", "welcome back", "like and subscribe", "smash that", "make money fast",
    "get rich", "life-changing", "life changing", "you need to see this", "wait for it", "will shock you", "changed my life",
    "you've been doing it wrong", "nobody talks about", "here's the thing",
]
FIRST_PERSON = re.compile(r"^(i|i'm|i've|i'd|my|me|we|we've|our)\b", re.I)
FILLER_START = re.compile(r"^(so|okay|ok|well|alright|right|um|uh|hi|hello)\b[, ]", re.I)
MAX_HOOK_WORDS = 16

HOOK_RULES = (
    "HOOK CRAFT: the first line decides whether people keep watching. Talk like a person to one friend, not like an advertiser. "
    "Open with ONE concrete thing from the topic: a specific surprising fact, a claim that goes against what people assume, a "
    "vivid scene or image, or a direct question about the viewer's real situation. Never invent a personal experience or "
    "result (no 'I did it in a month', 'I tried this', 'my routine'): the narrator has no personal story unless the creator "
    "supplied one. Do not invent numbers, times or names either; use only what the topic and script give you, or "
    "well-established facts. Leave a gap the next sentences fill, then deliver exactly what the opening promises. Keep it under "
    "14 words in plain spoken words, with at most one exclamation mark and no ALL-CAPS words. Never use ad clichés such as: "
    "'you won't believe', 'stop scrolling', 'game changer', 'what if I told you', 'in this video', 'did you know that', "
    "'the secret they don't want you to know', 'mind-blowing'."
)
SPOKEN_STYLE = (
    "WRITE FOR THE EAR: use contractions, mix short and longer sentences, one idea per sentence, an occasional question. No "
    "ad-speak, no pressure phrases (like 'smash that like button'), no exaggerated claims; calm confidence sounds more "
    "trustworthy than hype."
)


def weak_hook(hook: str, check_length: bool = True) -> str | None:
    """Why this line sounds like an ad / is a weak opening, or None. Plain-code rules, language-independent where possible."""
    h = " ".join((hook or "").split())
    if not h:
        return "it is empty"
    low = h.lower()
    for phrase in BANNED:
        if phrase in low:
            return f"it uses the ad cliché \"{phrase}\""
    if FILLER_START.match(h):
        return "it starts with a filler word"
    if FIRST_PERSON.match(h):
        return "it claims a personal experience the creator never provided (invented testimonials read as scams)"
    if check_length and len(h.split()) > MAX_HOOK_WORDS:
        return f"it is {len(h.split())} words — a hook should be under {MAX_HOOK_WORDS}"
    if h.count("!") > 1:
        return "it has more than one exclamation mark"
    if len([w for w in re.findall(r"[A-Za-z']{3,}", h) if w.isupper()]) >= 1:
        return "it shouts in ALL CAPS"
    return None


def first_sentence(script: str) -> str:
    m = re.split(r"(?<=[.!?…])\s+", " ".join((script or "").split()), maxsplit=1)
    return m[0] if m else ""


def problems(hooks: list[str], script: str = "") -> list[str]:
    """Rewrite instructions for weak hooks and a weak opening line; each names the exact line and the reason."""
    out = []
    for i, h in enumerate(hooks, 1):
        why = weak_hook(h)
        if why:
            out.append(f"HOOK_{i} (\"{h[:60]}\") is weak: {why} — rewrite it")
    if script:
        opening = first_sentence(script)
        why = weak_hook(opening, check_length=False)   # an opening sentence may run long; only the habits are checked
        if why:
            out.append(f"the script's opening line (\"{opening[:60]}\") is weak: {why} — rewrite the opening")
    return out
