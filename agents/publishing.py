"""
PUBLISHING AGENT
Takes generated post content → validates → schedules via Zernio.
For posts flagged needs_heygen=True → generates AI avatar video first.
For posts flagged needs_elevenlabs=True → generates voiceover first.

Validation rules:
  - caption.txt must exist and not be empty
  - Captions within platform character limits
  - Script exists for video posts
  - Free tier limits respected (HeyGen: 3/month, ElevenLabs: 10K chars/month)
"""

from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.table import Table

from agents.mentor import log_decision
from utils.claude_client import ask
from utils.file_manager import (
    append_activity_log, brand_context_string,
    load_post_status, save_post_status,
)
from utils.telegram_notify import notify
from utils.zernio_client import schedule_post

console = Console()

# Platform caption limits (characters)
CAPTION_LIMITS = {
    "instagram": 2200,
    "youtube": 5000,
    "linkedin": 3000,
    "twitter_x": 280,
    "pinterest": 500,
    "reddit": 40000,
}

# Platform → Zernio account env key
PLATFORM_ENV_KEYS = {
    "instagram": "ZERNIO_ACCOUNT_INSTAGRAM",
    "youtube": "ZERNIO_ACCOUNT_YOUTUBE",
    "linkedin": "ZERNIO_ACCOUNT_LINKEDIN",
    "twitter_x": "ZERNIO_ACCOUNT_TWITTER",
    "pinterest": "ZERNIO_ACCOUNT_PINTEREST",
}


def publish_week(brand_slug: str, calendar: dict) -> dict:
    """
    Main entry: validate and schedule all ready posts from a weekly calendar.
    Returns summary dict: {scheduled: [...], failed: [...], skipped: [...]}.
    """
    posts = calendar.get("posts", [])
    results = {"scheduled": [], "failed": [], "skipped": []}

    console.print(f"\n[bold cyan]Publishing Agent[/bold cyan]")
    console.print(f"Processing {len(posts)} posts for {calendar.get('week', 'week')}...\n")

    heygen_count = _get_heygen_used_this_month(brand_slug)
    el_chars_used = _get_el_chars_used_this_month(brand_slug)
    manual_posts_list = []

    for post in posts:
        post_id = post.get("post_id", "")
        platform = post.get("platform", "")

        if post.get("manual_only"):
            console.print(f"  [yellow]📝[/yellow] {post_id}: manual post — content generated, post yourself on {platform}")
            results["skipped"].append(post_id)
            manual_posts_list.append(post)
            continue

        status = load_post_status(brand_slug, platform, post_id)
        if status.get("status") in ("published", "scheduled"):
            results["skipped"].append(post_id)
            continue

        result = _publish_single(
            brand_slug=brand_slug,
            post=post,
            heygen_count=heygen_count,
            el_chars_used=el_chars_used,
        )

        if result["success"]:
            results["scheduled"].append(post_id)
            if result.get("used_heygen"):
                heygen_count += 1
            if result.get("el_chars"):
                el_chars_used += result["el_chars"]
        else:
            results["failed"].append({"post_id": post_id, "reason": result.get("error")})

    _print_publish_summary(results)
    if manual_posts_list:
        _save_manual_posting_guide(brand_slug, manual_posts_list, calendar)

    log_decision(
        brand_slug=brand_slug,
        agent="Publishing",
        action=f"Scheduled {len(results['scheduled'])} posts, {len(results['failed'])} failed",
        reasoning=(
            "Content only creates value when it reaches the audience. Publishing at "
            "pre-planned optimal times (rather than manually ad hoc) ensures we hit "
            "platform peak windows consistently — a major driver of organic reach."
        ),
        marketing_principle=(
            "Consistency beats perfection. An average post published consistently "
            "outperforms a perfect post published randomly. Algorithms reward accounts "
            "that post on a regular schedule — it signals that the account is active and "
            "worthy of distribution."
        ),
        what_to_watch=(
            "Check Zernio analytics 24h after each post goes live — "
            "first-hour engagement rate predicts total reach."
        ),
    )

    append_activity_log(brand_slug, {
        "type": "publishing",
        "week": calendar.get("week", ""),
        "scheduled": len(results["scheduled"]),
        "failed": len(results["failed"]),
        "skipped": len(results["skipped"]),
    })

    if results["failed"]:
        notify(
            f"⚠️ *Publishing — {len(results['failed'])} posts failed*\n"
            f"Brand: {brand_slug}\n"
            f"Check output/{brand_slug}/ for details."
        )
    else:
        notify(
            f"✅ *Publishing Complete*\n"
            f"Brand: {brand_slug}\n"
            f"{len(results['scheduled'])} posts scheduled\n"
            f"{calendar.get('week', '')}"
        )

    return results


def _publish_single(
    brand_slug: str,
    post: dict,
    heygen_count: int,
    el_chars_used: int,
) -> dict:
    """Validate, optionally generate video, then schedule via Zernio."""
    post_id = post.get("post_id", "")
    platform = post.get("platform", "")
    post_type = post.get("type", "static")
    scheduled_utc = post.get("scheduled_utc", "")

    post_dir = Path(f"output/{brand_slug}/{platform}/{post_id}")

    # Validate
    _existing = load_post_status(brand_slug, platform, post_id)
    validation = _validate_post(post_dir, platform, post_type)
    if not validation["valid"]:
        console.print(f"  [red]✗[/red] {post_id}: {validation['reason']}")
        save_post_status(brand_slug, platform, post_id, {
            **post, "status": "failed", "error": validation["reason"],
            "media_url": _existing.get("media_url"),
            "image_local": _existing.get("image_local"),
        })
        return {"success": False, "error": validation["reason"]}

    caption_path = post_dir / "caption.txt"
    caption = caption_path.read_text().strip()

    # HeyGen video generation for reels
    # Use media_url from status.json if already set (by creative studio or manually)
    existing_status = load_post_status(brand_slug, platform, post_id)
    media_url = existing_status.get("media_url") or None

    # If no hosted URL yet but local image.png exists, try to upload it now
    if media_url is None:
        local_image = post_dir / "image.png"
        if local_image.exists():
            try:
                from utils.image_host import upload_image
                media_url = upload_image(brand_slug, local_image)
                save_post_status(brand_slug, platform, post_id, {**existing_status, "media_url": media_url})
                console.print(f"  [cyan]☁[/cyan] {post_id}: image uploaded → {media_url[:60]}...")
            except Exception as e:
                console.print(f"  [yellow]⚠[/yellow] {post_id}: image upload failed — {e}")
    used_heygen = False
    el_chars = 0

    if post.get("needs_heygen") and post_type in ("reel", "youtube", "video"):
        if heygen_count >= 3:
            console.print(f"  [yellow]⚠[/yellow] {post_id}: HeyGen quota exhausted (3/month). Publishing text post.")
        else:
            video_url = _generate_heygen_video(brand_slug, post_dir, post)
            if video_url:
                media_url = video_url
                used_heygen = True
                console.print(f"  [cyan]🎬[/cyan] HeyGen video ready: {post_id}")

    elif post.get("needs_elevenlabs"):
        script_path = post_dir / "script.md"
        if script_path.exists():
            script_text = script_path.read_text().strip()
            if len(script_text) + el_chars_used <= 10000:
                audio_path = _generate_voiceover(brand_slug, post_id, script_text)
                if audio_path:
                    el_chars = len(script_text)
                    console.print(f"  [cyan]🎙[/cyan] Voiceover ready: {post_id}")

    # Platforms that require a media_url (image or video)
    MEDIA_REQUIRED_PLATFORMS = {"instagram", "pinterest", "tiktok", "youtube"}
    if platform in MEDIA_REQUIRED_PLATFORMS and not media_url:
        if platform == "youtube":
            reason = (
                f"YouTube post needs a video URL. "
                f"Create your Canva video, upload to YouTube, then set \"media_url\" "
                f"to the YouTube URL in output/{brand_slug}/{platform}/{post_id}/status.json and re-run."
            )
        else:
            reason = (
                f"{platform} requires an image. "
                f"Generate image using image_prompt.txt, upload to i.ibb.co (Direct link), "
                f"set \"media_url\" in output/{brand_slug}/{platform}/{post_id}/status.json and re-run."
            )
        console.print(f"  [yellow]⚠[/yellow] {post_id}: {reason}")
        save_post_status(brand_slug, platform, post_id, {
            **post, "status": "needs_media", "error": reason
        })
        return {"success": False, "error": reason}

    # YouTube videos uploaded directly by owner — mark published, skip Zernio
    if platform == "youtube" and media_url and (
        "youtube.com/watch" in media_url or "youtu.be/" in media_url
    ):
        console.print(f"  [green]✓[/green] {post_id}: YouTube video already published by owner")
        save_post_status(brand_slug, platform, post_id, {
            **post,
            "status": "published",
            "media_url": media_url,
            "youtube_url": media_url,
        })
        return {"success": True, "zernio_id": "", "used_heygen": False, "el_chars": 0}

    # Load Zernio account ID from brand .env
    from dotenv import dotenv_values
    brand_env = dotenv_values(f"brands/{brand_slug}/.env")
    platform_key = PLATFORM_ENV_KEYS.get(platform, "")
    account_id = brand_env.get(platform_key, "")

    if not account_id:
        reason = f"Zernio account not configured for {platform} in brands/{brand_slug}/.env"
        console.print(f"  [yellow]⚠[/yellow] {post_id}: {reason}")
        save_post_status(brand_slug, platform, post_id, {
            **post, "status": "needs_setup", "error": reason
        })
        return {"success": False, "error": reason}

    # Schedule via Zernio
    try:
        result = schedule_post(
            brand_slug=brand_slug,
            caption=caption,
            platforms=[platform],
            scheduled_utc=scheduled_utc,
            post_id=post_id,
            media_url=media_url,
        )
        zernio_id = result.get("id") or result.get("post_id") or result.get("postId") or ""
        save_post_status(brand_slug, platform, post_id, {
            **post,
            "status": "scheduled",
            "zernio_post_id": zernio_id,
            "scheduled_utc": scheduled_utc,
            "media_url": media_url,
        })
        console.print(f"  [green]✓[/green] {post_id} → scheduled ({platform})")
        return {"success": True, "zernio_id": zernio_id, "used_heygen": used_heygen, "el_chars": el_chars}

    except Exception as e:
        error = str(e)
        console.print(f"  [red]✗[/red] {post_id}: {error}")
        save_post_status(brand_slug, platform, post_id, {
            **post, "status": "failed", "error": error,
            "media_url": media_url,
            "image_local": existing_status.get("image_local"),
        })
        return {"success": False, "error": error}


def _validate_post(post_dir: Path, platform: str, post_type: str) -> dict:
    """Check post is ready to publish."""
    if not post_dir.exists():
        return {"valid": False, "reason": "Post directory missing — content not generated yet"}

    caption_path = post_dir / "caption.txt"
    if not caption_path.exists() or not caption_path.read_text().strip():
        return {"valid": False, "reason": "caption.txt missing or empty"}

    caption_len = len(caption_path.read_text().strip())
    limit = CAPTION_LIMITS.get(platform, 2200)
    if caption_len > limit:
        return {"valid": False, "reason": f"Caption {caption_len} chars exceeds {platform} limit of {limit}"}

    if post_type in ("reel", "youtube", "video") and not (post_dir / "script.md").exists():
        return {"valid": False, "reason": "script.md missing for video post"}

    return {"valid": True}


def _generate_heygen_video(brand_slug: str, post_dir: Path, post: dict) -> str | None:
    """Generate AI avatar video via HeyGen. Returns video URL or None."""
    try:
        from utils.heygen_client import generate_avatar_video, wait_for_video
        from utils.file_manager import load_ai_persona

        script_path = post_dir / "script.md"
        if not script_path.exists():
            return None
        script = script_path.read_text().strip()

        persona = load_ai_persona(brand_slug)
        avatar_id = persona.get("persona", {}).get("appearance", {}).get("heygen_avatar_id", "")
        voice_id = persona.get("persona", {}).get("voice", {}).get("heygen_voice_id", "")

        if not avatar_id or avatar_id == "SET_AFTER_HEYGEN_SETUP":
            console.print(f"  [yellow]⚠[/yellow] HeyGen avatar not configured yet — skipping video")
            return None

        result = generate_avatar_video(brand_slug, avatar_id, voice_id, script)
        video_id = result.get("video_id", "")
        if not video_id:
            return None

        return wait_for_video(brand_slug, video_id)
    except Exception as e:
        console.print(f"  [yellow]HeyGen error:[/yellow] {e}")
        return None


def _generate_voiceover(brand_slug: str, post_id: str, text: str) -> str | None:
    """Generate voiceover via ElevenLabs. Returns local file path or None."""
    try:
        from utils.elevenlabs_client import generate_voiceover
        from utils.file_manager import load_ai_persona

        persona = load_ai_persona(brand_slug)
        voice_id = persona.get("persona", {}).get("voice", {}).get("elevenlabs_voice_id", "")

        if not voice_id or voice_id == "SET_AFTER_ELEVENLABS_SETUP":
            return None

        output_path = f"output/{brand_slug}/audio/{post_id}_voiceover.mp3"
        return generate_voiceover(brand_slug, voice_id, text, output_path)
    except Exception as e:
        console.print(f"  [yellow]ElevenLabs error:[/yellow] {e}")
        return None


def _get_heygen_used_this_month(brand_slug: str) -> int:
    """Count HeyGen videos generated this calendar month."""
    month_prefix = datetime.now().strftime("%Y-%m")
    log_path = Path(f"output/{brand_slug}/activity_log.jsonl")
    if not log_path.exists():
        return 0
    import json
    count = 0
    for line in log_path.read_text().strip().splitlines():
        try:
            e = json.loads(line)
            if e.get("type") == "heygen_video" and e.get("ts", "").startswith(month_prefix):
                count += 1
        except Exception:
            pass
    return count


def _get_el_chars_used_this_month(brand_slug: str) -> int:
    """Sum ElevenLabs characters used this calendar month from activity log."""
    month_prefix = datetime.now().strftime("%Y-%m")
    log_path = Path(f"output/{brand_slug}/activity_log.jsonl")
    if not log_path.exists():
        return 0
    import json
    total = 0
    for line in log_path.read_text().strip().splitlines():
        try:
            e = json.loads(line)
            if e.get("type") == "elevenlabs_voiceover" and e.get("ts", "").startswith(month_prefix):
                total += e.get("chars", 0)
        except Exception:
            pass
    return total


def _save_manual_posting_guide(brand_slug: str, manual_posts: list[dict], calendar: dict):
    """Write a posting guide for all manual posts (Reddit etc.) the owner must post themselves."""
    from utils.file_manager import load_brand_profile
    profile = load_brand_profile(brand_slug)

    lines = [
        f"# MANUAL POSTING GUIDE\n",
        f"## Brand: {brand_slug.title()}\n",
        f"## Week: {calendar.get('week', '')}\n",
        f"## Generated: {datetime.now().strftime('%Y-%m-%d')}\n\n",
        "---\n\n",
        "Post these yourself — they cannot be auto-scheduled.\n\n",
    ]

    for post in manual_posts:
        post_id = post.get("post_id", "")
        platform = post.get("platform", "reddit")
        post_dir = Path(f"output/{brand_slug}/{platform}/{post_id}")

        lines.append(f"## {post_id}\n")
        lines.append(f"**Platform:** {platform.upper()}\n")
        lines.append(f"**Post on:** {post.get('scheduled_est', '')}\n")
        lines.append(f"**Topic:** {post.get('topic', '')}\n")
        lines.append(f"**Content pillar:** {post.get('content_pillar', '')}\n\n")

        if platform == "reddit":
            subreddits = profile.get("platforms", {}).get("reddit", {}).get("subreddits", [])
            if subreddits:
                lines.append(f"**Post in subreddits:** {', '.join(subreddits)}\n\n")

        caption_path = post_dir / "caption.txt"
        if caption_path.exists():
            lines.append("**Caption / post text:**\n```\n")
            lines.append(caption_path.read_text().strip())
            lines.append("\n```\n\n")
        else:
            lines.append("_Content not yet generated — run orchestrator to generate._\n\n")

        lines.append("---\n\n")

    output_path = f"output/{brand_slug}/MANUAL_POSTING_GUIDE.md"
    Path(output_path).write_text("".join(lines))

    notify(
        f"📝 *Manual Posts Ready — {len(manual_posts)} post(s)*\n"
        f"Post these yourself:\n"
        + "\n".join(
            f"  • {p['post_id']} → {p.get('platform', '').upper()} on {p.get('scheduled_est', '')}"
            for p in manual_posts
        )
        + f"\n📂 `{output_path}`"
    )

    console.print(f"\n[cyan]📝 Manual posting guide → {output_path}[/cyan]")


def _print_publish_summary(results: dict):
    table = Table(title="Publishing Summary", show_lines=False)
    table.add_column("Status", style="bold")
    table.add_column("Count")
    table.add_column("Details")

    table.add_row(
        "[green]Scheduled[/green]",
        str(len(results["scheduled"])),
        ", ".join(results["scheduled"][:5]) + ("..." if len(results["scheduled"]) > 5 else ""),
    )
    table.add_row(
        "[yellow]Skipped[/yellow]",
        str(len(results["skipped"])),
        "Already published or scheduled",
    )
    table.add_row(
        "[red]Failed[/red]",
        str(len(results["failed"])),
        "; ".join(f["post_id"] + ": " + f["reason"] for f in results["failed"][:3]),
    )
    console.print(table)
