from sqlalchemy import CheckConstraint, Column, ForeignKey, ForeignKeyConstraint, Index, Integer, SmallInteger, Text, UniqueConstraint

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
        CheckConstraint(
            "delivery_seq IS NOT NULL AND wicket_event_seq IS NOT NULL "
            "AND delivery_seq > 0 AND wicket_event_seq > 0",
            name="wickets_event_identity_check",
        ),
        UniqueConstraint("match_id", "innings_number", "delivery_seq", "wicket_event_seq", name="wickets_event_identity_key"),
        ForeignKeyConstraint(
            ["match_id", "innings_number", "delivery_seq"],
            ["deliveries.match_id", "deliveries.innings_number", "deliveries.delivery_seq"],
            name="wickets_delivery_position_fkey",
        ),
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

    delivery_seq = Column(Integer, nullable=False)

    wicket_event_seq = Column(SmallInteger, nullable=False)
