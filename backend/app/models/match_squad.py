from sqlalchemy import Column, ForeignKey, Index, Integer, Text

from app.db.database import Base


class MatchSquad(Base):
    __tablename__ = "match_squads"
    __table_args__ = (
        Index("idx_match_squads_player_id", "player_id"),
        Index("uq_match_squads_match_name", "match_id", "player_name", unique=True),
    )

    match_id = Column(
        Integer,
        ForeignKey("matches.match_id"),
        primary_key=True,
        autoincrement=False,
    )

    player_id = Column(
        Text,
        ForeignKey("players.player_id"),
        primary_key=True
    )

    team_name = Column(Text, nullable=False)

    player_name = Column(Text, nullable=False)