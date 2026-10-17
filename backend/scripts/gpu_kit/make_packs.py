"""Turn the GPU outputs into blind rating pages, and analyse the ratings afterwards. Pure Python (no GPU, no heavy imports).

    python make_packs.py voice|video|thumb WORKDIR [KIT]     -> WORKDIR/pack_<kind>/ (page + media + key.json)
    python make_packs.py analyze KEY.json RATINGS.json ...   -> mean rating per variant and scale

The page hides which model made which clip (labels are shuffled per item). key.json says which is which; keep it away from raters.
"""
import json
import pathlib
import random
import shutil
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import to_mp3  # noqa: E402

PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>__TITLE__</title>
<style>body{font:16px system-ui;max-width:860px;margin:20px auto;padding:0 14px;background:#f6f6f4;color:#222}.g{background:#fff;border-radius:8px;padding:14px;margin:0 0 16px}
.i{margin:12px 0;padding-top:10px;border-top:1px solid #eee}.i:first-of-type{border:0}.r{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:6px 0}.r span{min-width:170px;color:#555}
button{border:1px solid #999;background:#fff;border-radius:6px;padding:4px 10px;cursor:pointer}button.on{background:#222;color:#fff}img,video{max-width:100%;border-radius:6px}audio{width:100%}</style>
<h2>__TITLE__</h2><p>__HELP__</p><div id=m></div><button onclick=dl()>Download ratings</button>
<script>const D=__DATA__,S=__SCALES__,K='rk___TITLE__';let R={};try{R=JSON.parse(localStorage.getItem(K)||'{}')}catch(e){}
function set(k,v){R[k]=v;try{localStorage.setItem(K,JSON.stringify(R))}catch(e){}draw()}
function media(i){return i.kind=='audio'?`<audio controls preload=none src="${i.file}"></audio>`:i.kind=='video'?`<video controls loop muted playsinline src="${i.file}"></video>`:`<img src="${i.file}">`}
function draw(){document.getElementById('m').innerHTML=D.map(g=>`<div class=g><p>${g.text}</p>${g.items.map(i=>`<div class=i><b>${i.label}</b>${media(i)}${S.map(s=>`<div class=r><span>${s.label}</span>${[1,2,3,4,5].map(n=>`<button class="${R[g.id+'/'+i.label+'/'+s.id]===n?'on':''}" onclick="set('${g.id}/${i.label}/${s.id}',${n})">${n}</button>`).join('')}</div>`).join('')}</div>`).join('')}</div>`).join('')}
function dl(){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(R)],{type:'application/json'}));a.download='ratings___KIND___'+(prompt('Your name (letters only)')||'rater')+'.json';a.click()}draw()</script>"""


def build_page(out: pathlib.Path, kind: str, title: str, help_: str, scales: list[dict], groups: list[dict]) -> None:
    html = (PAGE.replace("__TITLE__", title).replace("__HELP__", help_).replace("__DATA__", json.dumps(groups))
            .replace("__SCALES__", json.dumps(scales)).replace("__KIND__", kind))
    (out / "index.html").write_text(html)


def shuffled_labels(n: int, seed: str) -> list[str]:
    labels = list("ABCDEFGH"[:n])
    random.Random(seed).shuffle(labels)
    return labels


def analyze(key: dict, rating_files: list[dict]) -> dict:
    """key: {group: {label: variant}}; ratings: {'group/label/scale': 1-5}. Returns {scale: {variant: {mean, n}}}."""
    acc: dict[str, dict[str, list[float]]] = {}
    for ratings in rating_files:
        for k, v in ratings.items():
            gid, label, scale = k.split("/")
            variant = key.get(gid, {}).get(label)
            if variant:
                acc.setdefault(scale, {}).setdefault(variant, []).append(float(v))
    return {s: {var: {"mean": round(statistics.fmean(vals), 2), "n": len(vals)} for var, vals in d.items()} for s, d in acc.items()}


def pack_voice(work: pathlib.Path, kit: pathlib.Path) -> None:
    out = work / "pack_voice"; (out / "audio").mkdir(parents=True, exist_ok=True)
    scripts = json.loads((kit / "inputs" / "voice_scripts.json").read_text())["scripts"]
    key, groups = {}, []
    for s in scripts:
        variants = {}
        for wav in sorted((work / "out_voice").glob(f"{s['id']}__*.wav")):
            variants[wav.stem.split("__", 1)[1]] = wav
        ctrl = kit / "inputs" / "control" / f"{s['id']}__edge_ava.mp3"
        if ctrl.exists():
            variants["edge_ava"] = ctrl
        names = sorted(variants)
        labels = shuffled_labels(len(names), s["id"])
        key[s["id"]] = dict(zip(labels, names))
        items = []
        for lab, name in zip(labels, names):
            dest = out / "audio" / f"{s['id']}_{lab}.mp3"
            to_mp3(str(variants[name]), str(dest))
            items.append({"label": lab, "file": f"audio/{dest.name}", "kind": "audio"})
        groups.append({"id": s["id"], "text": s["title"] + ": " + s["text"][:120] + "…", "items": sorted(items, key=lambda i: i["label"])})
    build_page(out, "voice", "Voice listening test", "Same words, different voices. Rate how natural and pleasant each is to keep listening to: 1 = robotic / like an ad, 5 = sounds like a real person.",
               [{"id": "natural", "label": "Natural (1-5)"}], groups)
    (work / "key_voice.json").write_text(json.dumps(key, indent=1))


def pack_video(work: pathlib.Path, kit: pathlib.Path) -> None:
    out = work / "pack_video"; (out / "video").mkdir(parents=True, exist_ok=True)
    scenes = json.loads((kit / "inputs" / "video_scenes.json").read_text())["scenes"]
    key, groups = {}, []
    for sc in scenes:
        src = work / "out_video" / f"{sc['id']}__wan1.3b.mp4"
        if not src.exists():
            continue
        shutil.copy(src, out / "video" / src.name)
        key[sc["id"]] = {"A": "wan2.1-1.3b"}
        groups.append({"id": sc["id"], "text": "Scene: " + sc["prompt"], "items": [{"label": "A", "file": f"video/{src.name}", "kind": "video"}]})
    build_page(out, "video", "AI scene clips", "Rate each generated clip. Match: does it show what the text describes? Natural: does it look like real footage without glitches?",
               [{"id": "match", "label": "Matches the text (1-5)"}, {"id": "natural", "label": "Looks natural (1-5)"}], groups)
    (work / "key_video.json").write_text(json.dumps(key, indent=1))


def pack_thumb(work: pathlib.Path, kit: pathlib.Path) -> None:
    out = work / "pack_thumb"; (out / "images").mkdir(parents=True, exist_ok=True)
    topics = json.loads((kit / "inputs" / "thumb_topics.json").read_text())["topics"]
    key, groups = {}, []
    for t in topics:
        arms = ["baseline", "category"]
        labels = shuffled_labels(2, t["id"])
        key[t["id"]] = dict(zip(labels, arms))
        items = []
        for lab, arm in zip(labels, arms):
            src = work / "out_thumb" / "images" / f"{t['id']}__{arm}.png"
            if src.exists():
                shutil.copy(src, out / "images" / f"{t['id']}_{lab}.png")
                items.append({"label": lab, "file": f"images/{t['id']}_{lab}.png", "kind": "image"})
        groups.append({"id": t["id"], "text": "Video topic: " + t["topic"], "items": sorted(items, key=lambda i: i["label"])})
    build_page(out, "thumb", "Thumbnail rating", "Imagine these as YouTube thumbnails for the video topic. Click: would you click it? Relevant: does the picture fit the topic?",
               [{"id": "click", "label": "Would click (1-5)"}, {"id": "relevant", "label": "Fits the topic (1-5)"}], groups)
    (work / "key_thumb.json").write_text(json.dumps(key, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "analyze":
        key = json.loads(pathlib.Path(sys.argv[2]).read_text())
        print(json.dumps(analyze(key, [json.loads(pathlib.Path(p).read_text()) for p in sys.argv[3:]]), indent=1))
    else:
        work = pathlib.Path(sys.argv[2]); kit = pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else pathlib.Path(__file__).parent
        {"voice": pack_voice, "video": pack_video, "thumb": pack_thumb}[cmd](work, kit)
        print("wrote", work / f"pack_{cmd}")
