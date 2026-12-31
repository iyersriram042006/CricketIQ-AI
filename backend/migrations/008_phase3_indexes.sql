-- Phase 3 Step 3B.2: Migration 008 (Targeted Phase 3 Performance Indexes)
-- Run order: 001 -> 002 -> 003 -> 004 -> 005 -> 006 -> backfill -> 007 -> 008_phase3_indexes.sql
-- Transactional, idempotent, lock-timeout guarded; validates existing index definitions
-- and rejects out-of-sequence execution before 007 completes.
-- Zero duplicate indexes: PK/UNIQUE constraints already cover wicket_fielders(wicket_id),
-- player_bowling_match_stats(match_id), match_innings(match_id), and career table PKs.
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
    idx_pred text;
    idx_def text;
BEGIN
    -- ---- 1. Enforce migration sequence prerequisite (007 must be applied) ----
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = to_regclass('public.deliveries')
          AND conname = 'deliveries_extras_sum_check'
          AND contype = 'c'
          AND convalidated
    ) THEN
        RAISE EXCEPTION 'Prerequisite migration 007 has not been applied (deliveries_extras_sum_check missing)';
    END IF;

    -- ---- 2. Validate or create the five non-redundant Phase 3 indexes ----
    FOR spec IN
        SELECT *
        FROM (VALUES
            (
                'wicket_fielders',
                'idx_wicket_fielders_fielder_id',
                ARRAY['fielder_id']::text[],
                ARRAY[0]::int2[],
                NULL::text,
                'fielder_id',
                NULL::text
            ),
            (
                'player_bowling_match_stats',
                'idx_player_bowling_match_stats_player_match',
                ARRAY['player_id', 'match_id']::text[],
                ARRAY[0, 0]::int2[],
                NULL::text,
                'player_id, match_id',
                NULL::text
            ),
            (
                'player_bowling_career_stats',
                'idx_player_bowling_career_wickets_desc',
                ARRAY['wickets', 'runs_conceded', 'player_id']::text[],
                -- PG indoption: 1 = DESC, 2 = NULLS FIRST -> 3 = DESC NULLS FIRST; 0 = ASC NULLS LAST.
                ARRAY[3, 0, 0]::int2[],
                NULL::text,
                'wickets DESC, runs_conceded ASC, player_id ASC',
                NULL::text
            ),
            (
                'player_fielding_career_stats',
                'idx_player_fielding_career_involvements_desc',
                ARRAY['involvements_total', 'player_id']::text[],
                ARRAY[3, 0]::int2[],
                NULL::text,
                'involvements_total DESC, player_id ASC',
                NULL::text
            ),
            (
                'match_innings',
                'idx_match_innings_phase_eligibility',
                ARRAY['phase_eligibility']::text[],
                ARRAY[0]::int2[],
                '(NOT is_super_over)',
                'phase_eligibility',
                'NOT is_super_over'
            )
        ) AS t(table_name, idx_name, cols, opts, expected_pred, col_sql, pred_sql)
    LOOP
        tbl_oid := to_regclass('public.' || quote_ident(spec.table_name));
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

        idx_oid := to_regclass('public.' || quote_ident(spec.idx_name));
        IF idx_oid IS NOT NULL THEN
            SELECT
                i.indrelid = tbl_oid
                AND NOT i.indisunique
                AND i.indisvalid
                AND i.indisready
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
                pg_get_expr(i.indpred, i.indrelid),
                pg_get_indexdef(idx_oid)
            INTO idx_ok, idx_cols, idx_opts, idx_pred, idx_def
            FROM pg_index i
            JOIN pg_class ic ON ic.oid = i.indexrelid
            JOIN pg_am am ON am.oid = ic.relam
            WHERE i.indexrelid = idx_oid;

            IF NOT COALESCE(idx_ok, false)
               OR idx_cols IS DISTINCT FROM spec.cols
               OR idx_opts IS DISTINCT FROM spec.opts
               OR idx_pred IS DISTINCT FROM spec.expected_pred THEN
                RAISE EXCEPTION 'Index % exists with incompatible definition: %',
                    spec.idx_name, COALESCE(idx_def, '<not an index>');
            END IF;

            CONTINUE;
        END IF;

        IF spec.pred_sql IS NULL THEN
            EXECUTE format(
                'CREATE INDEX %I ON public.%I USING btree (%s)',
                spec.idx_name, spec.table_name, spec.col_sql
            );
        ELSE
            EXECUTE format(
                'CREATE INDEX %I ON public.%I USING btree (%s) WHERE %s',
                spec.idx_name, spec.table_name, spec.col_sql, spec.pred_sql
            );
        END IF;
    END LOOP;
END
$migration$;

COMMIT;
