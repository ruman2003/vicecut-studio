"""Autonomous Travel Cinematics Pipeline Runner for ViceCut Studio.

Executes end-to-end production for pure landscape & nature travel reels:
  Scout Footage / Direct URL -> Ingest -> Scene AI Analysis -> Person/Face Removal -> B-Roll Edit -> QC -> Publish

Usage:
  python ops/run_travel.py --destination "Kashmir" --test
  python ops/run_travel.py --destination "Kashmir" --url "https://www.youtube.com/watch?v=..." --batch 5 --test
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
import os
import re
import sys

# Ensure vicecut-studio root is on sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from studio.editor.travel_editor import edit_travel_reel
from studio.intelligence.scene_analyzer import analyze_scenes
from studio.intelligence.scout import download_video, find_travel_videos
from studio.publisher.alerts import send_alert, send_success_summary
from studio.publisher.instagram import publish_reel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("ops.run_travel")


def save_checkpoint(stage: str, data: dict) -> None:
    """Save execution checkpoint to data/queue/."""
    queue_dir = os.path.join(PROJECT_ROOT, "data", "queue")
    os.makedirs(queue_dir, exist_ok=True)
    cp_path = os.path.join(queue_dir, "checkpoint_travel.json")
    payload = {
        "pipeline": "travel",
        "stage": stage,
        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "data": data,
    }
    with open(cp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def generate_travel_caption(destination: str) -> str:
    """Generate engaging Instagram caption for travel reels."""
    clean_tag = re.sub(r"[^a-zA-Z0-9]", "", destination).lower()
    return (
        f"🏔️ Pure Cinematic Perspective: {destination.upper()}\n\n"
        f"Untouched nature, aerial landscapes, and pure tranquility. 4K B-Roll edit.\n\n"
        f"Save this reel for your travel bucket list! ✈️\n\n"
        f"•\n•\n•\n"
        f"#{clean_tag} #travelgram #cinematictravel #naturephotography #broll #wanderlust #landscape4k #earthfocus #exploremore"
    )


def run_travel_pipeline(
    destination: str,
    test_mode: bool = False,
    source_video: str | None = None,
    youtube_url: str | None = None,
    music_path: str | None = None,
    batch_count: int = 1,
) -> dict:
    """Execute the full autonomous travel B-roll pipeline."""
    logger.info(f"=== Starting ViceCut Travel Studio Pipeline: '{destination}' (Batch: {batch_count}) ===")
    save_checkpoint("start", {"destination": destination, "url": youtube_url})

    downloads_dir = os.path.join(PROJECT_ROOT, "data", "downloads")
    renders_dir = os.path.join(PROJECT_ROOT, "data", "renders")
    os.makedirs(downloads_dir, exist_ok=True)
    os.makedirs(renders_dir, exist_ok=True)

    stage = "scout"
    slug = re.sub(r"[^a-zA-Z0-9_]", "_", destination).lower()

    try:
        # STEP 1: Ingest via local file, direct YouTube URL, or scout
        if source_video and os.path.isfile(source_video):
            logger.info(f"Using supplied source video: {source_video}")
            video_file = source_video
        elif youtube_url:
            stage = "download"
            logger.info(f"Using direct YouTube URL: {youtube_url}")
            target_name = f"travel_source_{slug}_{int(datetime.datetime.now().timestamp())}.mp4"
            video_file = download_video(youtube_url, downloads_dir, output_filename=target_name)
            if not video_file or not os.path.isfile(video_file):
                raise RuntimeError(f"Failed to download video from {youtube_url}")
        else:
            logger.info(f"Scouting YouTube cinematic footage for '{destination}'...")
            candidates = find_travel_videos(destination, max_results=5)
            if not candidates:
                raise RuntimeError(f"No suitable travel footage found for '{destination}'.")

            top_candidate = candidates[0]
            logger.info(f"Top candidate selected: '{top_candidate['title']}' (Score: {top_candidate['score']})")

            # STEP 2: Download Footage
            stage = "download"
            target_name = f"travel_source_{slug}.mp4"
            video_file = download_video(top_candidate["url"], downloads_dir, output_filename=target_name)
            if not video_file or not os.path.isfile(video_file):
                raise RuntimeError(f"Failed to download travel footage from {top_candidate['url']}.")

        save_checkpoint("ingested", {"video_file": video_file})

        # STEP 3: Scene AI Analysis & B-Roll Filtering
        stage = "analyze"
        logger.info("Analyzing video scenes for optimal scenic lighting and composition...")
        scenes = analyze_scenes(video_file, mode="travel", min_clip_sec=2.5, max_clip_sec=6.0, max_total_analyze_sec=300.0)
        logger.info(f"Detected {len(scenes)} candidate scenes.")
        save_checkpoint("analyzed", {"scene_count": len(scenes)})

        # STEP 4: Render B-Roll Reel(s) (Supports multi-batch generation for 1-hour videos)
        stage = "render"
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        produced_reels = []

        batch_size = max(1, min(batch_count, 15))
        chunk_len = max(1, len(scenes) // batch_size) if scenes else 1

        for b_idx in range(batch_size):
            part_suffix = f"_part{b_idx+1}" if batch_size > 1 else ""
            output_reel = os.path.join(renders_dir, f"travel_{slug}_{timestamp}{part_suffix}.mp4")
            sub_scenes = scenes[b_idx * chunk_len : (b_idx + 1) * chunk_len] if scenes else []

            logger.info(f"Editing pure B-roll 1080x1920 reel ({b_idx+1}/{batch_size}) to: {output_reel}")
            render_result = edit_travel_reel(
                source_video_path=video_file,
                scene_list=sub_scenes or scenes,
                output_path=output_reel,
                destination_name=f"{destination} {part_suffix}".strip(),
                music_path=music_path,
            )
            produced_reels.append({"path": output_reel, "result": render_result})

        output_reel = produced_reels[0]["path"]
        render_result = produced_reels[0]["result"]

        if not render_result.get("is_valid"):
            logger.warning(f"Travel QC flagged warnings: {render_result}")

        save_checkpoint("rendered", {"reels": produced_reels})

        # STEP 5: Publish or Test Mode Ingest
        stage = "publish"
        caption = generate_travel_caption(destination)
        if test_mode:
            logger.info(f"Executing in TEST MODE (--test enabled). {len(produced_reels)} reel(s) saved without publishing.")
            pub_result = {
                "status": "test_mode_saved",
                "video_path": output_reel,
                "all_reels": [r["path"] for r in produced_reels],
                "caption": caption,
                "account_type": "travel",
            }
        else:
            pub_result = publish_reel(
                video_path=output_reel,
                caption=caption,
                account_type="travel",
            )

        # STEP 6: Notification Summary
        send_success_summary("travel", output_reel, caption, render_result)
        save_checkpoint("completed", {"publish": pub_result, "render": render_result, "total_reels": len(produced_reels)})

        logger.info(f"=== Travel Studio Pipeline Completed Successfully ({len(produced_reels)} reels generated) ===")
        return {
            "status": "success",
            "reel_path": output_reel,
            "all_reels": [r["path"] for r in produced_reels],
            "render_metrics": render_result,
            "publish_result": pub_result,
        }

    except Exception as exc:
        logger.error(f"Pipeline failed at stage '{stage}': {exc}", exc_info=True)
        send_alert(
            subject=f"Travel Pipeline Failure at [{stage}]",
            body=f"Failed processing travel destination '{destination}'.\n\nError: {exc}",
            level="ERROR",
            details={"stage": stage, "destination": destination},
        )
        save_checkpoint("failed", {"stage": stage, "error": str(exc)})
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="ViceCut Studio - Autonomous Travel Pipeline")
    parser.add_argument("--destination", type=str, default="Kashmir", help="Destination name")
    parser.add_argument("--url", type=str, default=None, help="Direct YouTube URL to bypass search scout")
    parser.add_argument("--test", action="store_true", help="Run in test mode (no live publishing)")
    parser.add_argument("--source", type=str, default=None, help="Local video file path to bypass YouTube download")
    parser.add_argument("--music", type=str, default=None, help="Background music audio file")
    parser.add_argument("--batch", type=int, default=1, help="Generate N distinct reels from long source video (e.g. 5, 10)")

    args = parser.parse_args()

    try:
        run_travel_pipeline(
            destination=args.destination,
            test_mode=args.test,
            source_video=args.source,
            youtube_url=args.url,
            music_path=args.music,
            batch_count=args.batch,
        )
    except Exception:
        sys.exit(1)


if __name__ == "__main__":
    main()
