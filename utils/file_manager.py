"""
Consistent file I/O helpers for all agents.
All paths are relative to the project root.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path


def load_brand_profile(brand_slug: str) -> dict:
    path = Path(f"brands/{brand_slug}/brand_profile.json")
    if not path.exists():
        raise FileNotFoundError(f"Brand profile not found: {path}")
    with open(path) as f:
        return json.load(f)


def save_brand_profile(brand_slug: str, profile: dict):
    path = Path(f"brands/{brand_slug}/brand_profile.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(profile, f, indent=2)


def load_ai_persona(brand_slug: str) -> dict:
    path = Path(f"brands/{brand_slug}/ai_persona.json")
    if not path.exists():
        raise FileNotFoundError(f"AI persona not found: {path}")
    with open(path) as f:
        return json.load(f)


def save_ai_persona(brand_slug: str, persona: dict):
    path = Path(f"brands/{brand_slug}/ai_persona.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(persona, f, indent=2)


def save_report(rel_path: str, content: str):
    """Save a markdown report to output/. rel_path is relative to project root."""
    path = Path(rel_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        f.write(content)
    print(f"[saved] {path}")


def load_report(rel_path: str) -> str:
    path = Path(rel_path)
    if not path.exists():
        return ""
    with open(path) as f:
        return f.read()


def get_all_active_brands() -> list[str]:
    """Return slugs of all brands that have a brand_profile.json."""
    brands_dir = Path("brands")
    if not brands_dir.exists():
        return []
    return [
        d.name for d in brands_dir.iterdir()
        if d.is_dir() and (d / "brand_profile.json").exists()
    ]


def append_activity_log(brand_slug: str, entry: dict):
    """Append a line to the brand's activity log (JSONL format)."""
    log_path = Path(f"output/{brand_slug}/activity_log.jsonl")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry.setdefault("ts", datetime.now(timezone.utc).isoformat())
    with open(log_path, "a") as f:
        f.write(json.dumps(entry) + "\n")


def brand_context_string(brand_slug: str) -> str:
    """Return brand profile as a formatted string for Claude system prompt caching."""
    try:
        profile = load_brand_profile(brand_slug)
        try:
            persona = load_ai_persona(brand_slug)
        except FileNotFoundError:
            persona = {}
        return (
            f"BRAND PROFILE:\n{json.dumps(profile, indent=2)}\n\n"
            f"AI PERSONA:\n{json.dumps(persona, indent=2)}"
        )
    except FileNotFoundError:
        return ""


def make_post_dir(brand_slug: str, platform: str, post_id: str) -> Path:
    """Create and return the directory for a single post's output files."""
    path = Path(f"output/{brand_slug}/{platform}/{post_id}")
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_post_status(brand_slug: str, platform: str, post_id: str, status: dict):
    post_dir = make_post_dir(brand_slug, platform, post_id)
    with open(post_dir / "status.json", "w") as f:
        json.dump({**status, "updated_at": datetime.now(timezone.utc).isoformat()}, f, indent=2)


def load_post_status(brand_slug: str, platform: str, post_id: str) -> dict:
    path = Path(f"output/{brand_slug}/{platform}/{post_id}/status.json")
    if not path.exists():
        return {}
    with open(path) as f:
        return json.load(f)
