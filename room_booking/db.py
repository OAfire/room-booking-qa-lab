"""Small SQLite store. Each request gets a connection; writes use an immediate transaction."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

ROOMS = (
    (1, "Aurora", 4, "Screen, whiteboard"),
    (2, "Atlas", 8, "Screen, video conferencing"),
    (3, "Orion", 12, "Projector, whiteboard"),
)


def connect(path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(str(path), timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


def initialize(path: str | Path) -> None:
    with closing(connect(path)) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS rooms (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                capacity INTEGER NOT NULL CHECK (capacity > 0),
                equipment TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL REFERENCES rooms(id),
                title TEXT NOT NULL,
                start_at TEXT NOT NULL,
                end_at TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                CHECK (start_at < end_at)
            );
            CREATE INDEX IF NOT EXISTS idx_bookings_room_time
                ON bookings(room_id, start_at, end_at);
            """
        )
        connection.executemany(
            "INSERT OR IGNORE INTO rooms (id, name, capacity, equipment) VALUES (?, ?, ?, ?)",
            ROOMS,
        )


@contextmanager
def transaction(path: str | Path):
    connection = connect(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
