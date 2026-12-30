from typing import Literal

from pydantic import BaseModel, ConfigDict


class TeamResponse(BaseModel):
    team_id: int
    team_name: str

    model_config = ConfigDict(from_attributes=True)


class TeamSearchResponse(BaseModel):
    team_name: str


class TeamComparisonResponse(BaseModel):
    matches: int
    team1_wins: int
    team2_wins: int


class TeamProfileResponse(BaseModel):
    team_name: str
    matches: int
    wins: int
    win_percentage: float | None
    no_results: int
    highest_score: int | None
    lowest_score: int | None


class TeamBatterStatResponse(BaseModel):
    player_id: str
    batter: str
    runs: int


class TeamBowlerStatResponse(BaseModel):
    player_id: str
    bowler: str
    wickets: int


class TeamRecentFormEntry(BaseModel):
    season: str | None
    opponent: str
    result: Literal["W", "NR", "L"]


class TeamRecordsResponse(BaseModel):
    highest_successful_chase: int | None