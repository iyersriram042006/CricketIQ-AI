-- Step 3G.2B: validate staged constraints, then enforce NOT NULL.
-- Each committed validation stage is explicit; psql ON_ERROR_STOP or a
-- psycopg2 autocommit cursor must stop on the first error. A failed later
-- stage leaves earlier validated constraints safe for an identical rerun.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '120s';
DO $migration$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.deliveries'::regclass
          AND conname = 'deliveries_delivery_seq_required'
          AND contype = 'c'
          AND regexp_replace(pg_get_constraintdef(oid), ' NOT VALID$', '') = 'CHECK (((delivery_seq IS NOT NULL) AND (delivery_seq > 0)))'
    ) THEN
        RAISE EXCEPTION 'Migration 010 delivery sequence check is missing or incompatible';
    END IF;
END
$migration$;
ALTER TABLE public.deliveries VALIDATE CONSTRAINT deliveries_delivery_seq_required;
COMMIT;

BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '120s';
DO $migration$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.wickets'::regclass
          AND conname = 'wickets_event_identity_check'
          AND contype = 'c'
          AND regexp_replace(pg_get_constraintdef(oid), ' NOT VALID$', '') = 'CHECK (((delivery_seq IS NOT NULL) AND (wicket_event_seq IS NOT NULL) AND (delivery_seq > 0) AND (wicket_event_seq > 0)))'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.wickets'::regclass
          AND conname = 'wickets_event_identity_key'
          AND contype = 'u'
          AND pg_get_constraintdef(oid) = 'UNIQUE (match_id, innings_number, delivery_seq, wicket_event_seq)'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.wickets'::regclass
          AND conname = 'wickets_delivery_position_fkey'
          AND contype = 'f'
          AND regexp_replace(pg_get_constraintdef(oid), ' NOT VALID$', '') = 'FOREIGN KEY (match_id, innings_number, delivery_seq) REFERENCES deliveries(match_id, innings_number, delivery_seq)'
    ) THEN
        RAISE EXCEPTION 'Migration 010 wicket identity constraints are missing or incompatible';
    END IF;
END
$migration$;
ALTER TABLE public.wickets VALIDATE CONSTRAINT wickets_event_identity_check;
ALTER TABLE public.wickets VALIDATE CONSTRAINT wickets_delivery_position_fkey;
COMMIT;

BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '120s';
-- Parent deliveries is locked before child wickets, consistent with 010.
DO $migration$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.deliveries'::regclass
          AND conname = 'deliveries_delivery_seq_required' AND convalidated
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.wickets'::regclass
          AND conname IN ('wickets_event_identity_check', 'wickets_delivery_position_fkey')
          AND convalidated
        GROUP BY conrelid HAVING COUNT(*) = 2
    ) THEN
        RAISE EXCEPTION 'Wicket identity constraints must be validated before NOT NULL';
    END IF;
END
$migration$;
ALTER TABLE public.deliveries ALTER COLUMN delivery_seq SET NOT NULL;
ALTER TABLE public.wickets
    ALTER COLUMN delivery_seq SET NOT NULL,
    ALTER COLUMN wicket_event_seq SET NOT NULL;
COMMIT;
