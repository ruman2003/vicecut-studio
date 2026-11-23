"""Core FFmpeg Video Editing Engine for ViceCut Studio.

Provides robust, production-grade video processing utilities:
- Vertical 9:16 canvas synthesis with blurred background fill
- Precise frame-accurate sub-clip extraction
- Audio stripping & copyright-safe soundtrack replacement
- Dynamic text overlays / kinetic caption burns
- Multi-clip seamless concatenation and outro card integration
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)


def run_ff(*args: Union[str, List[str]], timeout: int = 300) -> Tuple[int, str, str]:
    """Execute FFmpeg command safely with automatic argument flattening and timeout."""
    flat_args: List[str] = ["ffmpeg", "-hide_banner", "-y"]
    for a in args:
        if isinstance(a, (list, tuple)):
            flat_args.extend(str(item) for item in a)
        else:
            flat_args.append(str(a))

    try:
        proc = subprocess.run(
            flat_args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        if proc.returncode != 0:
            logger.warning(f"FFmpeg returned code {proc.returncode}: {proc.stderr[-400:]}")
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        logger.error(f"FFmpeg timed out after {timeout} seconds.")
        return -1, "", "TIMEOUT"
    except Exception as exc:
        logger.error(f"FFmpeg subprocess failed: {exc}")
        return -1, "", str(exc)


def probe_video(video_path: str) -> Dict[str, Any]:
    """Inspect video properties via ffprobe (duration, dimensions, fps, audio presence)."""
    default_meta = {
        "duration": 0.0,
        "width": 0,
        "height": 0,
        "has_audio": False,
        "fps": 30.0,
    }

    if not os.path.isfile(video_path):
        logger.error(f"File not found: {video_path}")
        return default_meta

    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_streams",
        "-show_format",
        "-of", "json",
        video_path,
    ]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        if proc.returncode != 0:
            return default_meta

        data = json.loads(proc.stdout)
        streams = data.get("streams", [])
        format_info = data.get("format", {})

        duration = float(format_info.get("duration", 0.0))
        width = 0
        height = 0
        fps = 30.0
        has_audio = False

        for st in streams:
            codec_type = st.get("codec_type")
            if codec_type == "video" and width == 0:
                width = int(st.get("width", 0))
                height = int(st.get("height", 0))
                if duration == 0.0 and "duration" in st:
                    try:
                        duration = float(st["duration"])
                    except (ValueError, TypeError):
                        pass

                r_fps = st.get("r_frame_rate", "30/1")
                if "/" in r_fps:
                    num, den = r_fps.split("/")
                    fps = round(float(num) / max(1.0, float(den)), 2)
            elif codec_type == "audio":
                has_audio = True

        return {
            "duration": round(duration, 2),
            "width": width,
            "height": height,
            "has_audio": has_audio,
            "fps": fps,
        }
    except Exception as exc:
        logger.warning(f"ffprobe failed for {video_path}: {exc}")
        return default_meta


def measure_quality(video_path: str, start: float, duration: float) -> Dict[str, float]:
    """Measure motion score, average brightness, and visual stability score."""
    cmd = [
        "ffmpeg", "-hide_banner",
        "-ss", str(start),
        "-t", str(duration),
        "-i", video_path,
        "-vf", "signalstats",
        "-f", "null",
        "-",
    ]
    _, _, stderr = run_ff(cmd, timeout=30)

    yavg_vals = [float(m.group(1)) for m in re.finditer(r"YAVG=([0-9]+(?:\.[0-9]+)?)", stderr)]
    avg_luma = sum(yavg_vals) / len(yavg_vals) if yavg_vals else 100.0

    # Motion proxy: standard deviation of luma differences across frames
    if len(yavg_vals) > 2:
        diffs = [abs(yavg_vals[i] - yavg_vals[i - 1]) for i in range(1, len(yavg_vals))]
        motion_score = min(100.0, (sum(diffs) / len(diffs)) * 12.0)
    else:
        motion_score = 45.0

    # Stability score: optimal motion is between 20 and 60
    if 20.0 <= motion_score <= 65.0:
        stability_score = 90.0
    elif motion_score < 10.0:
        stability_score = 40.0  # static image
    else:
        stability_score = 60.0  # shaky cam

    return {
        "motion_score": round(motion_score, 2),
        "brightness": round(avg_luma, 2),
        "stability_score": round(stability_score, 2),
    }


def extract_clip(
    src: str,
    start: float,
    duration: float,
    output: str,
    strip_audio: bool = False,
) -> bool:
    """Extract a frame-accurate clip segment."""
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    cmd = [
        "-ss", str(start),
        "-t", str(duration),
        "-i", src,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
    ]
    if strip_audio:
        cmd.append("-an")
    else:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])

    cmd.append(output)
    code, _, _ = run_ff(cmd)
    return code == 0 and os.path.exists(output) and os.path.getsize(output) > 1000


def make_vertical_1080(src: str, output: str) -> bool:
    """Convert any video (e.g. 16:9 widescreen) to 1080x1920 (9:16) with blurred background fill."""
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)

    # Filter creates a zoomed & blurred 1080x1920 background, then overlays scaled foreground (ensuring even dimensions)
    filter_complex = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[bg];"
        "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2[v]"
    )

    cmd = [
        "-i", src,
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
    ]

    meta = probe_video(src)
    if meta.get("has_audio"):
        cmd.extend(["-map", "0:a?", "-c:a", "aac", "-b:a", "192k"])

    cmd.append(output)
    code, _, _ = run_ff(cmd, timeout=240)
    return code == 0 and os.path.exists(output) and os.path.getsize(output) > 1000


def remove_audio(src: str, output: str) -> bool:
    """Strip all audio tracks from video (essential for copyright safety)."""
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    cmd = [
        "-i", src,
        "-c:v", "copy",
        "-an",
        output,
    ]
    code, _, _ = run_ff(cmd)
    return code == 0 and os.path.exists(output)


def add_music_track(
    video: str,
    music_path: str,
    output: str,
    volume: float = 0.8,
    fade_out_sec: float = 2.0,
) -> bool:
    """Mix or replace audio with a background music track, trimming to video duration."""
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    meta = probe_video(video)
    dur = meta.get("duration", 15.0)

    # Loop music if shorter than video, apply volume and fade-out
    fade_start = max(0.0, dur - fade_out_sec)
    af_filter = f"volume={volume},afade=t=in:ss=0:d=1.0,afade=t=out:st={fade_start}:d={fade_out_sec}"

    cmd = [
        "-i", video,
        "-stream_loop", "-1",
        "-i", music_path,
        "-c:v", "copy",
        "-filter:a", af_filter,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-t", str(dur),
        "-shortest",
        output,
    ]
    code, _, _ = run_ff(cmd)
    return code == 0 and os.path.exists(output)


def _get_font_arg() -> str:
    """Return platform-appropriate fontfile argument for FFmpeg drawtext."""
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for p in candidates:
        if os.path.exists(p):
            escaped = p.replace(":", r"\:")
            return f":fontfile='{escaped}'"
    return ""


def add_captions(
    video: str,
    captions_list: List[Dict[str, Any]],
    output: str,
    font_color: str = "white",
    border_color: str = "black",
) -> bool:
    """Burn text overlays onto video using FFmpeg drawtext filter.

    captions_list item:
    {
        'text': 'KASHMIR',
        'start': 0.0,
        'end': 4.0,
        'fontsize': 56,
        'y_pos': 'h*0.8' # or 'h*0.5', etc.
    }
    """
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)

    if not captions_list:
        return remove_audio(video, output)

    draw_filters = []
    font_arg = _get_font_arg()
    for cap in captions_list:
        text = (
            cap.get("text", "")
            .replace("\\", "")
            .replace("'", "")
            .replace(":", "")
            .replace("%", r"\%")
        )
        start = cap.get("start", 0.0)
        end = cap.get("end", 5.0)
        size = cap.get("fontsize", 48)
        y = cap.get("y_pos", "(h-text_h)/2")

        draw_filters.append(
            f"drawtext=text='{text}'{font_arg}:fontcolor={font_color}:fontsize={size}:"
            f"box=1:boxcolor=black@0.4:boxborderw=10:"
            f"x=(w-text_w)/2:y={y}:"
            f"enable='between(t,{start},{end})'"
        )

    vf = ",".join(draw_filters)
    cmd = [
        "-i", video,
        "-vf", vf,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "19",
        "-c:a", "copy",
        output,
    ]
    code, _, _ = run_ff(cmd)
    return code == 0 and os.path.exists(output)


def concat_clips(clip_paths: List[str], output: str) -> bool:
    """Concatenate multiple video clips smoothly using concat demuxer."""
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    valid_clips = [c for c in clip_paths if os.path.isfile(c)]
    if not valid_clips:
        logger.error("No valid clips provided for concat.")
        return False

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        list_file = f.name
        for clip in valid_clips:
            # Escape path for FFmpeg concat list
            escaped = os.path.abspath(clip).replace("\\", "/")
            f.write(f"file '{escaped}'\n")

    try:
        cmd = [
            "-f", "concat",
            "-safe", "0",
            "-i", list_file,
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "19",
            "-pix_fmt", "yuv420p",
            output,
        ]
        code, _, _ = run_ff(cmd, timeout=240)
        return code == 0 and os.path.exists(output)
    finally:
        if os.path.exists(list_file):
            try:
                os.remove(list_file)
            except OSError:
                pass


def add_outro_card(
    video: str,
    text: str = "Follow for daily cinematic edits",
    output: str = "",
    duration: float = 2.0,
) -> bool:
    """Append a clean branded outro card with fade-in to the end of the video."""
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    meta = probe_video(video)
    w = meta.get("width") or 1080
    h = meta.get("height") or 1920

    # Create temporary color card
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
        card_temp = f.name

    try:
        clean_text = (
            text.replace("\\", "")
            .replace("'", "")
            .replace(":", "")
            .replace("%", r"\%")
        )
        font_arg = _get_font_arg()
        has_audio = meta.get("has_audio", False)

        # Generate 2s black card with centered text (with matched silent audio if video has audio)
        if has_audio:
            card_cmd = [
                "-f", "lavfi",
                "-i", f"color=c=black:s={w}x{h}:d={duration}:r=30",
                "-f", "lavfi",
                "-i", f"anullsrc=r=44100:cl=stereo",
                "-vf", f"drawtext=text='{clean_text}'{font_arg}:fontcolor=white:fontsize=44:x=(w-text_w)/2:y=(h-text_h)/2",
                "-c:v", "libx264",
                "-c:a", "aac",
                "-b:a", "192k",
                "-pix_fmt", "yuv420p",
                "-t", str(duration),
                card_temp,
            ]
        else:
            card_cmd = [
                "-f", "lavfi",
                "-i", f"color=c=black:s={w}x{h}:d={duration}:r=30",
                "-vf", f"drawtext=text='{clean_text}'{font_arg}:fontcolor=white:fontsize=44:x=(w-text_w)/2:y=(h-text_h)/2",
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                card_temp,
            ]
        code, _, _ = run_ff(card_cmd)
        if code != 0:
            # Fallback: copy original
            return extract_clip(video, 0.0, meta["duration"], output)

        return concat_clips([video, card_temp], output)
    finally:
        if os.path.exists(card_temp):
            try:
                os.remove(card_temp)
            except OSError:
                pass
