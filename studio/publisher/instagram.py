"""Instagram Graph API Publisher for ViceCut Studio.

Handles automated Reel publishing to Instagram Business / Creator accounts:
- Multi-account routing: 'movies' and 'travel' dedicated accounts
- Full container creation, processing status polling with exponential backoff, and publishing
- Automated Test Mode: When credentials or public URLs are absent, safely persists renders
  and publishing metadata to data/renders/ for audit and local verification.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import shutil
import time
from typing import Any, Dict, Optional

import requests

logger = logging.getLogger(__name__)


def _get_account_credentials(account_type: str) -> Dict[str, Optional[str]]:
    """Retrieve Instagram Graph API credentials for the designated account pipeline."""
    acct = account_type.lower()
    if acct == "movies":
        token = os.getenv("MOVIES_IG_TOKEN") or os.getenv("IG_ACCESS_TOKEN")
        account_id = os.getenv("MOVIES_IG_ACCOUNT_ID") or os.getenv("IG_ACCOUNT_ID")
    elif acct == "travel":
        token = os.getenv("TRAVEL_IG_TOKEN") or os.getenv("IG_ACCESS_TOKEN")
        account_id = os.getenv("TRAVEL_IG_ACCOUNT_ID") or os.getenv("IG_ACCOUNT_ID")
    else:
        token = os.getenv("IG_ACCESS_TOKEN")
        account_id = os.getenv("IG_ACCOUNT_ID")

    version = os.getenv("INSTAGRAM_GRAPH_VERSION", "v19.0")
    return {
        "token": token,
        "account_id": account_id,
        "version": version,
    }


def publish_reel(
    video_path: str,
    caption: str,
    account_type: str = "movies",
    public_video_url: Optional[str] = None,
    max_retries: int = 5,
) -> Dict[str, Any]:
    """Publish a completed Reel to Instagram or store in test mode.

    Args:
        video_path: Local path to the rendered 9:16 MP4 reel
        caption: Instagram caption (hashtags, credits, hook)
        account_type: 'movies' or 'travel'
        public_video_url: Publicly accessible URL for Graph API ingest (if hosted)
        max_retries: Number of poll attempts for container processing

    Returns:
        Dict indicating status ('published', 'test_mode_saved', 'failed') with media_id or path.
    """
    creds = _get_account_credentials(account_type)
    token = creds["token"]
    account_id = creds["account_id"]
    version = creds["version"]

    # 1. Test Mode Fallback Check
    # If credentials are not configured or video is not publicly hosted, execute TEST MODE
    if not token or not account_id or not public_video_url:
        logger.info(
            f"Instagram credentials or public URL missing for '{account_type}'. Running in TEST MODE."
        )
        return _save_test_mode_render(video_path, caption, account_type)

    # 2. Instagram Graph API Reel Publishing Flow
    graph_base = f"https://graph.facebook.com/{version}"
    headers = {"User-Agent": "ViceCutStudio/1.0"}

    try:
        # Step A: Initialize Reel Container
        init_url = f"{graph_base}/{account_id}/media"
        init_payload = {
            "media_type": "REELS",
            "video_url": public_video_url,
            "caption": caption,
            "access_token": token,
        }
        res_init = requests.post(init_url, data=init_payload, headers=headers, timeout=30)
        data_init = res_init.json()

        if res_init.status_code != 200 or "id" not in data_init:
            error_msg = data_init.get("error", {}).get("message", res_init.text)
            logger.error(f"Failed to create IG reel container: {error_msg}")
            return {
                "status": "failed",
                "error": error_msg,
                "stage": "container_creation",
                "account_type": account_type,
            }

        container_id = data_init["id"]
        logger.info(f"Container created ({container_id}). Waiting for video processing...")

        # Step B: Poll Container Status with Exponential Backoff
        status_url = f"{graph_base}/{container_id}"
        is_ready = False
        delay = 5.0

        for attempt in range(max_retries):
            time.sleep(delay)
            res_status = requests.get(
                status_url,
                params={"fields": "status_code,status", "access_token": token},
                headers=headers,
                timeout=15,
            )
            data_status = res_status.json()
            code = data_status.get("status_code")

            if code == "FINISHED":
                is_ready = True
                break
            elif code in ("ERROR", "EXPIRED"):
                error_desc = data_status.get("status", "Media processing failed on Instagram servers")
                return {
                    "status": "failed",
                    "error": error_desc,
                    "stage": "media_processing",
                    "container_id": container_id,
                }

            delay = min(delay * 1.5, 30.0)

        if not is_ready:
            return {
                "status": "failed",
                "error": f"Processing timed out after {max_retries} attempts",
                "stage": "processing_timeout",
                "container_id": container_id,
            }

        # Step C: Publish the Ready Container
        pub_url = f"{graph_base}/{account_id}/media_publish"
        pub_payload = {
            "creation_id": container_id,
            "access_token": token,
        }
        res_pub = requests.post(pub_url, data=pub_payload, headers=headers, timeout=30)
        data_pub = res_pub.json()

        if res_pub.status_code == 200 and "id" in data_pub:
            media_id = data_pub["id"]
            logger.info(f"Reel successfully published! Media ID: {media_id}")
            return {
                "status": "published",
                "media_id": media_id,
                "account_type": account_type,
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
        else:
            err = data_pub.get("error", {}).get("message", res_pub.text)
            return {
                "status": "failed",
                "error": err,
                "stage": "media_publish",
                "container_id": container_id,
            }

    except Exception as exc:
        logger.error(f"Unexpected error publishing Reel: {exc}")
        return {
            "status": "failed",
            "error": str(exc),
            "stage": "network_exception",
        }


def _save_test_mode_render(video_path: str, caption: str, account_type: str) -> Dict[str, Any]:
    """Persist the rendered video and accompanying metadata to data/renders/."""
    # Find base vicecut-studio path
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    renders_dir = os.path.join(project_root, "data", "renders")
    os.makedirs(renders_dir, exist_ok=True)

    timestamp_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = f"{account_type}_{timestamp_str}"
    target_video = os.path.join(renders_dir, f"{base_name}.mp4")
    target_meta = os.path.join(renders_dir, f"{base_name}_meta.json")

    if os.path.isfile(video_path):
        shutil.copy2(video_path, target_video)
    else:
        target_video = video_path

    metadata = {
        "status": "test_mode_saved",
        "account_type": account_type,
        "video_path": target_video,
        "caption": caption,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "instruction": "Ready for live publishing once IG tokens and CDN hosting are configured.",
    }

    with open(target_meta, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    logger.info(f"TEST MODE: Reel saved to {target_video} (Meta: {target_meta})")
    return metadata
