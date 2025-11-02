#!/usr/bin/env bash
set -euo pipefail

ROOT="/mnt/d/iioksana"
echo "==> Preparing system deps for iioksana (WSL/Ubuntu)"

# 1) APT deps
sudo apt update
sudo apt install -y \
  ffmpeg \
  tesseract-ocr tesseract-ocr-rus tesseract-ocr-ukr \
  poppler-utils \
  git curl xz-utils \
  python3-venv python3-dev \
  build-essential pkg-config \
  libpq-dev \
  fonts-noto fonts-noto-cjk

# 2) Project dirs on D
mkdir -p "$ROOT"/{blobs,sessions,models,logs,exports}
mkdir -p "$ROOT"/.cache/{pip,hf,sentencetransformers}

# 3) .env sane defaults (append if not present)
ENV="$ROOT/.env"

add_env () { grep -q "^$1=" "$ENV" 2>/dev/null || echo "$1=$2" >> "$ENV"; }

touch "$ENV"
add_env "FFMPEG_BIN" "/usr/bin/ffmpeg"
add_env "FFPROBE_BIN" "/usr/bin/ffprobe"
add_env "BLOBS_DIR" "$ROOT/blobs"
add_env "MODELS_DIR" "$ROOT/models"
add_env "PIP_CACHE_DIR" "$ROOT/.cache/pip"
add_env "HF_HOME" "$ROOT/.cache/hf"
add_env "TRANSFORMERS_CACHE" "$ROOT/.cache/hf"   # совместимость
add_env "SENTENCE_TRANSFORMERS_HOME" "$ROOT/.cache/sentencetransformers"

# OCR defaults
add_env "OCR_LANG" "eng+rus+ukr"
add_env "OCR_PSM"  "3"
add_env "OCR_OEM"  "3"

# STT defaults
add_env "STT_BACKEND" "auto"
add_env "STT_MODEL" "medium"
add_env "STT_DEVICE" "auto"
add_env "STT_COMPUTE_TYPE" "int8"
add_env "STT_LANGUAGE" "auto"
add_env "VAD_LEVEL" "2"
add_env "VAD_PAD_MS" "120"
add_env "VAD_MIN_SEG_MS" "180"
add_env "LOUDNORM_TWO_PASS" "1"

# Qdrant defaults (можно менять позже)
add_env "USE_QDRANT" "1"
add_env "QDRANT_URL" "http://127.0.0.1:6333"
add_env "QDRANT_COLLECTION" "iioksana_messages"
add_env "QDRANT_VECTOR_SIZE" "1024"
add_env "QDRANT_DISTANCE" "Cosine"
add_env "QDRANT_AUTOFIX" "1"

# Export convenient vars in current shell (optional)
set -a; source "$ENV"; set +a

echo "==> System deps installed. Dirs and .env prepared at $ROOT"
echo "Next: activate your venv and 'pip install -U -r requirements.txt' (или точечно нужные пакеты)."
