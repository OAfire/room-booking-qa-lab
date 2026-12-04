from datetime import datetime, timedelta, timezone

import pytest


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_swagger_is_available(client):
    assert client.get("/docs").status_code == 200
    assert "/api/bookings" in client.get("/openapi.json").json()["paths"]


def test_rooms_are_seeded(client):
    rooms = client.get("/api/rooms").json()
    assert [room["name"] for room in rooms] == ["Aurora", "Atlas", "Orion"]


def test_filter_by_capacity(client):
    assert [r["name"] for r in client.get("/api/rooms?min_capacity=8").json()] == ["Atlas", "Orion"]


def test_create_and_list_booking(client, booking):
    response = client.post("/api/bookings", json=booking)
    assert response.status_code == 201
    assert response.json()["id"] > 0
    assert response.json()["title"] == "Team sync"
    assert len(client.get("/api/bookings").json()) == 1


def test_filter_bookings_by_room(client, booking):
    client.post("/api/bookings", json=booking)
    assert len(client.get("/api/bookings?room_id=1").json()) == 1
    assert client.get("/api/bookings?room_id=2").json() == []


def test_cancel_booking(client, booking):
    booking_id = client.post("/api/bookings", json=booking).json()["id"]
    assert client.delete(f"/api/bookings/{booking_id}").status_code == 204
    assert client.get("/api/bookings").json() == []


def test_cancel_unknown_booking(client):
    assert client.delete("/api/bookings/999").status_code == 404


def test_room_not_found(client, booking):
    assert client.post("/api/bookings", json={**booking, "room_id": 999}).status_code == 404


def test_conflicting_booking_is_rejected(client, booking):
    assert client.post("/api/bookings", json=booking).status_code == 201
    assert client.post("/api/bookings", json=booking).status_code == 409


def test_overlap_rules_allow_adjacent_slots(client, booking, slot):
    client.post("/api/bookings", json=booking)
    adjacent = {**booking, "start_at": slot["end_at"], "end_at": "2030-03-10T12:00:00+00:00"}
    assert client.post("/api/bookings", json=adjacent).status_code == 201


def test_other_room_can_be_booked_at_same_time(client, booking):
    client.post("/api/bookings", json=booking)
    assert client.post("/api/bookings", json={**booking, "room_id": 2}).status_code == 201


def test_availability_excludes_booked_room(client, booking, slot):
    client.post("/api/bookings", json=booking)
    rooms = client.get("/api/rooms", params=slot).json()
    assert [room["id"] for room in rooms] == [2, 3]


def test_availability_returns_room_after_cancel(client, booking, slot):
    booking_id = client.post("/api/bookings", json=booking).json()["id"]
    client.delete(f"/api/bookings/{booking_id}")
    assert len(client.get("/api/rooms", params=slot).json()) == 3


@pytest.mark.parametrize(
    "change",
    [
        {"title": ""},
        {"title": "   "},
        {"room_id": 0},
        {"start_at": "not-a-date"},
        {"end_at": "2030-03-10T10:00:00+00:00"},
        {"end_at": "2030-03-10T09:00:00+00:00"},
        {"start_at": "2030-03-10T10:00:00", "end_at": "2030-03-10T11:00:00"},
    ],
)
def test_invalid_booking_returns_422(client, booking, change):
    assert client.post("/api/bookings", json={**booking, **change}).status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"start_at": "2030-03-10T10:00:00Z"},
        {"end_at": "2030-03-10T11:00:00Z"},
        {"start_at": "2030-03-10T11:00:00Z", "end_at": "2030-03-10T10:00:00Z"},
        {"min_capacity": 0},
    ],
)
def test_invalid_search_returns_422(client, params):
    assert client.get("/api/rooms", params=params).status_code == 422


def test_timezone_offsets_are_normalized(client, booking):
    shifted = {
        **booking,
        "start_at": "2030-03-10T13:00:00+03:00",
        "end_at": "2030-03-10T14:00:00+03:00",
    }
    assert client.post("/api/bookings", json=shifted).status_code == 201
    assert client.post("/api/bookings", json=booking).status_code == 409


def test_partial_overlap_is_rejected(client, booking):
    client.post("/api/bookings", json=booking)
    later = {**booking, "start_at": "2030-03-10T10:30:00Z", "end_at": "2030-03-10T11:30:00Z"}
    assert client.post("/api/bookings", json=later).status_code == 409


def test_no_stale_availability(client, booking):
    start = datetime(2030, 3, 10, 9, tzinfo=timezone.utc)
    params = {"start_at": start.isoformat(), "end_at": (start + timedelta(hours=3)).isoformat()}
    client.post("/api/bookings", json=booking)
    assert 1 not in [room["id"] for room in client.get("/api/rooms", params=params).json()]


def test_subsecond_adjacent_slots_do_not_conflict(client, booking):
    first = {
        **booking,
        "start_at": "2030-03-10T10:00:00.100Z",
        "end_at": "2030-03-10T10:00:00.200Z",
    }
    second = {
        **booking,
        "start_at": "2030-03-10T10:00:00.200Z",
        "end_at": "2030-03-10T10:00:00.300Z",
    }
    assert client.post("/api/bookings", json=first).status_code == 201
    assert client.post("/api/bookings", json=second).status_code == 201
