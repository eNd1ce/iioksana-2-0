#!/usr/bin/env bash
set -euo pipefail

ROOT="/mnt/d/iioksana"
VENV="$ROOT/.venv"

echo "==> [1/6] системные пакеты (apt)…"
sudo apt-get update -y
sudo apt-get install -y \
  python3-venv python3-dev build-essential \
  git curl jq \
  ffmpeg \
  tesseract-ocr tesseract-ocr-eng tesseract-ocr-rus tesseract-ocr-ukr \
  libpq-dev libmagic1 poppler-utils

echo "==> [2/6] каталоги кэшей/данных на D…"
mkdir -p "$ROOT"/{blobs,sessions,models,logs,.cache}
mkdir -p "$ROOT/.cache"/{pip,hf,sentencetransformers}

# экспортируем кэши в ~/.bashrc если ещё не прописаны
grep -q 'PIP_CACHE_DIR=' ~/.bashrc || cat >> ~/.bashrc <<'EOF'
# iioksana caches on D:
export PIP_CACHE_DIR=/mnt/d/iioksana/.cache/pip
export HF_HOME=/mnt/d/iioksana/.cache/hf
export TRANSFORMERS_CACHE=/mnt/d/iioksana/.cache/hf
export SENTENCE_TRANSFORMERS_HOME=/mnt/d/iioksana/.cache/sentencetransformers
EOF

export PIP_CACHE_DIR="$ROOT/.cache/pip"
export HF_HOME="$ROOT/.cache/hf"
export TRANSFORMERS_CACHE="$ROOT/.cache/hf"
export SENTENCE_TRANSFORMERS_HOME="$ROOT/.cache/sentencetransformers"

echo "==> [3/6] виртуальное окружение на D…"
if [ ! -d "$VENV" ]; then
  python3 -m venv "$VENV"
fi
# shellcheck disable=SC1090
source "$VENV/bin/activate"
python -m pip install --upgrade pip wheel setuptools

echo "==> [4/6] установка python-зависимостей…"
REQS="$ROOT/requirements/requirements-all.txt"
if [ "${1-}" = "minimal" ]; then
  REQS="$ROOT/requirements/requirements-core.txt"
elif [ "${1-}" = "core" ]; then
  REQS="$ROOT/requirements/requirements-core.txt"
elif [ "${1-}" = "rag" ]; then
  REQS="$ROOT/requirements/requirements-rag.txt"
elif [ "${1-}" = "media" ]; then
  REQS="$ROOT/requirements/requirements-media.txt"
elif [ "${1-}" = "db" ]; then
  REQS="$ROOT/requirements/requirements-db.txt"
fi
pip install -r "$REQS"

# по флагу — локальная LLM (llama.cpp)
if [ "${2-}" = "llm-local" ] || [ "${1-}" = "llm-local" ]; then
  pip install -r "$ROOT/requirements/requirements-llm-local.txt" || {
    echo "!! llama-cpp-python не встал. Это нормально на некоторых системах без компилятора/CUDA."
    echo "   Можно оставить режим OpenAI или поставить позже."
  }
fi

echo "==> [5/6] быстрая проверка ключевых утилит…"
command -v ffmpeg >/dev/null && ffmpeg -version | head -n1 || echo "ffmpeg not found"
command -v tesseract >/dev/null && tesseract --version | head -n1 || echo "tesseract not found"

echo "==> [6/6] готово. Активируй venv и запускай UI:"
echo "source $VENV/bin/activate"
echo "make ui"
