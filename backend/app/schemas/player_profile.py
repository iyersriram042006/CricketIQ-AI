from pydantic import BaseModel


class PlayerStatsProfileResponse(BaseModel):
    player_id: str
    player_name: str
    runs: int | None
    balls_faced: int | None
    fours: int | None
    sixes: int | None
    strike_rate: float | None


class PlayerCareerResponse(BaseModel):
    player_id: str
    player_name: str | None
    matches: int | None
    innings: int | None
    not_outs: int | None
    runs: int | None
    balls_faced: int | None
    highest_score: int | None
    average: float | None
    strike_rate: float | None
    hundreds: int | None
    fifties: int | None
    thirties: int | None
    ducks: int | None
    fours: int | None
    sixes: int | None
    dot_balls: int | None
    singles: int | None
    doubles: int | None
    triples: int | None
    boundary_percentage: float | None
    balls_per_boundary: float | None


class RecentInningResponse(BaseModel):
    season: str | None
    opponent: str | None
    runs: int | None
    balls_faced: int | None
    strike_rate: float | None
    out: bool | None


class CareerProgressionEntry(BaseModel):
    match_id: int
    season: str | None
    runs: int | None


class PlayerOpponentStatResponse(BaseModel):
    opponent: str | None
    innings: int
    runs: int | None
    average: float | None
    strike_rate: float | None


class PlayerSeasonStatResponse(BaseModel):
    season: str | None
    innings: int
    runs: int | None
    highest_score: int | None
    average: float | None
    strike_rate: float | None
    hundreds: int
    fifties: int


class PlayerVenueStatResponse(BaseModel):
    venue: str | None
    innings: int
    runs: int | None
    highest_score: int | None
    average: float | None
    strike_rate: float | None


class VsBowlerResponse(BaseModel):
    bowler_id: str
    bowler: str
    balls: int
    runs: int
    fours: int
    sixes: int
    dismissals: int
    average: float | None
    strike_rate: float | None
