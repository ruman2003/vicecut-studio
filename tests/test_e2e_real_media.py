"""Real Media End-to-End Forensic Integration Test Suite."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from studio.editor.core import (
    add_captions,
    add_outro_card,
    extract_clip,
    make_vertical_1080,
    measure_quality,
    probe_video,
)
from studio.editor.movie_editor import edit_movie_reel
from studio.editor.travel_editor import edit_travel_reel
from studio.intelligence.face_eraser import detect_persons, has_prominent_person
from studio.intelligence.scene_analyzer import analyze_scenes, get_video_duration, score_scene

REAL_SAMPLE = r"C:\Users\rudra\Documents\Earn\website S\ALL_PROJECT_ZIPS_AND_BUILDS\GTA_VI_Studio_Demo_v0.6.mp4"


@pytest.mark.skipif(not os.path.isfile(REAL_SAMPLE), reason="Sample video not available on this host")
def test_real_media_probe():
    meta = probe_video(REAL_SAMPLE)
    assert meta["duration"] > 0.0
    assert meta["width"] > 0
    assert meta["height"] > 0
    assert meta["fps"] > 0.0
    print(f"\n[E2E REAL MEDIA] Resolution: {meta['width']}x{meta['height']}, Duration: {meta['duration']}s")


@pytest.mark.skipif(not os.path.isfile(REAL_SAMPLE), reason="Sample video not available on this host")
def test_real_media_scene_analysis():
    scenes = analyze_scenes(REAL_SAMPLE, mode="movies", min_clip_sec=1.0, max_clip_sec=3.0, max_total_analyze_sec=10.0)
    assert len(scenes) > 0
    for s in scenes:
        assert 0.0 <= s["score"] <= 100.0
        assert "metrics" in s
    print(f"\n[E2E REAL MEDIA] Analyzed {len(scenes)} scenes in sample video.")


@pytest.mark.skipif(not os.path.isfile(REAL_SAMPLE), reason="Sample video not available on this host")
def test_real_media_opencv_detection():
    detections = detect_persons(REAL_SAMPLE, start_sec=0.0, duration_sec=5.0, sample_fps=2.0)
    assert isinstance(detections, list)
    has_person = has_prominent_person(REAL_SAMPLE, start_sec=0.0, duration_sec=5.0)
    print(f"\n[E2E REAL MEDIA] OpenCV person detection count: {len(detections)}, prominent: {has_person}")


@pytest.mark.skipif(not os.path.isfile(REAL_SAMPLE), reason="Sample video not available on this host")
def test_real_media_vertical_1080_synthesis(tmp_path):
    clip_extracted = str(tmp_path / "clip.mp4")
    vert_out = str(tmp_path / "vert_1080x1920.mp4")

    # Extract 3-second slice
    ok_ext = extract_clip(REAL_SAMPLE, start=1.0, duration=3.0, output=clip_extracted, strip_audio=True)
    assert ok_ext is True
    assert os.path.exists(clip_extracted)

    # Transform to 1080x1920 vertical canvas with blurred background fill
    ok_vert = make_vertical_1080(clip_extracted, vert_out)
    assert ok_vert is True
    assert os.path.exists(vert_out)

    meta_v = probe_video(vert_out)
    assert meta_v["width"] == 1080
    assert meta_v["height"] == 1920
    assert meta_v["duration"] >= 2.8
    print(f"\n[E2E REAL MEDIA] Vertical 9:16 synthesized: {meta_v['width']}x{meta_v['height']} (Size: {os.path.getsize(vert_out)} bytes)")


@pytest.mark.skipif(not os.path.isfile(REAL_SAMPLE), reason="Sample video not available on this host")
def test_real_media_captions_and_outro(tmp_path):
    clip_extracted = str(tmp_path / "clip_cap.mp4")
    captioned_out = str(tmp_path / "captioned.mp4")
    outro_out = str(tmp_path / "with_outro.mp4")

    extract_clip(REAL_SAMPLE, start=2.0, duration=3.0, output=clip_extracted, strip_audio=True)
    make_vertical_1080(clip_extracted, captioned_out)

    # Burn captions
    captions = [
        {"text": "CINEMATIC 4K", "start": 0.5, "end": 2.5, "fontsize": 50, "y_pos": "(h*0.25)"}
    ]
    ok_cap = add_captions(captioned_out, captions, str(tmp_path / "cap_done.mp4"))
    assert ok_cap is True

    # Add outro card
    ok_outro = add_outro_card(str(tmp_path / "cap_done.mp4"), text="Follow for Daily Reels", output=outro_out, duration=1.5)
    assert ok_outro is True
    assert os.path.exists(outro_out)

    meta_final = probe_video(outro_out)
    assert meta_final["width"] == 1080
    assert meta_final["height"] == 1920
    assert meta_final["duration"] >= 4.0
    print(f"\n[E2E REAL MEDIA] Full Reel with Captions & Outro: {meta_final['duration']}s, {meta_final['width']}x{meta_final['height']}")
