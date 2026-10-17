"""Self-hosted lip-sync: Wav2Lip (ONNX) on the server's own CPU.

Given one face photo and a slice of the real voiceover, it renders a talking
head: the mouth region is re-drawn frame by frame to match the audio while the
rest of the photo stays still. Why this exists: every free *hosted* lip-sync
Space tested was broken, took minutes on CPU, or shared a tiny per-account GPU
quota. This runs on our own box — no quota, no third-party uptime — because
Wav2Lip only generates a 96x96 mouth patch per frame, which is light enough for
a CPU through onnxruntime (no PyTorch needed).

Pipeline: audio -> mel spectrogram (re-implemented in numpy to match
Wav2Lip's audio.py) -> per-frame mel window + masked/reference face -> ONNX
model -> 96x96 patch -> feathered paste back into the photo -> ffmpeg.

Returns None on any failure (no face found, model missing, etc.) so the caller
falls back to the voice-reactive avatar.
"""
import os
import subprocess
import urllib.request
from pathlib import Path

import numpy as np

MODEL_URL = "https://huggingface.co/bluefoxcreation/Wav2lip-Onnx/resolve/main/wav2lip_gan.onnx"
MODEL_PATH = Path(os.getenv("WAV2LIP_MODEL", str(Path(__file__).resolve().parent.parent.parent / "models" / "wav2lip_gan.onnx")))

SR, N_FFT, HOP, WIN, N_MELS, FMIN, FMAX = 16000, 800, 200, 800, 80, 55, 7600
PREEMPH, REF_DB, MIN_DB, MAX_ABS = 0.97, 20.0, -100.0, 4.0
MEL_STEP = 16
FPS = 25

_session = None


def _ensure_model() -> Path:
    if not MODEL_PATH.exists():
        MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = MODEL_PATH.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URL, tmp)
        tmp.rename(MODEL_PATH)
    return MODEL_PATH


def _get_session():
    global _session
    if _session is None:
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = os.cpu_count() or 2
        _session = ort.InferenceSession(str(_ensure_model()), opts, providers=["CPUExecutionProvider"])
    return _session


def _mel_basis() -> np.ndarray:
    """librosa.filters.mel(sr, n_fft, n_mels, fmin, fmax): Slaney scale + area norm."""
    def hz_to_mel(f):
        f = np.asarray(f, dtype=np.float64)
        lin = f / (200.0 / 3)
        log_t = 1000.0 / (200.0 / 3)
        logstep = np.log(6.4) / 27.0
        return np.where(f >= 1000.0, log_t + np.log(np.maximum(f, 1e-9) / 1000.0) / logstep, lin)

    def mel_to_hz(m):
        m = np.asarray(m, dtype=np.float64)
        lin = (200.0 / 3) * m
        log_t = 1000.0 / (200.0 / 3)
        logstep = np.log(6.4) / 27.0
        return np.where(m >= log_t, 1000.0 * np.exp(logstep * (m - log_t)), lin)

    fftfreqs = np.linspace(0, SR / 2, 1 + N_FFT // 2)
    mel_f = mel_to_hz(np.linspace(hz_to_mel(FMIN), hz_to_mel(FMAX), N_MELS + 2))
    fdiff = np.diff(mel_f)
    ramps = mel_f[:, None] - fftfreqs[None, :]
    lower = -ramps[:-2] / fdiff[:-1, None]
    upper = ramps[2:] / fdiff[1:, None]
    weights = np.maximum(0, np.minimum(lower, upper))
    weights *= (2.0 / (mel_f[2 : N_MELS + 2] - mel_f[:N_MELS]))[:, None]
    return weights.astype(np.float32)


def melspectrogram(wav: np.ndarray) -> np.ndarray:
    """Wav2Lip's audio.melspectrogram: preemphasis -> STFT -> mel -> dB -> normalise to [-4, 4]."""
    wav = np.append(wav[0], wav[1:] - PREEMPH * wav[:-1]).astype(np.float32)
    pad = N_FFT // 2
    padded = np.pad(wav, (pad, pad), mode="reflect")
    window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(WIN) / WIN)).astype(np.float32)  # periodic hann
    n_frames = 1 + (len(padded) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n_frames)[:, None]
    spec = np.abs(np.fft.rfft(padded[idx] * window, axis=1)).T  # (1 + n_fft/2, T)
    mel = _mel_basis() @ spec
    db = 20 * np.log10(np.maximum(1e-5, mel)) - REF_DB
    return np.clip((2 * MAX_ABS) * ((db - MIN_DB) / (-MIN_DB)) - MAX_ABS, -MAX_ABS, MAX_ABS).astype(np.float32)


def _load_audio(path: str) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
        capture_output=True, check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _frame_envelope(wav: np.ndarray, n: int) -> list[float]:
    """Per-video-frame loudness in 0..1 (to drive head movement)."""
    hop = max(len(wav) // max(n, 1), 1)
    rms = np.array([np.sqrt(np.mean(wav[i * hop : (i + 1) * hop] ** 2)) if wav[i * hop : (i + 1) * hop].size else 0.0 for i in range(n)])
    peak = float(np.percentile(rms, 95)) or 1.0
    return np.clip(rms / peak, 0, 1).tolist()


def _head_motion(frame: np.ndarray, t: float, e: float) -> np.ndarray:
    """Small natural head movement: a slow sway and nod plus a lift on loud
    syllables, so the whole face moves, not just the mouth."""
    import cv2

    h, w = frame.shape[:2]
    angle = 1.6 * np.sin(t * 1.7) + 0.8 * np.sin(t * 0.6)
    scale = 1.045 + 0.02 * e
    dx = 4.0 * np.sin(t * 1.1)
    dy = 3.0 * np.sin(t * 2.3) - 4.0 * e
    m = cv2.getRotationMatrix2D((w / 2, h * 0.62), float(angle), float(scale))
    m[0, 2] += dx
    m[1, 2] += dy
    return cv2.warpAffine(frame, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _detect_face(bgr: np.ndarray):
    """Largest frontal face box (x1, y1, x2, y2), padded below to include the chin."""
    import cv2

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(max(64, bgr.shape[1] // 8),) * 2)
    if len(faces) == 0:
        return None
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    H, W = bgr.shape[:2]
    return max(x, 0), max(y, 0), min(x + w, W), min(y + h + int(0.12 * h), H)


def _head_and_shoulders(bgr: np.ndarray, size: int) -> np.ndarray | None:
    """Crops a square around the largest face (about 2.6x the face width,
    nudged down to include shoulders) and resizes it to `size`, so the mouth
    gets as many pixels as possible even when the source is a wide or
    full-body photo. Returns None when no face is found."""
    import cv2

    H, W = bgr.shape[:2]
    scale = 800 / max(H, W) if max(H, W) > 800 else 1.0
    small = cv2.resize(bgr, (int(W * scale), int(H * scale))) if scale < 1 else bgr
    box = _detect_face(small)
    if box is None:
        return None
    x1, y1, x2, y2 = (v / scale for v in box)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2 + 0.25 * (y2 - y1)
    side = int(min(max((x2 - x1) * 2.6, 160), min(H, W)))
    left = int(min(max(cx - side / 2, 0), W - side))
    top = int(min(max(cy - side / 2, 0), H - side))
    return cv2.resize(bgr[top : top + side, left : left + side], (size, size), interpolation=cv2.INTER_AREA)


def generate_talking_clip(audio_path: str, portrait_path: str, work_dir: Path, size: int = 512, fast: bool = False) -> Path | None:
    """Silent-or-muxed MP4 (25 fps, `size` px square, with the audio) of the
    portrait speaking `audio_path`, or None if it could not be made."""
    try:
        import cv2

        # fast: a smaller picture at 15 fps instead of 25 — roughly 3x quicker,
        # visibly softer and a little less smooth.
        if fast:
            size, fps = min(size, 320), 15
        else:
            fps = FPS

        bgr = cv2.imread(portrait_path)
        if bgr is None:
            return None
        bgr = _head_and_shoulders(bgr, size)
        if bgr is None:
            return None
        box = _detect_face(bgr)
        if box is None:
            return None
        x1, y1, x2, y2 = box
        wav = _load_audio(audio_path)
        if wav.size < SR // 4:
            return None
        mel = melspectrogram(wav)
        n_frames = max(int(len(wav) / SR * fps), 1)
        session = _get_session()

        face = cv2.resize(bgr[y1:y2, x1:x2], (96, 96)).astype(np.float32)
        masked = face.copy()
        masked[48:] = 0
        vid6 = np.concatenate([masked, face], axis=2).transpose(2, 0, 1) / 255.0  # (6, 96, 96)

        # fast mode runs the model on every 2nd frame and blends the frames in
        # between — the model is what takes the time.
        step = 2 if fast else 1
        keys = list(range(0, n_frames, step))
        if keys[-1] != n_frames - 1:
            keys.append(n_frames - 1)
        mels = []
        for i in keys:
            start = int(80.0 * i / fps)
            chunk = mel[:, start : start + MEL_STEP]
            if chunk.shape[1] < MEL_STEP:
                chunk = mel[:, -MEL_STEP:]
            mels.append(chunk)
        mels = np.stack(mels)[:, None, :, :].astype(np.float32)  # (N, 1, 80, 16)

        patches = []
        batch = 32
        for b in range(0, len(keys), batch):
            m = mels[b : b + batch]
            v = np.repeat(vid6[None].astype(np.float32), len(m), axis=0)
            out = session.run(None, {"mel": m, "vid": v})[0]  # (B, 3, 96, 96) in 0..1
            patches.extend((out.transpose(0, 2, 3, 1) * 255.0).clip(0, 255).astype(np.uint8))
        if step > 1:
            full = []
            for i in range(n_frames):
                k = min(i // step, len(patches) - 1)
                nxt = min(k + 1, len(patches) - 1)
                w = (i - keys[k]) / max(keys[nxt] - keys[k], 1) if nxt != k else 0.0
                full.append(((1 - w) * patches[k].astype(np.float32) + w * patches[nxt].astype(np.float32)).astype(np.uint8))
            patches = full

        bw, bh = x2 - x1, y2 - y1
        # Only the lower face (mouth, jaw) takes the model's output: its 96 px
        # patch is soft, so pasting the whole box blurred the eyes and made
        # the face look like a sticker. A wide soft edge hides the seam.
        feather = np.zeros((bh, bw), np.float32)
        cv2.rectangle(feather, (bw // 7, int(bh * 0.52)), (bw - bw // 7, bh - bh // 12), 1.0, -1)
        feather = cv2.GaussianBlur(feather, (0, 0), max(bw // 9, 3))[..., None]

        env = _frame_envelope(wav, len(patches))
        out_path = work_dir / f"lipsync_{abs(hash((audio_path, portrait_path))) % 10_000_000}.mp4"
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{size}x{size}",
             "-r", str(fps), "-i", "-", "-i", audio_path, "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out_path)],
            stdin=subprocess.PIPE,
        )
        region = bgr[y1:y2, x1:x2].astype(np.float32)
        prev = None
        for n, patch in enumerate(patches):
            p = cv2.resize(patch, (bw, bh), interpolation=cv2.INTER_CUBIC).astype(np.float32)
            # Temporal smoothing: the model flickers frame to frame, which
            # reads as a wobbling chin; blend each patch with the last one.
            p = p if prev is None else 0.55 * p + 0.45 * prev
            prev = p
            frame = bgr.copy()
            frame[y1:y2, x1:x2] = (p * feather + region * (1 - feather)).astype(np.uint8)
            proc.stdin.write(_head_motion(frame, n / fps, env[n]).tobytes())
        proc.stdin.close()
        if proc.wait() != 0 or not out_path.exists():
            return None
        return out_path
    except Exception:
        return None
