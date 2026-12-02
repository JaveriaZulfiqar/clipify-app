"""Turns almost any downloaded table of YouTube videos into the CSV that train_performance_model.py reads.

    python scripts/prepare_training_csv.py downloaded.csv [more.csv ...] --out videos.csv

It looks for the columns by their usual names (channel, title, views, duration, publish time), prints what it picked, and drops rows
it cannot use. Durations may be seconds, 1:30, 01:01:30 or ISO (PT1M30S). It only reshapes data: whether you may use a dataset is
decided by its licence and source, which you check on its download page.
"""
import csv
import re
import sys

CANDIDATES = {
    "channel": ["channel_id", "channelid", "channel_title", "channeltitle", "channel", "channel_name", "channelname", "author", "uploader"],
    "title": ["title", "video_title", "videotitle", "name"],
    "views": ["view_count", "viewcount", "views", "view", "video_views"],
    "duration_s": ["duration_s", "duration", "length", "video_length", "duration_seconds"],
    "video_id": ["video_id", "videoid", "id"],
    "published_at": ["published_at", "publishedat", "publish_time", "publishtime", "publish_date", "upload_date", "uploaddate", "date", "published"],
}


def norm(name: str) -> str:
    return re.sub(r"[\s\-]+", "_", name.strip().lower())


def pick_columns(header: list[str]) -> dict[str, str | None]:
    low = {norm(h): h for h in header}
    return {field: next((low[c] for c in options if c in low), None) for field, options in CANDIDATES.items()}


def parse_duration(value: str) -> float | None:
    v = (value or "").strip()
    if not v:
        return None
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", v.upper())
    if m and any(m.groups()):
        h, mi, s = (float(g) if g else 0.0 for g in m.groups())
        return h * 3600 + mi * 60 + s
    if ":" in v:
        try:
            parts = [float(p) for p in v.split(":")]
        except ValueError:
            return None
        sec = 0.0
        for p in parts:
            sec = sec * 60 + p
        return sec
    try:
        return float(v)
    except ValueError:
        return None


def parse_views(value: str) -> float | None:
    v = (value or "").strip().replace(",", "")
    try:
        return float(v)
    except ValueError:
        return None


def convert(paths: list[str]) -> tuple[list[list], dict]:
    """Rows are [channel, title, views, duration_s, published_at]. A video that appears several times (trending lists repeat a video
    for every day it trended, and across countries) is kept once, with its highest view count."""
    rows, report = [], {"read": 0, "kept": 0, "columns": {}}
    best: dict[str, int] = {}          # video id -> index of its row in `rows`
    for path in paths:
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            cols = pick_columns(reader.fieldnames or [])
            report["columns"][path] = cols
            if not (cols["channel"] and cols["title"] and cols["views"]):
                continue
            for r in reader:
                report["read"] += 1
                views = parse_views(r.get(cols["views"], ""))
                title = (r.get(cols["title"]) or "").strip()
                channel = (r.get(cols["channel"]) or "").strip()
                if views is None or views < 0 or not title or not channel:
                    continue
                dur = parse_duration(r.get(cols["duration_s"], "")) if cols["duration_s"] else None
                published = (r.get(cols["published_at"]) or "").strip() if cols["published_at"] else ""
                row = [channel, title, int(views), "" if dur is None else round(dur, 1), published]
                vid = (r.get(cols["video_id"]) or "").strip() if cols["video_id"] else ""
                if vid and vid in best:
                    if row[2] > rows[best[vid]][2]:
                        rows[best[vid]] = row
                    continue
                if vid:
                    best[vid] = len(rows)
                rows.append(row)
    report["kept"] = len(rows)
    return rows, report


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "videos.csv"
    args = [a for a in args if a != out]
    if not args:
        sys.exit(__doc__)
    rows, report = convert(args)
    for path, cols in report["columns"].items():
        print(path)
        for field, col in cols.items():
            print(f"   {field:13s} <- {col or '(not found)'}")
    if not rows:
        sys.exit("No usable rows: the file needs at least a channel, a title and a view count column.")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["channel", "title", "views", "duration_s", "published_at"])
        w.writerows(rows)
    channels = {r[0] for r in rows}
    big = sum(1 for c in channels if sum(1 for r in rows if r[0] == c) >= 5)
    print(f"\nwrote {out}: {len(rows)} videos, {len(channels)} channels ({big} with 5 or more videos)")
    if len(rows) < 200 or big < 10:
        print("NOTE: the trainer needs at least 200 videos from at least 10 channels with 5+ videos each; this file is too small.")


if __name__ == "__main__":
    main()
