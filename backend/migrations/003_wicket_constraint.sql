-- Step 6C.2: Widen wickets_kind_of_wicket_check to include 'retired not out'.
-- Transactional, idempotent, lock-timeout guarded; rejects unexpected constraint states.
-- Run order: 001_analytics_repair.sql -> 002_schema_integrity.sql -> 003_wicket_constraint.sql
BEGIN;
SET LOCAL lock_timeout = '10s';

DO $migration$
DECLARE
    wickets_oid oid := to_regclass('wickets');
    con_type "char";
    con_validated boolean;
    condef text;
    current_values text[];
    expected_old text[] := ARRAY[
        'bowled',
        'caught',
        'caught and bowled',
        'hit the ball twice',
        'hit wicket',
        'lbw',
        'obstructing the field',
        'retired hurt',
        'retired out',
        'run out',
        'stumped',
        'timed out'
    ];
    expected_new text[] := ARRAY[
        'bowled',
        'caught',
        'caught and bowled',
        'hit the ball twice',
        'hit wicket',
        'lbw',
        'obstructing the field',
        'retired hurt',
        'retired not out',
        'retired out',
        'run out',
        'stumped',
        'timed out'
    ];
BEGIN
    -- Validate table and target column.
    IF wickets_oid IS NULL OR NOT EXISTS (
        SELECT 1 FROM pg_class WHERE oid = wickets_oid AND relkind = 'r'
    ) THEN
        RAISE EXCEPTION 'Expected regular table wickets does not exist';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_attribute
        WHERE attrelid = wickets_oid
          AND attname = 'kind_of_wicket'
          AND NOT attisdropped
          AND format_type(atttypid, atttypmod) = 'text'
    ) THEN
        RAISE EXCEPTION 'wickets.kind_of_wicket column is missing or not text';
    END IF;

    LOCK TABLE wickets IN ACCESS EXCLUSIVE MODE;

    SELECT con.contype, con.convalidated, pg_get_constraintdef(con.oid)
    INTO con_type, con_validated, condef
    FROM pg_constraint con
    WHERE con.conrelid = wickets_oid
      AND con.conname = 'wickets_kind_of_wicket_check';

    IF condef IS NULL THEN
        RAISE EXCEPTION 'Expected constraint wickets_kind_of_wicket_check does not exist';
    END IF;

    IF con_type <> 'c' THEN
        RAISE EXCEPTION 'Constraint wickets_kind_of_wicket_check has unexpected type: %', con_type;
    END IF;

    IF NOT con_validated THEN
        RAISE EXCEPTION 'Constraint wickets_kind_of_wicket_check is not validated';
    END IF;

    IF condef !~ '^CHECK \(\(kind_of_wicket = ANY \(ARRAY\[''[^'']*''(::text)?(, ''[^'']*''(::text)?)*\]\)\)\)$' THEN
        RAISE EXCEPTION 'Unexpected wickets_kind_of_wicket_check definition: %', condef;
    END IF;

    SELECT array_agg(m[1] ORDER BY m[1])
    INTO current_values
    FROM regexp_matches(condef, '''([^'']*)''(?:::text)?', 'g') AS m;

    IF current_values = expected_new THEN
        RETURN;
    END IF;

    IF current_values <> expected_old THEN
        RAISE EXCEPTION 'Unexpected wickets_kind_of_wicket_check values: %', current_values;
    END IF;

    -- Atomic swap inside the transaction while holding ACCESS EXCLUSIVE lock.
    ALTER TABLE wickets DROP CONSTRAINT wickets_kind_of_wicket_check;
    ALTER TABLE wickets ADD CONSTRAINT wickets_kind_of_wicket_check CHECK (
        kind_of_wicket IN (
            'caught',
            'bowled',
            'lbw',
            'run out',
            'stumped',
            'hit wicket',
            'retired hurt',
            'retired out',
            'obstructing the field',
            'caught and bowled',
            'hit the ball twice',
            'timed out',
            'retired not out'
        )
    );
END
$migration$;

COMMIT;
