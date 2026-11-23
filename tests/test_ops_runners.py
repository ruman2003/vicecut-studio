"""Comprehensive Test Suite for Operations CLI Runners in ViceCut Studio."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from ops.run_movies import generate_movie_caption, run_movies_pipeline, save_checkpoint as save_checkpoint_m
from ops.run_travel import generate_travel_caption, run_travel_pipeline, save_checkpoint as save_checkpoint_t


def test_caption_generation():
    cap_m = generate_movie_caption("Avatar: The Way of Water", "doomsday")
    assert "AVATAR: THE WAY OF WATER" in cap_m
    assert "#avatarthewayofwater" in cap_m
    assert "#doomsdayedit" in cap_m

    cap_t = generate_travel_caption("Santorini, Greece")
    assert "SANTORINI, GREECE" in cap_t
    assert "#santorinigreece" in cap_t
    assert "#wanderlust" in cap_t


def test_checkpoint_saving():
    save_checkpoint_m("test_stage", {"key": "val_movie"})
    cp_m = BASE_DIR / "data" / "queue" / "checkpoint_movies.json"
    assert cp_m.exists()
    data_m = json.loads(cp_m.read_text(encoding="utf-8"))
    assert data_m["stage"] == "test_stage"
    assert data_m["data"]["key"] == "val_movie"

    save_checkpoint_t("test_stage", {"key": "val_travel"})
    cp_t = BASE_DIR / "data" / "queue" / "checkpoint_travel.json"
    assert cp_t.exists()
    data_t = json.loads(cp_t.read_text(encoding="utf-8"))
    assert data_t["stage"] == "test_stage"
    assert data_t["data"]["key"] == "val_travel"


@patch("ops.run_movies.find_movie_clips")
@patch("ops.run_movies.download_video")
@patch("ops.run_movies.analyze_scenes")
@patch("ops.run_movies.edit_movie_reel")
def test_run_movies_pipeline_test_mode(mock_edit, mock_analyze, mock_download, mock_scout, tmp_path):
    mock_scout.return_value = [{"id": "m1", "title": "Trailer", "url": "https://yt/m1", "score": 90.0}]
    mock_download.return_value = str(tmp_path / "trailer.mp4")
    (tmp_path / "trailer.mp4").write_bytes(b"video")
    mock_analyze.return_value = [{"start": 0.0, "duration": 3.0, "score": 85.0}]
    mock_edit.return_value = {
        "status": "success",
        "output_path": str(tmp_path / "render.mp4"),
        "duration": 15.0,
        "resolution": "1080x1920",
        "size_mb": 5.0,
        "is_valid": True,
    }

    res = run_movies_pipeline("Inception", style="doomsday", test_mode=True, batch_count=1)
    assert res["status"] == "success"
    assert res["publish_result"]["status"] == "test_mode_saved"
    assert len(res["all_reels"]) == 1


@patch("ops.run_travel.find_travel_videos")
@patch("ops.run_travel.download_video")
@patch("ops.run_travel.analyze_scenes")
@patch("ops.run_travel.edit_travel_reel")
def test_run_travel_pipeline_test_mode(mock_edit, mock_analyze, mock_download, mock_scout, tmp_path):
    mock_scout.return_value = [{"id": "t1", "title": "4K Scenic", "url": "https://yt/t1", "score": 92.0}]
    mock_download.return_value = str(tmp_path / "travel.mp4")
    (tmp_path / "travel.mp4").write_bytes(b"video")
    mock_analyze.return_value = [{"start": 0.0, "duration": 4.0, "score": 88.0}]
    mock_edit.return_value = {
        "status": "success",
        "output_path": str(tmp_path / "render_t.mp4"),
        "duration": 18.0,
        "resolution": "1080x1920",
        "size_mb": 6.0,
        "is_valid": True,
        "person_detected": False,
    }

    res = run_travel_pipeline("Kyoto", test_mode=True, batch_count=1)
    assert res["status"] == "success"
    assert res["publish_result"]["status"] == "test_mode_saved"
    assert len(res["all_reels"]) == 1
