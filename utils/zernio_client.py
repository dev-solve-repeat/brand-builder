"""
Zernio API client — multi-platform post scheduling and analytics.
Free tier: 20 posts/month to 15 platforms via one API key.
All social accounts connected inside Zernio dashboard first; agent uses account IDs.

Brand-specific credentials stored in brands/{slug}/.env
"""

import json
import os
import requests
from datetime import datetime, timezone
from pathlib import Path
from dotenv import dotenv_values


BASE = "https://zernio.com/api/v1"


def _get_key(brand_slug: str) -> str:
    """Load Zernio API key from brand-specific .env file."""
    brand_env = dotenv_values(f"brands/{brand_slug}/.env")
    key = brand_env.get("ZERNIO_API_KEY")
    if not key:
        raise ValueError(f"ZERNIO_API_KEY not set in brands/{brand_slug}/.env")
    return key


def _get_account_ids(brand_slug: str, platforms: list[str]) -> list[dict]:
    """Build the account_ids list from brand .env for requested platforms."""
    brand_env = dotenv_values(f"brands/{brand_slug}/.env")
    account_ids = []
    platform_map = {
        "instagram": "ZERNIO_ACCOUNT_INSTAGRAM",
        "facebook": "ZERNIO_ACCOUNT_FACEBOOK",
        "youtube": "ZERNIO_ACCOUNT_YOUTUBE",
        "linkedin": "ZERNIO_ACCOUNT_LINKEDIN",
        "twitter": "ZERNIO_ACCOUNT_TWITTER",
        "twitter_x": "ZERNIO_ACCOUNT_TWITTER",
        "pinterest": "ZERNIO_ACCOUNT_PINTEREST",
    }
    # Map internal platform names to Zernio's expected names
    zernio_name_map = {"twitter_x": "twitter"}
    for platform in platforms:
        env_key = platform_map.get(platform.lower())
        if env_key and brand_env.get(env_key):
            zernio_platform = zernio_name_map.get(platform.lower(), platform.lower())
            account_ids.append({"platform": zernio_platform, "accountId": brand_env[env_key]})
    return account_ids


def schedule_post(
    brand_slug: str,
    caption: str,
    platforms: list[str],
    scheduled_utc: str,
    post_id: str,
    media_url: str = None,
) -> dict:
    """
    Schedule a post via Zernio API.

    scheduled_utc: ISO format UTC string e.g. "2025-01-06T14:00:00Z"
    Returns the Zernio API response dict.
    """
    key = _get_key(brand_slug)
    account_ids = _get_account_ids(brand_slug, platforms)

    if not account_ids:
        raise ValueError(f"No Zernio account IDs configured for platforms: {platforms}")

    payload = {
        "content": caption,
        "platforms": account_ids,
        "scheduledFor": scheduled_utc,
        "timezone": "UTC",
    }
    if media_url:
        media_type = "video" if any(media_url.lower().endswith(ext) for ext in (".mp4", ".mov", ".avi", ".webm")) else "image"
        payload["mediaItems"] = [{"url": media_url, "type": media_type}]

    r = requests.post(
        f"{BASE}/posts",
        headers={"Authorization": f"Bearer {key}"},
        json=payload,
        timeout=30,
    )

    result = r.json() if r.content else {}
    if not r.ok:
        raise ValueError(f"Zernio API error ({r.status_code}): {result.get('message', r.text[:200])}")

    status = {
        "status": "scheduled" if r.ok else "failed",
        "zernio_id": result.get("id"),
        "scheduled_for": scheduled_utc,
        "platforms": platforms,
        "error": result.get("message") if not r.ok else None,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    # Persist status alongside the post files
    status_path = Path(f"output/{brand_slug}")
    # Post ID format: BRAND-DATE-PLATFORM-TYPE-NUM so we infer platform from post_id
    platform_dir = platforms[0].lower() if platforms else "unknown"
    status_file = Path(f"output/{brand_slug}/{platform_dir}/{post_id}/status.json")
    status_file.parent.mkdir(parents=True, exist_ok=True)
    with open(status_file, "w") as f:
        json.dump(status, f, indent=2)

    return result


def get_analytics(brand_slug: str, zernio_post_id: str) -> dict:
    """Pull analytics for a published post by its Zernio post ID."""
    key = _get_key(brand_slug)
    r = requests.get(
        f"{BASE}/posts/{zernio_post_id}/analytics",
        headers={"Authorization": f"Bearer {key}"},
        timeout=30,
    )
    return r.json() if r.ok else {}


def get_scheduled_posts(brand_slug: str) -> list:
    """List all scheduled (not yet published) posts for a brand."""
    key = _get_key(brand_slug)
    r = requests.get(
        f"{BASE}/posts?status=scheduled",
        headers={"Authorization": f"Bearer {key}"},
        timeout=30,
    )
    return r.json().get("data", []) if r.ok else []
