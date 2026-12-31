from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    text,
)

from app.db.database import Base


class MatchInnings(Base):
    __tablename__ = "match_innings"
    __table_args__ = (
        CheckConstraint("innings_number >= 1", name="match_innings_innings_number_check"),
        CheckConstraint(
            "completed_legal_balls >= 0",
            name="match_innings_completed_legal_balls_check",
        ),
        CheckConstraint(
            "wickets_fallen >= 0 AND wickets_fallen <= 10",
            name="match_innings_wickets_fallen_check",
        ),
        CheckConstraint(
            "(target_runs IS NULL AND target_overs_raw IS NULL AND target_legal_balls IS NULL) "
            "OR (target_runs IS NOT NULL AND target_runs >= 0 "
            "AND target_overs_raw IS NOT NULL AND btrim(target_overs_raw) <> '' "
            "AND target_legal_balls IS NOT NULL AND target_legal_balls > 0)",
            name="match_innings_target_consistency_check",
        ),
        CheckConstraint(
            "pp_type IS NULL OR pp_type IN ('mandatory')",
            name="match_innings_pp_type_check",
        ),
        CheckConstraint(
            "pp_to_resolution IS NULL OR pp_to_resolution IN ('exact_token', 'expanded_trailing_zero')",
            name="match_innings_pp_to_resolution_check",
        ),
        CheckConstraint(
            "(pp_type IS NULL AND pp_from_raw_token IS NULL AND pp_to_raw_token IS NULL "
            "AND pp_from_over_num IS NULL AND pp_from_ball_seq IS NULL "
            "AND pp_to_over_num IS NULL AND pp_to_ball_seq IS NULL "
            "AND pp_to_resolution IS NULL) "
            "OR (pp_type IS NOT NULL AND pp_from_raw_token IS NOT NULL AND btrim(pp_from_raw_token) <> '' "
            "AND pp_to_raw_token IS NOT NULL AND btrim(pp_to_raw_token) <> '' "
            "AND pp_from_over_num IS NOT NULL AND pp_from_over_num >= 0 "
            "AND pp_from_ball_seq IS NOT NULL AND pp_from_ball_seq >= 1 "
            "AND pp_to_over_num IS NOT NULL AND pp_to_over_num >= 0 "
            "AND pp_to_ball_seq IS NOT NULL AND pp_to_ball_seq >= 1 "
            "AND pp_to_resolution IS NOT NULL "
            "AND (pp_to_over_num > pp_from_over_num "
            "OR (pp_to_over_num = pp_from_over_num AND pp_to_ball_seq >= pp_from_ball_seq)))",
            name="match_innings_pp_fields_check",
        ),
        CheckConstraint(
            "(is_super_over AND phase_eligibility IS NULL) "
            "OR (NOT is_super_over AND phase_eligibility IS NOT NULL "
            "AND phase_eligibility IN ('full_20', 'shortened', 'abandoned_no_result'))",
            name="match_innings_phase_eligibility_check",
        ),
        Index(
            "idx_match_innings_phase_eligibility",
            "phase_eligibility",
            postgresql_where=text("NOT is_super_over"),
        ),
    )

    match_id = Column(
        Integer,
        ForeignKey("matches.match_id"),
        primary_key=True,
        autoincrement=False,
    )
    innings_number = Column(SmallInteger, primary_key=True, autoincrement=False)
    batting_team = Column(Text, nullable=False)
    is_super_over = Column(Boolean, nullable=False)
    target_runs = Column(Integer, nullable=True)
    target_overs_raw = Column(Text, nullable=True)
    target_legal_balls = Column(Integer, nullable=True)
    completed_legal_balls = Column(Integer, nullable=False)
    wickets_fallen = Column(SmallInteger, nullable=False)
    is_all_out = Column(Boolean, nullable=False)
    has_miscounted_overs = Column(Boolean, nullable=False)
    miscounted_over_numbers = Column(ARRAY(SmallInteger), nullable=False)
    pp_type = Column(Text, nullable=True)
    pp_from_raw_token = Column(Text, nullable=True)
    pp_to_raw_token = Column(Text, nullable=True)
    pp_from_over_num = Column(SmallInteger, nullable=True)
    pp_from_ball_seq = Column(SmallInteger, nullable=True)
    pp_to_over_num = Column(SmallInteger, nullable=True)
    pp_to_ball_seq = Column(SmallInteger, nullable=True)
    pp_to_resolution = Column(Text, nullable=True)
    phase_eligibility = Column(Text, nullable=True)
