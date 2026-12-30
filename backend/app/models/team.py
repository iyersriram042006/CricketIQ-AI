from sqlalchemy import Column, Integer, Text, UniqueConstraint

from app.db.database import Base


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("team_name", name="teams_team_name_key"),
    )

    team_id = Column(Integer, primary_key=True, autoincrement=False)
    team_name = Column(Text, nullable=False)