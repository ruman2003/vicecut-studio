"""YouTube Intelligence Scout for ViceCut Studio.

Scouts high-quality movie trailers/clips and cinematic travel footage using yt-dlp.
Scores videos based on relevance, duration, resolution, and visual suitability.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def _get_ytdl_search_results(query: str, max_results: int = 10) -> List[Dict[str, Any]]:
    """Extract video entries via yt-dlp without downloading."""
    try:
        import yt_dlp
    except ImportError:
        logger.error("yt-dlp is not installed. Run: pip install yt-dlp")
        return []

    ydl_opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True,
        "default_search": f"ytsearch{max_results}",
        "ignoreerrors": True,
        "no_warnings": True,
    }

    results: List[Dict[str, Any]] = []
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            search_query = f"ytsearch{max_results}:{query}"
            info = ydl.extract_info(search_query, download=False)
            if not info:
                return []
            entries = info.get("entries") or []
            for entry in entries:
                if entry and isinstance(entry, dict):
                    results.append(entry)
    except Exception as exc:
        logger.warning(f"Error querying yt-dlp for '{query}': {exc}")

    return results


def _score_movie_clip(entry: Dict[str, Any], query: str) -> float:
    """Score a candidate movie video based on official trailer indicators and duration."""
    score = 50.0
    title = (entry.get("title") or "").lower()
    uploader = (entry.get("uploader") or entry.get("channel") or "").lower()
    duration = entry.get("duration") or 0
    views = entry.get("view_count") or 0

    # Trailer sweet spot: 60s to 240s
    if 60 <= duration <= 210:
        score += 25.0
    elif 30 <= duration <= 360:
        score += 15.0
    elif duration > 600:
        score -= 20.0
    elif duration < 20:
        score -= 30.0

    # Official / studio signals
    official_keywords = ["official trailer", "teaser", "main trailer", "official teaser", "4k trailer"]
    if any(k in title for k in official_keywords):
        score += 20.0

    studio_keywords = ["warner", "marvel", "paramount", "sony", "universal", "a24", "lionsgate", "disney", "pictures"]
    if any(k in uploader for k in studio_keywords) or any(k in title for k in studio_keywords):
        score += 15.0

    # Penalize reactions, reviews, breakdown, commentary
    junk_keywords = ["reaction", "review", "explained", "breakdown", "ending", "interview", "podcast", "vlog"]
    if any(j in title for j in junk_keywords):
        score -= 40.0

    # View count boost (log-scale proxy)
    if views > 1_000_000:
        score += 15.0
    elif views > 100_000:
        score += 8.0

    return max(0.0, min(100.0, score))


def _score_travel_video(entry: Dict[str, Any], query: str) -> float:
    """Score a candidate travel video based on scenic B-roll indicators."""
    score = 50.0
    title = (entry.get("title") or "").lower()
    duration = entry.get("duration") or 0
    views = entry.get("view_count") or 0

    # Prefer long scenic videos for rich B-roll harvesting: 5 mins to 60+ mins
    if duration >= 1800:  # 30+ min
        score += 25.0
    elif duration >= 600:  # 10+ min
        score += 20.0
    elif duration >= 180:  # 3+ min
        score += 10.0
    elif duration < 60:
        score -= 25.0

    # Scenic keywords
    scenic_keywords = ["4k", "drone", "cinematic", "scenic", "landscape", "walking tour", "nature", "relaxing", "aerial", "8k"]
    matched_keywords = sum(1 for kw in scenic_keywords if kw in title)
    score += min(25.0, matched_keywords * 6.0)

    # Penalize talking heads, vlogs, budget guides, top 10 lists
    talk_keywords = ["vlog", "budget", "tips", "how to travel", "review", "scam", "q&a", "my experience"]
    if any(k in title for k in talk_keywords):
        score -= 30.0

    if views > 200_000:
        score += 10.0
    elif views > 50_000:
        score += 5.0

    return max(0.0, min(100.0, score))


def find_movie_clips(movie_name: str, max_results: int = 10) -> List[Dict[str, Any]]:
    """Scout movie trailers and high-impact clips for a given movie title.

    Args:
        movie_name: Name of the movie (e.g. 'Oppenheimer', 'Gladiator II')
        max_results: Max candidate videos to return

    Returns:
        Sorted list of candidates with metadata and suitability scores.
    """
    clean_name = movie_name.strip()
    queries = [
        f"{clean_name} official trailer 4k",
        f"{clean_name} official trailer",
        f"{clean_name} teaser trailer",
    ]

    candidates: Dict[str, Dict[str, Any]] = {}

    for q in queries:
        entries = _get_ytdl_search_results(q, max_results=max_results)
        for e in entries:
            vid = e.get("id") or e.get("url")
            if not vid or vid in candidates:
                continue

            webpage_url = e.get("webpage_url") or e.get("url") or f"https://www.youtube.com/watch?v={vid}"
            if not webpage_url.startswith("http"):
                webpage_url = f"https://www.youtube.com/watch?v={vid}"

            score = _score_movie_clip(e, clean_name)
            candidates[vid] = {
                "id": vid,
                "title": e.get("title", ""),
                "url": webpage_url,
                "duration": e.get("duration", 0),
                "views": e.get("view_count", 0),
                "uploader": e.get("uploader", ""),
                "score": round(score, 2),
                "type": "movie_trailer",
            }

    sorted_candidates = sorted(candidates.values(), key=lambda x: x["score"], reverse=True)
    return sorted_candidates[:max_results]


def find_travel_videos(destination: str, max_results: int = 10) -> List[Dict[str, Any]]:
    """Scout cinematic travel footage and scenic B-roll sources for a destination.

    Args:
        destination: Name of the place/region (e.g. 'Kashmir', 'Switzerland', 'Banff')
        max_results: Max candidate videos to return

    Returns:
        Sorted list of candidate videos with metadata and suitability scores.
    """
    clean_dest = destination.strip()
    queries = [
        f"{clean_dest} cinematic 4k drone landscape",
        f"{clean_dest} 4k walking tour nature scenic",
        f"{clean_dest} travel documentary b-roll 4k",
    ]

    candidates: Dict[str, Dict[str, Any]] = {}

    for q in queries:
        entries = _get_ytdl_search_results(q, max_results=max_results)
        for e in entries:
            vid = e.get("id") or e.get("url")
            if not vid or vid in candidates:
                continue

            webpage_url = e.get("webpage_url") or e.get("url") or f"https://www.youtube.com/watch?v={vid}"
            if not webpage_url.startswith("http"):
                webpage_url = f"https://www.youtube.com/watch?v={vid}"

            score = _score_travel_video(e, clean_dest)
            candidates[vid] = {
                "id": vid,
                "title": e.get("title", ""),
                "url": webpage_url,
                "duration": e.get("duration", 0),
                "views": e.get("view_count", 0),
                "uploader": e.get("uploader", ""),
                "score": round(score, 2),
                "type": "travel_scenic",
            }

    sorted_candidates = sorted(candidates.values(), key=lambda x: x["score"], reverse=True)
    return sorted_candidates[:max_results]


def download_video(
    video_url: str,
    output_dir: str,
    output_filename: Optional[str] = None,
    max_duration_sec: int = 900,
    download_section_sec: Optional[int] = 300,
) -> Optional[str]:
    """Download a video up to 1080p using yt-dlp.

    Args:
        video_url: YouTube video URL
        output_dir: Destination directory
        output_filename: Optional custom filename (e.g. source.mp4)
        max_duration_sec: If video is longer than this, use section download
        download_section_sec: Download only the first N seconds for long videos (saves GBs of bandwidth)

    Returns:
        Path to downloaded file or None on failure.
    """
    try:
        import yt_dlp
    except ImportError:
        logger.error("yt-dlp not installed")
        return None

    os.makedirs(output_dir, exist_ok=True)
    out_tmpl = (
        os.path.join(output_dir, output_filename)
        if output_filename
        else os.path.join(output_dir, "%(id)s.%(ext)s")
    )

    ydl_opts = {
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "outtmpl": out_tmpl,
        "merge_output_format": "mp4",
        "quiet": False,
        "no_warnings": True,
        "retries": 3,
        "socket_timeout": 30,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            # Check duration first
            info = ydl.extract_info(video_url, download=False)
            if info:
                duration = info.get("duration") or 0
                if max_duration_sec and duration > max_duration_sec and download_section_sec:
                    logger.info(f"Video duration is {duration}s (> {max_duration_sec}s). Downloading optimized {download_section_sec}s segment for B-roll harvest.")
                    ydl_opts["download_ranges"] = yt_dlp.utils.download_range_func(None, [(0, download_section_sec)])

            # Re-initialize with range opts if applied
            with yt_dlp.YoutubeDL(ydl_opts) as download_ydl:
                res = download_ydl.download([video_url])

            if res == 0:
                # Find the produced file
                if output_filename and os.path.exists(os.path.join(output_dir, output_filename)):
                    return os.path.join(output_dir, output_filename)
                vid = info.get("id") if info else "video"
                expected = os.path.join(output_dir, f"{vid}.mp4")
                if os.path.exists(expected):
                    return expected
                # Check directory for latest mp4 by modification time
                mp4_files = [os.path.join(output_dir, f) for f in os.listdir(output_dir) if f.endswith(".mp4")]
                if mp4_files:
                    return max(mp4_files, key=os.path.getmtime)
    except Exception as exc:
        logger.error(f"Failed to download video {video_url}: {exc}")

    return None
