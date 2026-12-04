import sqlite3

import pytest

from room_booking.db import connect, initialize


def test_initialization_is_idempotent(tmp_path):
    path = tmp_path / "app.db"
    initialize(path)
    initialize(path)
    with connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 3


def test_foreign_key_is_enforced(tmp_path):
    path = tmp_path / "app.db"
    initialize(path)
    with connect(path) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO bookings (room_id,title,start_at,end_at) VALUES (999,'X','a','b')"
            )


def test_database_rejects_reversed_interval(tmp_path):
    path = tmp_path / "app.db"
    initialize(path)
    with connect(path) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO bookings (room_id,title,start_at,end_at) VALUES (1,'X','b','a')"
            )
