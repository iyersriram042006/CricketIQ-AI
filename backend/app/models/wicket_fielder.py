from sqlalchemy import Boolean, CheckConstraint, Column, ForeignKey, Index, Integer, SmallInteger, Text, UniqueConstraint

from app.db.database import Base


class WicketFielder(Base):
    __tablename__ = "wicket_fielders"
    __table_args__ = (
        UniqueConstraint("wicket_id", "fielder_id", name="uq_wicket_fielders_wicket_player"),
        CheckConstraint("fielder_seq >= 1", name="wicket_fielders_fielder_seq_check"),
        Index("idx_wicket_fielders_fielder_id", "fielder_id"),
    )

    wicket_id = Column(
        Integer,
        ForeignKey("wickets.wicket_id"),
        primary_key=True,
        autoincrement=False,
    )
    fielder_seq = Column(SmallInteger, primary_key=True, autoincrement=False)
    fielder_id = Column(Text, ForeignKey("players.player_id"), nullable=False)
    fielder_name = Column(Text, nullable=False)
    is_substitute = Column(Boolean, nullable=False)
