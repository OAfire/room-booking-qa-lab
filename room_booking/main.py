"""HTTP API and accessible single-page interface for a room booking demo."""

import os
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from room_booking.db import connect, initialize, transaction

STATIC_DIR = Path(__file__).parent / "static"


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timezone offset is required")
    return value.astimezone(timezone.utc)


def timestamp(value: datetime) -> str:
    return as_utc(value).isoformat(timespec="microseconds").replace("+00:00", "Z")


def validate_interval(start_at: datetime, end_at: datetime) -> tuple[str, str]:
    try:
        start, end = timestamp(start_at), timestamp(end_at)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if start >= end:
        raise HTTPException(status_code=422, detail="End must be after start")
    return start, end


class BookingIn(BaseModel):
    room_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=100)
    start_at: datetime
    end_at: datetime

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        result = value.strip()
        if not result:
            raise ValueError("Title cannot be blank")
        return result


class BookingOut(BookingIn):
    id: int


def create_app(db_path: str | Path | None = None) -> FastAPI:
    database = Path(db_path or os.environ.get("ROOM_BOOKING_DB", "room-booking.db"))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        initialize(database)
        yield

    app = FastAPI(title="Room Booking QA Lab", version="0.1.0", lifespan=lifespan)

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/rooms")
    def list_rooms(
        min_capacity: int = Query(default=1, ge=1),
        start_at: datetime | None = None,
        end_at: datetime | None = None,
    ):
        if (start_at is None) != (end_at is None):
            raise HTTPException(status_code=422, detail="Both start_at and end_at are required")
        interval = validate_interval(start_at, end_at) if start_at and end_at else None
        with closing(connect(database)) as connection:
            if interval:
                rows = connection.execute(
                    """SELECT r.* FROM rooms r WHERE r.capacity >= ? AND NOT EXISTS (
                        SELECT 1 FROM bookings b WHERE b.room_id = r.id
                        AND b.start_at < ? AND b.end_at > ?
                    ) ORDER BY r.id""",
                    (min_capacity, interval[1], interval[0]),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM rooms WHERE capacity >= ? ORDER BY id", (min_capacity,)
                ).fetchall()
        return [dict(row) for row in rows]

    @app.get("/api/bookings")
    def list_bookings(room_id: int | None = Query(default=None, gt=0)):
        with closing(connect(database)) as connection:
            if room_id is None:
                rows = connection.execute("SELECT * FROM bookings ORDER BY start_at, id").fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM bookings WHERE room_id = ? ORDER BY start_at, id", (room_id,)
                ).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/bookings", response_model=BookingOut, status_code=201)
    def create_booking(payload: BookingIn):
        start, end = validate_interval(payload.start_at, payload.end_at)
        with transaction(database) as connection:
            if (
                connection.execute(
                    "SELECT 1 FROM rooms WHERE id = ?", (payload.room_id,)
                ).fetchone()
                is None
            ):
                raise HTTPException(status_code=404, detail="Room not found")
            conflict = connection.execute(
                """SELECT 1 FROM bookings WHERE room_id = ?
                AND start_at < ? AND end_at > ? LIMIT 1""",
                (payload.room_id, end, start),
            ).fetchone()
            if conflict:
                raise HTTPException(status_code=409, detail="Room is already booked for this time")
            try:
                cursor = connection.execute(
                    "INSERT INTO bookings (room_id, title, start_at, end_at) VALUES (?, ?, ?, ?)",
                    (payload.room_id, payload.title, start, end),
                )
            except sqlite3.IntegrityError as exc:
                raise HTTPException(status_code=422, detail="Invalid booking") from exc
            booking_id = cursor.lastrowid
        return {
            "id": booking_id,
            "room_id": payload.room_id,
            "title": payload.title,
            "start_at": start,
            "end_at": end,
        }

    @app.delete("/api/bookings/{booking_id}", status_code=204)
    def cancel_booking(booking_id: int):
        with transaction(database) as connection:
            cursor = connection.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Booking not found")

    return app


app = create_app()
