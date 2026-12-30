"""ORM-to-PostgreSQL catalog alignment tests against the post-005_indexes.sql schema.

Read-only catalog checks using the disposable *_test database built by conftest.py.
"""
import datetime
import re

from sqlalchemy.dialects import postgresql

from app.db.database import Base, SessionLocal
from app.models import (  # noqa: F401 - register all 10 ORM models on Base.metadata
    delivery,
    extras_breakdown,
    match,
    match_squad,
    player,
    player_of_match,
    powerplay,
    team,
    venue,
    wicket,
)

PG_DIALECT = postgresql.dialect()

EXPECTED_MAPPED_TABLES = {
    "deliveries",
    "extras_breakdown",
    "match_squads",
    "matches",
    "player_of_match",
    "players",
    "powerplays",
    "teams",
    "venues",
    "wickets",
}

EXPECTED_UNMAPPED_RELATIONS = {
    "player_career_stats",
    "player_match_stats",
    "player_stats",
    "team_aliases",
    "venue_aliases",
}

EXPECTED_INDEXES = {
    "deliveries": {
        ("idx_deliveries_batter", ("batter",), False),
        ("idx_deliveries_bowler", ("bowler",), False),
        ("idx_deliveries_match_id", ("match_id",), False),
        ("uq_deliveries_position", ("match_id", "innings_number", "delivery_seq"), True),
    },
    "extras_breakdown": {
        ("idx_extras_breakdown_match_id", ("match_id",), False),
    },
    "match_squads": {
        ("idx_match_squads_player_id", ("player_id",), False),
        ("uq_match_squads_match_name", ("match_id", "player_name"), True),
    },
    "matches": {
        ("idx_matches_date_match_id_desc", ("match_date DESC", "match_id DESC"), False),
        ("idx_matches_season", ("season",), False),
    },
    "player_of_match": set(),
    "players": set(),
    "powerplays": {
        ("idx_powerplays_match_id", ("match_id",), False),
    },
    "teams": set(),
    "venues": set(),
    "wickets": {
        ("idx_wickets_batter_out", ("batter_out",), False),
        ("idx_wickets_match_id", ("match_id",), False),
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


def _parse_check_expr(expr: str) -> tuple[str, frozenset[str]]:
    """Parse ORM `col IN (...)` or PostgreSQL `col = ANY (ARRAY[...])` CHECK expressions."""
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

    raise AssertionError(f"Unrecognized CHECK expression format: {expr!r}")


def _parse_indexdef(indexdef: str) -> tuple[tuple[str, ...], bool]:
    is_unique = indexdef.upper().startswith("CREATE UNIQUE INDEX ")
    match = re.search(r"\(([^()]+)\)\s*$", indexdef)
    assert match, f"Could not parse index columns from: {indexdef!r}"
    cols = tuple(part.strip() for part in match.group(1).split(","))
    return cols, is_unique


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


def _fetch_db_non_constraint_indexes(cur, table_name: str) -> set[tuple[str, tuple[str, ...], bool]]:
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
        cols, is_unique = _parse_indexdef(indexdef)
        result.add((name, cols, is_unique))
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
                fk.parent.name,
                fk.column.table.name,
                fk.column.name,
            )
            for fk in table.foreign_keys
        }
        db_fks = set()
        for _name, definition in _fetch_db_constraints(cur, table_name, "f"):
            fk_match = re.fullmatch(
                r"FOREIGN KEY \((\w+)\) REFERENCES (\w+)\((\w+)\)",
                definition,
            )
            assert fk_match, f"Unexpected FK def on {table_name}: {definition!r}"
            db_fks.add(fk_match.groups())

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
    for table_name in sorted(EXPECTED_MAPPED_TABLES):
        table = Base.metadata.tables[table_name]
        orm_checks = {
            con.name: _parse_check_expr(str(con.sqltext.compile(dialect=PG_DIALECT)))
            for con in table.constraints
            if con.__class__.__name__ == "CheckConstraint"
        }
        db_checks = {
            name: _parse_check_expr(definition)
            for name, definition in _fetch_db_constraints(cur, table_name, "c")
        }
        assert orm_checks == db_checks, (
            f"CHECK mismatch in {table_name}: ORM={orm_checks}, DB={db_checks}"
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
        orm_indexes = {
            (
                idx.name,
                tuple(
                    str(expr.compile(dialect=PG_DIALECT)).strip().removeprefix(f"{table_name}.")
                    for expr in idx.expressions
                ),
                bool(idx.unique),
            )
            for idx in table.indexes
        }
        db_indexes = _fetch_db_non_constraint_indexes(cur, table_name)
        assert orm_indexes == db_indexes, (
            f"Index mismatch in {table_name}: ORM={orm_indexes}, DB={db_indexes}"
        )
        assert orm_indexes == EXPECTED_INDEXES[table_name]

        pk_cols = tuple(col.name for col in table.primary_key.columns)
        for idx_name, idx_cols, _unique in orm_indexes:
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

        d = db.query(delivery.Delivery).order_by(delivery.Delivery.delivery_id.asc()).first()
        assert d is not None
        assert isinstance(d.non_boundary, bool)
        assert isinstance(d.delivery_seq, int)
        assert isinstance(d.batter_runs, int)
        assert isinstance(d.extras_runs, int)
        assert isinstance(d.total_runs, int)
        assert isinstance(d.wides, int)
    finally:
        db.close()
