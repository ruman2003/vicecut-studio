"""Comprehensive Test Suite for Scout Module in ViceCut Studio."""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from studio.intelligence.scout import (
    _get_ytdl_search_results,
    _score_movie_clip,
    _score_travel_video,
    download_video,
    find_movie_clips,
    find_travel_videos,
)


def test_score_movie_clip_optimal_trailer():
    entry = {
        "title": "Gladiator II - Official Trailer (4K)",
        "uploader": "Paramount Pictures",
        "duration": 150,
        "view_count": 5_000_000,
    }
    score = _score_movie_clip(entry, "Gladiator II")
    # Base 50 + duration 25 + official 20 + studio 15 + views 15 = 125 -> capped at 100
    assert score >= 90.0


def test_score_movie_clip_junk_reaction():
    entry = {
        "title": "Gladiator II Trailer REACTION & Ending Explained!",
        "uploader": "MovieFan101",
        "duration": 800,  # too long
        "view_count": 10_000,
    }
    score = _score_movie_clip(entry, "Gladiator II")
    # Penalized for junk keyword (-40) and duration > 600 (-20)
    assert score < 30.0


def test_score_travel_video_scenic():
    entry = {
        "title": "Switzerland 4K - Scenic Relaxation Drone & Nature Walking Tour",
        "uploader": "Nature4K",
        "duration": 1900,  # 30+ min long video
        "view_count": 500_000,
    }
    score = _score_travel_video(entry, "Switzerland")
    # Base 50 + duration 25 + scenic keywords (4k, drone, scenic, nature, walking tour, relaxing) + views
    assert score >= 90.0


def test_score_travel_video_vlog_penalty():
    entry = {
        "title": "Switzerland on a Budget - Travel Tips & My Experience Vlog",
        "uploader": "BackpackerVlogs",
        "duration": 400,
        "view_count": 25_000,
    }
    score = _score_travel_video(entry, "Switzerland")
    # Penalized for budget/vlog/tips
    assert score < 45.0


@patch("studio.intelligence.scout._get_ytdl_search_results")
def test_find_movie_clips_ranking_and_dedup(mock_search):
    mock_search.return_value = [
        {"id": "vid1", "title": "Official Trailer 4K", "duration": 140, "view_count": 2_000_000, "uploader": "Warner Bros"},
        {"id": "vid2", "title": "Trailer Reaction", "duration": 900, "view_count": 1_000, "uploader": "RandomGuy"},
        {"id": "vid1", "title": "Official Trailer 4K Duplicate", "duration": 140, "view_count": 2_000_000, "uploader": "Warner Bros"},
    ]
    results = find_movie_clips("Dune 2", max_results=5)
    assert len(results) == 2  # vid1 deduped
    assert results[0]["id"] == "vid1"
    assert results[0]["score"] > results[1]["score"]
    assert results[0]["url"] == "https://www.youtube.com/watch?v=vid1"


@patch("studio.intelligence.scout._get_ytdl_search_results")
def test_find_travel_videos_ranking(mock_search):
    mock_search.return_value = [
        {"id": "t1", "title": "Kashmir 4K Drone Aerial Scenic", "duration": 2000, "view_count": 300_000},
        {"id": "t2", "title": "Kashmir Vlog Scam Alert Tips", "duration": 300, "view_count": 20_000},
    ]
    results = find_travel_videos("Kashmir", max_results=5)
    assert len(results) == 2
    assert results[0]["id"] == "t1"
    assert results[0]["score"] > results[1]["score"]


@patch("yt_dlp.YoutubeDL")
def test_download_video_success(mock_ydl_cls, tmp_path):
    mock_ydl = MagicMock()
    mock_ydl.__enter__.return_value = mock_ydl
    mock_ydl.extract_info.return_value = {"id": "test1234", "duration": 120}
    mock_ydl.download.return_value = 0
    mock_ydl_cls.return_value = mock_ydl

    out_file = tmp_path / "test1234.mp4"
    out_file.write_bytes(b"dummy video data")

    result = download_video("https://youtube.com/watch?v=test1234", str(tmp_path), output_filename="test1234.mp4")
    assert result is not None
    assert os.path.exists(result)


@patch("yt_dlp.YoutubeDL")
def test_download_video_long_range_slice(mock_ydl_cls, tmp_path):
    mock_ydl = MagicMock()
    mock_ydl.__enter__.return_value = mock_ydl
    # Video is 3600 seconds (1 hour)
    mock_ydl.extract_info.return_value = {"id": "long_video", "duration": 3600}
    mock_ydl.download.return_value = 0
    mock_ydl_cls.return_value = mock_ydl

    out_file = tmp_path / "long_video.mp4"
    out_file.write_bytes(b"dummy video data")

    result = download_video(
        "https://youtube.com/watch?v=long_video",
        str(tmp_path),
        output_filename="long_video.mp4",
        max_duration_sec=900,
        download_section_sec=300,
    )
    assert result is not None
    assert os.path.exists(result)
