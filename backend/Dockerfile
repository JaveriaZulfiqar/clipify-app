FROM python:3.12-slim

# ffmpeg is required today by voice.py and will be required by the Phase 2
# video assembly pipeline (MoviePy/FFmpeg). Installed at the image layer so
# both the API and worker containers have it.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
# --timeout/--retries: PyPI has been intermittently slow to serve large
# wheels (google-api-python-client's dependency tree) from this network —
# pip's 15s default timeout was killing the build mid-download.
RUN pip install --no-cache-dir --timeout=120 --retries=8 -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
