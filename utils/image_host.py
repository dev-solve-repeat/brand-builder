"""
Image hosting — uploads local images for permanent public URLs.
Primary: Imgur anonymous upload (no account, widely accessible CDN).
Fallback 1: freeimage.host (no account, but some CDN restrictions).
Fallback 2: ImgBB (free account at https://api.imgbb.com — only if IMGBB_API_KEY is set).
"""

import base64
import requests
from pathlib import Path
from dotenv import dotenv_values

# Imgur anonymous client ID (public, no account required)
_IMGUR_CLIENT_ID = "546c25a59c58ad7"

# Public anonymous key for freeimage.host
_FREEIMAGE_PUBLIC_KEY = "6d207e02198a847aa98d0a2a901485a5"


def upload_image(brand_slug: str, image_path: Path) -> str:
    """
    Upload image to a public host. Returns permanent public URL.
    Tries Imgur first (most universally accessible), then freeimage.host, then ImgBB.
    """
    image_path = Path(image_path)
    if not image_path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    # Try Imgur first — i.imgur.com URLs are accepted everywhere
    try:
        return _upload_imgur(image_path)
    except Exception as imgur_err:
        pass

    # Fall back to freeimage.host
    try:
        return _upload_freeimage(image_path)
    except Exception as fi_err:
        # Fall back to ImgBB if configured
        brand_env = dotenv_values(f"brands/{brand_slug}/.env")
        if brand_env.get("IMGBB_API_KEY"):
            return _upload_imgbb(brand_env["IMGBB_API_KEY"], image_path)
        raise RuntimeError(
            f"All image hosts failed. Imgur: {imgur_err}, freeimage.host: {fi_err}. "
            f"Set IMGBB_API_KEY in brands/{brand_slug}/.env for another fallback."
        )


def _upload_imgur(image_path: Path) -> str:
    """Upload to Imgur anonymously. Returns direct i.imgur.com URL."""
    img_b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")
    r = requests.post(
        "https://api.imgur.com/3/image",
        headers={"Authorization": f"Client-ID {_IMGUR_CLIENT_ID}"},
        data={"image": img_b64, "type": "base64"},
        timeout=60,
    )
    if not r.ok:
        raise RuntimeError(f"Imgur HTTP {r.status_code}: {r.text[:200]}")
    result = r.json()
    if not result.get("success"):
        raise RuntimeError(f"Imgur error: {result}")
    url = result["data"]["link"]
    if not url:
        raise RuntimeError("Imgur returned empty URL")
    return url


def _upload_freeimage(image_path: Path) -> str:
    """Upload to freeimage.host using public API key. Returns permanent URL."""
    img_b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")
    r = requests.post(
        "https://freeimage.host/api/1/upload",
        data={"key": _FREEIMAGE_PUBLIC_KEY, "image": img_b64},
        timeout=60,
    )
    if not r.ok:
        raise RuntimeError(f"freeimage.host HTTP {r.status_code}: {r.text[:100]}")
    result = r.json()
    if result.get("status_code") != 200:
        raise RuntimeError(f"freeimage.host error: {result}")
    url = result["image"]["url"]
    if not url:
        raise RuntimeError("freeimage.host returned empty URL")
    return url


def _upload_imgbb(api_key: str, image_path: Path) -> str:
    """Upload to ImgBB. Returns permanent URL."""
    img_b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")
    r = requests.post(
        "https://api.imgbb.com/1/upload",
        data={"key": api_key, "image": img_b64, "name": image_path.stem},
        timeout=60,
    )
    if not r.ok:
        raise RuntimeError(f"ImgBB failed ({r.status_code}): {r.text[:200]}")
    result = r.json()
    if not result.get("success"):
        raise RuntimeError(f"ImgBB error: {result}")
    return result["data"]["url"]
