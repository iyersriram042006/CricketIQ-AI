from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cricket import NOT_A_DISMISSAL, REGULAR_INNINGS
from app.db.database import get_db
from app.schemas.scorecard import ScorecardResponse

router = APIRouter(tags=["Scorecard"])


def overs_notation(legal_by_over: dict) -> str:
    """Overs bowled, from {over_number: legal balls}; 19 overs and 5 balls is "19.5".

    Every over before the last one is complete, even if the umpire miscounted it
    and allowed 5 or 7 balls. Only the last over can be unfinished.
    """
    if not legal_by_over:
        return "0.0"
    last = max(legal_by_over)
    balls = legal_by_over[last]
    return f"{last + 1}.0" if balls >= 6 else f"{last}.{balls}"


@router.get("/matches/{match_id}/scorecard", response_model=ScorecardResponse)
def scorecard(
    match_id: int = Path(..., ge=1, le=2147483647),
    db: Session = Depends(get_db),
):
    params = {"id": match_id}

    def rows(sql):
        return [dict(r) for r in db.execute(text(sql), params).mappings()]

    match = rows("""
        SELECT
            match_id, team_1, team_2, venue, city, season,
            toss_winner, toss_decision, match_winner, match_date
        FROM matches
        WHERE match_id = :id
    """)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    # Deliveries and wickets are aggregated separately. Joining them on ball
    # number repeats rows, because wides and no-balls share a ball number.
    totals = rows("""
        SELECT batting_team, innings_number, SUM(total_runs) AS runs
        FROM deliveries
        WHERE match_id = :id
        GROUP BY batting_team, innings_number
        ORDER BY innings_number
    """)
    legal_balls = {}
    for r in rows("""
        WITH bowled AS (
            SELECT innings_number, over_number,
                   COUNT(*) FILTER (WHERE wides = 0) AS not_wide
            FROM deliveries WHERE match_id = :id
            GROUP BY innings_number, over_number
        ),
        no_balls AS (
            SELECT innings_number, over_number, COUNT(*) AS n
            FROM extras_breakdown
            WHERE match_id = :id AND extra_type = 'noballs'
            GROUP BY innings_number, over_number
        )
        SELECT b.innings_number, b.over_number, b.not_wide - COALESCE(n.n, 0) AS legal
        FROM bowled b
        LEFT JOIN no_balls n USING (innings_number, over_number)
    """):
        legal_balls.setdefault(r["innings_number"], {})[r["over_number"]] = r["legal"]
    fallen = {r["innings_number"]: r["n"] for r in rows(f"""
        SELECT innings_number, COUNT(*) AS n
        FROM wickets
        WHERE match_id = :id AND kind_of_wicket NOT IN {NOT_A_DISMISSAL}
        GROUP BY innings_number
    """)}

    innings = []
    for t in totals:
        number = t["innings_number"]
        innings.append({
            "batting_team": t["batting_team"],
            "innings_number": number,
            "runs": t["runs"],
            "overs": overs_notation(legal_balls.get(number, {})),
            "wickets": fallen.get(number, 0),
            "super_over": number > REGULAR_INNINGS,
        })

    # Includes batters who never faced a ball (non-strikers).
    # Resolve player IDs after aggregation via a match-scoped CTE (unique per
    # player_name post-repair, returning NULL if unresolved or ambiguous).
    batting = rows("""
        WITH seen AS (
            SELECT innings_number, batter AS name FROM deliveries WHERE match_id = :id
            UNION
            SELECT innings_number, non_striker FROM deliveries WHERE match_id = :id
            UNION
            SELECT innings_number, batter_out FROM wickets WHERE match_id = :id
        ),
        agg AS (
            SELECT s.innings_number, s.name AS batter,
                   COALESCE(SUM(d.batter_runs), 0) AS runs,
                   COUNT(d.delivery_id) FILTER (WHERE d.wides = 0) AS balls,
                   MIN(d.delivery_seq) AS first_seq
            FROM seen s
            LEFT JOIN deliveries d
                   ON d.match_id = :id AND d.innings_number = s.innings_number
                  AND d.batter = s.name
            GROUP BY s.innings_number, s.name
        ),
        squad_ids AS (
            SELECT player_name,
                   CASE WHEN COUNT(DISTINCT player_id) = 1 THEN MIN(player_id) END AS player_id
            FROM match_squads
            WHERE match_id = :id
            GROUP BY player_name
        )
        SELECT agg.innings_number, sid.player_id, agg.batter, agg.runs, agg.balls
        FROM agg
        LEFT JOIN squad_ids sid ON sid.player_name = agg.batter
        ORDER BY agg.innings_number, agg.first_seq NULLS LAST, agg.batter
    """)

    wickets = rows("""
        WITH squad_ids AS (
            SELECT player_name,
                   CASE WHEN COUNT(DISTINCT player_id) = 1 THEN MIN(player_id) END AS player_id
            FROM match_squads
            WHERE match_id = :id
            GROUP BY player_name
        )
        SELECT w.innings_number,
               out_s.player_id AS batter_out_id,
               w.batter_out,
               bowl_s.player_id AS bowler_id,
               w.bowler,
               w.kind_of_wicket
        FROM wickets w
        LEFT JOIN squad_ids out_s ON out_s.player_name = w.batter_out
        LEFT JOIN squad_ids bowl_s ON bowl_s.player_name = w.bowler
        WHERE w.match_id = :id
        ORDER BY w.innings_number, w.delivery_seq, w.wicket_event_seq
    """)

    return {"match": match[0], "innings": innings, "batting": batting, "wickets": wickets}
