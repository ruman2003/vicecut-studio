"""Deep Flask Web Dashboard and REST API Test Suite."""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from web.app import app, pipeline_lock, pipeline_state


@pytest.fixture
def client():
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    with app.test_client() as client:
        yield client


def test_index_route(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"ViceCut Studio" in res.data
    assert b"YouTube Video URL" in res.data
    assert b"Reels to Generate" in res.data


def test_renders_route(client):
    res = client.get("/renders")
    assert res.status_code == 200
    assert b"Render Library" in res.data


def test_api_status_endpoint(client):
    res = client.get("/api/status")
    assert res.status_code == 200
    data = res.get_json()
    assert "pipeline" in data
    assert "renders_count" in data
    assert "queue_count" in data
    assert "status" in data["pipeline"]


@patch("threading.Thread.start")
def test_trigger_movies_route(mock_thread, client):
    res = client.post(
        "/trigger/movies",
        data={
            "movie_name": "Gladiator II",
            "youtube_url": "https://www.youtube.com/watch?v=12345",
            "batch_count": "3",
            "test_mode": "on",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert mock_thread.called


@patch("threading.Thread.start")
def test_trigger_travel_route(mock_thread, client):
    res = client.post(
        "/trigger/travel",
        data={
            "destination": "Switzerland",
            "youtube_url": "https://www.youtube.com/watch?v=67890",
            "batch_count": "5",
            "test_mode": "on",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert mock_thread.called


def test_trigger_concurrency_protection(client):
    with pipeline_lock:
        pipeline_state["current_job"] = "Simulated Running Job"

    try:
        res = client.post(
            "/trigger/movies",
            data={"movie_name": "Avatar"},
            follow_redirects=True,
        )
        assert res.status_code == 200
        assert b"already currently running" in res.data
    finally:
        with pipeline_lock:
            pipeline_state["current_job"] = None


def test_serve_render_file(client, tmp_path):
    # Test serving a rendered video
    renders_dir = BASE_DIR / "data" / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)
    sample_reel = renders_dir / "test_sample_serve.mp4"
    sample_reel.write_bytes(b"dummy_mp4_bytes")

    try:
        res = client.get("/render/test_sample_serve.mp4")
        assert res.status_code == 200
        assert res.data == b"dummy_mp4_bytes"
        res.close()
    finally:
        if sample_reel.exists():
            try:
                sample_reel.unlink()
            except OSError:
                pass
