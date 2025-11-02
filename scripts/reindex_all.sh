#!/usr/bin/env bash
set -euo pipefail
ROOT="/mnt/d/iioksana"
ENV="$ROOT/.env"
[ -f "$ENV" ] && set -a && source "$ENV" && set +a

: "${DATABASE_URL:?Need DATABASE_URL in .env}"
: "${USE_QDRANT:=1}"

if [ "${USE_QDRANT}" != "1" ]; then
  echo "USE_QDRANT != 1 — индексация отключена. Set USE_QDRANT=1 in .env"
  exit 0
fi

PSQL_URL="$(echo "$DATABASE_URL" | sed 's/postgresql+psycopg2:/postgresql:/')"

# ограничение на количество сообщений на чат (0 = без лимита)
LIMIT="${1:-0}"

echo "==> Fetching chat_id list from DB..."
CHAT_IDS=$(psql "$PSQL_URL" -At -c "select chat_id from chat order by chat_id;") || {
  echo "psql error. Check DATABASE_URL and postgres is running."
  exit 1
}

if [ -z "$CHAT_IDS" ]; then
  echo "No chats in DB."
  exit 0
fi

echo "==> Reindexing chats into Qdrant..."
for CID in $CHAT_IDS; do
  echo "-- chat $CID"
  if [ "$LIMIT" = "0" ]; then
    python -m domain.services.retrieval index --chat "$CID" || { echo "fail chat $CID"; exit 1; }
  else
    python -m domain.services.retrieval index --chat "$CID" --limit "$LIMIT" || { echo "fail chat $CID"; exit 1; }
  fi
done

echo "==> Done."
