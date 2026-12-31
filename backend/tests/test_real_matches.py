"""The whole chain on unmodified Cricsheet files from data/raw.

Expected values are computed here by array position, without the pipeline's helpers.
"""
import json
import shutil
from collections import Counter

import psycopg2
import pytest

import stats_pipeline
from backfill_from_raw import backfill
from conftest import BACKEND, build_database, extract, recreate
from cricsheet import ball_number

RAW = BACKEND.parent / "data" / "raw"
MATCHES = {
    335987: "miscounted over with 5 balls",
    1136564: "miscounted over with 7 balls",
    1082594: "non-boundary four or six",
    1082625: "Super Over; two players had doubled rows",
    1359475: "Impact Player substitutions",
}


def load(match_id):
    return json.loads((RAW / f"{match_id}.json").read_text())


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    root = tmp_path_factory.mktemp("real")
    (root / "data" / "raw").mkdir(parents=True)
    for match_id in MATCHES:
        shutil.copyfile(RAW / f"{match_id}.json", root / "data" / "raw" / f"{match_id}.json")
        assert (root / "data/raw" / f"{match_id}.json").read_bytes() == (RAW / f"{match_id}.json").read_bytes()
    extract(root)
    return root, build_database(recreate("cricketiq_real_test"), root)


@pytest.fixture
def real_cur(real):
    conn = psycopg2.connect(real[1])
    with conn.cursor() as cursor:
        yield cursor
    conn.rollback()
    conn.close()


@pytest.mark.parametrize("match_id", MATCHES)
def test_every_row_maps_to_its_raw_position(real_cur, match_id):
    real_cur.execute("SELECT innings_number, delivery_seq, batter, bowler, total_runs, non_boundary "
                     "FROM deliveries WHERE match_id = %s ORDER BY 1, 2", (match_id,))
    expected = []
    for number, innings in enumerate(load(match_id)["innings"], start=1):
        balls = [b for over in innings["overs"] for b in over["deliveries"]]
        expected += [(number, i, b["batter"], b["bowler"], b["runs"]["total"],
                      b["runs"].get("non_boundary", False)) for i, b in enumerate(balls, start=1)]
    assert real_cur.fetchall() == expected


@pytest.mark.parametrize("match_id", MATCHES)
def test_derived_ball_number_equals_actual_delivery(match_id):
    for innings in load(match_id)["innings"]:
        for over in innings["overs"]:
            legal = 0
            for ball in over["deliveries"]:
                unlabeled = {k: v for k, v in ball.items() if k != "actual_delivery"}
                assert ball_number(unlabeled, legal) == int(ball["actual_delivery"].split(".")[1])
                if not {"wides", "noballs"} & set(ball.get("extras", {})):
                    legal += 1


def test_batting_rows_match_raw(real_cur):
    for match_id in MATCHES:
        data = load(match_id)
        ids = data["info"]["registry"]["people"]
        runs, fours = Counter(), Counter()
        for innings in data["innings"]:
            if innings.get("super_over"):
                continue
            for over in innings["overs"]:
                for ball in over["deliveries"]:
                    player = ids[ball["batter"]]
                    runs[player] += ball["runs"]["batter"]
                    fours[player] += ball["runs"]["batter"] == 4 and not ball["runs"].get("non_boundary")
        real_cur.execute("SELECT player_id, runs, fours FROM player_match_stats WHERE match_id = %s", (match_id,))
        got = {p: (r, f) for p, r, f in real_cur.fetchall()}
        assert {p: got[p] for p in runs} == {p: (runs[p], fours[p]) for p in runs}, match_id


def test_scorecard_overs_with_miscounted_overs(real, monkeypatch):
    from app.api.scorecard import scorecard
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    with Session(create_engine(real[1].replace("postgresql://", "postgresql+psycopg2://"))) as db:
        for match_id in MATCHES:
            body = scorecard(match_id, db)
            for innings, shown in zip(load(match_id)["innings"], body["innings"]):
                last = innings["overs"][-1]
                legal = sum(1 for b in last["deliveries"]
                            if not {"wides", "noballs"} & set(b.get("extras", {})))
                done = len(innings["overs"]) - 1
                want = f"{done + 1}.0" if legal >= 6 else f"{done}.{legal}"
                assert shown["overs"] == want, (match_id, shown["innings_number"])


@pytest.mark.parametrize("damage", [
    "UPDATE deliveries SET batter_runs = batter_runs + 1, total_runs = total_runs + 1 WHERE delivery_id = (SELECT min(delivery_id) FROM deliveries)",
    "DELETE FROM deliveries WHERE delivery_id = (SELECT max(delivery_id) FROM deliveries)",
    "UPDATE deliveries SET delivery_seq = delivery_seq + 1000 WHERE delivery_id = (SELECT min(delivery_id) FROM deliveries)",
])
def test_backfill_aborts_when_rows_do_not_map(real, real_cur, damage):
    real_cur.execute(damage)
    with pytest.raises(RuntimeError, match="do not map"):
        backfill(real_cur, str(real[0] / "data" / "raw"))


def test_rebuild_refuses_unmapped_deliveries(real_cur):
    real_cur.execute("UPDATE deliveries SET delivery_seq = NULL WHERE match_id = 335987")
    with pytest.raises(stats_pipeline.ReconciliationError, match="not mapped"):
        stats_pipeline.rebuild(real_cur)
