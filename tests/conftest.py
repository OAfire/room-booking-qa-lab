from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from room_booking.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as test_client:
        yield test_client


@pytest.fixture
def slot():
    start = datetime(2030, 3, 10, 10, tzinfo=timezone.utc)
    return {"start_at": start.isoformat(), "end_at": (start + timedelta(hours=1)).isoformat()}


@pytest.fixture
def booking(slot):
    return {"room_id": 1, "title": "Team sync", **slot}
