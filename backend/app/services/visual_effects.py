"""FFmpeg filter chains for color/contrast/clarity and platform aspect
ratio (Module 6 FE-1/2/4) plus caption burn-in (Module 5 FE-2). Applied as
parameters into the single final render pass, not a second re-encode —
mirrors voice.py's direct-FFmpeg-subprocess convention rather than routing
color grading through MoviePy's slower per-frame Python path.
"""
from typing import Literal

Platform = Literal["youtube", "facebook"]

# Both target platforms use 9:16 vertical for Shorts/Reels.
ASPECT_RATIO_FILTERS = {
    "youtube": "crop=ih*9/16:ih,scale=1080:1920",
    "facebook": "crop=ih*9/16:ih,scale=1080:1920",
}

# Export variants (Module 9) — cross-posting formats beyond the default
# vertical Shorts/Reels crop.
EXPORT_ASPECT_FILTERS = {
    "9:16": "crop=ih*9/16:ih,scale=1080:1920",
    "1:1": "crop=ih:ih,scale=1080:1080",
    "16:9": "crop=iw:iw*9/16,scale=1920:1080",
}


def build_visual_filter(
    platform: str,
    brightness: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    zoom: bool = True,
    fps: int = 24,
) -> str:
    """FFmpeg -vf filter string: aspect crop/scale + color/contrast + a mild
    clarity boost + subtle zoom for movement over otherwise-static scene
    backgrounds. `zoompan` here (not MoviePy) is the fix for the load-test
    finding above — same visual effect, at FFmpeg-native speed."""
    aspect = ASPECT_RATIO_FILTERS.get(platform, ASPECT_RATIO_FILTERS["youtube"])
    eq = f"eq=brightness={brightness}:contrast={contrast}:saturation={saturation}"
    sharpen = "unsharp=5:5:0.8:5:5:0.0"
    filters = [aspect]
    if zoom:
        # Slow linear zoom from 1.0x to ~1.08x over each scene's frames.
        filters.append(f"zoompan=z='min(zoom+0.0006,1.08)':d=1:s=1080x1920:fps={fps}")
    filters += [eq, sharpen]
    return ",".join(filters)


def build_watermark_filter(text: str = "Made with Clipify") -> str:
    """Simple text-overlay watermark (Phase 4 publish toggle) — bottom-right,
    semi-transparent. A text overlay rather than a logo image since there's
    no brand asset shipped yet; swapping to an image overlay later is a
    drop-in change at the call site (this returns a drawtext filter string
    to append to the -vf chain, same shape as build_caption_filter's output).
    """
    escaped = text.replace(":", "\\:").replace("'", "\\'")
    return (
        f"drawtext=text='{escaped}':fontsize=18:fontcolor=white@0.65:"
        "x=w-tw-24:y=h-th-24:box=1:boxcolor=black@0.35:boxborderw=6"
    )


def build_caption_filter(srt_path: str) -> str:
    """Burns in captions from an SRT file — readable style matching the
    existing amber/near-black Clipify visual language."""
    style = (
        "FontName=Arial,FontSize=14,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,BorderStyle=3,Outline=2,Shadow=0,"
        "Alignment=2,MarginV=80"
    )
    escaped = srt_path.replace(":", "\\:")
    return f"subtitles={escaped}:force_style='{style}'"
