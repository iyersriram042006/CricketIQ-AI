from sqlalchemy import (
    BigInteger,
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


class Delivery(Base):
    __tablename__ = "deliveries"
    __table_args__ = (
        CheckConstraint(
            "wides >= 0 AND noballs >= 0 AND byes >= 0 AND legbyes >= 0 AND penalty >= 0",
            name="deliveries_extras_nonneg_check",
        ),
        CheckConstraint(
            "extras_runs = wides + noballs + byes + legbyes + penalty",
            name="deliveries_extras_sum_check",
        ),
        CheckConstraint(
            "total_runs = batter_runs + extras_runs",
            name="deliveries_total_runs_sum_check",
        ),
        CheckConstraint("delivery_seq IS NOT NULL AND delivery_seq > 0", name="deliveries_delivery_seq_required"),
        Index("idx_deliveries_batter", "batter"),
        Index("idx_deliveries_bowler", "bowler"),
        Index("idx_deliveries_match_id", "match_id"),
        Index(
            "uq_deliveries_position",
            "match_id",
            "innings_number",
            "delivery_seq",
            unique=True,
        ),
    )

    delivery_id = Column(BigInteger, primary_key=True, autoincrement=True)

    match_id = Column(
        Integer,
        ForeignKey("matches.match_id"),
        nullable=False
    )

    innings_number = Column(SmallInteger, nullable=False)

    batting_team = Column(Text, nullable=False)

    over_number = Column(SmallInteger, nullable=False)

    ball_number = Column(SmallInteger, nullable=False)

    batter = Column(Text, nullable=False)

    non_striker = Column(Text, nullable=False)

    bowler = Column(Text, nullable=False)

    batter_runs = Column(SmallInteger, nullable=False, default=0, server_default=text("0"))

    extras_runs = Column(SmallInteger, nullable=False, default=0, server_default=text("0"))

    total_runs = Column(SmallInteger, nullable=False, default=0, server_default=text("0"))

    wides = Column(SmallInteger, nullable=False, default=0, server_default=text("0"))

    noballs = Column(SmallInteger, nullable=False)

    byes = Column(SmallInteger, nullable=False)

    legbyes = Column(SmallInteger, nullable=False)

    penalty = Column(SmallInteger, nullable=False)

    non_boundary = Column(Boolean, nullable=False, default=False, server_default=text("false"))

    delivery_seq = Column(Integer, nullable=False)
