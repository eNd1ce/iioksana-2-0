#!/usr/bin/env bash
set -euo pipefail
ROOT="/mnt/d/iioksana"
ENV="$ROOT/.env"
[ -f "$ENV" ] && set -a && source "$ENV" && set +a

if [ $# -lt 1 ]; then
  echo "usage: $0 <chat_id> [jsonl|csv]"
  exit 1
fi

CHAT_ID="$1"
FMT="${2:-jsonl}"
OUT_DIR="$ROOT/exports"
mkdir -p "$OUT_DIR"

PSQL_URL="$(echo "${DATABASE_URL:?Need DATABASE_URL}" | sed 's/postgresql+psycopg2:/postgresql:/')"

TS=$(date +%Y%m%d_%H%M%S)
OUT="$OUT_DIR/chat_${CHAT_ID}_${TS}.${FMT}"

echo "==> Export chat $CHAT_ID to $OUT"

if [ "$FMT" = "jsonl" ]; then
  psql "$PSQL_URL" -t -A -F $'\t' -c "
    SELECT
      m.id,
      m.chat_id,
      m.msg_id,
      m.sender_id,
      to_char(m.date, 'YYYY-MM-DD\"T\"HH24:MI:SSOF') as date_iso,
      coalesce(m.text,'') as text,
      coalesce(m.media_type,'') as media_type,
      coalesce(m.media_path,'') as media_path,
      coalesce(m.ocr_text,'') as ocr_text,
      coalesce(m.stt_text,'') as stt_text,
      coalesce(m.caption,'') as caption
    FROM message m WHERE m.chat_id=$CHAT_ID
    ORDER BY m.date ASC;
  " | python3 - <<'PY' > "$OUT"
import sys, json
for line in sys.stdin:
    line=line.rstrip("\n")
    if not line: 
        continue
    parts=line.split("\t")
    d={
      "id": int(parts[0]),
      "chat_id": int(parts[1]),
      "msg_id": int(parts[2]) if parts[2] else None,
      "sender_id": int(parts[3]) if parts[3] else None,
      "date": parts[4],
      "text": parts[5],
      "media_type": parts[6],
      "media_path": parts[7],
      "ocr_text": parts[8],
      "stt_text": parts[9],
      "caption": parts[10],
    }
    print(json.dumps(d, ensure_ascii=False))
PY
elif [ "$FMT" = "csv" ]; then
  psql "$PSQL_URL" -c "\copy (
    SELECT
      m.id, m.chat_id, m.msg_id, m.sender_id, m.date, m.text, m.media_type, m.media_path, m.ocr_text, m.stt_text, m.caption
    FROM message m WHERE m.chat_id=$CHAT_ID ORDER BY m.date ASC
  ) TO STDOUT WITH CSV HEADER" > "$OUT"
else
  echo "unknown format: $FMT"
  exit 1
fi

echo "OK -> $OUT"
