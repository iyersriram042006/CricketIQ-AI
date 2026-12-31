-- Phase 3 Step 3B.2: Migration 006 (Expand Phase)
-- Run order: 001 -> 002 -> 003 -> 004 -> 005 -> 006_phase3_schema_expand.sql
--            -> backfill_phase3_from_raw.py --apply
--            -> 007_phase3_validate_and_aggregates.sql
--            -> 008_phase3_indexes.sql
--
-- Transitional safety:
--   - New deliveries extras columns (noballs, byes, legbyes, penalty) are NULL
--     with NO DEFAULT until raw-data backfill populates every row. Unknown
--     historical extras are never represented as verified zeros.
--   - New matches outcome columns and batting aggregate metadata columns are
--     NULL until backfill / Step 3B.3 statistics rebuild.
--   - Existing tables/rows and historical migrations 001-005 are preserved.
--   - Does NOT add batter_id, non_striker_id, or bowler_id to deliveries.
BEGIN;
SET LOCAL lock_timeout = '10s';

DO $migration$
DECLARE
    deliveries_oid oid := to_regclass('public.deliveries');
    matches_oid oid := to_regclass('public.matches');
    wickets_oid oid := to_regclass('public.wickets');
    players_oid oid := to_regclass('public.players');
    pms_oid oid := to_regclass('public.player_match_stats');
    pcs_oid oid := to_regclass('public.player_career_stats');
    mi_oid oid;
    wf_oid oid;

    col_spec record;
    actual_type text;
    actual_nullable boolean;
    actual_default text;

    con_spec record;
    con_type "char";
    con_validated boolean;
    con_def text;
    norm_actual text;
    norm_expected text;
    pk_cols text[];
    uq_cols text[];
    fk_def text;
BEGIN
    -- ---- 1. Verify prerequisite post-005 schema ----
    IF deliveries_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = deliveries_oid AND relkind = 'r')
       OR matches_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = matches_oid AND relkind = 'r')
       OR wickets_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = wickets_oid AND relkind = 'r')
       OR players_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = players_oid AND relkind = 'r')
       OR pms_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = pms_oid AND relkind = 'r')
       OR pcs_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = pcs_oid AND relkind = 'r') THEN
        RAISE EXCEPTION 'One or more required regular tables do not exist; apply migrations 001-005 first';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = deliveries_oid AND attname = 'delivery_seq' AND NOT attisdropped
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = matches_oid AND attname = 'match_date' AND NOT attisdropped
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = pms_oid AND conname = 'player_match_stats_player_id_fkey' AND contype = 'f'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_class
        WHERE oid = to_regclass('public.idx_matches_season') AND relkind = 'i'
    ) THEN
        RAISE EXCEPTION 'Prerequisite migrations 001-005 are incomplete';
    END IF;

    -- Lock target relations up front in a consistent order to prevent lock upgrades.
    LOCK TABLE matches, players IN SHARE ROW EXCLUSIVE MODE;
    LOCK TABLE deliveries, wickets, player_match_stats, player_career_stats
        IN ACCESS EXCLUSIVE MODE;

    -- ---- 2. Expand deliveries with nullable extras (NO DEFAULT) ----
    FOR col_spec IN
        SELECT *
        FROM (VALUES
            ('deliveries', 'noballs', 'smallint'),
            ('deliveries', 'byes', 'smallint'),
            ('deliveries', 'legbyes', 'smallint'),
            ('deliveries', 'penalty', 'smallint'),
            ('matches', 'scheduled_overs', 'smallint'),
            ('matches', 'outcome_type', 'text'),
            ('matches', 'result_method', 'text'),
            ('matches', 'eliminator_team', 'text'),
            ('player_match_stats', 'innings_number', 'smallint'),
            ('player_match_stats', 'batting_position', 'smallint'),
            ('player_match_stats', 'batting_position_basis', 'text'),
            ('player_match_stats', 'is_shortened_innings', 'boolean'),
            ('player_career_stats', 'highest_score_not_out', 'boolean')
        ) AS t(tbl, col, expected_type)
    LOOP
        SELECT format_type(a.atttypid, a.atttypmod),
               NOT a.attnotnull,
               pg_get_expr(ad.adbin, ad.adrelid)
        INTO actual_type, actual_nullable, actual_default
        FROM pg_attribute a
        LEFT JOIN pg_attrdef ad ON ad.adrelid = a.attrelid AND ad.adnum = a.attnum
        WHERE a.attrelid = to_regclass('public.' || quote_ident(col_spec.tbl))
          AND a.attname = col_spec.col
          AND NOT a.attisdropped;

        IF actual_type IS NULL THEN
            EXECUTE format(
                'ALTER TABLE public.%I ADD COLUMN %I %s',
                col_spec.tbl, col_spec.col, col_spec.expected_type
            );
        ELSE
            IF actual_type <> col_spec.expected_type THEN
                RAISE EXCEPTION 'Column %.% has unexpected type % (expected %)',
                    col_spec.tbl, col_spec.col, actual_type, col_spec.expected_type;
            END IF;
            -- Allow post-007 NOT NULL state on safe reruns of 006 for tightened columns,
            -- but reject unexpected DEFAULT values on the newly required extras/outcome columns.
            IF actual_default IS NOT NULL THEN
                RAISE EXCEPTION 'Column %.% has unexpected default %',
                    col_spec.tbl, col_spec.col, actual_default;
            END IF;
        END IF;
    END LOOP;

    -- ---- 3. Add CHECK constraints on matches, player_match_stats ----
    FOR con_spec IN
        SELECT *
        FROM (VALUES
            (
                'matches',
                'matches_outcome_type_check',
                'CHECK (((outcome_type IS NULL) OR (outcome_type = ANY (ARRAY[''winner''::text, ''tie_eliminator''::text, ''no_result''::text]))))',
                'outcome_type IS NULL OR outcome_type IN (''winner'', ''tie_eliminator'', ''no_result'')'
            ),
            (
                'matches',
                'matches_result_method_check',
                'CHECK (((result_method IS NULL) OR (result_method = ''D/L''::text)))',
                'result_method IS NULL OR result_method IN (''D/L'')'
            ),
            (
                'matches',
                'matches_scheduled_overs_check',
                'CHECK (((scheduled_overs IS NULL) OR (scheduled_overs > 0)))',
                'scheduled_overs IS NULL OR scheduled_overs > 0'
            ),
            (
                'matches',
                'matches_eliminator_consistency_check',
                'CHECK ((((outcome_type = ''tie_eliminator''::text) AND (eliminator_team IS NOT NULL)) OR ((outcome_type IS DISTINCT FROM ''tie_eliminator''::text) AND (eliminator_team IS NULL))))',
                '(outcome_type = ''tie_eliminator'' AND eliminator_team IS NOT NULL) OR (outcome_type IS DISTINCT FROM ''tie_eliminator'' AND eliminator_team IS NULL)'
            ),
            (
                'player_match_stats',
                'player_match_stats_innings_number_check',
                'CHECK (((innings_number IS NULL) OR (innings_number = ANY (ARRAY[1, 2]))))',
                'innings_number IS NULL OR innings_number IN (1, 2)'
            ),
            (
                'player_match_stats',
                'player_match_stats_batting_position_check',
                'CHECK (((batting_position IS NULL) OR ((batting_position >= 1) AND (batting_position <= 11))))',
                'batting_position IS NULL OR (batting_position >= 1 AND batting_position <= 11)'
            ),
            (
                'player_match_stats',
                'player_match_stats_batting_position_basis_check',
                'CHECK (((batting_position_basis IS NULL) OR (batting_position_basis = ANY (ARRAY[''opening_striker''::text, ''opening_non_striker''::text, ''first_seen_batter''::text, ''first_seen_non_striker''::text, ''dismissed_only''::text, ''ambiguous_simultaneous''::text]))))',
                'batting_position_basis IS NULL OR batting_position_basis IN (''opening_striker'', ''opening_non_striker'', ''first_seen_batter'', ''first_seen_non_striker'', ''dismissed_only'', ''ambiguous_simultaneous'')'
            )
        ) AS t(tbl, cname, expected_pgdef, add_expr)
    LOOP
        SELECT con.contype, con.convalidated, pg_get_constraintdef(con.oid)
        INTO con_type, con_validated, con_def
        FROM pg_constraint con
        WHERE con.conrelid = to_regclass('public.' || quote_ident(con_spec.tbl))
          AND con.conname = con_spec.cname;

        IF con_def IS NULL THEN
            EXECUTE format(
                'ALTER TABLE public.%I ADD CONSTRAINT %I CHECK (%s)',
                con_spec.tbl, con_spec.cname, con_spec.add_expr
            );
        ELSE
            norm_actual := regexp_replace(con_def, '\s+', ' ', 'g');
            norm_expected := regexp_replace(con_spec.expected_pgdef, '\s+', ' ', 'g');
            IF con_type <> 'c' OR NOT con_validated OR norm_actual <> norm_expected THEN
                RAISE EXCEPTION 'Constraint % on % has incompatible definition: type=%, validated=%, def=%',
                    con_spec.cname, con_spec.tbl, con_type, con_validated, con_def;
            END IF;
        END IF;
    END LOOP;

    -- ---- 4. Create match_innings metadata table ----
    -- Preserves raw JSON tokens as text (so 5.1 vs 5.10 is never obscured by numeric(4,2)),
    -- stores authoritative integer (over_num, ball_seq) positions, and stores target overs
    -- as unambiguous integer target_legal_balls alongside the raw token.
    mi_oid := to_regclass('public.match_innings');
    IF mi_oid IS NULL THEN
        CREATE TABLE public.match_innings (
            match_id integer NOT NULL,
            innings_number smallint NOT NULL,
            batting_team text NOT NULL,
            is_super_over boolean NOT NULL,
            target_runs integer,
            target_overs_raw text,
            target_legal_balls integer,
            completed_legal_balls integer NOT NULL,
            wickets_fallen smallint NOT NULL,
            is_all_out boolean NOT NULL,
            has_miscounted_overs boolean NOT NULL,
            miscounted_over_numbers smallint[] NOT NULL,
            pp_type text,
            pp_from_raw_token text,
            pp_to_raw_token text,
            pp_from_over_num smallint,
            pp_from_ball_seq smallint,
            pp_to_over_num smallint,
            pp_to_ball_seq smallint,
            pp_to_resolution text,
            phase_eligibility text,
            CONSTRAINT match_innings_pkey PRIMARY KEY (match_id, innings_number),
            CONSTRAINT match_innings_match_id_fkey FOREIGN KEY (match_id) REFERENCES public.matches(match_id),
            CONSTRAINT match_innings_innings_number_check CHECK (innings_number >= 1),
            CONSTRAINT match_innings_completed_legal_balls_check CHECK (completed_legal_balls >= 0),
            CONSTRAINT match_innings_wickets_fallen_check CHECK (wickets_fallen >= 0 AND wickets_fallen <= 10),
            CONSTRAINT match_innings_target_consistency_check CHECK (
                (target_runs IS NULL AND target_overs_raw IS NULL AND target_legal_balls IS NULL)
                OR (
                    target_runs IS NOT NULL AND target_runs >= 0
                    AND target_overs_raw IS NOT NULL AND btrim(target_overs_raw) <> ''
                    AND target_legal_balls IS NOT NULL AND target_legal_balls > 0
                )
            ),
            CONSTRAINT match_innings_pp_type_check CHECK (
                pp_type IS NULL OR pp_type IN ('mandatory')
            ),
            CONSTRAINT match_innings_pp_to_resolution_check CHECK (
                pp_to_resolution IS NULL OR pp_to_resolution IN ('exact_token', 'expanded_trailing_zero')
            ),
            CONSTRAINT match_innings_pp_fields_check CHECK (
                (
                    pp_type IS NULL
                    AND pp_from_raw_token IS NULL AND pp_to_raw_token IS NULL
                    AND pp_from_over_num IS NULL AND pp_from_ball_seq IS NULL
                    AND pp_to_over_num IS NULL AND pp_to_ball_seq IS NULL
                    AND pp_to_resolution IS NULL
                )
                OR (
                    pp_type IS NOT NULL
                    AND pp_from_raw_token IS NOT NULL AND btrim(pp_from_raw_token) <> ''
                    AND pp_to_raw_token IS NOT NULL AND btrim(pp_to_raw_token) <> ''
                    AND pp_from_over_num IS NOT NULL AND pp_from_over_num >= 0
                    AND pp_from_ball_seq IS NOT NULL AND pp_from_ball_seq >= 1
                    AND pp_to_over_num IS NOT NULL AND pp_to_over_num >= 0
                    AND pp_to_ball_seq IS NOT NULL AND pp_to_ball_seq >= 1
                    AND pp_to_resolution IS NOT NULL
                    AND (
                        pp_to_over_num > pp_from_over_num
                        OR (pp_to_over_num = pp_from_over_num AND pp_to_ball_seq >= pp_from_ball_seq)
                    )
                )
            ),
            CONSTRAINT match_innings_phase_eligibility_check CHECK (
                (is_super_over AND phase_eligibility IS NULL)
                OR (
                    NOT is_super_over
                    AND phase_eligibility IS NOT NULL
                    AND phase_eligibility IN ('full_20', 'shortened', 'abandoned_no_result')
                )
            )
        );
    ELSE
        IF NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = mi_oid AND relkind = 'r') THEN
            RAISE EXCEPTION 'Existing relation match_innings is not a regular table';
        END IF;
        -- Validate columns (names, types, nullability, no unexpected defaults)
        IF (
            SELECT array_agg(
                a.attname || ':' || format_type(a.atttypid, a.atttypmod) || ':' ||
                CASE WHEN a.attnotnull THEN 'nn' ELSE 'null' END || ':' ||
                COALESCE(pg_get_expr(ad.adbin, ad.adrelid), '')
                ORDER BY a.attnum
            )
            FROM pg_attribute a
            LEFT JOIN pg_attrdef ad ON ad.adrelid = a.attrelid AND ad.adnum = a.attnum
            WHERE a.attrelid = mi_oid AND a.attnum > 0 AND NOT a.attisdropped
        ) IS DISTINCT FROM ARRAY[
            'match_id:integer:nn:',
            'innings_number:smallint:nn:',
            'batting_team:text:nn:',
            'is_super_over:boolean:nn:',
            'target_runs:integer:null:',
            'target_overs_raw:text:null:',
            'target_legal_balls:integer:null:',
            'completed_legal_balls:integer:nn:',
            'wickets_fallen:smallint:nn:',
            'is_all_out:boolean:nn:',
            'has_miscounted_overs:boolean:nn:',
            'miscounted_over_numbers:smallint[]:nn:',
            'pp_type:text:null:',
            'pp_from_raw_token:text:null:',
            'pp_to_raw_token:text:null:',
            'pp_from_over_num:smallint:null:',
            'pp_from_ball_seq:smallint:null:',
            'pp_to_over_num:smallint:null:',
            'pp_to_ball_seq:smallint:null:',
            'pp_to_resolution:text:null:',
            'phase_eligibility:text:null:'
        ] THEN
            RAISE EXCEPTION 'Existing table match_innings has incompatible column definitions';
        END IF;

        SELECT ARRAY(
            SELECT a.attname
            FROM pg_constraint con
            CROSS JOIN unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord)
            JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
            WHERE con.conrelid = mi_oid AND con.contype = 'p' AND con.conname = 'match_innings_pkey'
            ORDER BY k.ord
        ) INTO pk_cols;
        IF pk_cols IS DISTINCT FROM ARRAY['match_id', 'innings_number'] THEN
            RAISE EXCEPTION 'Existing match_innings has incompatible primary key: %', pk_cols;
        END IF;

        SELECT pg_get_constraintdef(con.oid) INTO fk_def
        FROM pg_constraint con
        WHERE con.conrelid = mi_oid AND con.contype = 'f' AND con.conname = 'match_innings_match_id_fkey'
          AND con.convalidated;
        IF fk_def IS DISTINCT FROM 'FOREIGN KEY (match_id) REFERENCES matches(match_id)' THEN
            RAISE EXCEPTION 'Existing match_innings has incompatible FK: %', fk_def;
        END IF;

        IF (
            SELECT COUNT(*) FROM pg_constraint
            WHERE conrelid = mi_oid AND contype = 'c' AND convalidated
              AND conname IN (
                  'match_innings_innings_number_check',
                  'match_innings_completed_legal_balls_check',
                  'match_innings_wickets_fallen_check',
                  'match_innings_target_consistency_check',
                  'match_innings_pp_type_check',
                  'match_innings_pp_to_resolution_check',
                  'match_innings_pp_fields_check',
                  'match_innings_phase_eligibility_check'
              )
        ) <> 8 THEN
            RAISE EXCEPTION 'Existing match_innings is missing one or more validated CHECK constraints';
        END IF;
    END IF;

    -- ---- 5. Create normalized wicket_fielders table ----
    -- Stores fielder_id directly against players(player_id) because 225/227
    -- substitute fielding events are absent from match_squads.
    wf_oid := to_regclass('public.wicket_fielders');
    IF wf_oid IS NULL THEN
        CREATE TABLE public.wicket_fielders (
            wicket_id integer NOT NULL,
            fielder_seq smallint NOT NULL,
            fielder_id text NOT NULL,
            fielder_name text NOT NULL,
            is_substitute boolean NOT NULL,
            CONSTRAINT wicket_fielders_pkey PRIMARY KEY (wicket_id, fielder_seq),
            CONSTRAINT uq_wicket_fielders_wicket_player UNIQUE (wicket_id, fielder_id),
            CONSTRAINT wicket_fielders_wicket_id_fkey FOREIGN KEY (wicket_id) REFERENCES public.wickets(wicket_id),
            CONSTRAINT wicket_fielders_fielder_id_fkey FOREIGN KEY (fielder_id) REFERENCES public.players(player_id),
            CONSTRAINT wicket_fielders_fielder_seq_check CHECK (fielder_seq >= 1)
        );
    ELSE
        IF NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = wf_oid AND relkind = 'r') THEN
            RAISE EXCEPTION 'Existing relation wicket_fielders is not a regular table';
        END IF;
        IF (
            SELECT array_agg(
                a.attname || ':' || format_type(a.atttypid, a.atttypmod) || ':' ||
                CASE WHEN a.attnotnull THEN 'nn' ELSE 'null' END || ':' ||
                COALESCE(pg_get_expr(ad.adbin, ad.adrelid), '')
                ORDER BY a.attnum
            )
            FROM pg_attribute a
            LEFT JOIN pg_attrdef ad ON ad.adrelid = a.attrelid AND ad.adnum = a.attnum
            WHERE a.attrelid = wf_oid AND a.attnum > 0 AND NOT a.attisdropped
        ) IS DISTINCT FROM ARRAY[
            'wicket_id:integer:nn:',
            'fielder_seq:smallint:nn:',
            'fielder_id:text:nn:',
            'fielder_name:text:nn:',
            'is_substitute:boolean:nn:'
        ] THEN
            RAISE EXCEPTION 'Existing table wicket_fielders has incompatible column definitions';
        END IF;

        SELECT ARRAY(
            SELECT a.attname
            FROM pg_constraint con
            CROSS JOIN unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord)
            JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
            WHERE con.conrelid = wf_oid AND con.contype = 'p' AND con.conname = 'wicket_fielders_pkey'
            ORDER BY k.ord
        ) INTO pk_cols;
        IF pk_cols IS DISTINCT FROM ARRAY['wicket_id', 'fielder_seq'] THEN
            RAISE EXCEPTION 'Existing wicket_fielders has incompatible primary key: %', pk_cols;
        END IF;

        SELECT ARRAY(
            SELECT a.attname
            FROM pg_constraint con
            CROSS JOIN unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord)
            JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
            WHERE con.conrelid = wf_oid AND con.contype = 'u' AND con.conname = 'uq_wicket_fielders_wicket_player'
            ORDER BY k.ord
        ) INTO uq_cols;
        IF uq_cols IS DISTINCT FROM ARRAY['wicket_id', 'fielder_id'] THEN
            RAISE EXCEPTION 'Existing wicket_fielders has incompatible unique constraint: %', uq_cols;
        END IF;

        IF (
            SELECT COUNT(*) FROM pg_constraint
            WHERE conrelid = wf_oid AND contype = 'f' AND convalidated
              AND (
                  (conname = 'wicket_fielders_wicket_id_fkey'
                   AND pg_get_constraintdef(oid) = 'FOREIGN KEY (wicket_id) REFERENCES wickets(wicket_id)')
                  OR (conname = 'wicket_fielders_fielder_id_fkey'
                      AND pg_get_constraintdef(oid) = 'FOREIGN KEY (fielder_id) REFERENCES players(player_id)')
              )
        ) <> 2 THEN
            RAISE EXCEPTION 'Existing wicket_fielders is missing one or more validated foreign keys';
        END IF;

        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conrelid = wf_oid AND contype = 'c' AND convalidated
              AND conname = 'wicket_fielders_fielder_seq_check'
        ) THEN
            RAISE EXCEPTION 'Existing wicket_fielders is missing validated CHECK constraint wicket_fielders_fielder_seq_check';
        END IF;
    END IF;
END
$migration$;

COMMIT;
