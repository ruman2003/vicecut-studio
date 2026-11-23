"""Comprehensive Test Suite for Instagram Publisher and Alert Engine in ViceCut Studio."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from studio.publisher.alerts import send_alert, send_success_summary
from studio.publisher.instagram import _get_account_credentials, publish_reel


def test_get_account_credentials_routing():
    with patch.dict(os.environ, {
        "MOVIES_IG_TOKEN": "token_movies_123",
        "MOVIES_IG_ACCOUNT_ID": "acct_movies_456",
        "TRAVEL_IG_TOKEN": "token_travel_789",
        "TRAVEL_IG_ACCOUNT_ID": "acct_travel_101",
    }):
        m_creds = _get_account_credentials("movies")
        assert m_creds["token"] == "token_movies_123"
        assert m_creds["account_id"] == "acct_movies_456"

        t_creds = _get_account_credentials("travel")
        assert t_creds["token"] == "token_travel_789"
        assert t_creds["account_id"] == "acct_travel_101"


def test_publish_reel_test_mode(tmp_path):
    dummy_video = tmp_path / "reel.mp4"
    dummy_video.write_bytes(b"dummy_video_stream")

    # In absence of IG tokens / public URL, automatically runs test mode
    with patch.dict(os.environ, {}, clear=True):
        res = publish_reel(str(dummy_video), "Test Caption", account_type="movies")
        assert res["status"] == "test_mode_saved"
        assert res["account_type"] == "movies"
        assert os.path.exists(res["video_path"])


@patch("requests.post")
@patch("requests.get")
def test_publish_reel_live_flow(mock_get, mock_post):
    # Step A: Container Creation
    mock_post.side_effect = [
        MagicMock(status_code=200, json=lambda: {"id": "container_999"}),  # init
        MagicMock(status_code=200, json=lambda: {"id": "media_77777"}),   # publish
    ]
    # Step B: Status Polling
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {"status_code": "FINISHED"},
    )

    with patch.dict(os.environ, {
        "MOVIES_IG_TOKEN": "valid_token",
        "MOVIES_IG_ACCOUNT_ID": "valid_account",
    }):
        res = publish_reel(
            video_path="dummy.mp4",
            caption="Live Caption",
            account_type="movies",
            public_video_url="https://cdn.example.com/reel.mp4",
        )
        assert res["status"] == "published"
        assert res["media_id"] == "media_77777"


def test_send_alert_fallback_logging():
    # In absence of SMTP credentials, it logs locally to data/alerts.log
    with patch.dict(os.environ, {}, clear=True):
        ok = send_alert("Test Subject", "Test Alert Message", level="INFO")
        assert ok is True
        alerts_file = BASE_DIR / "data" / "alerts.log"
        assert alerts_file.exists()
        log_content = alerts_file.read_text(encoding="utf-8")
        assert "Test Subject" in log_content
        assert "Test Alert Message" in log_content


def test_send_success_summary():
    with patch.dict(os.environ, {}, clear=True):
        ok = send_success_summary(
            pipeline="movies",
            reel_path="data/renders/reel_01.mp4",
            caption="Check out this epic cut!",
            metrics={"duration": 15.0, "size_mb": 4.5},
        )
        assert ok is True
