"""
DAILY ORCHESTRATOR
Runs autonomously every day at 6am IST (1:30am UTC) via cron or Claude Cowork.

For each active brand, every day:
  1. Weekly calendar: generate if missing for this week
  2. Content: generate for any ungenerated planned posts
  3. Publishing: schedule all ready posts via Zernio
  4. Viral check: detect 3x posts, spawn follow-ups
  5. Sunday: generate weekly analytics report + mentor lesson
  6. 1st of month: monthly research update + new monthly plan

Usage:
  python orchestrator.py              → run all brands
  python orchestrator.py {brand_slug} → run one brand only
"""

import sys
from datetime import datetime, timezone

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

from utils.file_manager import get_all_active_brands
from utils.telegram_notify import notify

console = Console()


def run(brand_slug: str = None):
    """Run the daily orchestrator for all brands (or one if slug provided)."""
    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y-%m-%d %H:%M UTC")

    console.print(Panel(
        f"[bold cyan]Daily Orchestrator[/bold cyan]\n"
        f"Running at {date_str}\n"
        f"Brand: {brand_slug or 'ALL'}",
        expand=False
    ))

    brands = [brand_slug] if brand_slug else get_all_active_brands()

    if not brands:
        console.print("[yellow]No active brands found. Run 'python main.py create' to get started.[/yellow]")
        return

    console.print(f"Active brands: {', '.join(brands)}\n")

    for slug in brands:
        console.print(Rule(f"[bold]{slug}[/bold]"))
        try:
            _run_brand(slug, now)
        except Exception as e:
            console.print(f"[red]Error running orchestrator for {slug}: {e}[/red]")
            notify(f"⚠️ *Orchestrator Error — {slug}*\nError: {str(e)[:200]}")

    console.print(Rule())
    console.print(f"[green]✓ Orchestrator complete — {date_str}[/green]")


def _run_brand(brand_slug: str, now: datetime):
    """Run the full daily pipeline for a single brand."""
    from agents.content_calendar import generate_weekly_calendar, get_pending_posts
    from agents.creative_studio import generate_week_content
    from agents.publishing import publish_week
    from agents.analytics import check_viral_posts, generate_viral_followups

    is_sunday = now.weekday() == 6
    is_first_of_month = now.day == 1
    week_num = now.strftime("%U")
    from pathlib import Path
    import json

    # ── STEP 1: WEEKLY CALENDAR ───────────────────────────────────────────────
    console.print("\n[bold]1. Content Calendar[/bold]")
    cal_path = Path(f"output/{brand_slug}/calendar/week_{now.strftime('%Y')}-{week_num}.json")

    if not cal_path.exists():
        console.print("  No calendar for this week — generating...")
        calendar = generate_weekly_calendar(brand_slug)
    else:
        with open(cal_path) as f:
            calendar = json.load(f)
        console.print(f"  ✓ Calendar loaded ({len(calendar.get('posts', []))} posts)")

    # ── STEP 2: GENERATE CONTENT (today's posts only) ────────────────────────
    console.print("\n[bold]2. Creative Studio[/bold]")
    today_str = now.strftime("%Y-%m-%d")
    pending = [
        p for p in calendar.get("posts", [])
        if p.get("status") == "planned"
        and not _content_exists(brand_slug, p)
        and _is_scheduled_today(p, today_str)
    ]

    if pending:
        console.print(f"  Generating content for {len(pending)} post(s) scheduled today ({today_str})...")
        generate_week_content(brand_slug, {"posts": pending, "week": calendar.get("week", "")})
    else:
        console.print(f"  ✓ No new posts to generate for today ({today_str})")

    # ── STEP 3: PUBLISHING ────────────────────────────────────────────────────
    console.print("\n[bold]3. Publishing[/bold]")
    results = publish_week(brand_slug, calendar)
    console.print(
        f"  ✓ {len(results['scheduled'])} scheduled, "
        f"{len(results['failed'])} failed, "
        f"{len(results['skipped'])} skipped"
    )

    # ── STEP 4: VIRAL CHECK ───────────────────────────────────────────────────
    console.print("\n[bold]4. Viral Detection[/bold]")
    viral_posts = check_viral_posts(brand_slug)
    if viral_posts:
        console.print(f"  [yellow]🚀 {len(viral_posts)} viral post(s) detected![/yellow]")
        for viral_post in viral_posts:
            follow_ups = generate_viral_followups(brand_slug, viral_post)
            if follow_ups:
                console.print(f"  Generating follow-up content ({len(follow_ups)} posts)...")
                generate_week_content(brand_slug, {"posts": follow_ups, "week": "viral-followup"})
                publish_week(brand_slug, {"posts": follow_ups, "week": "viral-followup"})
    else:
        console.print("  ✓ No viral signals detected")

    # ── STEP 5: SUNDAY WEEKLY REPORT ─────────────────────────────────────────
    if is_sunday:
        console.print("\n[bold]5. Weekly Report (Sunday)[/bold]")
        from agents.analytics import generate_weekly_report
        generate_weekly_report(brand_slug)
        console.print("  ✓ Weekly report + mentor lesson generated")

    # ── STEP 6: MONTHLY TASKS (1st of month) ─────────────────────────────────
    if is_first_of_month:
        console.print("\n[bold]6. Monthly Tasks (1st of month)[/bold]")
        from agents.market_research import run_monthly_research
        from agents.content_calendar import generate_monthly_plan

        console.print("  Running monthly research...")
        run_monthly_research(brand_slug)

        console.print("  Generating monthly content plan...")
        generate_monthly_plan(brand_slug)
        console.print("  ✓ Monthly research + plan generated")

    console.print(f"\n[green]✓ {brand_slug} complete[/green]")


def _content_exists(brand_slug: str, post: dict) -> bool:
    """Check if content has already been generated for a post."""
    from pathlib import Path
    post_dir = Path(f"output/{brand_slug}/{post.get('platform', '')}/{post.get('post_id', '')}")
    return (post_dir / "caption.txt").exists()


def _is_scheduled_today(post: dict, today_str: str) -> bool:
    """Return True if the post's scheduled_utc date matches today (UTC date string YYYY-MM-DD)."""
    utc = post.get("scheduled_utc", "")
    if not utc:
        return True  # no date set — include it so it doesn't get stuck forever
    return utc[:10] == today_str


if __name__ == "__main__":
    slug = sys.argv[1] if len(sys.argv) > 1 else None
    run(slug)
