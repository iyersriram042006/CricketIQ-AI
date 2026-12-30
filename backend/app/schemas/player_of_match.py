from pydantic import BaseModel, ConfigDict


class PlayerOfMatchResponse(BaseModel):
    match_id: int
    player_id: str
    player_name: str

    model_config = ConfigDict(from_attributes=True)