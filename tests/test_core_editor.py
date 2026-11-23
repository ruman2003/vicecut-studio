"""Comprehensive Test Suite for Core Video Editing Engine in ViceCut Studio."""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from studio.editor.core import (
    _get_font_arg,
    add_captions,
    add_music_track,
    add_outro_card,
    concat_clips,
    extract_clip,
    make_vertical_1080,
    measure_quality,
    probe_video,
    remove_audio,
    run_ff,
)


def test_probe_video_nonexistent():
    meta = probe_video("non_existent_path.mp4")
    assert meta["duration"] == 0.0
    assert meta["width"] == 0
    assert meta["height"] == 0
    assert meta["has_audio"] is False


@patch("subprocess.run")
def test_probe_video_mock(mock_run):
    mock_run.return_value = MagicMock(
        returncode=0,
        stdout='''{
            "format": {"duration": "18.5"},
            "streams": [
                {"codec_type": "video", "width": 1920, "height": 1080, "r_frame_rate": "60/1"},
                {"codec_type": "audio"}
            ]
        }''',
        stderr="",
    )
    with patch("os.path.isfile", return_value=True):
        meta = probe_video("test.mp4")
        assert meta["duration"] == 18.5
        assert meta["width"] == 1920
        assert meta["height"] == 1080
        assert meta["has_audio"] is True
        assert meta["fps"] == 60.0


def test_get_font_arg():
    font_arg = _get_font_arg()
    # On Windows or Linux, returns either empty string or valid :fontfile='...'
    assert isinstance(font_arg, str)
    if font_arg:
        assert font_arg.startswith(":fontfile=")


@patch("studio.editor.core.run_ff")
def test_measure_quality(mock_run_ff):
    mock_run_ff.return_value = (0, "", "YAVG=95.2\nYAVG=96.1\nYAVG=97.0\nYAVG=98.5\n")
    res = measure_quality("dummy.mp4", 0.0, 3.0)
    assert "motion_score" in res
    assert "brightness" in res
    assert "stability_score" in res
    assert 0 <= res["stability_score"] <= 100


@patch("studio.editor.core.run_ff")
def test_add_captions_escapes_unsafe_chars(mock_run_ff, tmp_path):
    out_file = tmp_path / "captioned.mp4"
    mock_run_ff.return_value = (0, "", "")

    captions = [
        {"text": "100% UNTOUCHED: 'PARADISE'\\", "start": 0.0, "end": 3.0, "fontsize": 48}
    ]

    with patch("os.path.exists", return_value=True):
        add_captions("input.mp4", captions, str(out_file))

    # Verify that run_ff was called and received escaped text
    assert mock_run_ff.called
    called_cmd = " ".join(mock_run_ff.call_args[0][0])
    assert "100\\% UNTOUCHED PARADISE" in called_cmd
    assert "'" not in "100\\% UNTOUCHED PARADISE"


def test_concat_clips_empty_list():
    assert concat_clips([], "out.mp4") is False
