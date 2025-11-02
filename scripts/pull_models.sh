#!/usr/bin/env bash
set -euo pipefail
ROOT="/mnt/d/iioksana"
ENV="$ROOT/.env"
[ -f "$ENV" ] && set -a && source "$ENV" && set +a

MODELS_DIR="${MODELS_DIR:-$ROOT/models}"
mkdir -p "$MODELS_DIR" "$HF_HOME" "$SENTENCE_TRANSFORMERS_HOME"

# STT model to prefetch for faster-whisper (tiny/base/small/medium/large-v3)
STT_MODEL="${STT_MODEL:-medium}"

echo "==> Prefetch faster-whisper model: $STT_MODEL into $MODELS_DIR"
python - <<PY
import os
os.environ.setdefault("HF_HOME", "$HF_HOME")
os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", "$SENTENCE_TRANSFORMERS_HOME")
os.environ.setdefault("TRANSFORMERS_CACHE", "$HF_HOME")
from faster_whisper import WhisperModel
m = WhisperModel("${STT_MODEL}", device="cpu", compute_type="int8", download_root="${MODELS_DIR}")
print("faster-whisper ok")
PY

echo "==> Prefetch embeddings (e5 + bge-m3) into HF cache on D"
python - <<PY
import os
os.environ.setdefault("HF_HOME", "$HF_HOME")
os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", "$SENTENCE_TRANSFORMERS_HOME")
os.environ.setdefault("TRANSFORMERS_CACHE", "$HF_HOME")
try:
    from sentence_transformers import SentenceTransformer
except Exception:
    import sys; sys.exit("Install: pip install sentence-transformers")
for name in ["intfloat/multilingual-e5-base", "BAAI/bge-m3"]:
    try:
        print("Downloading", name, "...")
        _ = SentenceTransformer(name)
        print("ok:", name)
    except Exception as e:
        print("skip:", name, e)
PY

echo "==> Done. Models are cached under $MODELS_DIR and $HF_HOME"
