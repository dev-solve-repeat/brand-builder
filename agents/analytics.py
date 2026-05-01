"""
ANALYTICS AGENT
Three jobs:
  1. Pull post performance from Zernio for all published posts
  2. Generate weekly performance report (every Sunday)
  3. Viral detection: 3x average impressions in 6h → auto-spawn follow-up posts

After every weekly report, triggers Mentor Agent to generate the weekly lesson.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from agents.mentor import log_decision, generate_weekly_lesson
from utils.claude_client import ask
from utils.file_manager import (
    append_activity_log, brand_context_string,
    load_brand_profile, load_post_status, save_post_status, save_report,
)
from utils.telegram_notify import notify
from utils.zernio_client import get_analytics

console = Console()

PERSONA = """You are a 30-year marketing analytics director who has analyzed performance
data for hundreds of brands across every major social platform. You understand what the
numbers actually mean — not just what they say on the surface.

You never produce reports full of numbers without interpretation. Every metric you present
has a verdict: is this good, average, or poor for this niche, platform, and brand stage?
You connect data to decisions: here's what happened, here's why, here's exactly what to
do about it next week.

You are direct. You say when something isn't working and exactly why. You also give full
credit when something works — and more importantly, you explain the mechanism so the team
can replicate it."""

WEEKLY_REPORT_PROMPT = """Generate a WEEKLY PERFORMANCE REPORT for this brand.

BRAND: {brand_name}
NICHE: {niche}
WEEK: {week_label}
BRAND JOURNEY MONTH: {brand_month}

RAW PERFORMANCE DATA:
{performance_data}

BENCHMARK CONTEXT:
- Instagram carousel engagement rate benchmark (new accounts, niche content): 3-6%
- Instagram reel views benchmark (new account): 200-2000 first week
- Pinterest pin saves benchmark (niche digital product): 5-20 saves/pin
- YouTube views benchmark (new channel, niche): 50-300 first week
- LinkedIn post engagement (professional audience): 2-4%

Generate the report in this exact structure:

---

# WEEKLY PERFORMANCE REPORT
## Brand: {brand_name}
## Week: {week_label}
## Generated: {date}

---

## EXECUTIVE SUMMARY
[3-4 sentences. What was the most important thing that happened this week?
What worked? What didn't? What should be the focus next week?]

**Week Rating:** [⭐ Getting Started / ⭐⭐ Building Momentum / ⭐⭐⭐ On Track / ⭐⭐⭐⭐ Strong Week / ⭐⭐⭐⭐⭐ Exceptional]

---

## PERFORMANCE METRICS

### Platform Breakdown
| Platform | Posts | Total Impressions | Avg Engagement Rate | Best Post | Benchmark | Verdict |
|----------|-------|-------------------|---------------------|-----------|-----------|---------|
| | | | | | | |

### Content Pillar Performance
| Pillar | Posts | Avg Impressions | Avg Engagement | Saves | Comments | Verdict |
|--------|-------|-----------------|----------------|-------|----------|---------|
| Educational | | | | | | |
| Entertaining | | | | | | |
| Inspirational | | | | | | |
| Promotional | | | | | | |

---

## TOP 3 POSTS THIS WEEK

### #1 Best Performer
**Post:** [ID + platform + type]
**Impressions:** [X] | **Engagement Rate:** [X%] | **Key metric:** [saves/clicks/comments]
**Why it worked:** [Specific mechanism — not "good content"]
**Replicate by:** [Exact next step to build on this]

### #2 Second Best
[Same format]

### #3 Third Best
[Same format]

---

## UNDERPERFORMERS

### What Didn't Work
**Post(s):** [IDs]
**The real reason:** [Specific diagnosis — wrong time? Wrong hook? Wrong platform? Wrong format?]
**The fix:** [Specific change for next week]

---

## VIRAL CANDIDATES 🚀
[Any posts approaching 3x average impressions? List them with current trajectory.
If none: "No viral signals this week."]

---

## CONVERSION METRICS
| Metric | This Week | Last Week | Change |
|--------|-----------|-----------|--------|
| Profile visits | | | |
| Bio link clicks | | | |
| Product page visits | | | |
| Sales / Revenue | | | |
| New followers | | | |

---

## TREND ANALYSIS
[Are the numbers going up, flat, or down week over week? What's driving the trend?
If week 1: set the baseline and explain what "good" looks like by Week 4.]

---

## NEXT WEEK PRIORITIES
Based on this week's data:
1. [Specific action based on what worked]
2. [Specific action based on what underperformed]
3. [Specific format or topic to test]

---

## PLATFORM-SPECIFIC NOTES
[Any platform-specific observations: algorithm behavior, optimal posting time adjustments,
format performance differences in US vs international audience if data shows it]

---

*Weekly Report | Analytics Agent*
*Data period: {week_start} to {week_end}*
"""

VIRAL_FOLLOWUP_PROMPT = """A post is going viral for the brand {brand_name}.

VIRAL POST DETAILS:
{viral_post_details}

BRAND CONTEXT:
{brand_summary}

Generate 3 follow-up posts to capitalize on this viral moment RIGHT NOW.
These should ride the same topic, format wave, or audience that's engaging with the viral post.

Return ONLY valid JSON:
{{
  "follow_ups": [
    {{
      "post_id": "viral_followup_{brand_slug}_01",
      "platform": "same platform as viral post",
      "type": "best type for rapid follow-up",
      "content_pillar": "pillar",
      "topic": "specific follow-up topic that expands on viral post",
      "hook": "Hook that references the viral momentum",
      "key_points": ["point 1", "point 2", "point 3"],
      "cta": "CTA optimized for the warm audience that just engaged",
      "scheduled_utc": "publish within next 24 hours",
      "rationale": "why this follow-up will capture viral audience"
    }}
  ]
}}"""


def generate_weekly_report(brand_slug: str) -> str:
    """
    Pull analytics for all posts published this week → generate report → trigger mentor lesson.
    Saves to output/{brand_slug}/analytics/WEEKLY_REPORT_{YYYY-WW}.md
    """
    profile = load_brand_profile(brand_slug)
    brand_ctx = brand_context_string(brand_slug)

    brand = profile.get("brand", {})
    brand_name = brand.get("name", brand_slug.replace("-", " ").title())
    niche = brand.get("niche", "")

    now = datetime.now(timezone.utc)
    week_num = now.strftime("%U")
    week_start = now - timedelta(days=now.weekday())
    week_end = week_start + timedelta(days=6)
    week_label = f"Week {week_num} ({week_start.strftime('%b %d')} – {week_end.strftime('%b %d, %Y')})"

    # Brand journey month
    activity_path = Path(f"output/{brand_slug}/activity_log.jsonl")
    brand_month = 1
    if activity_path.exists():
        lines = activity_path.read_text().strip().splitlines()
        if lines:
            try:
                first = json.loads(lines[0])
                first_ts = datetime.fromisoformat(first.get("ts", now.isoformat()))
                brand_month = max(1, (now.year - first_ts.year) * 12 + now.month - first_ts.month + 1)
            except Exception:
                pass

    console.print(f"\n[bold cyan]Analytics Agent[/bold cyan]")
    console.print(f"Generating weekly report: [italic]{week_label}[/italic]\n")

    # Pull analytics from Zernio for all published posts this week
    performance_data = _collect_week_analytics(brand_slug, week_start, week_end)

    report = ask(
        task_type="analytics_report",
        system=PERSONA,
        messages=[{"role": "user", "content": WEEKLY_REPORT_PROMPT.format(
            brand_name=brand_name,
            niche=niche,
            week_label=week_label,
            brand_month=brand_month,
            performance_data=json.dumps(performance_data, indent=2),
            date=now.strftime("%Y-%m-%d"),
            week_start=week_start.strftime("%Y-%m-%d"),
            week_end=week_end.strftime("%Y-%m-%d"),
        )}],
        brand_context=brand_ctx,
        stream=True,
    )

    report_path = f"output/{brand_slug}/analytics/WEEKLY_REPORT_{now.strftime('%Y')}-{week_num}.md"
    save_report(report_path, report)

    from utils.excel_reports import weekly_report_to_excel
    try:
        excel_path = weekly_report_to_excel(brand_slug, report, week_label)
        console.print(f"[green]✓ Weekly report Excel → {excel_path}[/green]")
    except Exception as e:
        console.print(f"[yellow]⚠ Report Excel skipped: {e}[/yellow]")

    notify(
        f"📈 *Weekly Report Ready*\n"
        f"Brand: {brand_name}\n"
        f"{week_label}\n"
        f"📂 `{report_path}`"
    )

    log_decision(
        brand_slug=brand_slug,
        agent="Analytics",
        action=f"Generated weekly performance report — {week_label}",
        reasoning=(
            "Data without analysis is noise. Weekly reports turn raw platform metrics "
            "into decisions: double down on what worked, fix what didn't, and spot "
            "viral moments before they peak."
        ),
        marketing_principle=(
            "Test → measure → iterate: the core loop of digital marketing. "
            "Every week is an experiment. The report is the debrief. "
            "Brands that skip the debrief repeat mistakes instead of compounding wins."
        ),
        what_to_watch=(
            "Engagement rate trend week over week — a rising trend means the algorithm "
            "is learning your audience. A flat or falling trend means something in the "
            "content mix needs to change."
        ),
    )

    append_activity_log(brand_slug, {
        "type": "analytics",
        "subtype": "weekly_report",
        "week": f"{now.strftime('%Y')}-{week_num}",
        "output": report_path,
        "post_count": len(performance_data),
    })

    # Auto-trigger mentor weekly lesson
    console.print("\n[yellow]Generating mentor weekly lesson...[/yellow]")
    generate_weekly_lesson(brand_slug, report)

    return report


def check_viral_posts(brand_slug: str) -> list[dict]:
    """
    Check all recently published posts for viral signals (3x average impressions in 6h).
    Returns list of viral post dicts. Called by orchestrator every 6 hours.
    """
    active_platforms = _get_active_platforms(brand_slug)
    all_posts = []
    now = datetime.now(timezone.utc)
    six_hours_ago = now - timedelta(hours=6)

    # Collect all published posts in the last 7 days
    for platform in active_platforms:
        platform_dir = Path(f"output/{brand_slug}/{platform}")
        if not platform_dir.exists():
            continue
        for post_dir in platform_dir.iterdir():
            if not post_dir.is_dir():
                continue
            status = load_post_status(brand_slug, platform, post_dir.name)
            if status.get("status") not in ("published", "scheduled"):
                continue

            # Only posts published within last 7 days
            pub_time_str = status.get("published_at", "")
            if not pub_time_str:
                continue
            try:
                pub_time = datetime.fromisoformat(pub_time_str)
                if (now - pub_time).days > 7:
                    continue
            except Exception:
                continue

            zernio_id = status.get("zernio_post_id", "")
            if zernio_id:
                try:
                    analytics = get_analytics(brand_slug, zernio_id)
                    status["analytics"] = analytics
                except Exception:
                    pass
            all_posts.append(status)

    if not all_posts:
        return []

    # Calculate average impressions across all posts
    impressions_list = [
        p.get("analytics", {}).get("impressions", 0) for p in all_posts
        if p.get("analytics", {}).get("impressions", 0) > 0
    ]
    if not impressions_list:
        return []

    avg_impressions = sum(impressions_list) / len(impressions_list)
    viral_threshold = avg_impressions * 3

    viral = []
    for post in all_posts:
        impressions = post.get("analytics", {}).get("impressions", 0)
        if impressions >= viral_threshold and impressions > 100:
            post["viral_multiplier"] = round(impressions / avg_impressions, 1)
            viral.append(post)
            console.print(
                f"  [bold yellow]🚀 VIRAL:[/bold yellow] {post.get('post_id')} — "
                f"{post['viral_multiplier']}x avg ({impressions:,} impressions)"
            )

    if viral:
        append_activity_log(brand_slug, {
            "type": "viral_detected",
            "count": len(viral),
            "posts": [p.get("post_id") for p in viral],
        })
        _notify_viral(brand_slug, viral)

    return viral


def generate_viral_followups(brand_slug: str, viral_post: dict) -> list[dict]:
    """
    Generate 3 follow-up post briefs to capitalize on a viral post.
    These get passed directly to Creative Studio.
    """
    profile = load_brand_profile(brand_slug)
    brand_ctx = brand_context_string(brand_slug)

    brand_name = profile.get("brand", {}).get("name", brand_slug)
    brand_summary = f"Niche: {profile.get('brand', {}).get('niche', '')} | Audience: {profile.get('brand', {}).get('target_audience', {}).get('lifestyle', '')}"

    viral_details = json.dumps({
        "post_id": viral_post.get("post_id"),
        "platform": viral_post.get("platform"),
        "type": viral_post.get("type"),
        "content_pillar": viral_post.get("content_pillar"),
        "analytics": viral_post.get("analytics", {}),
        "viral_multiplier": viral_post.get("viral_multiplier"),
    }, indent=2)

    raw = ask(
        task_type="content_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": VIRAL_FOLLOWUP_PROMPT.format(
            brand_name=brand_name,
            viral_post_details=viral_details,
            brand_summary=brand_summary,
            brand_slug=brand_slug,
        )}],
        brand_context=brand_ctx,
        stream=False,
    )

    import re
    raw = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`").strip()
    try:
        data = json.loads(raw)
        follow_ups = data.get("follow_ups", [])
        log_decision(
            brand_slug=brand_slug,
            agent="Analytics",
            action=f"Generated {len(follow_ups)} viral follow-up posts for {viral_post.get('post_id')}",
            reasoning=(
                "When a post goes viral, the audience is primed. They've already shown "
                "interest in this topic — follow-up content captures that warm audience "
                "before the momentum fades (usually 24-48h window)."
            ),
            marketing_principle=(
                "Viral amplification: when the algorithm starts distributing a post "
                "widely, related content from the same account gets a visibility boost. "
                "The 24h window after a viral moment is the most valuable posting time "
                "a brand will have — missing it is a major lost opportunity."
            ),
        )
        return follow_ups
    except Exception:
        return []


# ── HELPERS ───────────────────────────────────────────────────────────────────

def _collect_week_analytics(brand_slug: str, week_start: datetime, week_end: datetime) -> list[dict]:
    """Pull Zernio analytics for all posts published in the target week."""
    active_platforms = _get_active_platforms(brand_slug)
    results = []

    for platform in active_platforms:
        platform_dir = Path(f"output/{brand_slug}/{platform}")
        if not platform_dir.exists():
            continue
        for post_dir in platform_dir.iterdir():
            if not post_dir.is_dir():
                continue
            status = load_post_status(brand_slug, platform, post_dir.name)
            if status.get("status") not in ("published", "scheduled"):
                continue

            post_data = {
                "post_id": status.get("post_id", post_dir.name),
                "platform": platform,
                "type": status.get("type", ""),
                "content_pillar": status.get("content_pillar", ""),
                "scheduled_utc": status.get("scheduled_utc", ""),
                "analytics": {},
            }

            zernio_id = status.get("zernio_post_id", "")
            if zernio_id:
                try:
                    analytics = get_analytics(brand_slug, zernio_id)
                    post_data["analytics"] = analytics
                    save_post_status(brand_slug, platform, post_dir.name, {
                        **status, "analytics": analytics, "status": "published"
                    })
                except Exception as e:
                    post_data["analytics"] = {"error": str(e)}

            results.append(post_data)

    return results


def _get_active_platforms(brand_slug: str) -> list[str]:
    try:
        profile = load_brand_profile(brand_slug)
        return [
            k for k, v in profile.get("platforms", {}).items()
            if isinstance(v, dict) and v.get("active")
        ]
    except Exception:
        return ["instagram", "facebook", "youtube", "pinterest"]


def _notify_viral(brand_slug: str, viral_posts: list[dict]):
    lines = "\n".join(
        f"• {p.get('post_id')} — {p.get('viral_multiplier')}x ({p.get('platform')})"
        for p in viral_posts
    )
    notify(
        f"🚀 *VIRAL DETECTED — {brand_slug}*\n"
        f"{len(viral_posts)} post(s) hit 3x threshold:\n"
        f"{lines}\n"
        f"Follow-up posts being generated now."
    )


def print_analytics_table(analytics_data: list[dict]):
    table = Table(title="Weekly Analytics", show_lines=True)
    table.add_column("Post ID", max_width=25)
    table.add_column("Platform", style="cyan")
    table.add_column("Type")
    table.add_column("Pillar", style="green")
    table.add_column("Impressions", justify="right")
    table.add_column("Eng. Rate", justify="right")
    table.add_column("Saves", justify="right")

    for post in analytics_data:
        a = post.get("analytics", {})
        impressions = a.get("impressions", 0)
        engagement = a.get("engagement_rate", 0)
        saves = a.get("saves", 0)
        table.add_row(
            post.get("post_id", "")[-20:],
            post.get("platform", ""),
            post.get("type", ""),
            post.get("content_pillar", ""),
            f"{impressions:,}" if impressions else "—",
            f"{engagement:.1f}%" if engagement else "—",
            str(saves) if saves else "—",
        )
    console.print(table)
