"""
HeyGen API client — AI avatar video generation.
Free tier: 3 videos/month (3 min each, watermarked).
Used for Instagram Reels, YouTube Shorts, and TikTok.

Brand-specific credentials: HEYGEN_API_KEY in brands/{slug}/.env
"""

import os
import time
import requests
from dotenv import dotenv_values


BASE = "https://api.heygen.com"


def _get_key(brand_slug: str) -> str:
    brand_env = dotenv_values(f"brands/{brand_slug}/.env")
    key = brand_env.get("HEYGEN_API_KEY")
    if not key:
        raise ValueError(f"HEYGEN_API_KEY not set in brands/{brand_slug}/.env")
    return key


def generate_avatar_video(
    brand_slug: str,
    avatar_id: str,
    voice_id: str,
    script: str,
    ratio: str = "9:16",
    resolution: str = "1080p",
    background_color: str = "#FFFFFF",
) -> dict:
    """
    Submit a video generation job to HeyGen.
    Returns the video_id to poll for status.
    """
    key = _get_key(brand_slug)

    payload = {
        "video_inputs": [{
            "character": {
                "type": "avatar",
                "avatar_id": avatar_id,
                "avatar_style": "normal",
            },
            "voice": {
                "type": "text",
                "input_text": script,
                "voice_id": voice_id,
            },
            "background": {
                "type": "color",
                "value": background_color,
            },
        }],
        "aspect_ratio": ratio,
        "test": False,
    }

    r = requests.post(
        f"{BASE}/v2/video/generate",
        headers={"X-Api-Key": key, "Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )

    if not r.ok:
        raise RuntimeError(f"HeyGen generate failed: {r.status_code} {r.text}")

    return r.json().get("data", {})


def wait_for_video(brand_slug: str, video_id: str, max_wait_seconds: int = 600) -> str:
    """
    Poll HeyGen until video is ready. Returns the download URL.
    Raises RuntimeError if failed or timed out.
    """
    key = _get_key(brand_slug)
    elapsed = 0
    poll_interval = 15

    while elapsed < max_wait_seconds:
        r = requests.get(
            f"{BASE}/v1/video_status.get?video_id={video_id}",
            headers={"X-Api-Key": key},
            timeout=30,
        )
        if r.ok:
            data = r.json().get("data", {})
            status = data.get("status")
            if status == "completed":
                return data.get("video_url", "")
            if status == "failed":
                raise RuntimeError(f"HeyGen video {video_id} failed: {data.get('error')}")

        time.sleep(poll_interval)
        elapsed += poll_interval

    raise RuntimeError(f"HeyGen video {video_id} timed out after {max_wait_seconds}s")


def list_avatars(brand_slug: str) -> list:
    """Return list of available avatars for this account."""
    key = _get_key(brand_slug)
    r = requests.get(
        f"{BASE}/v2/avatars",
        headers={"X-Api-Key": key},
        timeout=30,
    )
    return r.json().get("data", {}).get("avatars", []) if r.ok else []
