"""Reads a (possibly partial) download of YouNiverse's yt_metadata_en.jsonl.gz and writes the CSV train_performance_model.py reads.

    curl -L -r 0-200000000 -o yn_head.gz "https://zenodo.org/api/records/4650046/files/yt_metadata_en.jsonl.gz/content"
    python scripts/prepare_youniverse.py yn_head.gz --out videos.csv

YouNiverse (Ribeiro, Horta, West et al., EPFL; https://zenodo.org/records/4650046) is licensed CC BY 4.0: credit it wherever results are
shown. It holds EVERY video of each channel it covers (flops included), crawled on 2019-10-31, with title, duration, upload date and
view count. The file is grouped by channel, so the first part of the download is already many whole channels.
Per channel: videos with a title, a view count and an upload date; at most --per-channel (default 150, chosen at random so large
channels do not dominate) and only channels with at least --min-videos (default 20).
"""
import csv
import gzip
import json
import random
import sys


def read_channels(path: str):
    """Yields (channel_id, [rows]) for each channel in the file, ignoring a truncated end."""
    cur, rows = None, []
    try:
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                ch = d.get("channel_id")
                if ch != cur:
                    if cur is not None and rows:
                        yield cur, rows
                    cur, rows = ch, []
                rows.append(d)
    except (EOFError, OSError):
        pass                       # a partial download ends mid-stream; the last channel is incomplete so it is dropped
    return


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = lambda name, default: type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default
    out = opt("--out", "videos.csv")
    per, minv = opt("--per-channel", 150), opt("--min-videos", 20)
    args = [a for a in args if a != out and not a.isdigit()]
    if not args:
        sys.exit(__doc__)
    rng = random.Random(0)
    n_rows = n_ch = 0
    with open(out, "w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        w.writerow(["channel", "title", "views", "duration_s", "published_at"])
        for ch, items in read_channels(args[0]):
            good = [d for d in items if d.get("title") and d.get("view_count") is not None and d.get("upload_date")]
            if len(good) < minv:
                continue
            if len(good) > per:
                good = rng.sample(good, per)
            n_ch += 1
            for d in good:
                w.writerow([ch, str(d["title"]).strip(), int(d["view_count"]), d.get("duration") or "", str(d["upload_date"])[:10]])
                n_rows += 1
    print(f"wrote {out}: {n_rows} videos from {n_ch} channels")


if __name__ == "__main__":
    main()
