from pydantic import BaseModel, ConfigDict


class VenueResponse(BaseModel):
    venue_id: int
    venue_name: str
    city: str | None = None

    model_config = ConfigDict(from_attributes=True)