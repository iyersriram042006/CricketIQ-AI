"""ORM-to-PostgreSQL catalog alignment tests against the post-008_phase3_indexes.sql schema.

Read-only catalog checks using the disposable *_test database built by conftest.py.
"""
import datetime
import re

from sqlalchemy.dialects import postgresql

from app.db.database import Base, SessionLocal
from app.models import (  # noqa: F401 - register all 12 ORM models on Base.metadata
    delivery,
    extras_breakdown,
    match,
    match_innings,
    match_squad,
    player,
    player_of_match,
    powerplay,
    team,
    venue,
    wicket,
    wicket_fielder,
)

PG_DIALECT = postgresql.dialect()

EXPECTED_MAPPED_TABLES = {
    "deliveries",
    "extras_breakdown",
    "match_innings",
    "match_squads",
    "matches",
    "player_of_match",
    "players",
    "powerplays",
    "teams",
    "venues",
    "wicket_fielders",
    "wickets",
}

EXPECTED_UNMAPPED_RELATIONS = {
    "player_bowling_career_stats",
    "player_bowling_match_stats",
    "player_career_stats",
    "player_fielding_career_stats",
    "player_match_stats",
    "player_stats",
    "team_aliases",
    "venue_aliases",
}

EXPECTED_INDEXES = {
    "deliveries": {
        ("idx_deliveries_batter", ("batter",), False, None),
        ("idx_deliveries_bowler", ("bowler",), False, None),
        ("idx_deliveries_match_id", ("match_id",), False, None),
        ("uq_deliveries_position", ("match_id", "innings_number", "delivery_seq"), True, None),
    },
    "extras_breakdown": {
        ("idx_extras_breakdown_match_id", ("match_id",), False, None),
    },
    "match_innings": {
        ("idx_match_innings_phase_eligibility", ("phase_eligibility",), False, "NOT is_super_over"),
    },
    "match_squads": {
        ("idx_match_squads_player_id", ("player_id",), False, None),
        ("uq_match_squads_match_name", ("match_id", "player_name"), True, None),
    },
    "matches": {
        ("idx_matches_date_match_id_desc", ("match_date DESC", "match_id DESC"), False, None),
        ("idx_matches_season", ("season",), False, None),
    },
    "player_of_match": set(),
    "players": set(),
    "powerplays": {
        ("idx_powerplays_match_id", ("match_id",), False, None),
    },
    "teams": set(),
    "venues": set(),
    "wicket_fielders": {
        ("idx_wicket_fielders_fielder_id", ("fielder_id",), False, None),
    },
    "wickets": {
        ("idx_wickets_batter_out", ("batter_out",), False, None),
        ("idx_wickets_match_id", ("match_id",), False, None),
    },
}


def _norm_pg_type(type_str: str) -> str:
    aliases = {
        "BIGINT": "bigint",
        "BOOLEAN": "boolean",
        "DATE": "date",
        "INTEGER": "integer",
        "SMALLINT": "smallint",
        "TEXT": "text",
    }
    stripped = type_str.strip()
    if stripped.upper() in aliases:
        return aliases[stripped.upper()]
    return re.sub(r"\s+", "", stripped.lower())


def _parse_check_expr(expr: str) -> tuple[str, frozenset[str]] | str:
    """Parse simple IN/ANY CHECK expressions or normalize complex CHECK SQL."""
    in_match = re.fullmatch(r"\s*(\w+)\s+IN\s*\((.+)\)\s*", expr, flags=re.IGNORECASE | re.DOTALL)
    if in_match:
        col, body = in_match.groups()
        return col, frozenset(re.findall(r"'([^']*)'", body))

    pg_match = re.fullmatch(
        r"\s*CHECK\s*\(\((\w+)\s*=\s*ANY\s*\(ARRAY\[(.+)\]\)\)\)\s*",
        expr,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if pg_match:
        col, body = pg_match.groups()
        return col, frozenset(re.findall(r"'([^']*)'", body))

    return expr


def _parse_indexdef(indexdef: str) -> tuple[tuple[str, ...], bool, str | None]:
    is_unique = indexdef.upper().startswith("CREATE UNIQUE INDEX ")
    where_clause = None
    body = indexdef
    if " WHERE " in indexdef:
        body, where_clause = indexdef.split(" WHERE ", 1)
        where_clause = where_clause.strip()
    match = re.search(r"\(([^()]+)\)\s*$", body)
    assert match, f"Could not parse index columns from: {indexdef!r}"
    cols = tuple(part.strip() for part in match.group(1).split(","))
    return cols, is_unique, where_clause


def _fetch_db_columns(cur, table_name: str) -> dict[str, dict]:
    cur.execute(
        """
        SELECT a.attname,
               format_type(a.atttypid, a.atttypmod) AS data_type,
               a.attnotnull,
               pg_get_expr(ad.adbin, ad.adrelid) AS column_default
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid
        LEFT JOIN pg_attrdef ad ON ad.adrelid = c.oid AND ad.adnum = a.attnum
        WHERE n.nspname = 'public'
          AND c.relname = %s
          AND c.relkind = 'r'
          AND a.attnum > 0
          AND NOT a.attisdropped
        ORDER BY a.attnum
        """,
        (table_name,),
    )
    return {
        row[0]: {
            "type": _norm_pg_type(row[1]),
            "nullable": not row[2],
            "default": row[3],
        }
        for row in cur.fetchall()
    }


def _fetch_db_constraints(cur, table_name: str, contype: str) -> list[tuple[str, str]]:
    cur.execute(
        """
        SELECT con.conname, pg_get_constraintdef(con.oid)
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relname = %s
          AND con.contype = %s
        ORDER BY con.conname
        """,
        (table_name, contype),
    )
    return cur.fetchall()


def _fetch_db_non_constraint_indexes(
    cur, table_name: str
) -> set[tuple[str, tuple[str, ...], bool, str | None]]:
    cur.execute(
        """
        SELECT idx.relname, pg_get_indexdef(idx.oid)
        FROM pg_index i
        JOIN pg_class tbl ON tbl.oid = i.indrelid
        JOIN pg_namespace n ON n.oid = tbl.relnamespace
        JOIN pg_class idx ON idx.oid = i.indexrelid
        WHERE n.nspname = 'public'
          AND tbl.relname = %s
          AND NOT EXISTS (
              SELECT 1
              FROM pg_constraint con
              WHERE con.conindid = i.indexrelid
                AND con.contype IN ('p', 'u')
          )
        ORDER BY idx.relname
        """,
        (table_name,),
    )
    result = set()
    for name, indexdef in cur.fetchall():
        cols, is_unique, where_clause = _parse_indexdef(indexdef)
        result.add((name, cols, is_unique, where_clause))
    return result


def test_mapped_and_unmapped_relations(cur):
    assert set(Base.metadata.tables) == EXPECTED_MAPPED_TABLES

    cur.execute(
        """
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind IN ('r', 'm')
        ORDER BY c.relname
        """
    )
    db_relations = {row[0] for row in cur.fetchall()}
    assert db_relations == EXPECTED_MAPPED_TABLES | EXPECTED_UNMAPPED_RELATIONS


def test_columns_and_types_match_catalog(cur):
    for table_name in sorted(EXPECTED_MAPPED_TABLES):
        table = Base.metadata.tables[table_name]
        db_cols = _fetch_db_columns(cur, table_name)
        assert set(table.columns.keys()) == set(db_cols.keys()), f"Column mismatch in {table_name}"

        for col in table.columns:
            orm_type = _norm_pg_type(col.type.compile(dialect=PG_DIALECT))
            assert orm_type == db_cols[col.name]["type"], (
                f"Type mismatch on {table_name}.{col.name}: ORM={orm_type}, DB={db_cols[col.name]['type']}"
            )


def test_nullability_matches_catalog(cur):
    mismatches = {}
    for table_name in sorted(EXPECTED_MAPPED_TABLES):
        table = Base.metadata.tables[table_name]
        db_cols = _fetch_db_columns(cur, table_name)
        for col in table.columns:
            db_nullable = db_cols[col.name]["nullable"]
            if bool(col.nullable) != db_nullable:
                mismatches[(table_name, col.name)] = (bool(col.nullable), db_nullable)

    assert mismatches == {}


def test_primary_keys_match_catalog(cur):
    mismatches = {}
    for table_name in sorted(EXPECTED_MAPPED_TABLES):
        table = Base.metadata.tables[table_name]
        orm_pk_cols = tuple(col.name for col in table.primary_key.columns)
        db_pks = _fetch_db_constraints(cur, table_name, "p")

        if not db_pks:
            mismatches[table_name] = (orm_pk_cols, None)
            continue

        assert len(db_pks) == 1
        db_pk_name, db_pk_def = db_pks[0]
        assert db_pk_name == f"{table_name}_pkey"
        match = re.fullmatch(r"PRIMARY KEY \((.+)\)", db_pk_def)
        assert match, f"Unexpected PK def on {table_name}: {db_pk_def!r}"
        db_pk_cols = tuple(part.strip() for part in match.group(1).split(","))
        if orm_pk_cols != db_pk_cols:
            mismatches[table_name] = (orm_pk_cols, db_pk_cols)

    assert mismatches == {}


def test_server_defaults_and_autoincrement_match_catalog(cur):
    for table_name in sorted(EXPECTED_MAPPED_TABLES):
        table = Base.metadata.tables[table_name]
        db_cols = _fetch_db_columns(cur, table_name)

        for col in table.columns:
            db_default = db_cols[col.name]["default"]
            is_sequence = isinstance(db_default, str) and db_default.startswith("nextval(")

            if is_sequence:
                assert col.primary_key and len(table.primary_key.columns) == 1
                assert col.autoincrement is True, (
                    f"{table_name}.{col.name} has sequence {db_default} but autoincrement={col.autoincrement!r}"
                )
                assert col.server_default is None
                continue

            if col.primary_key and str(col.type.compile(dialect=PG_DIALECT)).upper() in {
                "INTEGER",
                "BIGINT",
                "SMALLINT",
            }:
                assert col.autoincrement is False, (
                    f"{table_name}.{col.name} has no sequence but autoincrement={col.autoincrement!r}"
                )

            if db_default is None:
                assert col.server_default is None, (
                    f"{table_name}.{col.name} has unexpected ORM server_default={col.server_default!r}"
                )
            else:
                assert col.server_default is not None, (
                    f"{table_name}.{col.name} is missing ORM server_default for DB default {db_default!r}"
                )
                orm_default = str(col.server_default.arg.compile(dialect=PG_DIALECT)).strip()
                assert orm_default == db_default, (
                    f"Default mismatch on {table_name}.{col.name}: ORM={orm_default!r}, DB={db_default!r}"
                )


def test_foreign_keys_match_catalog(cur):
    for table_name in sorted(EXPECTED_MAPPED_TABLES):
        table = Base.metadata.tables[table_name]
        orm_fks = {
            (
                tuple(element.parent.name for element in fk.elements),
                fk.elements[0].column.table.name,
                tuple(element.column.name for element in fk.elements),
            )
            for fk in table.foreign_key_constraints
        }
        db_fks = set()
        for _name, definition in _fetch_db_constraints(cur, table_name, "f"):
            fk_match = re.fullmatch(
                r"FOREIGN KEY \(([^)]+)\) REFERENCES (\w+)\(([^)]+)\)",
                definition,
            )
            assert fk_match, f"Unexpected FK def on {table_name}: {definition!r}"
            source, target_table, target = fk_match.groups()
            db_fks.add((tuple(s.strip() for s in source.split(",")), target_table,
                        tuple(s.strip() for s in target.split(","))))

        assert orm_fks == db_fks, f"FK mismatch in {table_name}: ORM={orm_fks}, DB={db_fks}"


def test_unique_constraints_match_catalog(cur):
    for table_name in sorted(EXPECTED_MAPPED_TABLES):
        table = Base.metadata.tables[table_name]
        orm_uqs = {
            (con.name, tuple(col.name for col in con.columns))
            for con in table.constraints
            if con.__class__.__name__ == "UniqueConstraint"
        }
        db_uqs = set()
        for name, definition in _fetch_db_constraints(cur, table_name, "u"):
            uq_match = re.fullmatch(r"UNIQUE \((.+)\)", definition)
            assert uq_match, f"Unexpected UNIQUE def on {table_name}: {definition!r}"
            cols = tuple(part.strip() for part in uq_match.group(1).split(","))
            db_uqs.add((name, cols))

        assert orm_uqs == db_uqs, f"UNIQUE mismatch in {table_name}: ORM={orm_uqs}, DB={db_uqs}"


def test_check_constraints_match_catalog_exactly(cur):
    def _semantic_tokens(sql: str) -> str:
        text = sql.strip()
        if text.upper().startswith("CHECK "):
            text = text[6:].strip()
        text = text.replace("::text", "").replace("(", "").replace(")", "")
        return re.sub(r"\s+", " ", text).strip().lower()

    for table_name in sorted(EXPECTED_MAPPED_TABLES):
        table = Base.metadata.tables[table_name]
        orm_checks = {
            con.name: str(con.sqltext.compile(dialect=PG_DIALECT))
            for con in table.constraints
            if con.__class__.__name__ == "CheckConstraint"
        }
        db_checks = dict(_fetch_db_constraints(cur, table_name, "c"))
        assert set(orm_checks) == set(db_checks), (
            f"CHECK name mismatch in {table_name}: ORM={set(orm_checks)}, DB={set(db_checks)}"
        )
        for name in sorted(orm_checks):
            parsed_orm = _parse_check_expr(orm_checks[name])
            parsed_db = _parse_check_expr(db_checks[name])
            if isinstance(parsed_orm, tuple) and isinstance(parsed_db, tuple):
                assert parsed_orm == parsed_db, (
                    f"CHECK mismatch on {table_name}.{name}: ORM={parsed_orm}, DB={parsed_db}"
                )
            else:
                # Complex checks: verify name, column references, literals, and stripped SQL match;
                # IN (...) vs ANY (ARRAY[...]) differences checked via exact regex inside SQL migrations.
                norm_orm = _semantic_tokens(orm_checks[name])
                norm_db = _semantic_tokens(db_checks[name])
                if "in '" in norm_orm and "any array[" in norm_db:
                    # Normalize simple IN clauses inside composite checks for comparison.
                    norm_db = re.sub(
                        r"= any array\[([^\]]+)\]",
                        lambda m: f"in {m.group(1)}",
                        norm_db,
                    )
                    norm_db = norm_db.replace(" ,", ",")
                    norm_orm = norm_orm.replace(" ,", ",")
                elif "in '" in norm_orm and "= '" in norm_db:
                    # PostgreSQL canonicalizes single-element IN ('x') to = 'x'.
                    norm_orm = re.sub(r"\bin\s+('[^']+')", r"= \1", norm_orm)
                assert norm_orm == norm_db, (
                    f"CHECK mismatch on {table_name}.{name}:\n  ORM={norm_orm!r}\n  DB ={norm_db!r}"
                )

    wickets_checks = dict(_fetch_db_constraints(cur, "wickets", "c"))
    wickets_col, wickets_values = _parse_check_expr(
        wickets_checks["wickets_kind_of_wicket_check"]
    )
    assert wickets_col == "kind_of_wicket"
    assert wickets_values == frozenset({
        "caught",
        "bowled",
        "lbw",
        "run out",
        "stumped",
        "hit wicket",
        "retired hurt",
        "retired out",
        "obstructing the field",
        "caught and bowled",
        "hit the ball twice",
        "timed out",
        "retired not out",
    })


def test_indexes_match_catalog_without_redundant_pk_indexes(cur):
    pk_overlaps = set()
    for table_name in sorted(EXPECTED_MAPPED_TABLES):
        table = Base.metadata.tables[table_name]
        orm_indexes = set()
        for idx in table.indexes:
            where_sql = idx.dialect_options["postgresql"].get("where")
            where_str = None
            if where_sql is not None:
                where_str = str(where_sql.compile(dialect=PG_DIALECT)).strip()
            orm_indexes.add((
                idx.name,
                tuple(
                    str(expr.compile(dialect=PG_DIALECT)).strip().removeprefix(f"{table_name}.")
                    for expr in idx.expressions
                ),
                bool(idx.unique),
                where_str,
            ))
        db_indexes = _fetch_db_non_constraint_indexes(cur, table_name)
        norm_orm = {
            (n, c, u, re.sub(r"[()\s]+", " ", w).strip().lower() if w else None)
            for n, c, u, w in orm_indexes
        }
        norm_db = {
            (n, c, u, re.sub(r"[()\s]+", " ", w).strip().lower() if w else None)
            for n, c, u, w in db_indexes
        }
        assert norm_orm == norm_db, (
            f"Index mismatch in {table_name}: ORM={orm_indexes}, DB={db_indexes}"
        )
        assert orm_indexes == EXPECTED_INDEXES[table_name]

        pk_cols = tuple(col.name for col in table.primary_key.columns)
        for idx_name, idx_cols, _unique, _where in orm_indexes:
            if idx_cols == pk_cols:
                pk_overlaps.add((table_name, idx_name))
            assert not idx_name.startswith("ix_"), (
                f"Unexpected auto-generated index {idx_name} on {table_name}"
            )

    assert pk_overlaps == set()


def test_orm_hydrates_new_migrated_columns(database):
    db = SessionLocal()
    try:
        m = db.query(match.Match).order_by(match.Match.match_id.asc()).first()
        assert m is not None
        assert isinstance(m.match_date, datetime.date)
        assert m.scheduled_overs == 20
        assert m.outcome_type == "tie_eliminator"
        assert m.eliminator_team == "Reds"

        d = db.query(delivery.Delivery).order_by(delivery.Delivery.delivery_id.asc()).first()
        assert d is not None
        assert isinstance(d.non_boundary, bool)
        assert isinstance(d.delivery_seq, int)
        assert isinstance(d.batter_runs, int)
        assert isinstance(d.extras_runs, int)
        assert isinstance(d.total_runs, int)
        assert isinstance(d.wides, int)
        assert isinstance(d.noballs, int)
        assert isinstance(d.byes, int)
        assert isinstance(d.legbyes, int)
        assert isinstance(d.penalty, int)

        mi = (
            db.query(match_innings.MatchInnings)
            .filter_by(match_id=1, innings_number=1)
            .one()
        )
        assert mi.is_super_over is False
        assert mi.phase_eligibility in {"full_20", "shortened", "abandoned_no_result"}
        assert isinstance(mi.completed_legal_balls, int)

        wf_rows = db.query(wicket_fielder.WicketFielder).all()
        assert isinstance(wf_rows, list)
    finally:
        db.close()
