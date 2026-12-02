"""The one quality encode of a render.

Before: the video was encoded three times (every scene with MoviePy's slow preset, then a colour/zoom pass, then a caption pass)
and each 1080x1920 pass costs 30-70 s on the 2-CPU server. Now the scene files are a cheap intermediate and this single FFmpeg
command decodes the joined video once, applies the colour/zoom filters once, and writes BOTH outputs from that one decode:

  graded.mp4  clean copy without captions: thumbnails and the "replace a section" edits read frames from it. Fast preset, high
              quality, it is never published.
  final.mp4   the same picture with the captions burned in: what people watch and publish.

Audio is copied from the joined file, never re-encoded.
"""
import os
import subprocess

# A slower preset gives a smaller file for the same look but costs CPU time. superfast measured ~1.6x faster than veryfast on the
# 2-CPU server for a file about a third larger at the same quality setting (CRF 23): the picture looks the same, YouTube
# re-encodes it anyway. Set RENDER_PRESET=veryfast (or slower) on a bigger machine if file size matters more than speed.
FINAL_PRESET = os.getenv("RENDER_PRESET", "superfast")
FINAL_CRF = "23"
GRADED_PRESET = "ultrafast"
GRADED_CRF = "21"


def grade_and_caption_command(raw: str, visual_filter: str, ass_filter: str, graded_out: str, final_out: str,
                              ffmpeg: str = "ffmpeg", final_preset: str | None = None) -> list[str]:
    graph = f"[0:v]{visual_filter},split=2[g][c0];[c0]{ass_filter}[c]"
    common = ["-pix_fmt", "yuv420p", "-c:a", "copy"]
    return [
        ffmpeg, "-y", "-v", "error", "-i", raw, "-filter_complex", graph,
        "-map", "[g]", "-map", "0:a?", "-c:v", "libx264", "-preset", GRADED_PRESET, "-crf", GRADED_CRF, *common, graded_out,
        "-map", "[c]", "-map", "0:a?", "-c:v", "libx264", "-preset", final_preset or FINAL_PRESET, "-crf", FINAL_CRF, *common, final_out,
    ]


def grade_and_caption(raw: str, visual_filter: str, ass_filter: str, graded_out: str, final_out: str,
                      ffmpeg: str = "ffmpeg", final_preset: str | None = None) -> None:
    subprocess.run(grade_and_caption_command(raw, visual_filter, ass_filter, graded_out, final_out, ffmpeg, final_preset),
                   check=True, capture_output=True)


def caption_only_command(raw: str, ass_filter: str, final_out: str, ffmpeg: str = "ffmpeg", final_preset: str | None = None) -> list[str]:
    """Captions burned onto an already graded video: the only full-size encode left when scenes were graded as they were built."""
    return [ffmpeg, "-y", "-v", "error", "-i", raw, "-vf", ass_filter, "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264",
            "-preset", final_preset or FINAL_PRESET, "-crf", FINAL_CRF, "-pix_fmt", "yuv420p", "-c:a", "copy", final_out]


def caption_only(raw: str, ass_filter: str, graded_out: str, final_out: str, ffmpeg: str = "ffmpeg", final_preset: str | None = None) -> None:
    """graded.mp4 is the (already graded) joined video itself, copied as is; final.mp4 is the same picture with captions."""
    import shutil
    shutil.copyfile(raw, graded_out)
    subprocess.run(caption_only_command(raw, ass_filter, final_out, ffmpeg, final_preset), check=True, capture_output=True)
