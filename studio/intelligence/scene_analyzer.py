"""AI Scene Quality Analyzer for ViceCut Studio.

Leverages FFmpeg filters (freezedetect, silencedetect, scene detection, signalstats, astats)
to identify, analyze, and score video scenes for cinematic Travel B-roll and high-impact Movie edits.
Requires no heavy machine learning dependencies.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def _run_ffmpeg_cmd(cmd: List[str], timeout: int = 60) -> Tuple[int, str, str]:
    """Execute ffmpeg / ffprobe command safely."""
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        logger.warning(f"FFmpeg command timed out after {timeout}s: {' '.join(cmd[:4])}")
        return -1, "", "TIMEOUT"
    except Exception as exc:
        logger.error(f"Failed running FFmpeg command: {exc}")
        return -1, "", str(exc)


def get_video_duration(video_path: str) -> float:
    """Get video duration in seconds using ffprobe."""
    if not os.path.isfile(video_path):
        return 0.0

    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_path,
    ]
    ret, stdout, _ = _run_ffmpeg_cmd(cmd, timeout=15)
    if ret == 0 and stdout.strip():
        try:
            return float(stdout.strip())
        except ValueError:
            pass
    return 0.0


def detect_scene_cuts(video_path: str, threshold: float = 0.28, max_duration: Optional[float] = None) -> List[float]:
    """Detect timestamps where scene cuts occur using FFmpeg scene detection filter."""
    if not os.path.isfile(video_path):
        return []

    cmd = ["ffmpeg", "-hide_banner"]
    if max_duration:
        cmd.extend(["-t", str(max_duration)])

    cmd.extend([
        "-i", video_path,
        "-filter:v", f"select='gt(scene,{threshold})',showinfo",
        "-f", "null",
        "-",
    ])

    ret, _, stderr = _run_ffmpeg_cmd(cmd, timeout=120)
    timestamps = [0.0]

    # Parse showinfo pts_time
    for match in re.finditer(r"pts_time:([0-9]+\.?[0-9]*)", stderr):
        try:
            ts = float(match.group(1))
            if ts > timestamps[-1] + 1.0:  # Enforce at least 1s between cuts
                timestamps.append(round(ts, 2))
        except ValueError:
            continue

    total_dur = get_video_duration(video_path)
    if total_dur > timestamps[-1]:
        timestamps.append(round(total_dur, 2))

    # If cuts are sparse (e.g. continuous shot), divide into 4s intervals
    if len(timestamps) <= 2 and total_dur > 8.0:
        timestamps = [round(t, 2) for t in list(range(0, int(total_dur), 4))]
        if total_dur not in timestamps:
            timestamps.append(round(total_dur, 2))

    return timestamps


def score_scene(
    video_path: str,
    start: float,
    duration: float,
    mode: str = "general",
) -> Dict[str, Any]:
    """Analyze and score a specific video slice for visual quality and audio characteristics.

    Args:
        video_path: Path to source video
        start: Start time in seconds
        duration: Duration of slice in seconds
        mode: 'travel', 'movies', or 'general'

    Returns:
        Dict with score (0-100), type, reason, and detailed metrics.
    """
    if duration <= 0:
        duration = 3.0

    # 1. Visual analysis (brightness, contrast, freeze) via signalstats & freezedetect
    vf_filter = "signalstats,freezedetect=n=-50dB:d=1.0"
    cmd_visual = [
        "ffmpeg", "-hide_banner",
        "-ss", str(start),
        "-t", str(duration),
        "-i", video_path,
        "-vf", vf_filter,
        "-f", "null",
        "-",
    ]

    _, _, stderr_visual = _run_ffmpeg_cmd(cmd_visual, timeout=30)

    # Parse average luma (brightness): YAVG in range 0-255
    yavg_values = [float(m.group(1)) for m in re.finditer(r"YAVG=([0-9]+(?:\.[0-9]+)?)", stderr_visual)]
    avg_luma = sum(yavg_values) / len(yavg_values) if yavg_values else 110.0

    # Detect freeze
    freeze_detected = "lavfi.freezedetect.freeze_start" in stderr_visual

    # 2. Audio energy analysis via volumedetect
    cmd_audio = [
        "ffmpeg", "-hide_banner",
        "-ss", str(start),
        "-t", str(duration),
        "-i", video_path,
        "-af", "volumedetect",
        "-f", "null",
        "-",
    ]
    _, _, stderr_audio = _run_ffmpeg_cmd(cmd_audio, timeout=20)

    mean_vol = -30.0
    max_vol = -15.0
    mean_match = re.search(r"mean_volume:\s*(-?[0-9]+\.?[0-9]*)\s*dB", stderr_audio)
    if mean_match:
        mean_vol = float(mean_match.group(1))
    max_match = re.search(r"max_volume:\s*(-?[0-9]+\.?[0-9]*)\s*dB", stderr_audio)
    if max_match:
        max_vol = float(max_match.group(1))

    # Base scoring logic
    score = 65.0
    scene_type = "standard"
    reasons: List[str] = []

    # Lighting penalty / reward
    if avg_luma < 35.0:
        score -= 30.0
        reasons.append("too dark or underexposed")
    elif avg_luma > 230.0:
        score -= 25.0
        reasons.append("blown out / overexposed")
    elif 70.0 <= avg_luma <= 180.0:
        score += 15.0
        reasons.append("optimal lighting and dynamic range")

    # Static / Freeze penalty
    if freeze_detected:
        score -= 35.0
        reasons.append("static image or title card detected")

    if mode == "travel":
        # Travel favors well-lit, steady cinematic landscape shots
        if 80.0 <= avg_luma <= 170.0:
            score += 15.0
            reasons.append("rich daytime scenic lighting")
        # In travel, loud talking audio usually means vlogger talking
        if mean_vol > -18.0:
            score -= 10.0
            reasons.append("likely talking head / commentary")
        else:
            score += 5.0
            reasons.append("clean ambient backdrop")
        scene_type = "cinematic_b_roll"

    elif mode == "movies":
        # Movies favor dramatic contrasts, high audio energy (action, punchlines, music swell)
        if max_vol > -6.0 or mean_vol > -16.0:
            score += 20.0
            reasons.append("high audio impact / action crescendo")
            scene_type = "action_impact"
        else:
            scene_type = "dialogue_dramatic"

        # Movies often have intentional darker scenes (Batman, sci-fi)
        if 40.0 <= avg_luma <= 85.0:
            score += 10.0
            reasons.append("cinematic moody contrast")

    final_score = max(5.0, min(98.0, round(score, 1)))

    return {
        "start": round(start, 2),
        "duration": round(duration, 2),
        "end": round(start + duration, 2),
        "score": final_score,
        "type": scene_type,
        "reason": ", ".join(reasons) if reasons else "standard cinematic scene",
        "metrics": {
            "avg_luma": round(avg_luma, 1),
            "mean_volume_db": round(mean_vol, 1),
            "max_volume_db": round(max_vol, 1),
            "freeze_detected": freeze_detected,
        },
    }


def analyze_scenes(
    video_path: str,
    mode: str = "general",
    min_clip_sec: float = 2.0,
    max_clip_sec: float = 6.0,
    max_total_analyze_sec: Optional[float] = 300.0,
) -> List[Dict[str, Any]]:
    """Scan video, detect scenes, and score every candidate segment.

    Args:
        video_path: Path to video file
        mode: 'travel', 'movies', or 'general'
        min_clip_sec: Minimum length of a scene
        max_clip_sec: Maximum length of a scene
        max_total_analyze_sec: Limit analysis to first N seconds for speed

    Returns:
        List of scene dictionaries with scores, ordered chronologically.
    """
    total_dur = get_video_duration(video_path)
    if total_dur <= 0:
        logger.error(f"Cannot analyze invalid video: {video_path}")
        return []

    analyze_dur = min(total_dur, max_total_analyze_sec) if max_total_analyze_sec else total_dur
    cuts = detect_scene_cuts(video_path, threshold=0.28, max_duration=analyze_dur)

    scenes: List[Dict[str, Any]] = []

    for i in range(len(cuts) - 1):
        c_start = cuts[i]
        c_end = cuts[i + 1]
        c_dur = c_end - c_start

        if c_dur < min_clip_sec:
            continue

        # If a single cut is too long, subdivide it into max_clip_sec chunks
        sub_start = c_start
        while sub_start + min_clip_sec <= c_end:
            sub_dur = min(max_clip_sec, c_end - sub_start)
            scene_info = score_scene(video_path, sub_start, sub_dur, mode=mode)
            scenes.append(scene_info)
            sub_start += sub_dur

    # Fallback if no cuts detected
    if not scenes:
        step = 4.0
        cur = 0.0
        while cur + 2.0 <= analyze_dur:
            dur = min(step, analyze_dur - cur)
            scenes.append(score_scene(video_path, cur, dur, mode=mode))
            cur += dur

    return scenes
