"""HTTP-слой: только приём запроса и вызов services. Логики здесь нет."""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import AwareDatetime

from app.modules.booking import services
from app.modules.booking.auth import CurrentUser, get_current_user
from app.modules.booking.schemas import BookingCreate, BookingUpdate

router = APIRouter()


@router.post("/bookings", status_code=201, tags=["bookings"])
def create_booking(
    data: BookingCreate,
    response: Response,
    user: CurrentUser = Depends(get_current_user),
    idempotency_key: Optional[str] = Header(None),
):
    booking, replayed = services.create_booking(user.id, data, idempotency_key)
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return booking


@router.get("/bookings/me", tags=["bookings"])
def my_bookings(
    status: Optional[str] = Query(None, pattern="^(CONFIRMED|CANCELLED)$"),
    room_id: Optional[int] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: CurrentUser = Depends(get_current_user),
):
    return services.list_my_bookings(user.id, status, room_id, limit, offset)


@router.get("/bookings/{booking_id}", tags=["bookings"])
def get_booking(booking_id: int, user: CurrentUser = Depends(get_current_user)):
    return services.get_booking(booking_id, user)


@router.patch("/bookings/{booking_id}", tags=["bookings"])
def update_booking(
    booking_id: int, data: BookingUpdate, user: CurrentUser = Depends(get_current_user)
):
    return services.update_booking(booking_id, user, data)


@router.post("/bookings/{booking_id}/cancel", tags=["bookings"])
def cancel_booking(booking_id: int, user: CurrentUser = Depends(get_current_user)):
    return services.cancel_booking(booking_id, user)


@router.get("/rooms/{room_id}/availability", tags=["availability"])
def availability(
    room_id: int,
    start: AwareDatetime,
    end: AwareDatetime,
    user: CurrentUser = Depends(get_current_user),
):
    if end <= start:
        raise HTTPException(422, "end must be after start")
    return services.check_availability(room_id, start, end)
