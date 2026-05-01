"""
Image Generator — creates social media images using Pollinations.ai (FLUX model).
Completely free. No API key. No account. No cost ever.

Usage: just call generate_image() — no credentials required.
"""

import hashlib
import requests
from pathlib import Path
from urllib.parse import quote

# Platform → (width, height)
PLATFORM_SIZES = {
    "instagram": (1024, 1024),   # square
    "facebook":  (1024, 1024),   # square
    "pinterest": (1024, 1792),   # 2:3 portrait
    "youtube":   (1792, 1024),   # 16:9 thumbnail
    "default":   (1024, 1024),
}


def generate_image(
    brand_slug: str,
    prompt: str,
    output_path: Path,
    platform: str = "instagram",
    quality: str = "standard",   # kept for API compatibility, unused here
) -> Path:
    """
    Generate image via Pollinations.ai (FLUX). Returns path to saved file.
    Free — no API key required.
    """
    width, height = PLATFORM_SIZES.get(platform, PLATFORM_SIZES["default"])

    # Deterministic seed from prompt so re-runs produce consistent images
    seed = int(hashlib.md5(prompt.encode()).hexdigest()[:8], 16) % 99999

    encoded_prompt = quote(prompt)
    url = (
        f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        f"?width={width}&height={height}&seed={seed}&model=flux&nologo=true&enhance=true"
    )

    r = requests.get(url, timeout=120)
    if not r.ok:
        raise RuntimeError(f"Pollinations.ai error ({r.status_code}): {r.text[:200]}")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(r.content)

    return output_path
