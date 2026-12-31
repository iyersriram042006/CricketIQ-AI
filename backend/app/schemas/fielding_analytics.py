import datetime
from typing import Literal

from pydantic import BaseModel

FieldingAttribution = Literal["primary", "substitute"]
FieldingDismissalCategory = Literal[
    "caught",
    "caught and bowled",
    "stumped",
    "run out (solo)",
    "run out (assisted)",
]


class _FieldingSplitMetrics(BaseModel):
    catches_primary: int
    catches_substitute: int
    catches_cnb: int
    catches_total: int
    stumpings_primary: int
    stumpings_substitute: int
    stumpings_total: int
    run_outs_solo_primary: int
    run_outs_solo_substitute: int
    run_outs_assisted_primary: int
    run_outs_assisted_substitute: int
    run_outs_total_primary: int
    run_outs_total_substitute: int
    run_outs_total: int
    involvements_primary: int
    involvements_substitute: int
    involvements_total: int


class FieldingOverviewResponse(_FieldingSplitMetrics):
    player_id: str
    player_name: str
    matches: int
    matches_with_involvements: int


class FieldingSeasonStatResponse(_FieldingSplitMetrics):
    season: str


class FieldingOpponentStatResponse(_FieldingSplitMetrics):
    opponent: str


class FieldingVenueStatResponse(_FieldingSplitMetrics):
    venue: str | None


class FieldingDismissalTypeEntry(BaseModel):
    category: FieldingDismissalCategory
    count: int
    primary_count: int
    substitute_count: int
    percentage_of_involvements: float | None


class FieldingDismissalTypesResponse(BaseModel):
    player_id: str
    player_name: str
    involvements_total: int
    breakdown: list[FieldingDismissalTypeEntry]


class FieldingMatchEntry(_FieldingSplitMetrics):
    match_id: int
    match_date: datetime.date | None
    season: str
    fielding_team: str
    opponent: str
    venue: str | None
    innings_number: int
    is_shortened_innings: bool
