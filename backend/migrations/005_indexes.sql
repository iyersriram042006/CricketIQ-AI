-- Step 6D: Targeted btree performance indexes for verified query patterns.
-- Transactional, idempotent, lock-timeout guarded; validates existing index
-- definitions rather than blindly trusting CREATE INDEX IF NOT EXISTS.
-- Note: CREATE INDEX (non-CONCURRENT) runs inside the transaction and acquires
-- SHARE lock on each table, bounded by lock_timeout.
-- Run order: 001 -> 002 -> 003 -> 004 -> 005_indexes.sql
BEGIN;
SET LOCAL lock_timeout = '10s';

DO $migration$
DECLARE
    spec record;
    tbl_oid oid;
    idx_oid oid;
    idx_ok boolean;
    idx_cols text[];
    idx_opts int2[];
    idx_def text;
BEGIN
    FOR spec IN
        SELECT *
        FROM (VALUES
            (
                'match_squads',
                'idx_match_squads_player_id',
                ARRAY['player_id']::text[],
                ARRAY[0]::int2[],
                'player_id'
            ),
            (
                'player_match_stats',
                'idx_player_match_stats_player_match',
                ARRAY['player_id', 'match_id']::text[],
                ARRAY[0, 0]::int2[],
                'player_id, match_id'
            ),
            (
                'extras_breakdown',
                'idx_extras_breakdown_match_id',
                ARRAY['match_id']::text[],
                ARRAY[0]::int2[],
                'match_id'
            ),
            (
                'powerplays',
                'idx_powerplays_match_id',
                ARRAY['match_id']::text[],
                ARRAY[0]::int2[],
                'match_id'
            ),
            (
                'matches',
                'idx_matches_date_match_id_desc',
                ARRAY['match_date', 'match_id']::text[],
                -- PG indoption: 1 = DESC, 2 = NULLS FIRST -> 3 = DESC (default NULLS FIRST).
                ARRAY[3, 3]::int2[],
                'match_date DESC, match_id DESC'
            ),
            (
                'matches',
                'idx_matches_season',
                ARRAY['season']::text[],
                ARRAY[0]::int2[],
                'season'
            )
        ) AS t(table_name, idx_name, cols, opts, col_sql)
    LOOP
        tbl_oid := to_regclass(spec.table_name);
        IF tbl_oid IS NULL OR NOT EXISTS (
            SELECT 1 FROM pg_class WHERE oid = tbl_oid AND relkind = 'r'
        ) THEN
            RAISE EXCEPTION 'Expected regular table % does not exist', spec.table_name;
        END IF;

        IF (
            SELECT COUNT(*)
            FROM pg_attribute
            WHERE attrelid = tbl_oid
              AND NOT attisdropped
              AND attname = ANY(spec.cols)
        ) <> array_length(spec.cols, 1) THEN
            RAISE EXCEPTION 'Table % is missing one or more columns for index % (%)',
                spec.table_name, spec.idx_name, spec.cols;
        END IF;

        idx_oid := to_regclass(spec.idx_name);
        IF idx_oid IS NOT NULL THEN
            SELECT
                i.indrelid = tbl_oid
                AND NOT i.indisunique
                AND i.indisvalid
                AND i.indisready
                AND i.indpred IS NULL
                AND i.indexprs IS NULL
                AND i.indnatts = array_length(spec.cols, 1)
                AND i.indnkeyatts = array_length(spec.cols, 1)
                AND am.amname = 'btree'
                AND NOT EXISTS (
                    SELECT 1 FROM pg_constraint con WHERE con.conindid = i.indexrelid
                ),
                ARRAY(
                    SELECT a.attname
                    FROM unnest(i.indkey::int2[]) WITH ORDINALITY AS k(attnum, ord)
                    JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
                    ORDER BY k.ord
                ),
                ARRAY(
                    SELECT o
                    FROM unnest(i.indoption::int2[]) WITH ORDINALITY AS t(o, ord)
                    ORDER BY t.ord
                ),
                pg_get_indexdef(idx_oid)
            INTO idx_ok, idx_cols, idx_opts, idx_def
            FROM pg_index i
            JOIN pg_class ic ON ic.oid = i.indexrelid
            JOIN pg_am am ON am.oid = ic.relam
            WHERE i.indexrelid = idx_oid;

            IF NOT COALESCE(idx_ok, false)
               OR idx_cols IS DISTINCT FROM spec.cols
               OR idx_opts IS DISTINCT FROM spec.opts THEN
                RAISE EXCEPTION 'Index % exists with incompatible definition: %',
                    spec.idx_name, COALESCE(idx_def, '<not an index>');
            END IF;

            CONTINUE;
        END IF;

        EXECUTE format(
            'CREATE INDEX %I ON %I USING btree (%s)',
            spec.idx_name, spec.table_name, spec.col_sql
        );
    END LOOP;
END
$migration$;

COMMIT;
