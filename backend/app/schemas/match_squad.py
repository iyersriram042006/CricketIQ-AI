from pydantic import BaseModel, ConfigDict


class MatchSquadResponse(BaseModel):
    match_id: int
    player_id: str
    team_name: str
    player_name: str

    model_config = ConfigDict(from_attributes=True)