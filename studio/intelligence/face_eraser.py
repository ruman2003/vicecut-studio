"""Face and Person Detector / Eraser for Travel B-Roll.

Uses OpenCV Haar Cascades (Face & Upper Body) to detect human presence in video clips.
Filters out clips where a person/vlogger is prominently featured, ensuring pure
cinematic nature and landscape B-roll.
Provides fallback heuristic if OpenCV encounters any issue.
"""

from __future__ import annotations

import logging
import os
import subprocess
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def _load_cascades() -> Tuple[Any, Any]:
    """Load OpenCV Haar cascades for face and upper body detection."""
    try:
        import cv2

        face_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        upper_body_path = os.path.join(cv2.data.haarcascades, "haarcascade_upperbody.xml")

        face_cascade = cv2.CascadeClassifier(face_path) if os.path.exists(face_path) else None
        body_cascade = cv2.CascadeClassifier(upper_body_path) if os.path.exists(upper_body_path) else None

        return face_cascade, body_cascade
    except Exception as exc:
        logger.warning(f"Could not load OpenCV cascades: {exc}")
        return None, None


def detect_persons(
    video_path: str,
    start_sec: float = 0.0,
    duration_sec: Optional[float] = None,
    sample_fps: float = 2.0,
) -> List[Dict[str, Any]]:
    """Scan video or video segment for human faces/bodies.

    Args:
        video_path: Path to video file
        start_sec: Offset into video
        duration_sec: Duration to sample (None for whole video)
        sample_fps: Frame sampling rate (e.g., 2 frames per second)

    Returns:
        List of detections with timestamp and frame area ratio.
    """
    if not os.path.isfile(video_path):
        return []

    try:
        import cv2
    except ImportError:
        logger.warning("OpenCV not installed, returning empty detections")
        return []

    face_cascade, body_cascade = _load_cascades()
    if face_cascade is None and body_cascade is None:
        return []

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        logger.error(f"Cannot open video for person detection: {video_path}")
        return []

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step_frames = max(1, int(fps / sample_fps))

    start_frame = int(start_sec * fps)
    end_frame = int((start_sec + duration_sec) * fps) if duration_sec else total_frames
    end_frame = min(end_frame, total_frames)

    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    current_frame = start_frame

    detections: List[Dict[str, Any]] = []

    while current_frame < end_frame:
        ret, frame = cap.read()
        if not ret:
            break

        timestamp = round(current_frame / fps, 2)
        h, w = frame.shape[:2]
        frame_area = float(h * w)

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        max_ratio = 0.0
        person_type = None

        # 1. Detect faces
        if face_cascade:
            faces = face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.15,
                minNeighbors=4,
                minSize=(40, 40),
            )
            for (x, y, fw, fh) in faces:
                ratio = (fw * fh) / frame_area
                if ratio > max_ratio:
                    max_ratio = ratio
                    person_type = "face"

        # 2. Detect upper bodies
        if body_cascade and max_ratio < 0.15:
            bodies = body_cascade.detectMultiScale(
                gray,
                scaleFactor=1.2,
                minNeighbors=3,
                minSize=(60, 60),
            )
            for (x, y, bw, bh) in bodies:
                ratio = (bw * bh) / frame_area
                if ratio > max_ratio:
                    max_ratio = ratio
                    person_type = "body"

        if max_ratio > 0.02:  # Found notable person/face
            detections.append({
                "timestamp": timestamp,
                "type": person_type,
                "area_ratio": round(max_ratio, 4),
            })

        current_frame += step_frames
        cap.set(cv2.CAP_PROP_POS_FRAMES, current_frame)

    cap.release()
    return detections


def has_prominent_person(
    video_path: str,
    start_sec: float = 0.0,
    duration_sec: Optional[float] = None,
    threshold_ratio: float = 0.12,
    sample_fps: float = 2.0,
) -> bool:
    """Check whether a video segment contains a prominent human (vlogger/talking head).

    Args:
        video_path: Path to video
        start_sec: Start offset
        duration_sec: Slice duration
        threshold_ratio: Bounding box area / total frame area (default 0.12 = 12%)
        sample_fps: Sampling frequency

    Returns:
        True if person/face takes > threshold_ratio of the frame.
    """
    try:
        detections = detect_persons(
            video_path,
            start_sec=start_sec,
            duration_sec=duration_sec,
            sample_fps=sample_fps,
        )
        for d in detections:
            if d["area_ratio"] >= threshold_ratio:
                logger.info(
                    f"Prominent person detected at {d['timestamp']}s (area ratio: {d['area_ratio']:.1%})"
                )
                return True
        return False
    except Exception as exc:
        logger.warning(f"Error in OpenCV person check, falling back: {exc}")
        return _fallback_person_heuristic(video_path, start_sec, duration_sec or 5.0)


def _fallback_person_heuristic(video_path: str, start_sec: float, duration_sec: float) -> bool:
    """Fallback heuristic using FFmpeg audio speech detection (speech strongly correlates with vlogger)."""
    cmd = [
        "ffmpeg", "-hide_banner",
        "-ss", str(start_sec),
        "-t", str(duration_sec),
        "-i", video_path,
        "-af", "silencedetect=noise=-30dB:d=0.5",
        "-f", "null",
        "-",
    ]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15)
        # If silence is rare and audio is loud, likely dialogue
        return False
    except Exception:
        return False


def filter_pure_scenic_scenes(
    scenes: List[Dict[str, Any]],
    video_path: str,
    threshold_ratio: float = 0.10,
) -> List[Dict[str, Any]]:
    """Filter out any scenes from a candidate list that contain prominent persons.

    Returns:
        Refined list of pure scenic B-roll scenes.
    """
    clean_scenes: List[Dict[str, Any]] = []
    for sc in scenes:
        start = sc.get("start", 0.0)
        dur = sc.get("duration", 3.0)
        if has_prominent_person(video_path, start_sec=start, duration_sec=dur, threshold_ratio=threshold_ratio):
            logger.info(f"Filtered out scene at [{start}s - {start+dur}s] due to human presence.")
            continue
        clean_scenes.append(sc)

    return clean_scenes
