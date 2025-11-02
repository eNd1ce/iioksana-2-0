FROM python:3.12-slim

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ffmpeg \
    tesseract-ocr tesseract-ocr-rus tesseract-ocr-ukr \
    poppler-utils \
    build-essential \
    gcc \
    libpq-dev \
    curl \
    ca-certificates \
  && rm -rf /var/lib/apt/lists/*

ENV PIP_NO_CACHE_DIR=1 \
    PIP_CACHE_DIR=/mnt/d/iioksana/.cache/pip \
    HF_HOME=/mnt/d/iioksana/.cache/hf \
    TRANSFORMERS_CACHE=/mnt/d/iioksana/.cache/hf \
    SENTENCE_TRANSFORMERS_HOME=/mnt/d/iioksana/.cache/sentencetransformers \
    FFMPEG_BIN=/usr/bin/ffmpeg \
    FFPROBE_BIN=/usr/bin/ffprobe

WORKDIR /mnt/d/iioksana

RUN python -m pip install --upgrade pip && pip install \
    telethon python-dotenv \
    asyncpg psycopg2-binary \
    qdrant-client \
    faster-whisper webrtcvad openai-whisper \
    pillow pytesseract pymupdf pdf2image \
    requests sentence-transformers rq redis

# команда — в compose (apps.workers.queue_worker)
