-- Step 3G.2B: enforce new wicket identity writes after the raw backfill.
-- Lock parent deliveries before child wickets. The unique build is small but
-- takes ACCESS EXCLUSIVE; do this in a measured maintenance window.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '120s';
LOCK TABLE public.deliveries IN ACCESS EXCLUSIVE MODE;
LOCK TABLE public.wickets IN ACCESS EXCLUSIVE MODE;

DO $migration$
DECLARE
    definition text;
    valid_position boolean;
    valid_fielder_index boolean;
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = to_regclass('public.wickets')
          AND attname = 'delivery_seq' AND atttypid = 'integer'::regtype
          AND NOT attisdropped AND NOT atthasdef
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = to_regclass('public.wickets')
          AND attname = 'wicket_event_seq' AND atttypid = 'smallint'::regtype
          AND NOT attisdropped AND NOT atthasdef
    ) OR to_regclass('public.idx_wicket_fielders_fielder_id') IS NULL THEN
        RAISE EXCEPTION 'Prerequisite migrations 008-009 are incomplete';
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
    WHERE i.indexrelid = to_regclass('public.uq_deliveries_position');
    IF NOT COALESCE(valid_position, false) THEN
        RAISE EXCEPTION 'uq_deliveries_position is missing or incompatible';
    END IF;
    SELECT i.indrelid = to_regclass('public.wicket_fielders')
           AND NOT i.indisunique AND i.indisvalid AND i.indisready
           AND i.indpred IS NULL AND i.indexprs IS NULL
           AND i.indnkeyatts = 1 AND i.indnatts = 1 AND am.amname = 'btree'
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

    IF EXISTS (SELECT 1 FROM public.deliveries WHERE delivery_seq IS NULL OR delivery_seq <= 0)
       OR EXISTS (
           SELECT 1 FROM public.wickets
           WHERE delivery_seq IS NULL OR delivery_seq <= 0
              OR wicket_event_seq IS NULL OR wicket_event_seq <= 0
       ) THEN
        RAISE EXCEPTION 'Exact delivery and wicket event sequences must be populated and positive before 010';
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.wickets
        GROUP BY match_id, innings_number, delivery_seq, wicket_event_seq
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Duplicate wicket event identity before 010';
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.wickets w
        LEFT JOIN public.deliveries d
          ON d.match_id = w.match_id AND d.innings_number = w.innings_number
         AND d.delivery_seq = w.delivery_seq
        WHERE d.delivery_id IS NULL OR d.over_number <> w.over_number
           OR d.ball_number <> w.ball_number OR d.bowler <> w.bowler
           OR d.batting_team <> w.batting_team
    ) THEN
        RAISE EXCEPTION 'Wicket identity has orphan or conflicting delivery fields before 010';
    END IF;

    SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint
    WHERE conrelid = 'public.wickets'::regclass
      AND conname = 'wickets_event_identity_key';
    IF definition IS NULL THEN
        ALTER TABLE public.wickets ADD CONSTRAINT wickets_event_identity_key
            UNIQUE (match_id, innings_number, delivery_seq, wicket_event_seq);
    ELSIF definition <> 'UNIQUE (match_id, innings_number, delivery_seq, wicket_event_seq)' THEN
        RAISE EXCEPTION 'Existing wickets_event_identity_key has incompatible definition';
    END IF;

    SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint
    WHERE conrelid = 'public.wickets'::regclass
      AND conname = 'wickets_event_identity_check';
    IF definition IS NULL THEN
        ALTER TABLE public.wickets ADD CONSTRAINT wickets_event_identity_check
            CHECK (delivery_seq IS NOT NULL AND wicket_event_seq IS NOT NULL
                   AND delivery_seq > 0 AND wicket_event_seq > 0) NOT VALID;
    ELSIF regexp_replace(definition, ' NOT VALID$', '') <> 'CHECK (((delivery_seq IS NOT NULL) AND (wicket_event_seq IS NOT NULL) AND (delivery_seq > 0) AND (wicket_event_seq > 0)))' THEN
        RAISE EXCEPTION 'Existing wickets_event_identity_check has incompatible definition';
    END IF;

    SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint
    WHERE conrelid = 'public.deliveries'::regclass
      AND conname = 'deliveries_delivery_seq_required';
    IF definition IS NULL THEN
        ALTER TABLE public.deliveries ADD CONSTRAINT deliveries_delivery_seq_required
            CHECK (delivery_seq IS NOT NULL AND delivery_seq > 0) NOT VALID;
    ELSIF regexp_replace(definition, ' NOT VALID$', '') <> 'CHECK (((delivery_seq IS NOT NULL) AND (delivery_seq > 0)))' THEN
        RAISE EXCEPTION 'Existing deliveries_delivery_seq_required has incompatible definition';
    END IF;

    SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint
    WHERE conrelid = 'public.wickets'::regclass
      AND conname = 'wickets_delivery_position_fkey';
    IF definition IS NULL THEN
        ALTER TABLE public.wickets ADD CONSTRAINT wickets_delivery_position_fkey
            FOREIGN KEY (match_id, innings_number, delivery_seq)
            REFERENCES public.deliveries (match_id, innings_number, delivery_seq)
            ON UPDATE NO ACTION ON DELETE NO ACTION NOT VALID;
    ELSIF regexp_replace(definition, ' NOT VALID$', '') <> 'FOREIGN KEY (match_id, innings_number, delivery_seq) REFERENCES deliveries(match_id, innings_number, delivery_seq)' THEN
        RAISE EXCEPTION 'Existing wickets_delivery_position_fkey has incompatible definition';
    END IF;
END
$migration$;

COMMIT;
