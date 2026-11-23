"""Comprehensive Test Suite for Movie Reel Editor in ViceCut Studio."""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from studio.editor.movie_editor import edit_movie_reel, select_movie_scenes


def test_select_movie_scenes_doomsday_style():
    # Doomsday cuts should be ~1.4s each
    scene_list = [
        {"start": 10.0, "duration": 5.0, "score": 95.0},
        {"start": 20.0, "duration": 5.0, "score": 88.0},
        {"start": 30.0, "duration": 5.0, "score": 92.0},
        {"start": 40.0, "duration": 5.0, "score": 70.0},
        {"start": 50.0, "duration": 5.0, "score": 85.0},
    ]
    selected = select_movie_scenes(scene_list, target_total_sec=6.0, style="doomsday")
    assert len(selected) > 0
    # Every clip should be truncated to 1.4s
    for s in selected:
        assert s["duration"] == 1.4

    # Result should be sorted chronologically by start
    starts = [s["start"] for s in selected]
    assert starts == sorted(starts)


def test_select_movie_scenes_emotional_style():
    # Emotional cuts should be ~4.0s each
    scene_list = [
        {"start": 10.0, "duration": 5.0, "score": 95.0},
        {"start": 20.0, "duration": 5.0, "score": 88.0},
    ]
    selected = select_movie_scenes(scene_list, target_total_sec=8.0, style="emotional")
    for s in selected:
        assert s["duration"] == 4.0


@patch("studio.editor.movie_editor.extract_clip", return_value=True)
@patch("studio.editor.movie_editor.make_vertical_1080", return_value=True)
@patch("studio.editor.movie_editor.concat_clips", return_value=True)
@patch("studio.editor.movie_editor.add_captions", return_value=True)
@patch("studio.editor.movie_editor.add_outro_card", return_value=True)
@patch("studio.editor.movie_editor.probe_video")
@patch("os.path.getsize")
@patch("os.replace")
def test_edit_movie_reel_pipeline(
    mock_replace, mock_size, mock_probe, mock_outro, mock_cap, mock_concat, mock_vert, mock_extract, tmp_path
):
    mock_probe.return_value = {
        "duration": 15.0,
        "width": 1080,
        "height": 1920,
        "has_audio": False,
        "fps": 30.0,
    }
    mock_size.return_value = 15 * 1024 * 1024  # 15 MB

    scenes = [
        {"start": 0.0, "duration": 4.0, "score": 90.0},
        {"start": 6.0, "duration": 4.0, "score": 85.0},
    ]

    out_file = str(tmp_path / "final_movie.mp4")
    # Simulate file created
    (tmp_path / "final_movie.mp4").write_bytes(b"data")

    res = edit_movie_reel(
        source_video_path="input.mp4",
        scene_list=scenes,
        output_path=out_file,
        movie_title="GLADIATOR II",
        style="doomsday",
        target_duration=12.0,
    )

    assert res["status"] == "success"
    assert res["is_valid"] is True
    assert res["resolution"] == "1080x1920"
    assert res["duration"] == 15.0
