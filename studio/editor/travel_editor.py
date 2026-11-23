"""Travel Cinematics Reel Editor for ViceCut Studio.

Creates breathtaking scenic travel reels (pure landscape & nature B-roll, no vloggers or talking heads)
optimized for 9:16 vertical reels. Features automated person filtering, location branding,
cinematic background blur scaling, audio stripping, and quality validation.
"""

from __future__ import annotations

import logging
import os
import tempfile
from typing import Any, Dict, List, Optional

from studio.editor.core import (
    add_captions,
    add_music_track,
    add_outro_card,
    concat_clips,
    extract_clip,
    make_vertical_1080,
    probe_video,
    remove_audio,
)
from studio.intelligence.face_eraser import filter_pure_scenic_scenes, has_prominent_person

logger = logging.getLogger(__name__)


def select_travel_broll(
    scene_list: List[Dict[str, Any]],
    video_path: str,
    target_duration: float = 22.0,
    min_clip_sec: float = 3.5,
    max_clip_sec: float = 6.0,
) -> List[Dict[str, Any]]:
    """Filter out human presence and select 3 to 5 stunning B-roll scenes."""
    # 1. Filter out scenes containing people
    scenic_scenes = filter_pure_scenic_scenes(scene_list, video_path)
    if not scenic_scenes:
        logger.warning("No person-free scenes found, falling back to original scene list.")
        scenic_scenes = scene_list

    # 2. Sort by scenic visual score
    ranked = sorted(scenic_scenes, key=lambda s: s.get("score", 0), reverse=True)

    # 3. Pick 3 to 5 diverse scenes
    selected: List[Dict[str, Any]] = []
    accumulated_time = 0.0

    for sc in ranked:
        if accumulated_time >= target_duration or len(selected) >= 5:
            break

        start = sc.get("start", 0.0)
        raw_dur = sc.get("duration", 4.0)
        clip_dur = max(min_clip_sec, min(max_clip_sec, raw_dur))

        # Check for temporal overlap with already selected scenes
        overlaps = any(abs(start - sel["start"]) < min_clip_sec for sel in selected)
        if overlaps:
            continue

        selected.append({
            "start": start,
            "duration": clip_dur,
            "score": sc.get("score", 70.0),
        })
        accumulated_time += clip_dur

    # Sort selected scenes chronologically
    return sorted(selected, key=lambda s: s["start"])


def edit_travel_reel(
    source_video_path: str,
    scene_list: List[Dict[str, Any]],
    output_path: str,
    destination_name: str = "Wanderlust",
    music_path: Optional[str] = None,
    target_duration: float = 22.0,
) -> Dict[str, Any]:
    """Assemble a pure B-roll cinematic travel reel.

    Args:
        source_video_path: Source scenic video
        scene_list: Candidate scenes detected
        output_path: Destination path for final reel
        destination_name: Location name (e.g. 'Kashmir, India', 'Banff, Canada')
        music_path: Optional ambient background music track
        target_duration: Target duration in seconds

    Returns:
        Dict with render metrics, person-check validation, and output path.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    temp_dir = tempfile.mkdtemp(prefix="vicecut_travel_")

    try:
        # 1. Select B-roll cuts
        broll_scenes = select_travel_broll(
            scene_list,
            source_video_path,
            target_duration=target_duration,
        )

        if not broll_scenes:
            # Fallback segment
            meta = probe_video(source_video_path)
            dur = min(20.0, meta["duration"] if meta["duration"] > 0 else 20.0)
            broll_scenes = [{"start": 10.0, "duration": dur, "score": 75.0}]

        # 2. Extract and format vertical clips
        clip_paths: List[str] = []
        for idx, sc in enumerate(broll_scenes):
            raw_clip = os.path.join(temp_dir, f"travel_raw_{idx:03d}.mp4")
            vert_clip = os.path.join(temp_dir, f"travel_vert_{idx:03d}.mp4")

            ok = extract_clip(
                source_video_path,
                start=sc["start"],
                duration=sc["duration"],
                output=raw_clip,
                strip_audio=True,  # Always strip original audio (copyright safe)
            )
            if not ok:
                continue

            ok_vert = make_vertical_1080(raw_clip, vert_clip)
            if ok_vert:
                clip_paths.append(vert_clip)

        if not clip_paths:
            raise RuntimeError("Failed to extract any valid travel scenes.")

        # 3. Concatenate scenes
        stitched = os.path.join(temp_dir, "stitched.mp4")
        if not concat_clips(clip_paths, stitched):
            raise RuntimeError("Failed to stitch travel clips.")

        # 4. Add elegant location typography
        titled = os.path.join(temp_dir, "titled.mp4")
        captions = [
            {
                "text": destination_name.upper(),
                "start": 0.5,
                "end": 4.5,
                "fontsize": 54,
                "y_pos": "(h*0.20)",
            },
            {
                "text": "CINEMATIC B-ROLL // 4K NATURE",
                "start": 0.8,
                "end": 4.2,
                "fontsize": 30,
                "y_pos": "(h*0.25)",
            },
        ]
        if not add_captions(stitched, captions, titled):
            titled = stitched

        # 5. Add ambient music if available
        current_stage = titled
        if music_path and os.path.isfile(music_path):
            with_music = os.path.join(temp_dir, "with_music.mp4")
            if add_music_track(current_stage, music_path, with_music, volume=0.75):
                current_stage = with_music

        # 6. Outro branding
        outro_video = os.path.join(temp_dir, "with_outro.mp4")
        outro_ok = add_outro_card(
            current_stage,
            text=f"Save & Follow for more {destination_name} travel",
            output=outro_video,
            duration=2.2,
        )
        if outro_ok:
            current_stage = outro_video

        # 7. Move to final destination
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
            except OSError:
                pass
        os.replace(current_stage, output_path)

        # 8. Rigorous Quality & Person Self-Check
        qc_meta = probe_video(output_path)
        file_size_mb = os.path.getsize(output_path) / (1024 * 1024)
        has_person = has_prominent_person(output_path, threshold_ratio=0.15)

        is_valid = (
            qc_meta["duration"] >= 12.0
            and qc_meta["width"] == 1080
            and qc_meta["height"] == 1920
            and file_size_mb < 50.0
            and not has_person
        )

        return {
            "status": "success" if is_valid else "warning",
            "output_path": output_path,
            "duration": qc_meta["duration"],
            "resolution": f"{qc_meta['width']}x{qc_meta['height']}",
            "size_mb": round(file_size_mb, 2),
            "scenes_used": len(clip_paths),
            "destination": destination_name,
            "person_detected": has_person,
            "is_valid": is_valid,
        }

    finally:
        # Cleanup
        for root, dirs, files in os.walk(temp_dir, topdown=False):
            for name in files:
                try:
                    os.remove(os.path.join(root, name))
                except OSError:
                    pass
            for name in dirs:
                try:
                    os.rmdir(os.path.join(root, name))
                except OSError:
                    pass
        try:
            os.rmdir(temp_dir)
        except OSError:
            pass
