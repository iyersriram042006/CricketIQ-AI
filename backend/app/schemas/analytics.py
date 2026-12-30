from pydantic import BaseModel


class TopBatterResponse(BaseModel):
    player_id: str
    batter: str
    runs: int | None
    balls_faced: int | None
    fours: int | None
    sixes: int | None
    strike_rate: float | None


class TopBowlerResponse(BaseModel):
    player_id: str
    bowler: str
    wickets: int
    matches: int


class DashboardResponse(BaseModel):
    matches: int
    players: int
    teams: int
    venues: int
    deliveries: int
    wickets: int


class TopTeamResponse(BaseModel):
    team: str
    wins: int


class OrangeCapResponse(BaseModel):
    player_id: str
    batter: str
    runs: int | None


class PurpleCapResponse(BaseModel):
    player_id: str
    bowler: str
    wickets: int


class TopVenueResponse(BaseModel):
    venue: str | None
    matches: int
