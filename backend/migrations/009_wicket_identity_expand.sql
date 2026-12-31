-- Step 3G.2B: nullable wicket event identity. Apply only after 008.
-- Lock order in later stages: deliveries, then wickets.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '120s';

DO $migration$
DECLARE
    position_index oid := to_regclass('public.uq_deliveries_position');
    valid_position boolean;
    valid_fielder_index boolean;
    existing_columns integer;
BEGIN
    IF to_regclass('public.deliveries') IS NULL
       OR to_regclass('public.wickets') IS NULL
       OR to_regclass('public.wicket_fielders') IS NULL
       OR to_regclass('public.player_bowling_match_stats') IS NULL
       OR to_regclass('public.idx_wicket_fielders_fielder_id') IS NULL
       OR NOT EXISTS (
           SELECT 1 FROM pg_constraint
           WHERE conrelid = to_regclass('public.deliveries')
             AND conname = 'deliveries_extras_sum_check'
             AND contype = 'c' AND convalidated
       ) THEN
        RAISE EXCEPTION 'Prerequisite migrations 006-008 are incomplete';
    END IF;

    SELECT i.indrelid = to_regclass('public.deliveries')
           AND i.indisunique AND i.indisvalid AND i.indisready
           AND i.indpred IS NULL AND i.indexprs IS NULL
           AND i.indnkeyatts = 3 AND i.indnatts = 3
           AND am.amname = 'btree'
           AND ARRAY(
               SELECT a.attname
               FROM unnest(i.indkey::int2[]) WITH ORDINALITY AS k(attnum, ord)
               JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
               ORDER BY k.ord
           ) = ARRAY['match_id', 'innings_number', 'delivery_seq']::name[]
    INTO valid_position
    FROM pg_index i JOIN pg_class idx ON idx.oid = i.indexrelid
    JOIN pg_am am ON am.oid = idx.relam
    WHERE i.indexrelid = position_index;
    IF NOT COALESCE(valid_position, false) THEN
        RAISE EXCEPTION 'uq_deliveries_position is missing or incompatible';
    END IF;

    SELECT i.indrelid = to_regclass('public.wicket_fielders')
           AND NOT i.indisunique AND i.indisvalid AND i.indisready
           AND i.indpred IS NULL AND i.indexprs IS NULL
           AND i.indnkeyatts = 1 AND i.indnatts = 1
           AND am.amname = 'btree'
           AND ARRAY(
               SELECT a.attname FROM unnest(i.indkey::int2[]) AS k(attnum)
               JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
           ) = ARRAY['fielder_id']::name[]
    INTO valid_fielder_index
    FROM pg_index i JOIN pg_class idx ON idx.oid = i.indexrelid
    JOIN pg_am am ON am.oid = idx.relam
    WHERE i.indexrelid = to_regclass('public.idx_wicket_fielders_fielder_id');
    IF NOT COALESCE(valid_fielder_index, false) THEN
        RAISE EXCEPTION 'idx_wicket_fielders_fielder_id is missing or incompatible';
    END IF;

    IF EXISTS (SELECT 1 FROM public.deliveries WHERE delivery_seq IS NULL OR delivery_seq <= 0) THEN
        RAISE EXCEPTION 'deliveries.delivery_seq must be populated and positive before 009';
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = to_regclass('public.wickets') AND NOT attisdropped
          AND ((attname = 'delivery_seq' AND
                (atttypid <> 'integer'::regtype OR atthasdef))
            OR (attname = 'wicket_event_seq' AND
                (atttypid <> 'smallint'::regtype OR atthasdef)))
    ) THEN
        RAISE EXCEPTION 'Existing wicket identity column has an incompatible definition';
    END IF;
    SELECT COUNT(*) INTO existing_columns
    FROM pg_attribute
    WHERE attrelid = to_regclass('public.wickets') AND NOT attisdropped
      AND attname IN ('delivery_seq', 'wicket_event_seq');
    IF existing_columns = 1 THEN
        RAISE EXCEPTION 'Partially applied wicket identity columns are incompatible with 009';
    END IF;
END
$migration$;

ALTER TABLE public.wickets
    ADD COLUMN IF NOT EXISTS delivery_seq integer,
    ADD COLUMN IF NOT EXISTS wicket_event_seq smallint;

COMMIT;
