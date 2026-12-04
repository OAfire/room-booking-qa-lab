"""Run against a disposable server: locust -f locustfile.py --host http://127.0.0.1:8000."""

from locust import HttpUser, between, task


class BookingReader(HttpUser):
    wait_time = between(1, 3)

    @task(3)
    def list_rooms(self):
        with self.client.get("/api/rooms", catch_response=True) as response:
            if response.status_code != 200 or len(response.json()) != 3:
                response.failure("Room list unavailable")

    @task(1)
    def search_availability(self):
        self.client.get(
            "/api/rooms",
            params={"start_at": "2030-03-10T10:00:00Z", "end_at": "2030-03-10T11:00:00Z"},
        )
