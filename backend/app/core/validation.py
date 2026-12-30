from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session


def ensure_match_exists(db: Session, match_id: int) -> None:
    match_exists = db.execute(
        text("SELECT 1 FROM matches WHERE match_id = :match_id"),
        {"match_id": match_id},
    ).first()
    if match_exists is None:
        raise HTTPException(status_code=404, detail="Match not found")
