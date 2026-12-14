-- Run only against an isolated test PostgreSQL database with psql -X -v ON_ERROR_STOP=1.
-- The transaction is read-only and uses synthetic timestamps; no schema is required.
BEGIN READ ONLY;

WITH events(created_at, event_type, visitor_id) AS (
    VALUES
      ('2026-01-01 20:30:00+00'::timestamptz, 'page_view'::text, 'visitor-a'::text),
      ('2026-01-01 21:15:00+00'::timestamptz, 'page_view'::text, 'visitor-b'::text),
      ('2026-01-01 20:45:00+00'::timestamptz, 'download'::text, 'visitor-a'::text)
)
SELECT date(timezone('Asia/Almaty', created_at)) AS local_day,
       event_type, count(*) AS events, count(DISTINCT visitor_id) AS visitors
FROM events
GROUP BY date(timezone('Asia/Almaty', created_at)), event_type
ORDER BY date(timezone('Asia/Almaty', created_at)) DESC, event_type;

WITH events(created_at, visitor_id) AS (
    VALUES
      ('2026-01-01 20:30:00+00'::timestamptz, 'visitor-a'::text),
      ('2026-01-01 21:15:00+00'::timestamptz, 'visitor-b'::text)
)
SELECT extract(hour FROM timezone('Asia/Almaty', created_at)) AS local_hour,
       count(*) AS events, count(DISTINCT visitor_id) AS visitors
FROM events
GROUP BY extract(hour FROM timezone('Asia/Almaty', created_at))
ORDER BY extract(hour FROM timezone('Asia/Almaty', created_at));

ROLLBACK;
