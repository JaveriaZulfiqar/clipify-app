FROM python:3.12-slim

# ffmpeg is required today by voice.py and will be required by the Phase 2
# video assembly pipeline (MoviePy/FFmpeg). Installed at the image layer so
# both the API and worker containers have it. fonts-dejavu-core is pinned
# explicitly (rather than relying on it arriving transitively) since
# visual_effects.py's caption styles depend on specific font families
# actually being present for fontconfig to resolve.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl fonts-dejavu-core fontconfig \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Caption font choices (visual_effects.py's CAPTION_FONTS) beyond the
# DejaVu family above — Poppins (rounded modern sans, the CapCut/TikTok
# caption look) and Bebas Neue (tall condensed display face), both
# OFL-licensed free fonts, bundled as files rather than fetched at build
# time so a build never depends on GitHub being reachable.
COPY fonts/*.ttf /usr/share/fonts/truetype/clipify/
RUN fc-cache -f

COPY requirements.txt .
# --timeout/--retries: PyPI has been intermittently slow to serve large
# wheels (google-api-python-client's dependency tree) from this network —
# pip's 15s default timeout was killing the build mid-download.
RUN pip install --no-cache-dir --timeout=120 --retries=8 -r requirements.txt

# Optional Kokoro voice engine (services/tts_kokoro.py). Built in by default in docker-compose.yml (WITH_KOKORO=1);
# without it the app uses Edge-TTS. CPU-only torch, so no GPU libraries are pulled in.
ARG WITH_KOKORO=0
COPY requirements-kokoro.txt .
RUN if [ "$WITH_KOKORO" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends espeak-ng && rm -rf /var/lib/apt/lists/* \
      && pip install --no-cache-dir --timeout=120 --retries=8 torch --index-url https://download.pytorch.org/whl/cpu \
      && pip install --no-cache-dir --timeout=120 --retries=8 -r requirements-kokoro.txt; \
    fi

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
