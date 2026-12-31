import datetime
from typing import Literal

from pydantic import BaseModel

SampleSizeTier = Literal["very_small", "small", "moderate", "larger"]
PhaseName = Literal["powerplay", "middle", "death"]
BattingMatchupSort = Literal["runs", "balls_faced", "dismissals", "strike_rate", "average"]
BowlingMatchupSort = Literal[
    "wickets",
    "legal_balls",
    "runs_conceded",
    "economy",
    "bowling_average",
    "bowling_strike_rate",
]


class MatchupEntry(BaseModel):
    opponent_id: str
    opponent_name: str
    matches: int
    total_deliveries: int
    legal_balls: int
    balls_faced: int
    runs: int
    runs_conceded: int
    dismissals: int
    fours: int
    sixes: int
    batting_dot_balls: int
    bowler_dot_balls: int
    strict_dot_balls: int
    batting_strike_rate: float | None
    batting_average: float | None
    bowling_average: float | None
    bowling_economy: float | None
    bowling_strike_rate: float | None
    batting_dot_ball_percentage: float | None
    bowler_dot_ball_percentage: float | None
    strict_dot_ball_percentage: float | None
    boundary_percentage: float | None
    boundary_run_percentage: float | None
    sample_size_tier: SampleSizeTier


class PhaseCohortInfo(BaseModel):
    cohort: Literal["full_20"]
    excluded_shortened_innings: int
    excluded_abandoned_innings: int
    excluded_super_over_innings: int
    pp_expanded_trailing_zero_innings: int


class BattingPhaseEntry(BaseModel):
    phase: PhaseName
    matches: int
    innings: int
    runs: int
    balls_faced: int
    dismissals: int
    average: float | None
    strike_rate: float | None
    fours: int
    sixes: int
    dot_balls: int
    dot_ball_percentage: float | None
    boundary_percentage: float | None
    boundary_run_percentage: float | None
    sample_size: int


class BattingPhasesResponse(PhaseCohortInfo):
    player_id: str
    player_name: str
    phases: list[BattingPhaseEntry]


class BowlingPhaseEntry(BaseModel):
    phase: PhaseName
    matches: int
    innings: int
    legal_balls: int
    total_deliveries: int
    overs: str
    runs_conceded: int
    wickets: int
    average: float | None
    economy: float | None
    strike_rate: float | None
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


class BowlingPhasesResponse(PhaseCohortInfo):
    player_id: str
    player_name: str
    phases: list[BowlingPhaseEntry]


class BattingRollingWindow(BaseModel):
    sample_size: int
    runs: int
    mean_runs_per_innings: float
    average: float | None
    strike_rate: float | None


class BattingFormEntry(BaseModel):
    match_id: int
    match_date: datetime.date | None
    season: str | None
    opponent: str
    venue: str | None
    runs: int
    balls_faced: int
    fours: int
    sixes: int
    strike_rate: float | None
    not_out: bool
    dismissal_type: str | None
    cumulative_runs: int
    rolling_5: BattingRollingWindow | None
    rolling_10: BattingRollingWindow | None


class BowlingRollingWindow(BaseModel):
    sample_size: int
    wickets: int
    mean_wickets_per_innings: float
    economy: float | None
    average: float | None
    strike_rate: float | None


class BowlingFormEntry(BaseModel):
    match_id: int
    match_date: datetime.date | None
    season: str
    opponent: str
    venue: str | None
    wickets: int
    legal_balls: int
    overs: str
    runs_conceded: int
    economy: float | None
    average: float | None
    strike_rate: float | None
    dot_ball_percentage: float | None
    rolling_5: BowlingRollingWindow | None
    rolling_10: BowlingRollingWindow | None


class BattingConsistencyResponse(BaseModel):
    player_id: str
    player_name: str
    cohort: str
    sample_size: int
    mean_runs_per_innings: float | None
    median_runs: float | None
    stddev_runs_pop: float | None
    q1_runs: float | None
    q3_runs: float | None
    iqr_runs: float | None
    min_runs: int | None
    max_runs: int | None
    ducks: int
    duck_percentage: float | None
    thirty_plus: int
    thirty_plus_percentage: float | None
    fifty_plus: int
    fifty_plus_percentage: float | None
    hundred_plus: int
    hundred_plus_percentage: float | None
    not_outs: int
    average: float | None
    strike_rate: float | None


class BowlingConsistencyResponse(BaseModel):
    player_id: str
    player_name: str
    cohort: str
    sample_size: int
    mean_wickets_per_innings: float | None
    median_wickets: float | None
    stddev_wickets_pop: float | None
    q1_wickets: float | None
    q3_wickets: float | None
    iqr_wickets: float | None
    wicketless_innings: int
    wicketless_percentage: float | None
    one_plus_wickets: int
    one_plus_wickets_percentage: float | None
    two_plus_wickets: int
    two_plus_wickets_percentage: float | None
    four_wicket_hauls: int
    five_wicket_hauls: int
    aggregate_economy: float | None
    median_economy: float | None
    stddev_economy_pop: float | None
    economy_sample_size: int
