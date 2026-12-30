
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.delivery import Delivery
from app.schemas.delivery import DeliveryResponse

router = APIRouter()


@router.get("/deliveries", response_model=list[DeliveryResponse])
def get_deliveries(
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return (
        db.query(Delivery)
        .order_by(Delivery.delivery_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/deliveries/{delivery_id}", response_model=DeliveryResponse)
def get_delivery(
    delivery_id: int = Path(..., ge=1, le=9223372036854775807),
    db: Session = Depends(get_db),
):
    delivery = (
        db.query(Delivery)
        .filter(Delivery.delivery_id == delivery_id)
        .first()
    )

    if delivery is None:
        raise HTTPException(
            status_code=404,
            detail="Delivery not found",
        )

    return delivery
