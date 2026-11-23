"""Comprehensive Test Suite for Travel Reel Editor in ViceCut Studio."""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from studio.editor.travel_editor import edit_travel_reel, select_travel_broll


@patch("studio.editor.travel_editor.filter_pure_scenic_scenes")
def test_select_travel_broll(mock_filter):
    # Mock scenic scenes returned after human presence filtering
    mock_filter.return_value = [
        {"start": 10.0, "duration": 4.5, "score": 92.0},
        {"start": 25.0, "duration": 5.0, "score": 88.0},
        {"start": 40.0, "duration": 4.0, "score": 85.0},
    ]

    selected = select_travel_broll([], "dummy.mp4", target_duration=12.0)
    assert len(selected) >= 2
    # Check chronological ordering
    starts = [s["start"] for s in selected]
    assert starts == sorted(starts)


@patch("studio.editor.travel_editor.extract_clip", return_value=True)
@patch("studio.editor.travel_editor.make_vertical_1080", return_value=True)
@patch("studio.editor.travel_editor.concat_clips", return_value=True)
@patch("studio.editor.travel_editor.add_captions", return_value=True)
@patch("studio.editor.travel_editor.add_outro_card", return_value=True)
@patch("studio.editor.travel_editor.probe_video")
@patch("studio.editor.travel_editor.has_prominent_person", return_value=False)
@patch("os.path.getsize")
@patch("os.replace")
def test_edit_travel_reel_pipeline(
    mock_replace, mock_size, mock_person, mock_probe, mock_outro, mock_cap, mock_concat, mock_vert, mock_extract, tmp_path
):
    mock_probe.return_value = {
        "duration": 18.0,
        "width": 1080,
        "height": 1920,
        "has_audio": False,
        "fps": 30.0,
    }
    mock_size.return_value = 18 * 1024 * 1024

    scenes = [
        {"start": 0.0, "duration": 4.0, "score": 90.0},
        {"start": 10.0, "duration": 4.0, "score": 88.0},
    ]

    out_file = str(tmp_path / "final_travel.mp4")
    (tmp_path / "final_travel.mp4").write_bytes(b"data")

    res = edit_travel_reel(
        source_video_path="input.mp4",
        scene_list=scenes,
        output_path=out_file,
        destination_name="Kashmir",
        target_duration=15.0,
    )

    assert res["status"] == "success"
    assert res["is_valid"] is True
    assert res["person_detected"] is False
    assert res["destination"] == "Kashmir"
