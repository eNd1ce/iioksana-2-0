-- PostgreSQL schema for iioksana (fixed PK for partitioned table)

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Пользователи Telegram
CREATE TABLE IF NOT EXISTS app_user (
    user_id      BIGINT PRIMARY KEY,
    is_bot       BOOLEAN NOT NULL DEFAULT FALSE,
    username     TEXT,
    first_name   TEXT,
    last_name    TEXT,
    lang_code    TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Чаты
CREATE TABLE IF NOT EXISTS chat (
    chat_id      BIGINT PRIMARY KEY,
    kind         TEXT NOT NULL,  -- private|group|supergroup|channel
    title        TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Участники чата
CREATE TABLE IF NOT EXISTS chat_member (
    chat_id      BIGINT NOT NULL REFERENCES chat(chat_id) ON DELETE CASCADE,
    user_id      BIGINT NOT NULL REFERENCES app_user(user_id) ON DELETE CASCADE,
    role         TEXT,
    joined_at    TIMESTAMPTZ,
    PRIMARY KEY (chat_id, user_id)
);

-- Сообщения (PARTITIONED по дате)
CREATE TABLE IF NOT EXISTS message (
    id           BIGSERIAL,  -- не PK; удобный суррогат для логов
    chat_id      BIGINT NOT NULL REFERENCES chat(chat_id) ON DELETE CASCADE,
    msg_id       BIGINT NOT NULL,   -- message id в рамках чата
    sender_id    BIGINT REFERENCES app_user(user_id),
    date         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reply_to     BIGINT,
    text         TEXT,
    media_type   TEXT,
    media_path   TEXT,
    ocr_text     TEXT,
    stt_text     TEXT,
    caption      TEXT,
    meta         JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (chat_id, msg_id, date)    -- <-- включает ключ партиционирования
) PARTITION BY RANGE (date);

-- Индексы
CREATE INDEX IF NOT EXISTS idx_message_id         ON message (id);             -- для быстрых джойнов по id
CREATE INDEX IF NOT EXISTS idx_message_chat_msg   ON message (chat_id, msg_id);-- быстрый поиск по паре
CREATE INDEX IF NOT EXISTS idx_message_chat_date  ON message (chat_id, date DESC);
CREATE INDEX IF NOT EXISTS idx_message_sender     ON message (sender_id);
CREATE INDEX IF NOT EXISTS idx_message_meta_gin   ON message USING gin (meta);

-- Дефолтная партиция
CREATE TABLE IF NOT EXISTS message_p_default
    PARTITION OF message DEFAULT;

-- Вложения
CREATE TABLE IF NOT EXISTS attachment (
    id           BIGSERIAL PRIMARY KEY,
    chat_id      BIGINT NOT NULL,
    msg_id       BIGINT NOT NULL,
    msg_date     TIMESTAMPTZ NOT NULL,
    file_path    TEXT NOT NULL,
    file_sha256  TEXT,
    mime_type    TEXT,
    size_bytes   BIGINT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (chat_id, msg_id, msg_date)
        REFERENCES message(chat_id, msg_id, date) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_attachment_msg ON attachment (chat_id, msg_id, msg_date);

-- Персона чата
CREATE TABLE IF NOT EXISTS persona (
    chat_id      BIGINT PRIMARY KEY REFERENCES chat(chat_id) ON DELETE CASCADE,
    tone         TEXT,
    style        JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Долговременная память
CREATE TABLE IF NOT EXISTS memory (
    id           BIGSERIAL PRIMARY KEY,
    chat_id      BIGINT REFERENCES chat(chat_id) ON DELETE CASCADE,
    user_id      BIGINT REFERENCES app_user(user_id) ON DELETE SET NULL,
    kind         TEXT NOT NULL,               -- fact|event|summary|pin|...
    content      TEXT NOT NULL,
    importance   SMALLINT NOT NULL DEFAULT 1, -- 1..5
    meta         JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_memory_chat_kind ON memory (chat_id, kind, created_at DESC);

-- Джобы воркеров
CREATE TABLE IF NOT EXISTS job (
    id           BIGSERIAL PRIMARY KEY,
    rq_job_id    TEXT UNIQUE,
    kind         TEXT NOT NULL,               -- stt_transcribe|video_process|ocr_image|...
    status       TEXT NOT NULL,               -- queued|started|done|failed
    payload      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_job_kind_status ON job (kind, status, created_at DESC);

-- Итоговые сжатия/резюме диалогов
CREATE TABLE IF NOT EXISTS summary (
    id           BIGSERIAL PRIMARY KEY,
    chat_id      BIGINT NOT NULL REFERENCES chat(chat_id) ON DELETE CASCADE,
    period_start TIMESTAMPTZ,
    period_end   TIMESTAMPTZ,
    text         TEXT NOT NULL,
    meta         JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_summary_chat ON summary (chat_id, created_at DESC);

-- Для trgm-индексов нужна расширение pg_trgm:
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Опциональные trigram-индексы
CREATE INDEX IF NOT EXISTS idx_message_text_trgm ON message USING gin (text gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_message_stt_trgm  ON message USING gin (stt_text gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_message_ocr_trgm  ON message USING gin (ocr_text gin_trgm_ops);
