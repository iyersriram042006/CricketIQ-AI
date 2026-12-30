from pydantic import BaseModel, ConfigDict


class ExtrasBreakdownResponse(BaseModel):
    extra_id: int
    match_id: int
    innings_number: int
    over_number: int
    ball_number: int
    extra_type: str
    extra_runs: int

    model_config = ConfigDict(from_attributes=True)