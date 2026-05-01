"""
ElevenLabs API client — AI voiceover generation.
Free tier: 10,000 characters/month.
Used for standalone voiceover tracks when not using HeyGen's built-in TTS.

Brand-specific credentials: ELEVENLABS_API_KEY in brands/{slug}/.env
"""

import os
import requests
from pathlib import Path
from dotenv import dotenv_values


BASE = "https://api.elevenlabs.io/v1"


def _get_key(brand_slug: str) -> str:
    brand_env = dotenv_values(f"brands/{brand_slug}/.env")
    key = brand_env.get("ELEVENLABS_API_KEY")
    if not key:
        raise ValueError(f"ELEVENLABS_API_KEY not set in brands/{brand_slug}/.env")
    return key


def generate_voiceover(
    brand_slug: str,
    voice_id: str,
    text: str,
    output_path: str,
    stability: float = 0.5,
    similarity_boost: float = 0.75,
) -> str:
    """
    Generate a voiceover MP3 and save it to output_path.
    Returns the saved file path.
    """
    key = _get_key(brand_slug)

    r = requests.post(
        f"{BASE}/text-to-speech/{voice_id}",
        headers={
            "xi-api-key": key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        json={
            "text": text,
            "model_id": "eleven_monolingual_v1",
            "voice_settings": {
                "stability": stability,
                "similarity_boost": similarity_boost,
            },
        },
        timeout=60,
    )

    if not r.ok:
        raise RuntimeError(f"ElevenLabs TTS failed: {r.status_code} {r.text}")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(r.content)

    return str(path)


def get_remaining_characters(brand_slug: str) -> int:
    """Return remaining free-tier character quota for this month."""
    key = _get_key(brand_slug)
    r = requests.get(
        f"{BASE}/user/subscription",
        headers={"xi-api-key": key},
        timeout=15,
    )
    if r.ok:
        data = r.json()
        limit = data.get("character_limit", 0)
        used = data.get("character_count", 0)
        return max(0, limit - used)
    return 0


def list_voices(brand_slug: str) -> list:
    """Return available voices for this account."""
    key = _get_key(brand_slug)
    r = requests.get(f"{BASE}/voices", headers={"xi-api-key": key}, timeout=15)
    return r.json().get("voices", []) if r.ok else []
