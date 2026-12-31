import datetime
from typing import Literal

from pydantic import BaseModel

DismissalType = Literal[
    "caught",
    "bowled",
    "lbw",
    "run out",
    "stumped",
    "hit wicket",
    "retired out",
    "obstructing the field",
    "caught and bowled",
    "hit the ball twice",
    "timed out",
]

InningsType = Literal["batting_first", "chasing"]
PositionAttributionStatus = Literal["exact", "ambiguous"]


class _BattingSplitMetrics(BaseModel):
    innings: int
    not_outs: int
    dismissals: int
    runs: int
    balls_faced: int
    highest_score: int | None
    highest_score_not_out: bool | None
    average: float | None
    strike_rate: float | None
    hundreds: int
    fifties: int
    thirties: int
    ducks: int
    fours: int
    sixes: int
    dot_balls: int
    dot_ball_percentage: float | None
    boundary_percentage: float | None
    boundary_run_percentage: float | None
    balls_per_boundary: float | None


class BattingOverviewResponse(_BattingSplitMetrics):
    player_id: str
    player_name: str
    matches: int
    singles: int
    doubles: int
    triples: int


class BattingSeasonStatResponse(_BattingSplitMetrics):
    season: str | None


class BattingPositionStatResponse(_BattingSplitMetrics):
    batting_position: int | None
    attribution_status: PositionAttributionStatus
    attribution_bases: list[str]


class BattingDismissalEntry(BaseModel):
    dismissal_type: str
    count: int
    percentage_of_dismissals: float | None
    percentage_of_innings: float | None


class BattingDismissalsResponse(BaseModel):
    player_id: str
    player_name: str
    innings: int
    not_outs: int
    dismissals: int
    dismissals_percentage_of_innings: float | None
    not_outs_percentage_of_innings: float | None
    breakdown: list[BattingDismissalEntry]


class BattingInningsTypeStatResponse(_BattingSplitMetrics):
    innings_type: InningsType
    innings_number: Literal[1, 2]


class BattingOpponentStatResponse(_BattingSplitMetrics):
    opponent: str


class BattingVenueStatResponse(_BattingSplitMetrics):
    venue: str | None


class BattingInningsEntry(BaseModel):
    match_id: int
    match_date: datetime.date | None
    season: str | None
    batting_team: str
    opponent: str
    venue: str | None
    innings_number: int
    innings_type: InningsType
    batting_position: int
    batting_position_basis: str
    is_position_ambiguous: bool
    runs: int
    balls_faced: int
    fours: int
    sixes: int
    strike_rate: float | None
    not_out: bool
    dismissal_type: str | None
    is_shortened_innings: bool
