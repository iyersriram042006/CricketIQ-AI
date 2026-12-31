-- Phase 3 Step 3B.2: Migration 007 (Validate Backfill, Tighten Constraints, Aggregate Tables)
-- Prerequisite: 006_phase3_schema_expand.sql AND backfill_phase3_from_raw.py --apply completed.
-- Aborts atomically if any historical delivery has NULL extras, invalid sums, missing
-- match_innings, invalid powerplay delivery positions, missing match outcome metadata,
-- or inconsistent wicket_fielders rows.
--
-- Note: Newly required deliveries extras columns (noballs, byes, legbyes, penalty) are set
-- NOT NULL with NO DEFAULT so future ingestion must explicitly supply every component.
-- Aggregate tables created here remain EMPTY until Step 3B.3 extends stats_pipeline.py.
BEGIN;
SET LOCAL lock_timeout = '10s';

DO $migration$
DECLARE
    deliveries_oid oid := to_regclass('public.deliveries');
    matches_oid oid := to_regclass('public.matches');
    wickets_oid oid := to_regclass('public.wickets');
    players_oid oid := to_regclass('public.players');
    mi_oid oid := to_regclass('public.match_innings');
    wf_oid oid := to_regclass('public.wicket_fielders');

    col_name text;
    bad_count bigint;
    actual_default text;
    con_spec record;
    con_type "char";
    con_validated boolean;
    con_def text;
    tbl_oid oid;
    expected_cols text[];
    tbl_spec record;
BEGIN
    -- ---- 1. Verify prerequisite migration 006 objects ----
    IF deliveries_oid IS NULL OR matches_oid IS NULL OR wickets_oid IS NULL
       OR players_oid IS NULL OR mi_oid IS NULL OR wf_oid IS NULL THEN
        RAISE EXCEPTION 'Required tables missing; apply 006_phase3_schema_expand.sql first';
    END IF;

    FOREACH col_name IN ARRAY ARRAY['noballs', 'byes', 'legbyes', 'penalty'] LOOP
        IF NOT EXISTS (
            SELECT 1 FROM pg_attribute
            WHERE attrelid = deliveries_oid AND attname = col_name AND NOT attisdropped
              AND format_type(atttypid, atttypmod) = 'smallint'
        ) THEN
            RAISE EXCEPTION 'deliveries.% column missing or wrong type; apply 006 first', col_name;
        END IF;
        SELECT pg_get_expr(ad.adbin, ad.adrelid) INTO actual_default
        FROM pg_attribute a
        LEFT JOIN pg_attrdef ad ON ad.adrelid = a.attrelid AND ad.adnum = a.attnum
        WHERE a.attrelid = deliveries_oid AND a.attname = col_name AND NOT a.attisdropped;
        IF actual_default IS NOT NULL THEN
            RAISE EXCEPTION 'deliveries.% has unexpected DEFAULT % (must be explicitly populated)',
                col_name, actual_default;
        END IF;
    END LOOP;

    IF NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = matches_oid AND attname = 'scheduled_overs' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) = 'smallint'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = matches_oid AND attname = 'outcome_type' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) = 'text'
    ) THEN
        RAISE EXCEPTION 'matches outcome columns missing or wrong type; apply 006 first';
    END IF;

    -- Lock parent and target tables up front in consistent parent-before-child order
    -- to avoid lock upgrades (ALTER TABLE ... SET NOT NULL requires ACCESS EXCLUSIVE on matches/deliveries;
    -- foreign key creation references players/matches/wickets under SHARE ROW EXCLUSIVE+).
    LOCK TABLE players IN SHARE ROW EXCLUSIVE MODE;
    LOCK TABLE matches, deliveries, wickets, match_innings, wicket_fielders IN ACCESS EXCLUSIVE MODE;

    -- ---- 2. Preflight backfill completeness & consistency checks ----
    SELECT COUNT(*) INTO bad_count
    FROM deliveries
    WHERE noballs IS NULL OR byes IS NULL OR legbyes IS NULL OR penalty IS NULL;
    IF bad_count > 0 THEN
        RAISE EXCEPTION 'deliveries has % row(s) with NULL extras; run backfill_phase3_from_raw.py --apply first', bad_count;
    END IF;

    SELECT COUNT(*) INTO bad_count
    FROM deliveries
    WHERE wides < 0 OR noballs < 0 OR byes < 0 OR legbyes < 0 OR penalty < 0;
    IF bad_count > 0 THEN
        RAISE EXCEPTION 'deliveries has % row(s) with negative extras', bad_count;
    END IF;

    SELECT COUNT(*) INTO bad_count
    FROM deliveries
    WHERE extras_runs <> (wides + noballs + byes + legbyes + penalty);
    IF bad_count > 0 THEN
        RAISE EXCEPTION 'deliveries has % row(s) where extras_runs <> wides + noballs + byes + legbyes + penalty', bad_count;
    END IF;

    SELECT COUNT(*) INTO bad_count
    FROM deliveries
    WHERE total_runs <> (batter_runs + extras_runs);
    IF bad_count > 0 THEN
        RAISE EXCEPTION 'deliveries has % row(s) where total_runs <> batter_runs + extras_runs', bad_count;
    END IF;

    SELECT COUNT(*) INTO bad_count
    FROM matches
    WHERE scheduled_overs IS NULL OR outcome_type IS NULL;
    IF bad_count > 0 THEN
        RAISE EXCEPTION 'matches has % row(s) with NULL scheduled_overs or outcome_type; run backfill_phase3_from_raw.py --apply first', bad_count;
    END IF;

    SELECT COUNT(*) INTO bad_count
    FROM (
        SELECT DISTINCT match_id, innings_number FROM deliveries
        UNION
        SELECT DISTINCT match_id, innings_number FROM wickets
    ) src
    LEFT JOIN match_innings mi
      ON mi.match_id = src.match_id AND mi.innings_number = src.innings_number
    WHERE mi.match_id IS NULL;
    IF bad_count > 0 THEN
        RAISE EXCEPTION 'match_innings is missing % (match_id, innings_number) row(s)', bad_count;
    END IF;

    -- Verify authoritative powerplay start/end delivery positions exist inside deliveries.
    WITH positioned AS (
        SELECT match_id,
               innings_number,
               over_number,
               delivery_seq,
               ROW_NUMBER() OVER (
                   PARTITION BY match_id, innings_number, over_number
                   ORDER BY delivery_seq
               ) AS ball_seq_in_over
        FROM deliveries
    )
    SELECT COUNT(*) INTO bad_count
    FROM match_innings mi
    LEFT JOIN positioned pf
      ON pf.match_id = mi.match_id
     AND pf.innings_number = mi.innings_number
     AND pf.over_number = mi.pp_from_over_num
     AND pf.ball_seq_in_over = mi.pp_from_ball_seq
    LEFT JOIN positioned pt
      ON pt.match_id = mi.match_id
     AND pt.innings_number = mi.innings_number
     AND pt.over_number = mi.pp_to_over_num
     AND pt.ball_seq_in_over = mi.pp_to_ball_seq
    WHERE mi.pp_type IS NOT NULL
      AND (
          pf.delivery_seq IS NULL
          OR pt.delivery_seq IS NULL
          OR pf.delivery_seq > pt.delivery_seq
      );
    IF bad_count > 0 THEN
        RAISE EXCEPTION 'match_innings has % row(s) with invalid powerplay start/end delivery positions', bad_count;
    END IF;

    -- Verify caught/stumped have exactly 1 fielder and caught and bowled has 0.
    SELECT COUNT(*) INTO bad_count
    FROM wickets w
    LEFT JOIN (
        SELECT wicket_id, COUNT(*) AS cnt FROM wicket_fielders GROUP BY wicket_id
    ) wf ON wf.wicket_id = w.wicket_id
    WHERE (w.kind_of_wicket IN ('caught', 'stumped') AND COALESCE(wf.cnt, 0) <> 1)
       OR (w.kind_of_wicket = 'caught and bowled' AND COALESCE(wf.cnt, 0) <> 0);
    IF bad_count > 0 THEN
        RAISE EXCEPTION 'wicket_fielders cardinality invalid for % caught/stumped/c&b wicket(s)', bad_count;
    END IF;

    -- Verify no non-substitute fielder is absent from match_squads.
    SELECT COUNT(*) INTO bad_count
    FROM wicket_fielders wf
    JOIN wickets w ON w.wicket_id = wf.wicket_id
    LEFT JOIN match_squads ms
      ON ms.match_id = w.match_id AND ms.player_id = wf.fielder_id
    WHERE NOT wf.is_substitute AND ms.player_id IS NULL;
    IF bad_count > 0 THEN
        RAISE EXCEPTION 'wicket_fielders has % non-substitute fielder(s) absent from match_squads', bad_count;
    END IF;

    -- ---- 3. Tighten deliveries extras (NOT NULL, NO DEFAULT) and matches outcome columns ----
    ALTER TABLE public.deliveries
        ALTER COLUMN noballs SET NOT NULL,
        ALTER COLUMN byes SET NOT NULL,
        ALTER COLUMN legbyes SET NOT NULL,
        ALTER COLUMN penalty SET NOT NULL;

    ALTER TABLE public.matches
        ALTER COLUMN scheduled_overs SET NOT NULL,
        ALTER COLUMN outcome_type SET NOT NULL;

    -- ---- 4. Add/validate deliveries arithmetic CHECK constraints ----
    FOR con_spec IN
        SELECT *
        FROM (VALUES
            (
                'deliveries',
                'deliveries_extras_nonneg_check',
                'CHECK (((wides >= 0) AND (noballs >= 0) AND (byes >= 0) AND (legbyes >= 0) AND (penalty >= 0)))',
                'wides >= 0 AND noballs >= 0 AND byes >= 0 AND legbyes >= 0 AND penalty >= 0'
            ),
            (
                'deliveries',
                'deliveries_extras_sum_check',
                'CHECK ((extras_runs = ((((wides + noballs) + byes) + legbyes) + penalty)))',
                'extras_runs = wides + noballs + byes + legbyes + penalty'
            ),
            (
                'deliveries',
                'deliveries_total_runs_sum_check',
                'CHECK ((total_runs = (batter_runs + extras_runs)))',
                'total_runs = batter_runs + extras_runs'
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
            IF con_type <> 'c' OR NOT con_validated
               OR regexp_replace(con_def, '\s+', ' ', 'g') <> regexp_replace(con_spec.expected_pgdef, '\s+', ' ', 'g') THEN
                RAISE EXCEPTION 'Constraint % on % has incompatible definition: %',
                    con_spec.cname, con_spec.tbl, con_def;
            END IF;
        END IF;
    END LOOP;

    -- ---- 5. Create empty aggregate tables (populated in Step 3B.3) ----
    IF to_regclass('public.player_bowling_match_stats') IS NULL THEN
        CREATE TABLE public.player_bowling_match_stats (
            match_id integer NOT NULL,
            player_id text NOT NULL,
            player_name text NOT NULL,
            innings_number smallint NOT NULL,
            season text NOT NULL,
            venue text,
            opponent text NOT NULL,
            is_shortened_innings boolean NOT NULL,
            legal_balls integer NOT NULL,
            total_deliveries integer NOT NULL,
            runs_conceded integer NOT NULL,
            wickets smallint NOT NULL,
            maidens smallint NOT NULL,
            dot_balls integer NOT NULL,
            strict_dot_balls integer NOT NULL,
            fours_conceded integer NOT NULL,
            sixes_conceded integer NOT NULL,
            wides_balls integer NOT NULL,
            wides_runs integer NOT NULL,
            noballs_balls integer NOT NULL,
            noballs_runs integer NOT NULL,
            economy numeric(6,2),
            strike_rate numeric(6,2),
            average numeric(7,2),
            CONSTRAINT player_bowling_match_stats_pkey PRIMARY KEY (match_id, player_id),
            CONSTRAINT player_bowling_match_stats_match_id_fkey FOREIGN KEY (match_id) REFERENCES public.matches(match_id),
            CONSTRAINT player_bowling_match_stats_player_id_fkey FOREIGN KEY (player_id) REFERENCES public.players(player_id),
            CONSTRAINT pbms_innings_number_check CHECK (innings_number IN (1, 2)),
            CONSTRAINT pbms_counts_nonneg_check CHECK (
                legal_balls >= 0 AND total_deliveries >= legal_balls
                AND runs_conceded >= 0 AND wickets >= 0 AND wickets <= 10
                AND maidens >= 0
                AND dot_balls >= 0 AND dot_balls <= legal_balls
                AND strict_dot_balls >= 0 AND strict_dot_balls <= dot_balls
                AND fours_conceded >= 0 AND sixes_conceded >= 0
                AND wides_balls >= 0 AND wides_runs >= wides_balls
                AND noballs_balls >= 0 AND noballs_runs >= noballs_balls
            )
        );
    END IF;

    IF to_regclass('public.player_bowling_career_stats') IS NULL THEN
        CREATE TABLE public.player_bowling_career_stats (
            player_id text NOT NULL,
            player_name text NOT NULL,
            matches_bowled integer NOT NULL,
            legal_balls integer NOT NULL,
            total_deliveries integer NOT NULL,
            runs_conceded integer NOT NULL,
            wickets integer NOT NULL,
            maidens integer NOT NULL,
            dot_balls integer NOT NULL,
            strict_dot_balls integer NOT NULL,
            fours_conceded integer NOT NULL,
            sixes_conceded integer NOT NULL,
            wides_balls integer NOT NULL,
            wides_runs integer NOT NULL,
            noballs_balls integer NOT NULL,
            noballs_runs integer NOT NULL,
            four_wicket_hauls integer NOT NULL,
            five_wicket_hauls integer NOT NULL,
            best_wickets smallint NOT NULL,
            best_runs_conceded integer NOT NULL,
            best_legal_balls integer NOT NULL,
            best_match_id integer NOT NULL,
            economy numeric(6,2),
            average numeric(7,2),
            strike_rate numeric(6,2),
            boundary_ball_pct_conceded numeric(6,2),
            last_updated timestamp without time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT player_bowling_career_stats_pkey PRIMARY KEY (player_id),
            CONSTRAINT player_bowling_career_stats_player_id_fkey FOREIGN KEY (player_id) REFERENCES public.players(player_id),
            CONSTRAINT player_bowling_career_stats_best_match_id_fkey FOREIGN KEY (best_match_id) REFERENCES public.matches(match_id),
            CONSTRAINT pbcs_counts_check CHECK (
                matches_bowled >= 1 AND legal_balls >= 0 AND total_deliveries >= legal_balls
                AND runs_conceded >= 0 AND wickets >= 0 AND maidens >= 0
                AND dot_balls >= 0 AND dot_balls <= legal_balls
                AND strict_dot_balls >= 0 AND strict_dot_balls <= dot_balls
                AND fours_conceded >= 0 AND sixes_conceded >= 0
                AND wides_balls >= 0 AND wides_runs >= wides_balls
                AND noballs_balls >= 0 AND noballs_runs >= noballs_balls
                AND four_wicket_hauls >= 0 AND five_wicket_hauls >= 0
                AND best_wickets >= 0 AND best_runs_conceded >= 0 AND best_legal_balls >= 0
            ),
            CONSTRAINT pbcs_boundary_pct_check CHECK (
                boundary_ball_pct_conceded IS NULL
                OR (boundary_ball_pct_conceded >= 0 AND boundary_ball_pct_conceded <= 100)
            )
        );
    END IF;

    IF to_regclass('public.player_fielding_career_stats') IS NULL THEN
        CREATE TABLE public.player_fielding_career_stats (
            player_id text NOT NULL,
            player_name text NOT NULL,
            catches_primary integer NOT NULL,
            catches_substitute integer NOT NULL,
            catches_cnb integer NOT NULL,
            catches_total integer NOT NULL,
            stumpings_primary integer NOT NULL,
            stumpings_substitute integer NOT NULL,
            stumpings_total integer NOT NULL,
            run_outs_solo_primary integer NOT NULL,
            run_outs_solo_substitute integer NOT NULL,
            run_outs_assisted_primary integer NOT NULL,
            run_outs_assisted_substitute integer NOT NULL,
            run_outs_total_primary integer NOT NULL,
            run_outs_total_substitute integer NOT NULL,
            run_outs_total integer NOT NULL,
            involvements_total integer NOT NULL,
            last_updated timestamp without time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT player_fielding_career_stats_pkey PRIMARY KEY (player_id),
            CONSTRAINT player_fielding_career_stats_player_id_fkey FOREIGN KEY (player_id) REFERENCES public.players(player_id),
            CONSTRAINT pfcs_counts_and_sums_check CHECK (
                catches_primary >= 0 AND catches_substitute >= 0 AND catches_cnb >= 0
                AND catches_total = catches_primary + catches_cnb + catches_substitute
                AND stumpings_primary >= 0 AND stumpings_substitute >= 0
                AND stumpings_total = stumpings_primary + stumpings_substitute
                AND run_outs_solo_primary >= 0 AND run_outs_solo_substitute >= 0
                AND run_outs_assisted_primary >= 0 AND run_outs_assisted_substitute >= 0
                AND run_outs_total_primary = run_outs_solo_primary + run_outs_assisted_primary
                AND run_outs_total_substitute = run_outs_solo_substitute + run_outs_assisted_substitute
                AND run_outs_total = run_outs_total_primary + run_outs_total_substitute
                AND involvements_total = catches_total + stumpings_total + run_outs_total
            )
        );
    END IF;

    -- ---- 6. Validate aggregate table shapes & exact constraint definitions on reruns ----
    FOR tbl_spec IN
        SELECT *
        FROM (VALUES
            (
                'player_bowling_match_stats',
                ARRAY[
                    'match_id:integer:nn', 'player_id:text:nn', 'player_name:text:nn',
                    'innings_number:smallint:nn', 'season:text:nn', 'venue:text:null',
                    'opponent:text:nn', 'is_shortened_innings:boolean:nn',
                    'legal_balls:integer:nn', 'total_deliveries:integer:nn',
                    'runs_conceded:integer:nn', 'wickets:smallint:nn', 'maidens:smallint:nn',
                    'dot_balls:integer:nn', 'strict_dot_balls:integer:nn',
                    'fours_conceded:integer:nn', 'sixes_conceded:integer:nn',
                    'wides_balls:integer:nn', 'wides_runs:integer:nn',
                    'noballs_balls:integer:nn', 'noballs_runs:integer:nn',
                    'economy:numeric(6,2):null', 'strike_rate:numeric(6,2):null',
                    'average:numeric(7,2):null'
                ]::text[]
            ),
            (
                'player_bowling_career_stats',
                ARRAY[
                    'player_id:text:nn', 'player_name:text:nn', 'matches_bowled:integer:nn',
                    'legal_balls:integer:nn', 'total_deliveries:integer:nn',
                    'runs_conceded:integer:nn', 'wickets:integer:nn', 'maidens:integer:nn',
                    'dot_balls:integer:nn', 'strict_dot_balls:integer:nn',
                    'fours_conceded:integer:nn', 'sixes_conceded:integer:nn',
                    'wides_balls:integer:nn', 'wides_runs:integer:nn',
                    'noballs_balls:integer:nn', 'noballs_runs:integer:nn',
                    'four_wicket_hauls:integer:nn', 'five_wicket_hauls:integer:nn',
                    'best_wickets:smallint:nn', 'best_runs_conceded:integer:nn',
                    'best_legal_balls:integer:nn', 'best_match_id:integer:nn',
                    'economy:numeric(6,2):null', 'average:numeric(7,2):null',
                    'strike_rate:numeric(6,2):null',
                    'boundary_ball_pct_conceded:numeric(6,2):null',
                    'last_updated:timestamp without time zone:nn'
                ]::text[]
            ),
            (
                'player_fielding_career_stats',
                ARRAY[
                    'player_id:text:nn', 'player_name:text:nn',
                    'catches_primary:integer:nn', 'catches_substitute:integer:nn',
                    'catches_cnb:integer:nn', 'catches_total:integer:nn',
                    'stumpings_primary:integer:nn', 'stumpings_substitute:integer:nn',
                    'stumpings_total:integer:nn',
                    'run_outs_solo_primary:integer:nn', 'run_outs_solo_substitute:integer:nn',
                    'run_outs_assisted_primary:integer:nn', 'run_outs_assisted_substitute:integer:nn',
                    'run_outs_total_primary:integer:nn', 'run_outs_total_substitute:integer:nn',
                    'run_outs_total:integer:nn', 'involvements_total:integer:nn',
                    'last_updated:timestamp without time zone:nn'
                ]::text[]
            )
        ) AS t(tbl, cols)
    LOOP
        tbl_oid := to_regclass('public.' || quote_ident(tbl_spec.tbl));
        IF NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = tbl_oid AND relkind = 'r') THEN
            RAISE EXCEPTION 'Expected regular table % does not exist', tbl_spec.tbl;
        END IF;
        SELECT array_agg(
            a.attname || ':' || format_type(a.atttypid, a.atttypmod) || ':' ||
            CASE WHEN a.attnotnull THEN 'nn' ELSE 'null' END
            ORDER BY a.attnum
        )
        INTO expected_cols
        FROM pg_attribute a
        WHERE a.attrelid = tbl_oid AND a.attnum > 0 AND NOT a.attisdropped;
        IF expected_cols IS DISTINCT FROM tbl_spec.cols THEN
            RAISE EXCEPTION 'Existing table % has incompatible columns: %', tbl_spec.tbl, expected_cols;
        END IF;
    END LOOP;

    FOR con_spec IN
        SELECT *
        FROM (VALUES
            ('player_bowling_match_stats', 'player_bowling_match_stats_pkey', 'p',
             'PRIMARY KEY (match_id, player_id)'),
            ('player_bowling_match_stats', 'player_bowling_match_stats_match_id_fkey', 'f',
             'FOREIGN KEY (match_id) REFERENCES matches(match_id)'),
            ('player_bowling_match_stats', 'player_bowling_match_stats_player_id_fkey', 'f',
             'FOREIGN KEY (player_id) REFERENCES players(player_id)'),
            ('player_bowling_match_stats', 'pbms_innings_number_check', 'c',
             'CHECK ((innings_number = ANY (ARRAY[1, 2])))'),
            ('player_bowling_match_stats', 'pbms_counts_nonneg_check', 'c',
             'CHECK (((legal_balls >= 0) AND (total_deliveries >= legal_balls) AND (runs_conceded >= 0) AND (wickets >= 0) AND (wickets <= 10) AND (maidens >= 0) AND (dot_balls >= 0) AND (dot_balls <= legal_balls) AND (strict_dot_balls >= 0) AND (strict_dot_balls <= dot_balls) AND (fours_conceded >= 0) AND (sixes_conceded >= 0) AND (wides_balls >= 0) AND (wides_runs >= wides_balls) AND (noballs_balls >= 0) AND (noballs_runs >= noballs_balls)))'),
            ('player_bowling_career_stats', 'player_bowling_career_stats_pkey', 'p',
             'PRIMARY KEY (player_id)'),
            ('player_bowling_career_stats', 'player_bowling_career_stats_player_id_fkey', 'f',
             'FOREIGN KEY (player_id) REFERENCES players(player_id)'),
            ('player_bowling_career_stats', 'player_bowling_career_stats_best_match_id_fkey', 'f',
             'FOREIGN KEY (best_match_id) REFERENCES matches(match_id)'),
            ('player_bowling_career_stats', 'pbcs_counts_check', 'c',
             'CHECK (((matches_bowled >= 1) AND (legal_balls >= 0) AND (total_deliveries >= legal_balls) AND (runs_conceded >= 0) AND (wickets >= 0) AND (maidens >= 0) AND (dot_balls >= 0) AND (dot_balls <= legal_balls) AND (strict_dot_balls >= 0) AND (strict_dot_balls <= dot_balls) AND (fours_conceded >= 0) AND (sixes_conceded >= 0) AND (wides_balls >= 0) AND (wides_runs >= wides_balls) AND (noballs_balls >= 0) AND (noballs_runs >= noballs_balls) AND (four_wicket_hauls >= 0) AND (five_wicket_hauls >= 0) AND (best_wickets >= 0) AND (best_runs_conceded >= 0) AND (best_legal_balls >= 0)))'),
            ('player_bowling_career_stats', 'pbcs_boundary_pct_check', 'c',
             'CHECK (((boundary_ball_pct_conceded IS NULL) OR ((boundary_ball_pct_conceded >= (0)::numeric) AND (boundary_ball_pct_conceded <= (100)::numeric))))'),
            ('player_fielding_career_stats', 'player_fielding_career_stats_pkey', 'p',
             'PRIMARY KEY (player_id)'),
            ('player_fielding_career_stats', 'player_fielding_career_stats_player_id_fkey', 'f',
             'FOREIGN KEY (player_id) REFERENCES players(player_id)'),
            ('player_fielding_career_stats', 'pfcs_counts_and_sums_check', 'c',
             'CHECK (((catches_primary >= 0) AND (catches_substitute >= 0) AND (catches_cnb >= 0) AND (catches_total = ((catches_primary + catches_cnb) + catches_substitute)) AND (stumpings_primary >= 0) AND (stumpings_substitute >= 0) AND (stumpings_total = (stumpings_primary + stumpings_substitute)) AND (run_outs_solo_primary >= 0) AND (run_outs_solo_substitute >= 0) AND (run_outs_assisted_primary >= 0) AND (run_outs_assisted_substitute >= 0) AND (run_outs_total_primary = (run_outs_solo_primary + run_outs_assisted_primary)) AND (run_outs_total_substitute = (run_outs_solo_substitute + run_outs_assisted_substitute)) AND (run_outs_total = (run_outs_total_primary + run_outs_total_substitute)) AND (involvements_total = ((catches_total + stumpings_total) + run_outs_total))))')
        ) AS t(tbl, cname, expected_type, expected_pgdef)
    LOOP
        SELECT con.contype, con.convalidated, pg_get_constraintdef(con.oid)
        INTO con_type, con_validated, con_def
        FROM pg_constraint con
        WHERE con.conrelid = to_regclass('public.' || quote_ident(con_spec.tbl))
          AND con.conname = con_spec.cname;

        IF con_def IS NULL
           OR con_type::text <> con_spec.expected_type
           OR NOT con_validated
           OR regexp_replace(con_def, '\s+', ' ', 'g') <> regexp_replace(con_spec.expected_pgdef, '\s+', ' ', 'g') THEN
            RAISE EXCEPTION 'Constraint % on % is missing or incompatible: type=%, validated=%, def=%',
                con_spec.cname, con_spec.tbl, con_type, con_validated, COALESCE(con_def, '<missing>');
        END IF;
    END LOOP;

    IF (
        SELECT COUNT(*) FROM pg_constraint
        WHERE conrelid = to_regclass('public.player_bowling_match_stats')
          AND contype IN ('p', 'u', 'f', 'c')
    ) <> 5 THEN
        RAISE EXCEPTION 'player_bowling_match_stats has unexpected constraint count';
    END IF;
    IF (
        SELECT COUNT(*) FROM pg_constraint
        WHERE conrelid = to_regclass('public.player_bowling_career_stats')
          AND contype IN ('p', 'u', 'f', 'c')
    ) <> 5 THEN
        RAISE EXCEPTION 'player_bowling_career_stats has unexpected constraint count';
    END IF;
    IF (
        SELECT COUNT(*) FROM pg_constraint
        WHERE conrelid = to_regclass('public.player_fielding_career_stats')
          AND contype IN ('p', 'u', 'f', 'c')
    ) <> 3 THEN
        RAISE EXCEPTION 'player_fielding_career_stats has unexpected constraint count';
    END IF;
END
$migration$;

COMMIT;
