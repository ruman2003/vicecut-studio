"""Comprehensive Test Suite for Face and Person Eraser in ViceCut Studio."""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from studio.intelligence.face_eraser import (
    _load_cascades,
    detect_persons,
    filter_pure_scenic_scenes,
    has_prominent_person,
)


def test_detect_persons_nonexistent_file():
    assert detect_persons("non_existent.mp4") == []


@patch("studio.intelligence.face_eraser.detect_persons")
def test_has_prominent_person_true(mock_detect):
    mock_detect.return_value = [
        {"timestamp": 2.0, "type": "face", "area_ratio": 0.18},  # 18% > 12%
    ]
    res = has_prominent_person("dummy.mp4", threshold_ratio=0.12)
    assert res is True


@patch("studio.intelligence.face_eraser.detect_persons")
def test_has_prominent_person_false(mock_detect):
    mock_detect.return_value = [
        {"timestamp": 2.0, "type": "body", "area_ratio": 0.04},  # distant person in landscape
    ]
    res = has_prominent_person("dummy.mp4", threshold_ratio=0.12)
    assert res is False


@patch("studio.intelligence.face_eraser.has_prominent_person")
def test_filter_pure_scenic_scenes(mock_has_person):
    # Scene 1: pure scenic (no person)
    # Scene 2: vlogger talking head (prominent person)
    # Scene 3: pure scenic drone shot (no person)
    def side_effect(video_path, start_sec=0.0, duration_sec=None, threshold_ratio=0.10):
        if start_sec == 5.0:
            return True  # has vlogger
        return False

    mock_has_person.side_effect = side_effect

    scenes = [
        {"start": 0.0, "duration": 4.0, "score": 85.0},
        {"start": 5.0, "duration": 4.0, "score": 90.0},
        {"start": 10.0, "duration": 4.0, "score": 80.0},
    ]

    filtered = filter_pure_scenic_scenes(scenes, "dummy.mp4", threshold_ratio=0.10)
    assert len(filtered) == 2
    assert filtered[0]["start"] == 0.0
    assert filtered[1]["start"] == 10.0
