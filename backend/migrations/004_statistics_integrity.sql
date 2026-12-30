-- Step 6C.3: Align player_match_stats.player_id to text (preserving player_stats
-- materialized view) and add/validate five single-column foreign keys.
-- Transactional, idempotent, lock-timeout guarded; never uses DROP CASCADE and
-- never deletes or modifies existing data.
-- Run order: 001_analytics_repair.sql -> 002_schema_integrity.sql
--            -> 003_wicket_constraint.sql -> 004_statistics_integrity.sql
BEGIN;
SET LOCAL lock_timeout = '10s';

DO $migration$
DECLARE
    pms_oid oid := to_regclass('player_match_stats');
    pcs_oid oid := to_regclass('player_career_stats');
    ps_oid oid := to_regclass('player_stats');
    matches_oid oid := to_regclass('matches');
    players_oid oid := to_regclass('players');
    teams_oid oid := to_regclass('teams');
    venues_oid oid := to_regclass('venues');
    team_aliases_oid oid := to_regclass('team_aliases');
    venue_aliases_oid oid := to_regclass('venue_aliases');

    pms_player_id_attnum smallint;
    pms_player_id_type text;
    ps_cols text[];
    ps_expected_cols text[] := ARRAY[
        'player_id:text',
        'batter:text',
        'runs:bigint',
        'balls_faced:bigint',
        'fours:bigint',
        'sixes:bigint',
        'strike_rate:numeric'
    ];
    ps_expected_def text :=
        'select p.player_id, p.player_name as batter, sum(s.runs) as runs, '
        'sum(s.balls_faced) as balls_faced, sum(s.fours) as fours, sum(s.sixes) as sixes, '
        'round(100.0 * sum(s.runs) / nullif(sum(s.balls_faced), 0), 2) as strike_rate '
        'from player_match_stats s join players p on p.player_id = s.player_id '
        'group by p.player_id, p.player_name';
    old_viewdef text;
    norm_viewdef text;
    ps_uq_ok boolean;
    ps_uq_cols text[];

    need_type_change boolean := false;
    problem text;
    old_owner name;
    old_comment text;
    old_ispopulated boolean;
    old_grants text[] := '{}';
    old_col_comments text[] := '{}';
    old_index_defs text[] := '{}';
    old_index_comments text[] := '{}';
    stmt text;
    item record;

    fk_spec record;
    fk_oid oid;
    fk_type "char";
    fk_validated boolean;
    fk_def text;
    expected_fk_def text;
    other_fk_name text;
    orphan_count bigint;
BEGIN
    -- ---- 1. Verify required tables, materialized view, and key column types ----
    IF pms_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = pms_oid AND relkind = 'r')
       OR pcs_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = pcs_oid AND relkind = 'r')
       OR matches_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = matches_oid AND relkind = 'r')
       OR players_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = players_oid AND relkind = 'r')
       OR teams_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = teams_oid AND relkind = 'r')
       OR venues_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = venues_oid AND relkind = 'r')
       OR team_aliases_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = team_aliases_oid AND relkind = 'r')
       OR venue_aliases_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = venue_aliases_oid AND relkind = 'r') THEN
        RAISE EXCEPTION 'One or more required regular tables do not exist';
    END IF;

    IF ps_oid IS NULL OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = ps_oid AND relkind = 'm') THEN
        RAISE EXCEPTION 'Expected materialized view player_stats does not exist';
    END IF;

    -- Lock parent and child relations up front in a consistent order to block
    -- concurrent writes from invalidating preflight checks and avoid lock upgrades.
    LOCK TABLE matches, players, teams, venues IN SHARE ROW EXCLUSIVE MODE;
    LOCK TABLE player_career_stats, player_match_stats, team_aliases, venue_aliases
        IN ACCESS EXCLUSIVE MODE;

    -- Verify column types involved in type alignment and foreign keys.
    SELECT attnum, format_type(atttypid, atttypmod)
    INTO pms_player_id_attnum, pms_player_id_type
    FROM pg_attribute
    WHERE attrelid = pms_oid AND attname = 'player_id' AND NOT attisdropped;

    IF pms_player_id_type IS NULL OR pms_player_id_type NOT IN ('character varying(20)', 'text') THEN
        RAISE EXCEPTION 'Unexpected player_match_stats.player_id type: %', pms_player_id_type;
    END IF;
    need_type_change := (pms_player_id_type = 'character varying(20)');

    IF NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = pms_oid AND attname = 'match_id' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) = 'integer'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = matches_oid AND attname = 'match_id' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) = 'integer'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = players_oid AND attname = 'player_id' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) = 'text'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = pcs_oid AND attname = 'player_id' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) = 'text'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = teams_oid AND attname = 'team_name' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) = 'text'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = venues_oid AND attname = 'venue_name' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) = 'text'
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = team_aliases_oid AND attname = 'canonical_name' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) IN ('character varying(100)', 'text')
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = venue_aliases_oid AND attname = 'canonical_name' AND NOT attisdropped
          AND format_type(atttypid, atttypmod) IN ('character varying(200)', 'text')
    ) THEN
        RAISE EXCEPTION 'Unexpected column definition on one or more FK tables';
    END IF;

    -- ---- 2. Verify player_stats shape, definition, and uq_player_stats_player ----
    SELECT array_agg(attname || ':' || format_type(atttypid, atttypmod) ORDER BY attnum)
    INTO ps_cols
    FROM pg_attribute
    WHERE attrelid = ps_oid AND attnum > 0 AND NOT attisdropped;

    IF ps_cols IS DISTINCT FROM ps_expected_cols THEN
        RAISE EXCEPTION 'Unexpected player_stats columns: % (run 001_analytics_repair.sql first)', ps_cols;
    END IF;

    SELECT pg_get_viewdef(ps_oid, true) INTO old_viewdef;
    norm_viewdef := lower(btrim(regexp_replace(old_viewdef, '\s+', ' ', 'g'), ' ;'));
    norm_viewdef := replace(norm_viewdef, 's.player_id::text', 's.player_id');
    norm_viewdef := replace(norm_viewdef, '::numeric', '');
    IF norm_viewdef <> ps_expected_def THEN
        RAISE EXCEPTION 'Unexpected player_stats definition: %', old_viewdef;
    END IF;

    SELECT
        i.indisunique
        AND i.indisvalid
        AND i.indisready
        AND i.indpred IS NULL
        AND i.indexprs IS NULL
        AND i.indnatts = 1
        AND i.indnkeyatts = 1
        AND am.amname = 'btree',
        ARRAY(
            SELECT a.attname
            FROM unnest(i.indkey::int2[]) WITH ORDINALITY AS k(attnum, ord)
            JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
            ORDER BY k.ord
        )
    INTO ps_uq_ok, ps_uq_cols
    FROM pg_index i
    JOIN pg_class ic ON ic.oid = i.indexrelid
    JOIN pg_am am ON am.oid = ic.relam
    WHERE i.indrelid = ps_oid AND ic.relname = 'uq_player_stats_player';

    IF NOT COALESCE(ps_uq_ok, false) OR ps_uq_cols <> ARRAY['player_id'] THEN
        RAISE EXCEPTION 'Expected unique index uq_player_stats_player (player_id) is missing or incompatible';
    END IF;

    -- ---- 3. Preflight dependencies before any DDL if player_id type must change ----
    IF need_type_change THEN
        SELECT string_agg(DISTINCT r.ev_class::regclass::text, ', ')
        INTO problem
        FROM pg_depend d
        JOIN pg_rewrite r ON r.oid = d.objid
        WHERE d.classid = 'pg_rewrite'::regclass
          AND d.refobjid = pms_oid
          AND d.refobjsubid IN (0, pms_player_id_attnum)
          AND r.ev_class NOT IN (pms_oid, ps_oid);
        IF problem IS NOT NULL THEN
            RAISE EXCEPTION 'player_match_stats.player_id has unexpected view/rule dependents: %', problem;
        END IF;

        SELECT string_agg(con.conname, ', ')
        INTO problem
        FROM pg_constraint con
        WHERE con.confrelid = pms_oid
          AND con.contype = 'f'
          AND pms_player_id_attnum = ANY(con.confkey);
        IF problem IS NOT NULL THEN
            RAISE EXCEPTION 'player_match_stats.player_id is referenced by foreign key(s): %', problem;
        END IF;

        SELECT string_agg(DISTINCT r.ev_class::regclass::text, ', ')
        INTO problem
        FROM pg_depend d
        JOIN pg_rewrite r ON r.oid = d.objid
        WHERE d.classid = 'pg_rewrite'::regclass
          AND d.refobjid = ps_oid
          AND r.ev_class <> ps_oid;
        IF problem IS NOT NULL THEN
            RAISE EXCEPTION 'player_stats has dependent objects: %', problem;
        END IF;

        IF EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid = ps_oid AND NOT tgisinternal) THEN
            RAISE EXCEPTION 'player_stats has user triggers; migrate manually';
        END IF;

        IF EXISTS (
            SELECT 1 FROM pg_class
            WHERE oid = ps_oid AND (reloptions IS NOT NULL OR reltablespace <> 0)
        ) OR EXISTS (
            SELECT 1 FROM pg_attribute
            WHERE attrelid = ps_oid AND attnum > 0 AND NOT attisdropped AND attacl IS NOT NULL
        ) THEN
            RAISE EXCEPTION 'player_stats has options, custom tablespace, or column grants; migrate manually';
        END IF;

        IF EXISTS (
            SELECT 1
            FROM pg_index i
            WHERE i.indrelid = ps_oid
              AND (
                  NOT i.indisvalid
                  OR NOT i.indisready
                  OR EXISTS (SELECT 1 FROM pg_constraint con WHERE con.conindid = i.indexrelid)
              )
        ) THEN
            RAISE EXCEPTION 'player_stats has invalid or constraint-backed indexes; migrate manually';
        END IF;
    END IF;

    -- ---- 4. Preflight all five foreign keys and orphan counts before any DDL ----
    FOR fk_spec IN
        SELECT *
        FROM (VALUES
            ('player_match_stats', 'match_id', 'matches', 'match_id', 'player_match_stats_match_id_fkey'),
            ('player_match_stats', 'player_id', 'players', 'player_id', 'player_match_stats_player_id_fkey'),
            ('player_career_stats', 'player_id', 'players', 'player_id', 'player_career_stats_player_id_fkey'),
            ('team_aliases', 'canonical_name', 'teams', 'team_name', 'team_aliases_canonical_name_fkey'),
            ('venue_aliases', 'canonical_name', 'venues', 'venue_name', 'venue_aliases_canonical_name_fkey')
        ) AS t(child_table, child_col, parent_table, parent_col, fk_name)
    LOOP
        expected_fk_def := format(
            'FOREIGN KEY (%I) REFERENCES %I(%I)',
            fk_spec.child_col, fk_spec.parent_table, fk_spec.parent_col
        );

        SELECT con.oid, con.contype, con.convalidated, pg_get_constraintdef(con.oid)
        INTO fk_oid, fk_type, fk_validated, fk_def
        FROM pg_constraint con
        WHERE con.conrelid = to_regclass(fk_spec.child_table)
          AND con.conname = fk_spec.fk_name;

        IF fk_oid IS NOT NULL THEN
            IF fk_type <> 'f' OR NOT fk_validated OR fk_def <> expected_fk_def THEN
                RAISE EXCEPTION 'Unexpected definition for % on %: type=%, validated=%, def=%',
                    fk_spec.fk_name, fk_spec.child_table, fk_type, fk_validated, fk_def;
            END IF;
            CONTINUE;
        END IF;

        SELECT con.conname
        INTO other_fk_name
        FROM pg_constraint con
        JOIN pg_attribute ca ON ca.attrelid = con.conrelid AND ca.attnum = con.conkey[1]
        WHERE con.conrelid = to_regclass(fk_spec.child_table)
          AND con.contype = 'f'
          AND array_length(con.conkey, 1) = 1
          AND ca.attname = fk_spec.child_col;

        IF other_fk_name IS NOT NULL THEN
            RAISE EXCEPTION 'Column %.% already has unexpected foreign key %',
                fk_spec.child_table, fk_spec.child_col, other_fk_name;
        END IF;

        EXECUTE format(
            'SELECT COUNT(*) FROM %I c '
            'WHERE c.%I IS NOT NULL '
            'AND NOT EXISTS (SELECT 1 FROM %I p WHERE p.%I = c.%I)',
            fk_spec.child_table, fk_spec.child_col,
            fk_spec.parent_table, fk_spec.parent_col, fk_spec.child_col
        ) INTO orphan_count;

        IF orphan_count > 0 THEN
            RAISE EXCEPTION '%.% has % orphaned reference(s) to %.%',
                fk_spec.child_table, fk_spec.child_col, orphan_count,
                fk_spec.parent_table, fk_spec.parent_col;
        END IF;
    END LOOP;

    -- ---- 5. Widen player_match_stats.player_id and rebuild player_stats safely ----
    IF need_type_change THEN
        SELECT pg_get_userbyid(c.relowner), obj_description(c.oid, 'pg_class'), c.relispopulated
        INTO old_owner, old_comment, old_ispopulated
        FROM pg_class c
        WHERE c.oid = ps_oid;

        FOR item IN
            SELECT CASE WHEN a.grantee = 0 THEN 'PUBLIC'
                        ELSE quote_ident(pg_get_userbyid(a.grantee)) END AS grantee,
                   a.privilege_type,
                   a.is_grantable
            FROM pg_class c, aclexplode(c.relacl) a
            WHERE c.oid = ps_oid AND a.grantee <> c.relowner
        LOOP
            old_grants := old_grants || format(
                'GRANT %s ON player_stats TO %s%s',
                item.privilege_type,
                item.grantee,
                CASE WHEN item.is_grantable THEN ' WITH GRANT OPTION' ELSE '' END
            );
        END LOOP;

        FOR item IN
            SELECT a.attname, d.description
            FROM pg_attribute a
            JOIN pg_description d
              ON d.objoid = a.attrelid AND d.objsubid = a.attnum AND d.classoid = 'pg_class'::regclass
            WHERE a.attrelid = ps_oid AND a.attnum > 0 AND NOT a.attisdropped
            ORDER BY a.attnum
        LOOP
            old_col_comments := old_col_comments || format(
                'COMMENT ON COLUMN player_stats.%I IS %L',
                item.attname,
                item.description
            );
        END LOOP;

        FOR item IN
            SELECT n.nspname, idx.relname, pg_get_indexdef(idx.oid) AS indexdef,
                   obj_description(idx.oid, 'pg_class') AS idx_comment
            FROM pg_index i
            JOIN pg_class idx ON idx.oid = i.indexrelid
            JOIN pg_namespace n ON n.oid = idx.relnamespace
            WHERE i.indrelid = ps_oid
            ORDER BY idx.relname
        LOOP
            old_index_defs := old_index_defs || item.indexdef;
            IF item.idx_comment IS NOT NULL THEN
                old_index_comments := old_index_comments || format(
                    'COMMENT ON INDEX %I.%I IS %L',
                    item.nspname,
                    item.relname,
                    item.idx_comment
                );
            END IF;
        END LOOP;

        DROP MATERIALIZED VIEW player_stats;  -- no CASCADE on purpose

        ALTER TABLE player_match_stats
            ALTER COLUMN player_id TYPE text;

        EXECUTE format($sql$
            CREATE MATERIALIZED VIEW player_stats AS
            SELECT p.player_id,
                   p.player_name AS batter,
                   SUM(s.runs) AS runs,
                   SUM(s.balls_faced) AS balls_faced,
                   SUM(s.fours) AS fours,
                   SUM(s.sixes) AS sixes,
                   ROUND(100.0 * SUM(s.runs) / NULLIF(SUM(s.balls_faced), 0), 2) AS strike_rate
            FROM player_match_stats s
            JOIN players p ON p.player_id = s.player_id
            GROUP BY p.player_id, p.player_name
            %s
        $sql$, CASE WHEN old_ispopulated THEN 'WITH DATA' ELSE 'WITH NO DATA' END);

        EXECUTE format('ALTER MATERIALIZED VIEW player_stats OWNER TO %I', old_owner);

        -- Remove any non-owner privileges added by default privileges, then restore exact grants.
        FOR item IN
            SELECT DISTINCT CASE WHEN a.grantee = 0 THEN 'PUBLIC'
                                 ELSE quote_ident(pg_get_userbyid(a.grantee)) END AS grantee
            FROM pg_class c, aclexplode(c.relacl) a
            WHERE c.oid = to_regclass('player_stats') AND a.grantee <> c.relowner
        LOOP
            EXECUTE format('REVOKE ALL ON player_stats FROM %s', item.grantee);
        END LOOP;
        FOREACH stmt IN ARRAY old_grants LOOP
            EXECUTE stmt;
        END LOOP;

        FOREACH stmt IN ARRAY old_index_defs LOOP
            EXECUTE stmt;
        END LOOP;
        FOREACH stmt IN ARRAY old_index_comments LOOP
            EXECUTE stmt;
        END LOOP;

        IF old_comment IS NOT NULL THEN
            EXECUTE format('COMMENT ON MATERIALIZED VIEW player_stats IS %L', old_comment);
        END IF;
        FOREACH stmt IN ARRAY old_col_comments LOOP
            EXECUTE stmt;
        END LOOP;
    END IF;

    -- ---- 6. Add validated single-column foreign keys (no cascade) ----
    FOR fk_spec IN
        SELECT *
        FROM (VALUES
            ('player_match_stats', 'match_id', 'matches', 'match_id', 'player_match_stats_match_id_fkey'),
            ('player_match_stats', 'player_id', 'players', 'player_id', 'player_match_stats_player_id_fkey'),
            ('player_career_stats', 'player_id', 'players', 'player_id', 'player_career_stats_player_id_fkey'),
            ('team_aliases', 'canonical_name', 'teams', 'team_name', 'team_aliases_canonical_name_fkey'),
            ('venue_aliases', 'canonical_name', 'venues', 'venue_name', 'venue_aliases_canonical_name_fkey')
        ) AS t(child_table, child_col, parent_table, parent_col, fk_name)
    LOOP
        IF NOT EXISTS (
            SELECT 1
            FROM pg_constraint con
            WHERE con.conrelid = to_regclass(fk_spec.child_table)
              AND con.conname = fk_spec.fk_name
        ) THEN
            EXECUTE format(
                'ALTER TABLE %I ADD CONSTRAINT %I FOREIGN KEY (%I) REFERENCES %I (%I)',
                fk_spec.child_table, fk_spec.fk_name, fk_spec.child_col,
                fk_spec.parent_table, fk_spec.parent_col
            );
        END IF;
    END LOOP;
END
$migration$;

COMMIT;
