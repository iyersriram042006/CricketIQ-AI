from pydantic import BaseModel, ConfigDict


class PowerplayResponse(BaseModel):
    powerplay_id: int
    match_id: int
    innings_number: int
    from_over: float
    to_over: float
    powerplay_type: str

    model_config = ConfigDict(from_attributes=True)