"""Movie Precision Reel Editor for ViceCut Studio.

Creates high-impact, precision-cut movie edit reels (such as Doomsday-style fast edits,
emotional cinematic tributes, and hype reels) optimized for 9:16 vertical platforms.
Features automated scene window selection, cinematic letterboxing, kinetic titling,
audio stripping for copyright safety, and rigorous output quality self-checks.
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

logger = logging.getLogger(__name__)


def select_movie_scenes(
    scene_list: List[Dict[str, Any]],
    target_total_sec: float = 22.0,
    style: str = "doomsday",
) -> List[Dict[str, Any]]:
    """Select and time-slice candidate scenes based on the chosen editing style."""
    if not scene_list:
        return []

    # Sort candidates by impact score
    ranked = sorted(scene_list, key=lambda s: s.get("score", 0), reverse=True)

    # Style pacing configuration
    if style == "doomsday":
        # Rapid, aggressive, beat-sync cuts: 1.0s to 1.8s each
        clip_dur = 1.4
        max_clips = int(target_total_sec / clip_dur)
        chosen_raw = ranked[:max_clips]
    elif style == "hype":
        # Dynamic cuts: 1.8s to 2.5s each
        clip_dur = 2.0
        max_clips = int(target_total_sec / clip_dur)
        chosen_raw = ranked[:max_clips]
    else:  # 'emotional'
        # Longer dramatic scenes: 3.5s to 5.0s each
        clip_dur = 4.0
        max_clips = int(target_total_sec / clip_dur)
        chosen_raw = ranked[:max_clips]

    # Re-order chronologically for narrative flow
    chosen_sorted = sorted(chosen_raw, key=lambda s: s.get("start", 0))

    selected: List[Dict[str, Any]] = []
    total = 0.0

    for s in chosen_sorted:
        if total >= target_total_sec:
            break
        dur = min(clip_dur, s.get("duration", clip_dur))
        selected.append({
            "start": s.get("start", 0.0),
            "duration": dur,
            "score": s.get("score", 0),
            "type": s.get("type", "movie_moment"),
        })
        total += dur

    return selected


def edit_movie_reel(
    source_video_path: str,
    scene_list: List[Dict[str, Any]],
    output_path: str,
    movie_title: str = "CINEMATIC MOVIE EDIT",
    style: str = "doomsday",
    music_path: Optional[str] = None,
    target_duration: float = 20.0,
) -> Dict[str, Any]:
    """Assemble a high-octane 9:16 vertical movie edit reel.

    Args:
        source_video_path: Source trailer or footage path
        scene_list: Detected & scored scenes
        output_path: Destination path for final reel
        movie_title: Movie name for title typography
        style: 'doomsday' (fast cuts), 'emotional' (dramatic), or 'hype'
        music_path: Optional background soundtrack path
        target_duration: Target reel duration in seconds

    Returns:
        Dict detailing render metrics, validation status, and output path.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    temp_dir = tempfile.mkdtemp(prefix="vicecut_movie_")

    try:
        # 1. Select scene segments
        selected_scenes = select_movie_scenes(scene_list, target_total_sec=target_duration, style=style)
        if not selected_scenes:
            # Fallback if no scenes supplied: extract first 20s
            meta = probe_video(source_video_path)
            dur = min(20.0, meta["duration"] if meta["duration"] > 0 else 20.0)
            selected_scenes = [{"start": 5.0, "duration": dur, "score": 80.0}]

        # 2. Extract and format individual clips
        clip_paths: List[str] = []
        for idx, sc in enumerate(selected_scenes):
            raw_clip = os.path.join(temp_dir, f"raw_{idx:03d}.mp4")
            vert_clip = os.path.join(temp_dir, f"vert_{idx:03d}.mp4")

            ok = extract_clip(
                source_video_path,
                start=sc["start"],
                duration=sc["duration"],
                output=raw_clip,
                strip_audio=True,  # Strip original audio for copyright safety
            )
            if not ok:
                continue

            # Transform into 9:16 vertical canvas with blurred background fill
            ok_vert = make_vertical_1080(raw_clip, vert_clip)
            if ok_vert:
                clip_paths.append(vert_clip)

        if not clip_paths:
            raise RuntimeError("Failed to extract any valid movie clips.")

        # 3. Concatenate clips
        stitched = os.path.join(temp_dir, "stitched.mp4")
        if not concat_clips(clip_paths, stitched):
            raise RuntimeError("Failed to concatenate movie clips.")

        # 4. Add cinematic typography title card overlay
        titled = os.path.join(temp_dir, "titled.mp4")
        captions = [
            {
                "text": movie_title.upper(),
                "start": 0.3,
                "end": 3.8,
                "fontsize": 58,
                "y_pos": "(h*0.22)",
            },
            {
                "text": f"OFFICIAL EDIT // {style.upper()} CUT",
                "start": 0.5,
                "end": 3.5,
                "fontsize": 32,
                "y_pos": "(h*0.27)",
            },
        ]
        if not add_captions(stitched, captions, titled):
            titled = stitched

        # 5. Add background music if available
        current_stage = titled
        if music_path and os.path.isfile(music_path):
            with_music = os.path.join(temp_dir, "with_music.mp4")
            if add_music_track(current_stage, music_path, with_music, volume=0.85):
                current_stage = with_music

        # 6. Add branded outro card
        outro_video = os.path.join(temp_dir, "with_outro.mp4")
        outro_ok = add_outro_card(
            current_stage,
            text=f"Follow for more {movie_title} edits",
            output=outro_video,
            duration=2.0,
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

        # 8. Rigorous Quality Self-Check
        qc_meta = probe_video(output_path)
        file_size_mb = os.path.getsize(output_path) / (1024 * 1024)

        is_valid = (
            qc_meta["duration"] >= 10.0
            and qc_meta["width"] == 1080
            and qc_meta["height"] == 1920
            and file_size_mb < 50.0
        )

        return {
            "status": "success" if is_valid else "warning",
            "output_path": output_path,
            "duration": qc_meta["duration"],
            "resolution": f"{qc_meta['width']}x{qc_meta['height']}",
            "size_mb": round(file_size_mb, 2),
            "scenes_used": len(clip_paths),
            "style": style,
            "is_valid": is_valid,
        }

    finally:
        # Cleanup temporary scratch files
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
