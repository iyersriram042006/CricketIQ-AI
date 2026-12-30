from sqlalchemy import CheckConstraint, Column, Date, Index, Integer, Text, desc

from app.db.database import Base


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        CheckConstraint(
            "toss_decision IN ('bat', 'field')",
            name="matches_toss_decision_check",
        ),
        Index("idx_matches_date_match_id_desc", desc("match_date"), desc("match_id")),
        Index("idx_matches_season", "season"),
    )

    match_id = Column(Integer, primary_key=True, autoincrement=False)

    team_1 = Column(Text, nullable=False)
    team_2 = Column(Text, nullable=False)

    venue = Column(Text)
    city = Column(Text)

    season = Column(Text)

    toss_winner = Column(Text)
    toss_decision = Column(Text)

    match_winner = Column(Text)

    match_date = Column(Date, nullable=True)