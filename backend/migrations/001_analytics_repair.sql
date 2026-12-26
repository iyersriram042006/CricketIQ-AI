-- Schema changes for the corrected analytics pipeline. Safe to run more than once.
-- Run order: this file -> backfill_from_raw.py --apply -> generate_player_match_stats.py --apply
BEGIN;
SET LOCAL lock_timeout = '10s';

ALTER TABLE deliveries ADD COLUMN IF NOT EXISTS non_boundary boolean NOT NULL DEFAULT false;
ALTER TABLE deliveries ADD COLUMN IF NOT EXISTS delivery_seq integer;
ALTER TABLE matches ADD COLUMN IF NOT EXISTS match_date date;

-- Guarantee that joining on (match, name) or (match, id) can never multiply rows.
CREATE UNIQUE INDEX IF NOT EXISTS uq_match_squads_match_name ON match_squads (match_id, player_name);
CREATE UNIQUE INDEX IF NOT EXISTS uq_match_squads_match_player ON match_squads (match_id, player_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_deliveries_position
    ON deliveries (match_id, innings_number, delivery_seq);

-- player_stats now derives from player_match_stats, grouped by player ID, not by name.
-- A materialized view cannot be altered in place, so it is dropped and recreated once.
-- Owner, grants and comment are carried over. Anything else that would be lost stops
-- the migration instead. A second run finds the new shape and leaves the view alone.
DO $migration$
DECLARE
    old_oid oid := to_regclass('player_stats');
    old_owner name;
    old_comment text;
    problem text;
    grants text[] := '{}';
    statement text;
    item record;
BEGIN
    IF old_oid IS NOT NULL THEN
        IF EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = old_oid
                   AND attname = 'player_id' AND NOT attisdropped) THEN
            RETURN;
        END IF;

        SELECT string_agg(DISTINCT r.ev_class::regclass::text, ', ') INTO problem
        FROM pg_depend d JOIN pg_rewrite r ON r.oid = d.objid
        WHERE d.classid = 'pg_rewrite'::regclass AND d.refobjid = old_oid AND r.ev_class <> old_oid;
        IF problem IS NOT NULL THEN
            RAISE EXCEPTION 'player_stats has dependent objects: %', problem;
        END IF;
        IF EXISTS (SELECT 1 FROM pg_index WHERE indrelid = old_oid)
           OR EXISTS (SELECT 1 FROM pg_class WHERE oid = old_oid
                      AND (reloptions IS NOT NULL OR reltablespace <> 0))
           OR EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = old_oid AND attacl IS NOT NULL)
           OR EXISTS (SELECT 1 FROM pg_description WHERE objoid = old_oid AND objsubid > 0) THEN
            RAISE EXCEPTION 'player_stats has indexes, options, column grants or column comments; migrate them by hand';
        END IF;

        SELECT pg_get_userbyid(relowner), obj_description(oid, 'pg_class')
          INTO old_owner, old_comment FROM pg_class WHERE oid = old_oid;
        FOR item IN
            SELECT CASE WHEN a.grantee = 0 THEN 'PUBLIC'
                        ELSE quote_ident(pg_get_userbyid(a.grantee)) END AS grantee,
                   a.privilege_type, a.is_grantable
            FROM pg_class c, aclexplode(c.relacl) a
            WHERE c.oid = old_oid AND a.grantee <> c.relowner
        LOOP
            grants := grants || format('GRANT %s ON player_stats TO %s%s', item.privilege_type,
                item.grantee, CASE WHEN item.is_grantable THEN ' WITH GRANT OPTION' ELSE '' END);
        END LOOP;
        DROP MATERIALIZED VIEW player_stats;   -- no CASCADE on purpose
    END IF;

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
    GROUP BY p.player_id, p.player_name;
    CREATE UNIQUE INDEX uq_player_stats_player ON player_stats (player_id);

    IF old_owner IS NOT NULL THEN
        EXECUTE format('ALTER MATERIALIZED VIEW player_stats OWNER TO %I', old_owner);
        -- Remove anything added by default privileges, then restore exactly the old grants.
        FOR item IN
            SELECT DISTINCT CASE WHEN a.grantee = 0 THEN 'PUBLIC'
                        ELSE quote_ident(pg_get_userbyid(a.grantee)) END AS grantee
            FROM pg_class c, aclexplode(c.relacl) a
            WHERE c.oid = to_regclass('player_stats') AND a.grantee <> c.relowner
        LOOP
            EXECUTE format('REVOKE ALL ON player_stats FROM %s', item.grantee);
        END LOOP;
        FOREACH statement IN ARRAY grants LOOP
            EXECUTE statement;
        END LOOP;
        IF old_comment IS NOT NULL THEN
            EXECUTE format('COMMENT ON MATERIALIZED VIEW player_stats IS %L', old_comment);
        END IF;
    END IF;
END
$migration$;
COMMIT;
