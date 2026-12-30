from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Integer, SmallInteger, Text

from app.db.database import Base


class Wicket(Base):
    __tablename__ = "wickets"
    __table_args__ = (
        CheckConstraint(
            "kind_of_wicket IN ("
            "'caught', 'bowled', 'lbw', 'run out', 'stumped', 'hit wicket', "
            "'retired hurt', 'retired out', 'obstructing the field', "
            "'caught and bowled', 'hit the ball twice', 'timed out', 'retired not out'"
            ")",
            name="wickets_kind_of_wicket_check",
        ),
        Index("idx_wickets_batter_out", "batter_out"),
        Index("idx_wickets_match_id", "match_id"),
    )

    wicket_id = Column(Integer, primary_key=True, autoincrement=True)

    match_id = Column(
        Integer,
        ForeignKey("matches.match_id"),
        nullable=False
    )

    innings_number = Column(SmallInteger, nullable=False)

    batting_team = Column(Text, nullable=False)

    over_number = Column(SmallInteger, nullable=False)

    ball_number = Column(SmallInteger, nullable=False)

    batter_out = Column(Text, nullable=False)

    bowler = Column(Text, nullable=False)

    fielder = Column(Text)

    kind_of_wicket = Column(Text, nullable=False)