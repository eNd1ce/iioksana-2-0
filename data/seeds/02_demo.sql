-- Демоданные (опционально). Можно запускать повторно — конфликты игнорируем.
INSERT INTO chat (chat_id, kind, title) VALUES
  (0, 'private', 'local-demo')
ON CONFLICT (chat_id) DO NOTHING;

INSERT INTO persona (chat_id, tone, style) VALUES
  (0, 'дружелюбный', '{"emoji": true, "short": false}')
ON CONFLICT (chat_id) DO UPDATE SET tone = EXCLUDED.tone;
