"""Free stock video sourcing (Pexels) for Video Assembly scenes — chosen over
a paid AI video-generation model (Sora/Veo/Kling) after discussing cost: those
bill per second of generated video (real money per render, on top of already
multi-minute CPU render times), while Pexels' Video API is free, has no
per-call cost, and is fast enough to fit inside the existing render pass.

Each scene's spoken words become a search query; the best-matching clip is
downloaded and used as that scene's background instead of a solid color.
Failure at any point (no API key, no results, network error) falls back to
the original solid-color scene rather than failing the whole render — stock
footage is a quality improvement, not a hard dependency.
"""
import os
import re

import httpx

PEXELS_API_KEY = os.getenv("PEXELS_API_KEY")
PEXELS_SEARCH_URL = "https://api.pexels.com/videos/search"

# Common words that add nothing to a visual search query — pronouns, articles,
# auxiliary verbs. Short and blunt on purpose; this doesn't need to be a real
# NLP stopword list, just enough to turn spoken narration into search terms.
_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "i", "you", "he", "she", "it", "we", "they", "my", "your", "his", "her",
    "its", "our", "their", "this", "that", "these", "those", "and", "or",
    "but", "so", "if", "of", "to", "in", "on", "at", "for", "with", "as",
    "just", "not", "no", "do", "does", "did", "have", "has", "had", "will",
    "would", "can", "could", "should", "up", "out", "about", "into", "than",
    "then", "there", "here", "what", "when", "how", "all", "one", "let",
}


def _query_from_text(text: str, max_words: int = 6) -> str:
    words = re.findall(r"[a-zA-Z']+", text.lower())
    keywords = [w for w in words if w not in _STOPWORDS and len(w) > 2]
    return " ".join(keywords[:max_words]) or text[:40]


def _best_video_file(video: dict) -> str | None:
    files = video.get("video_files", [])
    # Prefer a portrait-ish HD file close to our 1080x1920 target — anything
    # already close to vertical needs the least cropping in video_assembly.py.
    portrait_hd = [f for f in files if f.get("height", 0) > f.get("width", 1) and f.get("quality") == "hd"]
    hd = [f for f in files if f.get("quality") == "hd"]
    candidates = portrait_hd or hd or files
    if not candidates:
        return None
    return max(candidates, key=lambda f: f.get("width", 0)).get("link")


def search_video(query_text: str) -> str | None:
    """Returns a direct downloadable mp4 URL for the best-matching stock clip,
    or None if unconfigured / nothing found / the request failed."""
    if not PEXELS_API_KEY:
        return None
    query = _query_from_text(query_text)
    if not query:
        return None

    headers = {"Authorization": PEXELS_API_KEY}
    try:
        with httpx.Client(timeout=10) as client:
            for params in (
                {"query": query, "orientation": "portrait", "per_page": 5},
                {"query": query, "per_page": 5},  # retry without orientation filter — most stock is landscape
            ):
                resp = client.get(PEXELS_SEARCH_URL, headers=headers, params=params)
                if resp.status_code != 200:
                    continue
                videos = resp.json().get("videos", [])
                if videos:
                    link = _best_video_file(videos[0])
                    if link:
                        return link
    except httpx.HTTPError:
        return None
    return None


def download_video(url: str, dest_path: str) -> str:
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        with client.stream("GET", url) as resp:
            resp.raise_for_status()
            with open(dest_path, "wb") as f:
                for chunk in resp.iter_bytes(chunk_size=1 << 16):
                    f.write(chunk)
    return dest_path
