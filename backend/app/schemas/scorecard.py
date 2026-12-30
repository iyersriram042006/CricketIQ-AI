from datetime import date

from pydantic import BaseModel


class ScorecardMatch(BaseModel):
    match_id: int
    team_1: str
    team_2: str
    venue: str | None = None
    city: str | None = None
    season: str | None = None
    toss_winner: str | None = None
    toss_decision: str | None = None
    match_winner: str | None = None
    match_date: date | None = None


class ScorecardInnings(BaseModel):
    batting_team: str
    innings_number: int
    runs: int
    overs: str
    wickets: int
    super_over: bool


class ScorecardBattingEntry(BaseModel):
    innings_number: int
    player_id: str | None
    batter: str
    runs: int
    balls: int


class ScorecardWicket(BaseModel):
    innings_number: int
    batter_out_id: str | None
    batter_out: str
    bowler_id: str | None
    bowler: str
    kind_of_wicket: str


class ScorecardResponse(BaseModel):
    match: ScorecardMatch
    innings: list[ScorecardInnings]
    batting: list[ScorecardBattingEntry]
    wickets: list[ScorecardWicket]
