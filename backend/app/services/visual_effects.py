"""FFmpeg filter chains for color/contrast/clarity and platform aspect
ratio (Module 6 FE-1/2/4) plus caption burn-in (Module 5 FE-2). Applied as
parameters into the single final render pass, not a second re-encode —
mirrors voice.py's direct-FFmpeg-subprocess convention rather than routing
color grading through MoviePy's slower per-frame Python path.
"""
import re

from app.services import platform_rules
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
    # Source is always 1080x1920 (portrait, FRAME_SIZE in video_assembly.py) —
    # crop=iw:iw takes the full width and trims height down to match,
    # centered vertically. crop=ih:ih was wrong: ih is 1920, so it tried to
    # crop a 1920-wide square out of a video that's only 1080 wide.
    "1:1": "crop=iw:iw,scale=1080:1080",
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
    """FFmpeg -vf filter string: aspect crop/scale + colour/contrast + a mild clarity boost.

    `zoom` is accepted for compatibility but no longer adds a filter here. The old global `zoompan` (one zoom accumulating over the
    whole video) made FFmpeg write wrong timestamps on a joined multi-scene file: a 65 s video came out 54.7 s long, so the picture
    ended 10 s before the narration. The slow push-in now happens per scene, where it is correct (scene_render.zoom_filter)."""
    aspect = ASPECT_RATIO_FILTERS.get(platform, ASPECT_RATIO_FILTERS["youtube"])
    sharpen = "unsharp=5:5:0.8:5:5:0.0"
    filters = [aspect]
    if (brightness, contrast, saturation) != (0.0, 1.0, 1.0):
        # With the default settings eq changes nothing, so it is left out instead of touching every pixel of every frame.
        filters.append(f"eq=brightness={brightness}:contrast={contrast}:saturation={saturation}")
    filters.append(sharpen)
    return ",".join(filters)


def build_grade_filter(brightness: float = 0.0, contrast: float = 1.0, saturation: float = 1.0) -> str:
    """The colour and clarity part of build_visual_filter without the aspect crop (scene footage is already 1080x1920). Applied to
    each scene as it is built, so the finished video needs no separate grading pass."""
    filters = []
    if (brightness, contrast, saturation) != (0.0, 1.0, 1.0):
        filters.append(f"eq=brightness={brightness}:contrast={contrast}:saturation={saturation}")
    filters.append("unsharp=5:5:0.8:5:5:0.0")
    return ",".join(filters)


def build_watermark_filter(text: str = "Made with Clipify") -> str:
    """Simple text-overlay watermark (Phase 4 publish toggle) — bottom-right,
    semi-transparent. A text overlay rather than a logo image since there's
    no brand asset shipped yet; swapping to an image overlay later is a
    drop-in change at the call site (this returns a drawtext filter string
    to append to the -vf chain, same shape as build_ass_filter's output).
    """
    escaped = text.replace(":", "\\:").replace("'", "\\'")
    return (
        f"drawtext=text='{escaped}':fontsize=18:fontcolor=white@0.65:"
        "x=w-tw-24:y=h-th-24:box=1:boxcolor=black@0.35:boxborderw=6"
    )


# The canvas captions are always burned onto — matches video_assembly.py's
# FRAME_SIZE. Export variants (different aspect ratios) re-crop AFTER
# captions are already burned in, so this is the one resolution caption
# sizing ever has to account for.
CAPTION_CANVAS = (1080, 1920)

# Fonts actually installed in the Docker image (Dockerfile copies these +
# fonts-dejavu-core, then fc-cache) — real distinct choices, not aliases
# that fontconfig would silently resolve to the same face (e.g. "Arial"
# isn't installed at all; it silently substitutes DejaVu Sans, which is why
# this list names the real families instead).
CAPTION_FONTS = ["DejaVu Sans", "DejaVu Serif", "DejaVu Sans Mono", "Poppins", "Bebas Neue"]
DEFAULT_CAPTION_FONT = "DejaVu Sans"
MIN_CAPTION_FONT_SIZE = 28
MAX_CAPTION_FONT_SIZE = 140

# Real on-canvas pixel sizes (font_size below is what actually renders at
# CAPTION_CANVAS's 1080x1920 — see build_caption_ass, which sets PlayResX/
# PlayResY explicitly so these numbers mean exactly what they say). This
# replaced an SRT+force_style approach that left PlayRes ambiguous: libass
# fell back to an implicit ~288px-tall reference resolution and scaled
# everything up ~6.7x to fit the real 1920px-tall frame, which sized text
# far larger than intended AND amplified MarginV by the same ~6.7x — captions
# meant to sit near the bottom edge instead rendered starting around the
# frame's vertical middle, so multi-line/wrapped cues extended off the top
# edge. Confirmed by rendering real test frames before/after this fix.
CAPTION_STYLES = {
    # Sentence-fragment cues (words_to_srt / scenes_to_srt) — small, unobtrusive.
    "classic": {"font_size": 48, "bold": False, "outline": 4},
    # Word-by-word cues (words_to_word_srt) — big, bold, high-contrast pop-in
    # text, the CapCut/TikTok look.
    "bold": {"font_size": 80, "bold": True, "outline": 6},
}

# A separate axis from style on purpose — someone fixing "captions are
# covering a face" wants to move them, not change the font. ASS numpad
# alignment: 2=bottom-center, 5=middle-center, 8=top-center; margin_v is
# measured from whichever edge alignment anchors to, so top/middle need much
# smaller clearance than bottom's platform-UI-chrome allowance.
CAPTION_POSITIONS = {
    "bottom": {"alignment": 2, "margin_v": 130},
    "middle": {"alignment": 5, "margin_v": 0},
    "top": {"alignment": 8, "margin_v": 90},
}


WATERMARK_OVERLAY_POSITIONS = {
    "bottom-right": "W-w-24:H-h-24",
    "bottom-left": "24:H-h-24",
    "top-right": "W-w-24:24",
    "top-left": "24:24",
}


def build_watermark_image_filter_complex(position: str = "bottom-right") -> str:
    """filter_complex fragment overlaying input 1 (a Brand Kit's logo image)
    onto input 0 (the video) — used instead of build_watermark_filter's
    drawtext string when a real logo image is available rather than plain
    text. Caller is responsible for `-map "[outv]" -map 0:a` on the ffmpeg
    command this fragment is passed to."""
    xy = WATERMARK_OVERLAY_POSITIONS.get(position, WATERMARK_OVERLAY_POSITIONS["bottom-right"])
    return f"[0:v][1:v]overlay={xy}:format=auto[outv]"


def _srt_cues(srt_text: str) -> list[tuple[str, str, str]]:
    """Parses SRT text into (start, end, text) with "HH:MM:SS,mmm" timestamps."""
    cues = []
    for block in srt_text.strip().split("\n\n"):
        lines = block.strip().split("\n")
        if len(lines) < 2:
            continue
        m = re.match(r"(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})", lines[1])
        if not m:
            continue
        cues.append((m.group(1), m.group(2), " ".join(lines[2:])))
    return cues


def _srt_time_to_ass(t: str) -> str:
    """"HH:MM:SS,mmm" -> "H:MM:SS.cc" — ASS uses centiseconds and a
    single-digit (not zero-padded) hour."""
    hms, ms = t.split(",")
    h, m, s = hms.split(":")
    return f"{int(h)}:{m}:{s}.{int(ms) // 10:02}"


def _escape_ass_text(text: str) -> str:
    # {..} is ASS's own override-tag syntax — strip it from caption text so
    # a stray brace in a transcript/translation can't be read as styling.
    return text.replace("\\", "\\\\").replace("{", "").replace("}", "").replace("\n", "\\N")


def build_caption_ass(
    srt_text: str, style: str = "bold", position: str = "bottom",
    font_name: str | None = None, font_size: int | None = None,
    y_percent: float | None = None, platform: str | None = None,
) -> str:
    """Builds a complete .ass document from SRT-timed cues, to be burned in
    via build_ass_filter. Sets PlayResX/PlayResY explicitly to CAPTION_CANVAS
    — the fix for the sizing/position bug described above — so `font_size`
    and each position's margin_v are real, predictable on-canvas pixels.

    `y_percent` (0-100 from the top) is the drag-to-place override: when
    set it wins over the top/middle/bottom preset and the caption block is
    centred on that exact row via a per-line \\an5\\pos tag."""
    style_cfg = CAPTION_STYLES.get(style, CAPTION_STYLES["bold"])
    pos_cfg = dict(CAPTION_POSITIONS.get(position, CAPTION_POSITIONS["bottom"]))
    if position == "bottom" or position not in CAPTION_POSITIONS:
        # keep bottom captions clear of the platform's own title and buttons (services/platform_rules.py)
        pos_cfg["margin_v"] = platform_rules.caption_bottom_margin(platform, pos_cfg["margin_v"])
    width, height = CAPTION_CANVAS
    name = font_name if font_name in CAPTION_FONTS else DEFAULT_CAPTION_FONT
    size = font_size if font_size and MIN_CAPTION_FONT_SIZE <= font_size <= MAX_CAPTION_FONT_SIZE else style_cfg["font_size"]
    bold = 1 if style_cfg["bold"] else 0

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{name},{size},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
        f"{bold},0,0,0,100,100,0,0,1,{style_cfg['outline']},0,"
        f"{pos_cfg['alignment']},60,60,{pos_cfg['margin_v']},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    pos_tag = ""
    if y_percent is not None:
        y_px = round(height * min(max(float(y_percent), 5.0), 95.0) / 100)
        pos_tag = f"{{\\an5\\pos({width // 2},{y_px})}}"
    events = "".join(
        f"Dialogue: 0,{_srt_time_to_ass(start)},{_srt_time_to_ass(end)},Default,,0,0,0,,{pos_tag}{_escape_ass_text(text)}\n"
        for start, end, text in _srt_cues(srt_text)
    )
    return header + events


def build_ass_filter(ass_path: str) -> str:
    """The ffmpeg -vf fragment that burns in an already-written .ass file
    (from build_caption_ass) — a separate function from that one since the
    caller needs to write the file to disk before ffmpeg can read it."""
    escaped = ass_path.replace(":", "\\:")
    return f"ass={escaped}"
