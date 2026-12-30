-- Step 6C.1: Enforce composite primary keys on match_squads and player_of_match.
-- Transactional, idempotent, lock-timeout guarded; never deletes or modifies data.
-- Run order: 001_analytics_repair.sql -> 002_schema_integrity.sql
BEGIN;
SET LOCAL lock_timeout = '10s';

DO $migration$
DECLARE
    squads_oid oid := to_regclass('match_squads');
    potm_oid oid := to_regclass('player_of_match');
    match_name_idx_oid oid := to_regclass('uq_match_squads_match_name');
    match_player_idx_oid oid := to_regclass('uq_match_squads_match_player');
    pk_name text;
    pk_cols text[];
    idx_ok boolean;
    idx_cols text[];
    null_count bigint;
    dup_count bigint;
BEGIN
    -- ---- Validate table existence and required columns ----
    IF squads_oid IS NULL OR NOT EXISTS (
        SELECT 1 FROM pg_class WHERE oid = squads_oid AND relkind = 'r'
    ) THEN
        RAISE EXCEPTION 'Expected regular table match_squads does not exist';
    END IF;
    IF potm_oid IS NULL OR NOT EXISTS (
        SELECT 1 FROM pg_class WHERE oid = potm_oid AND relkind = 'r'
    ) THEN
        RAISE EXCEPTION 'Expected regular table player_of_match does not exist';
    END IF;

    IF NOT (
        SELECT COUNT(*) = 3
        FROM pg_attribute
        WHERE attrelid = squads_oid
          AND NOT attisdropped
          AND (
              (attname = 'match_id' AND format_type(atttypid, atttypmod) = 'integer')
              OR (attname = 'player_id' AND format_type(atttypid, atttypmod) = 'text')
              OR (attname = 'player_name' AND format_type(atttypid, atttypmod) = 'text')
          )
    ) THEN
        RAISE EXCEPTION 'match_squads has unexpected column definitions';
    END IF;

    IF NOT (
        SELECT COUNT(*) = 3
        FROM pg_attribute
        WHERE attrelid = potm_oid
          AND NOT attisdropped
          AND (
              (attname = 'match_id' AND format_type(atttypid, atttypmod) = 'integer')
              OR (attname = 'player_id' AND format_type(atttypid, atttypmod) = 'text')
              OR (attname = 'player_name' AND format_type(atttypid, atttypmod) = 'text')
          )
    ) THEN
        RAISE EXCEPTION 'player_of_match has unexpected column definitions';
    END IF;

    -- Lock both tables before preflight checks and DDL so concurrent writers cannot
    -- introduce NULLs or duplicates between validation and constraint creation.
    LOCK TABLE match_squads, player_of_match IN ACCESS EXCLUSIVE MODE;

    -- ---- Verify uq_match_squads_match_name is present and compatible ----
    IF match_name_idx_oid IS NULL THEN
        RAISE EXCEPTION 'Required unique index uq_match_squads_match_name does not exist; run 001_analytics_repair.sql first';
    END IF;
    SELECT
        i.indrelid = squads_oid
        AND i.indisunique
        AND i.indisvalid
        AND i.indisready
        AND i.indpred IS NULL
        AND i.indexprs IS NULL
        AND i.indnatts = 2
        AND i.indnkeyatts = 2
        AND am.amname = 'btree',
        ARRAY(
            SELECT a.attname
            FROM unnest(i.indkey::int2[]) WITH ORDINALITY AS k(attnum, ord)
            JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
            ORDER BY k.ord
        )
    INTO idx_ok, idx_cols
    FROM pg_index i
    JOIN pg_class ic ON ic.oid = i.indexrelid
    JOIN pg_am am ON am.oid = ic.relam
    WHERE i.indexrelid = match_name_idx_oid;

    IF NOT COALESCE(idx_ok, false) OR idx_cols <> ARRAY['match_id', 'player_name'] THEN
        RAISE EXCEPTION 'Index uq_match_squads_match_name is incompatible (cols: %)', idx_cols;
    END IF;

    -- ---- match_squads primary key ----
    SELECT con.conname,
           ARRAY(
               SELECT a.attname
               FROM unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord)
               JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
               ORDER BY k.ord
           )
    INTO pk_name, pk_cols
    FROM pg_constraint con
    WHERE con.conrelid = squads_oid AND con.contype = 'p';

    IF pk_name IS NOT NULL THEN
        IF pk_name <> 'match_squads_pkey' OR pk_cols <> ARRAY['match_id', 'player_id'] THEN
            RAISE EXCEPTION 'match_squads has unexpected primary key % (%)', pk_name, pk_cols;
        END IF;
        IF EXISTS (
            SELECT 1 FROM pg_attribute
            WHERE attrelid = squads_oid
              AND attname IN ('match_id', 'player_id')
              AND NOT attnotnull
        ) THEN
            RAISE EXCEPTION 'match_squads primary key columns must be NOT NULL';
        END IF;
    ELSE
        SELECT COUNT(*) INTO null_count
        FROM match_squads
        WHERE match_id IS NULL OR player_id IS NULL;
        IF null_count > 0 THEN
            RAISE EXCEPTION 'match_squads has % row(s) with NULL match_id or player_id', null_count;
        END IF;

        SELECT COUNT(*) INTO dup_count
        FROM (
            SELECT match_id, player_id
            FROM match_squads
            GROUP BY match_id, player_id
            HAVING COUNT(*) > 1
        ) d;
        IF dup_count > 0 THEN
            RAISE EXCEPTION 'match_squads has % duplicate (match_id, player_id) group(s)', dup_count;
        END IF;

        SELECT COUNT(*) INTO dup_count
        FROM (
            SELECT match_id, player_name
            FROM match_squads
            GROUP BY match_id, player_name
            HAVING COUNT(*) > 1
        ) d;
        IF dup_count > 0 THEN
            RAISE EXCEPTION 'match_squads has % duplicate (match_id, player_name) group(s)', dup_count;
        END IF;

        ALTER TABLE match_squads
            ALTER COLUMN match_id SET NOT NULL,
            ALTER COLUMN player_id SET NOT NULL;

        IF match_player_idx_oid IS NOT NULL THEN
            SELECT
                i.indrelid = squads_oid
                AND i.indisunique
                AND i.indisvalid
                AND i.indisready
                AND i.indpred IS NULL
                AND i.indexprs IS NULL
                AND i.indnatts = 2
                AND i.indnkeyatts = 2
                AND am.amname = 'btree'
                AND NOT EXISTS (
                    SELECT 1 FROM pg_constraint con WHERE con.conindid = i.indexrelid
                ),
                ARRAY(
                    SELECT a.attname
                    FROM unnest(i.indkey::int2[]) WITH ORDINALITY AS k(attnum, ord)
                    JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
                    ORDER BY k.ord
                )
            INTO idx_ok, idx_cols
            FROM pg_index i
            JOIN pg_class ic ON ic.oid = i.indexrelid
            JOIN pg_am am ON am.oid = ic.relam
            WHERE i.indexrelid = match_player_idx_oid;

            IF NOT COALESCE(idx_ok, false) OR idx_cols <> ARRAY['match_id', 'player_id'] THEN
                RAISE EXCEPTION 'Index uq_match_squads_match_player is incompatible (cols: %)', idx_cols;
            END IF;

            -- Reuses the existing unique btree index and renames it to match_squads_pkey.
            ALTER TABLE match_squads
                ADD CONSTRAINT match_squads_pkey PRIMARY KEY USING INDEX uq_match_squads_match_player;
        ELSE
            ALTER TABLE match_squads
                ADD CONSTRAINT match_squads_pkey PRIMARY KEY (match_id, player_id);
        END IF;
    END IF;

    -- ---- player_of_match primary key ----
    pk_name := NULL;
    pk_cols := NULL;
    SELECT con.conname,
           ARRAY(
               SELECT a.attname
               FROM unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord)
               JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
               ORDER BY k.ord
           )
    INTO pk_name, pk_cols
    FROM pg_constraint con
    WHERE con.conrelid = potm_oid AND con.contype = 'p';

    IF pk_name IS NOT NULL THEN
        IF pk_name <> 'player_of_match_pkey' OR pk_cols <> ARRAY['match_id', 'player_id'] THEN
            RAISE EXCEPTION 'player_of_match has unexpected primary key % (%)', pk_name, pk_cols;
        END IF;
        IF EXISTS (
            SELECT 1 FROM pg_attribute
            WHERE attrelid = potm_oid
              AND attname IN ('match_id', 'player_id')
              AND NOT attnotnull
        ) THEN
            RAISE EXCEPTION 'player_of_match primary key columns must be NOT NULL';
        END IF;
    ELSE
        SELECT COUNT(*) INTO null_count
        FROM player_of_match
        WHERE match_id IS NULL OR player_id IS NULL;
        IF null_count > 0 THEN
            RAISE EXCEPTION 'player_of_match has % row(s) with NULL match_id or player_id', null_count;
        END IF;

        SELECT COUNT(*) INTO dup_count
        FROM (
            SELECT match_id, player_id
            FROM player_of_match
            GROUP BY match_id, player_id
            HAVING COUNT(*) > 1
        ) d;
        IF dup_count > 0 THEN
            RAISE EXCEPTION 'player_of_match has % duplicate (match_id, player_id) group(s)', dup_count;
        END IF;

        ALTER TABLE player_of_match
            ALTER COLUMN match_id SET NOT NULL,
            ALTER COLUMN player_id SET NOT NULL;

        ALTER TABLE player_of_match
            ADD CONSTRAINT player_of_match_pkey PRIMARY KEY (match_id, player_id);
    END IF;
END
$migration$;

COMMIT;
