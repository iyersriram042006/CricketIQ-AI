import datetime
from typing import Literal

from pydantic import BaseModel

BowlerWicketType = Literal[
    "bowled",
    "caught",
    "caught and bowled",
    "lbw",
    "stumped",
    "hit wicket",
]

BowlingInningsType = Literal["bowling_first", "defending"]


class _BowlingSplitMetrics(BaseModel):
    innings: int
    matches_bowled: int
    legal_balls: int
    total_deliveries: int
    overs: str
    runs_conceded: int
    wickets: int
    average: float | None
    economy: float | None
    strike_rate: float | None
    maidens: int
    dot_balls: int
    strict_dot_balls: int
    dot_ball_percentage: float | None
    strict_dot_ball_percentage: float | None
    fours_conceded: int
    sixes_conceded: int
    boundary_ball_pct_conceded: float | None
    wides_balls: int
    wides_runs: int
    noballs_balls: int
    noballs_runs: int
    four_wicket_hauls: int
    five_wicket_hauls: int


class BowlingOverviewResponse(_BowlingSplitMetrics):
    player_id: str
    player_name: str
    matches: int
    best_wickets: int | None
    best_runs_conceded: int | None
    best_legal_balls: int | None
    best_overs: str | None
    best_bowling: str | None
    best_match_id: int | None


class BowlingSeasonStatResponse(_BowlingSplitMetrics):
    season: str


class BowlingOpponentStatResponse(_BowlingSplitMetrics):
    opponent: str


class BowlingVenueStatResponse(_BowlingSplitMetrics):
    venue: str | None


class BowlingInningsTypeStatResponse(_BowlingSplitMetrics):
    innings_type: BowlingInningsType
    innings_number: Literal[1, 2]


class BowlingWicketTypeEntry(BaseModel):
    wicket_type: BowlerWicketType
    count: int
    percentage_of_wickets: float | None


class BowlingWicketTypesResponse(BaseModel):
    player_id: str
    player_name: str
    innings: int
    wickets: int
    breakdown: list[BowlingWicketTypeEntry]


class BowlingDisciplineResponse(BaseModel):
    player_id: str
    player_name: str
    innings: int
    legal_balls: int
    total_deliveries: int
    illegal_deliveries: int
    wides_balls: int
    wides_runs: int
    noballs_balls: int
    noballs_runs: int
    legal_delivery_percentage: float | None
    wide_delivery_percentage: float | None
    noball_delivery_percentage: float | None
    fours_conceded: int
    sixes_conceded: int
    boundary_ball_pct_conceded: float | None
    dot_balls: int
    strict_dot_balls: int
    dot_ball_percentage: float | None
    strict_dot_ball_percentage: float | None


class BowlingBestPerformanceEntry(BaseModel):
    match_id: int
    match_date: datetime.date | None
    season: str
    bowling_team: str
    opponent: str
    venue: str | None
    wickets: int
    runs_conceded: int
    legal_balls: int
    overs: str
    maidens: int
    economy: float | None
    strike_rate: float | None
    is_shortened_innings: bool


class BowlingInningsEntry(BaseModel):
    match_id: int
    match_date: datetime.date | None
    season: str
    bowling_team: str
    opponent: str
    venue: str | None
    innings_number: int
    innings_type: BowlingInningsType
    legal_balls: int
    total_deliveries: int
    overs: str
    runs_conceded: int
    wickets: int
    maidens: int
    dot_balls: int
    strict_dot_balls: int
    dot_ball_percentage: float | None
    strict_dot_ball_percentage: float | None
    fours_conceded: int
    sixes_conceded: int
    boundary_ball_pct_conceded: float | None
    wides_balls: int
    wides_runs: int
    noballs_balls: int
    noballs_runs: int
    average: float | None
    economy: float | None
    strike_rate: float | None
    is_shortened_innings: bool
