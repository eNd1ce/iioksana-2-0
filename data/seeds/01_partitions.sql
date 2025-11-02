-- Создаём месячные партиции для message на 3 месяца назад и 6 вперёд.
DO $$
DECLARE
  start_date DATE := date_trunc('month', CURRENT_DATE) - INTERVAL '3 months';
  end_date   DATE := date_trunc('month', CURRENT_DATE) + INTERVAL '6 months';
  d DATE;
  part_name TEXT;
  from_ts TIMESTAMPTZ;
  to_ts   TIMESTAMPTZ;
BEGIN
  d := start_date;
  WHILE d <= end_date LOOP
    part_name := format('message_p_%s', to_char(d, 'YYYYMM'));
    from_ts := date_trunc('month', d);
    to_ts   := (date_trunc('month', d) + INTERVAL '1 month');
    EXECUTE format($f$
      DO $g$
      BEGIN
        IF NOT EXISTS (
          SELECT 1 FROM pg_class c
          JOIN pg_namespace n ON n.oid = c.relnamespace
          WHERE c.relname = '%I' AND n.nspname = 'public'
        ) THEN
          EXECUTE 'CREATE TABLE %I PARTITION OF message FOR VALUES FROM (''%s'') TO (''%s'')';
          EXECUTE 'CREATE INDEX IF NOT EXISTS idx_'||'%I'||'_chat_date ON '||quote_ident('%I')||' (chat_id, date DESC)';
          EXECUTE 'CREATE INDEX IF NOT EXISTS idx_'||'%I'||'_sender    ON '||quote_ident('%I')||' (sender_id)';
        END IF;
      END
      $g$;
    $f$, part_name, part_name, from_ts, to_ts, part_name, part_name, part_name, part_name);
    d := d + INTERVAL '1 month';
  END LOOP;
END$$;
