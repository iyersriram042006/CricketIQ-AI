from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Integer, SmallInteger, Text

from app.db.database import Base


class ExtrasBreakdown(Base):
    __tablename__ = "extras_breakdown"
    __table_args__ = (
        CheckConstraint(
            "extra_type IN ('wides', 'noballs', 'byes', 'legbyes', 'penalty')",
            name="extras_breakdown_type_check",
        ),
        Index("idx_extras_breakdown_match_id", "match_id"),
    )

    extra_id = Column(Integer, primary_key=True, autoincrement=True)

    match_id = Column(
        Integer,
        ForeignKey("matches.match_id"),
        nullable=False
    )

    innings_number = Column(SmallInteger, nullable=False)

    over_number = Column(SmallInteger, nullable=False)

    ball_number = Column(SmallInteger, nullable=False)

    extra_type = Column(Text, nullable=False)

    extra_runs = Column(SmallInteger, nullable=False)