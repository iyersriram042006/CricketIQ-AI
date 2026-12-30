from sqlalchemy import Column, Integer, Text, UniqueConstraint

from app.db.database import Base


class Venue(Base):
    __tablename__ = "venues"
    __table_args__ = (
        UniqueConstraint("venue_name", name="venues_venue_name_key"),
    )

    venue_id = Column(Integer, primary_key=True, autoincrement=False)
    venue_name = Column(Text, nullable=False)
    city = Column(Text, nullable=True)