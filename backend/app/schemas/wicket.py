from pydantic import BaseModel, ConfigDict


class WicketResponse(BaseModel):
    wicket_id: int
    match_id: int
    innings_number: int
    batting_team: str
    over_number: int
    ball_number: int
    batter_out: str
    bowler: str
    fielder: str | None = None
    kind_of_wicket: str

    model_config = ConfigDict(from_attributes=True)