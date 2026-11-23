"""Comprehensive Test Suite for Scene Quality Analyzer in ViceCut Studio."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from studio.intelligence.scene_analyzer import (
    _run_ffmpeg_cmd,
    analyze_scenes,
    detect_scene_cuts,
    get_video_duration,
    score_scene,
)


def test_get_video_duration_nonexistent():
    assert get_video_duration("non_existent_file.mp4") == 0.0


@patch("studio.intelligence.scene_analyzer._run_ffmpeg_cmd")
def test_get_video_duration_mock(mock_cmd):
    mock_cmd.return_value = (0, "42.5\n", "")
    with patch("os.path.isfile", return_value=True):
        dur = get_video_duration("dummy.mp4")
        assert dur == 42.5


@patch("studio.intelligence.scene_analyzer._run_ffmpeg_cmd")
@patch("studio.intelligence.scene_analyzer.get_video_duration")
def test_detect_scene_cuts(mock_dur, mock_cmd):
    mock_dur.return_value = 20.0
    stderr_sample = (
        "[Parsed_showinfo_1 @ 000001] n:   1 pts:   1000 pts_time:2.500 pos:  12345\n"
        "[Parsed_showinfo_1 @ 000001] n:   2 pts:   2000 pts_time:5.800 pos:  67890\n"
        "[Parsed_showinfo_1 @ 000001] n:   3 pts:   3000 pts_time:12.100 pos: 99999\n"
    )
    mock_cmd.return_value = (0, "", stderr_sample)
    with patch("os.path.isfile", return_value=True):
        cuts = detect_scene_cuts("dummy.mp4", threshold=0.28)
        assert cuts[0] == 0.0
        assert 2.5 in cuts
        assert 5.8 in cuts
        assert 12.1 in cuts
        assert cuts[-1] == 20.0


@patch("studio.intelligence.scene_analyzer._run_ffmpeg_cmd")
def test_score_scene_movies_action(mock_cmd):
    # Mock visual analysis: optimal luma (115.0), no freeze
    visual_stderr = "YAVG=115.0\nYAVG=120.0\n"
    # Mock audio analysis: high volume action swell
    audio_stderr = "mean_volume: -12.5 dB\nmax_volume: -2.0 dB\n"

    def side_effect(cmd, timeout=30):
        if "signalstats" in " ".join(cmd):
            return 0, "", visual_stderr
        elif "volumedetect" in " ".join(cmd):
            return 0, "", audio_stderr
        return 0, "", ""

    mock_cmd.side_effect = side_effect

    res = score_scene("dummy.mp4", 10.0, 3.0, mode="movies")
    assert res["score"] >= 80.0
    assert res["type"] == "action_impact"
    assert res["metrics"]["avg_luma"] == 117.5
    assert not res["metrics"]["freeze_detected"]


@patch("studio.intelligence.scene_analyzer._run_ffmpeg_cmd")
def test_score_scene_travel_scenic(mock_cmd):
    visual_stderr = "YAVG=130.0\n"
    # Low ambient audio (no loud vlogger talking)
    audio_stderr = "mean_volume: -28.0 dB\nmax_volume: -15.0 dB\n"

    def side_effect(cmd, timeout=30):
        if "signalstats" in " ".join(cmd):
            return 0, "", visual_stderr
        elif "volumedetect" in " ".join(cmd):
            return 0, "", audio_stderr
        return 0, "", ""

    mock_cmd.side_effect = side_effect

    res = score_scene("dummy.mp4", 5.0, 4.0, mode="travel")
    assert res["score"] >= 80.0
    assert res["type"] == "cinematic_b_roll"
    assert "optimal lighting" in res["reason"]


@patch("studio.intelligence.scene_analyzer._run_ffmpeg_cmd")
def test_score_scene_dark_and_freeze_penalty(mock_cmd):
    visual_stderr = "YAVG=15.0\nlavfi.freezedetect.freeze_start: 1.0\n"
    audio_stderr = "mean_volume: -45.0 dB\nmax_volume: -30.0 dB\n"

    def side_effect(cmd, timeout=30):
        if "signalstats" in " ".join(cmd):
            return 0, "", visual_stderr
        return 0, "", audio_stderr

    mock_cmd.side_effect = side_effect

    res = score_scene("dummy.mp4", 0.0, 3.0, mode="movies")
    assert res["score"] < 40.0
    assert res["metrics"]["freeze_detected"] is True
    assert "too dark" in res["reason"]


@patch("studio.intelligence.scene_analyzer.get_video_duration")
@patch("studio.intelligence.scene_analyzer.detect_scene_cuts")
@patch("studio.intelligence.scene_analyzer.score_scene")
def test_analyze_scenes_orchestration(mock_score, mock_cuts, mock_dur):
    mock_dur.return_value = 15.0
    mock_cuts.return_value = [0.0, 4.0, 9.0, 15.0]
    mock_score.return_value = {
        "start": 0.0,
        "duration": 4.0,
        "end": 4.0,
        "score": 85.0,
        "type": "scenic",
        "reason": "great",
        "metrics": {},
    }

    scenes = analyze_scenes("dummy.mp4", mode="travel", min_clip_sec=2.0, max_clip_sec=5.0)
    assert len(scenes) >= 3
