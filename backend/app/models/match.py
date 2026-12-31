from sqlalchemy import CheckConstraint, Column, Date, Index, Integer, SmallInteger, Text, desc

from app.db.database import Base


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        CheckConstraint(
            "toss_decision IN ('bat', 'field')",
            name="matches_toss_decision_check",
        ),
        CheckConstraint(
            "outcome_type IS NULL OR outcome_type IN ('winner', 'tie_eliminator', 'no_result')",
            name="matches_outcome_type_check",
        ),
        CheckConstraint(
            "result_method IS NULL OR result_method IN ('D/L')",
            name="matches_result_method_check",
        ),
        CheckConstraint(
            "scheduled_overs IS NULL OR scheduled_overs > 0",
            name="matches_scheduled_overs_check",
        ),
        CheckConstraint(
            "(outcome_type = 'tie_eliminator' AND eliminator_team IS NOT NULL) "
            "OR (outcome_type IS DISTINCT FROM 'tie_eliminator' AND eliminator_team IS NULL)",
            name="matches_eliminator_consistency_check",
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

    scheduled_overs = Column(SmallInteger, nullable=False)
    outcome_type = Column(Text, nullable=False)
    result_method = Column(Text, nullable=True)
    eliminator_team = Column(Text, nullable=True)
