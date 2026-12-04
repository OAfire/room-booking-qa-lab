"""Browser checks. Run with `pytest -m ui` after `playwright install chromium`."""

import os
import socket
import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.ui


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {**os.environ, "ROOM_BOOKING_DB": str(tmp_path_factory.mktemp("ui") / "ui.db")}
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "room_booking.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    url = f"http://127.0.0.1:{port}"
    import httpx

    try:
        for _ in range(100):
            try:
                if httpx.get(f"{url}/health", timeout=0.2).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if process.poll() is not None:
                raise RuntimeError("App server stopped before it became ready")
            time.sleep(0.1)
        else:
            raise RuntimeError("App server did not become ready")
        yield url
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stderr.close()


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        yield browser
        browser.close()


def test_page_has_accessible_structure(browser, server):
    page = browser.new_page()
    page.goto(server)
    assert page.get_by_role("heading", name="Room Booking QA Lab").count() == 1
    assert page.get_by_label("Start").count() == 1
    assert page.get_by_label("End").count() == 1
    assert page.get_by_role("link", name="API documentation").get_attribute("href") == "/docs"
    page.close()


def test_search_book_cancel_journey(browser, server):
    page = browser.new_page()
    page.goto(server)
    page.get_by_label("Start").fill("2030-03-10T10:00")
    page.get_by_label("End").fill("2030-03-10T11:00")
    page.get_by_role("button", name="Search availability").click()
    page.get_by_role("status").get_by_text("3 room(s) available.").wait_for()
    page.get_by_label("Booking title for Aurora").fill("Planning")
    page.get_by_role("button", name="Book Aurora").click()
    page.get_by_role("status").get_by_text("Aurora booked.").wait_for()
    page.get_by_text("Planning · Room 1").wait_for()
    page.get_by_role("button", name="Cancel booking Planning").click()
    page.get_by_role("status").get_by_text("Booking cancelled.").wait_for()
    assert page.get_by_text("No bookings yet.").is_visible()
    page.close()


def test_invalid_interval_shows_error(browser, server):
    page = browser.new_page()
    page.goto(server)
    page.get_by_label("Start").fill("2030-03-10T11:00")
    page.get_by_label("End").fill("2030-03-10T10:00")
    page.get_by_role("button", name="Search availability").click()
    assert page.get_by_role("status").inner_text() == "End must be after start."
    page.close()
