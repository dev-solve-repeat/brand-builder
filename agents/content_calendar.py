"""
CONTENT CALENDAR AGENT
Two outputs:
  1. Monthly Plan — strategic overview (topics, campaigns, milestones)
  2. Weekly Calendar — execution-ready post list with timing, type, hook, brief

Multi-timezone scheduling:
  US/Canada: EST base times
  Europe:    +5h offset from EST
  Gulf:      +9h offset from EST

Content mix: 40% educational / 25% entertaining / 20% inspirational / 15% promotional
Free tier constraint: ~20 scheduled posts/month via Zernio
"""

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from agents.mentor import log_decision
from utils.claude_client import ask
from utils.file_manager import (
    append_activity_log, brand_context_string,
    load_brand_profile, load_report, save_report,
)
from utils.telegram_notify import notify

console = Console()

PERSONA = """You are a 30-year content strategist and editorial director who has built
content calendars for brands across every major platform. You have planned content for
bootstrapped founders and enterprise marketing teams alike.

You understand the mechanics of every platform algorithm, the psychology of content timing,
and how to build an audience that converts. You plan content with military precision and
creative intelligence — every post has a job to do.

You never fill a calendar with filler. Every post is purposeful, timed correctly, and
contributes to a specific stage in the audience journey (know → like → trust → buy)."""

# ── MONTHLY PLAN ──────────────────────────────────────────────────────────────

MONTHLY_PLAN_PROMPT = """Create a MONTHLY CONTENT PLAN for this brand.

BRAND: {brand_name}
NICHE: {niche}
MONTH: {month_name} {year}
MONTH NUMBER IN BRAND JOURNEY: {brand_month}
ACTIVE PLATFORMS: {platforms}
CONTENT PILLARS:
{content_pillars}
PRODUCTS TO PROMOTE:
{products}

COMPETITIVE CONTEXT (from research):
{research_summary}

PREVIOUS MONTH PERFORMANCE (if available):
{previous_performance}

CONSTRAINTS:
- HeyGen free tier: max 3 AI avatar videos/month (skip if quota exhausted)
- ElevenLabs free tier: max 10,000 characters/month for voiceover
- No paid ads yet — organic only
- Owner is India-based, targeting US + Canada + UK/Europe + Gulf audiences
- All images for Instagram and Pinterest are created manually by the owner — agent saves image prompts only
- All YouTube videos are created manually by the owner in Canva — agent saves scripts only
- Reddit posts are always manual_only (owner posts them directly)

WEEKLY POSTING TARGETS (designed to stay within Zernio free tier of 20 posts/month):
- Instagram: 3 posts/week — 12/month via Zernio (owner provides image)
- Twitter/X: 1 post/week — 4/month via Zernio (thread)
- Pinterest: 1 post/week — 4/month via Zernio (owner provides image)
- YouTube: 2 posts/week — direct upload, NOT via Zernio (owner creates Canva video)
- Reddit: 3 posts/week — manual_only, NOT via Zernio (owner posts directly, no images)
Total Zernio posts: 20/month (exactly free tier)

CONTENT MIX TARGET:
- 40% Educational (builds Know + credibility)
- 25% Entertaining (builds Like + shareability)
- 20% Inspirational (builds Trust + emotional connection)
- 15% Promotional (converts to sales)

Generate the plan in this exact format:

---

# MONTHLY CONTENT PLAN — {month_name} {year}
## Brand: {brand_name}
## Month {brand_month} of brand journey
## Generated: {date}

---

## MONTH THEME AND FOCUS
[What is the overarching theme or campaign for this month?
What stage of the brand journey are we in? What must be accomplished this month?]

**Month {brand_month} Priority:** [e.g., "Build awareness + first sales" / "Double down on what's working" / "Launch new product"]

---

## CONTENT MIX BREAKDOWN (for this month's ~40 posts)
| Content Pillar | Posts | % | Purpose This Month |
|----------------|-------|---|-------------------|
| Educational | | 40% | |
| Entertaining | | 25% | |
| Inspirational | | 20% | |
| Promotional | | 15% | |
| **Total** | **~40** | **100%** | |

---

## PLATFORM ALLOCATION
| Platform | Posts This Month | Post Types | Why This Allocation |
|----------|-----------------|------------|---------------------|
| Instagram | | | |
| YouTube | | | |
| Pinterest | | | |
| Twitter/X | | | |
| Reddit | | | (manual posting — generate content only, owner posts it) |

---

## WEEKLY BREAKDOWN

### Week 1 (Days 1-7) — Theme: [week theme]
**Goal:** [what we're building this week]
| Day | Platform | Type | Pillar | Topic / Hook |
|-----|----------|------|--------|--------------|
| Mon | | | | |
| Tue | | | | |
| Wed | | | | |
| Thu | | | | |
| Fri | | | | |
| Sat | | | | |
| Sun | | | | |

### Week 2 (Days 8-14) — Theme: [week theme]
**Goal:** [what we're building this week]
| Day | Platform | Type | Pillar | Topic / Hook |
|-----|----------|------|--------|--------------|
| Mon | | | | |
| Tue | | | | |
| Wed | | | | |
| Thu | | | | |
| Fri | | | | |
| Sat | | | | |
| Sun | | | | |

### Week 3 (Days 15-21) — Theme: [week theme]
**Goal:** [what we're building this week]
| Day | Platform | Type | Pillar | Topic / Hook |
|-----|----------|------|--------|--------------|
| Mon | | | | |
| Tue | | | | |
| Wed | | | | |
| Thu | | | | |
| Fri | | | | |
| Sat | | | | |
| Sun | | | | |

### Week 4 (Days 22-28+) — Theme: [week theme]
**Goal:** [what we're building this week]
| Day | Platform | Type | Pillar | Topic / Hook |
|-----|----------|------|--------|--------------|
| Mon | | | | |
| Tue | | | | |
| Wed | | | | |
| Thu | | | | |
| Fri | | | | |
| Sat | | | | |
| Sun | | | | |

---

## AI AVATAR VIDEO PLAN (3 videos this month via HeyGen)
| Video # | Week | Platform | Topic | Why This Topic for Video |
|---------|------|----------|-------|--------------------------|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |

---

## PROMOTIONAL STRATEGY (3 promotional posts)
[How and when to introduce the product offer this month.
What's the sequence: awareness → consideration → conversion?]

**Offer angle for Month {brand_month}:** [specific CTA and offer framing]
**Promotional post schedule:** [when each promo post drops and why that timing]

---

## HASHTAG STRATEGY FOR THIS MONTH
[Any hashtag adjustments based on what's trending or what the research showed]
- Primary set: [for main posts]
- Secondary set: [for reach expansion]
- Trending tags to test: [2-3 new ones to experiment with this month]

---

## SUCCESS METRICS FOR THIS MONTH
| Metric | Target | Why This Target |
|--------|--------|-----------------|
| Total impressions | | |
| Avg engagement rate | | |
| Profile visits | | |
| Product link clicks | | |
| Sales / revenue | | |
| New followers | | |

---

## MONTH {brand_month} MENTOR NOTE
[1 paragraph: what marketing concept should the owner pay most attention to this month?
Connect it to the specific content strategy above.]

---

*Content Calendar Agent | Monthly Plan*
*Next update: 1st of {next_month}*
"""

# ── WEEKLY CALENDAR ───────────────────────────────────────────────────────────

WEEKLY_CALENDAR_PROMPT = """Generate a DETAILED WEEKLY CONTENT CALENDAR for execution.

BRAND: {brand_name}
WEEK: {week_label} ({week_start} to {week_end})
ACTIVE PLATFORMS: {platforms}
CONTENT PILLARS:
{content_pillars}
PRODUCTS:
{products}

MONTHLY PLAN CONTEXT (what this week should accomplish):
{monthly_plan_context}

PREVIOUS WEEK PERFORMANCE (if available):
{previous_performance}

TIMING RULES:
- US/Canada base times (EST): 9am, 12pm, 6pm, 9pm
- Europe offset: EST + 5h (so 9am EST = 2pm London/3pm Berlin)
- Gulf offset: EST + 9h (so 9am EST = 6pm Dubai/Riyadh)
- Post at US prime time — Europe and Gulf benefit from the offset automatically

CONSTRAINTS:
- Generate exactly 10 posts this week: 3 Instagram + 1 Twitter/X + 2 YouTube + 1 Pinterest + 3 Reddit
- All Instagram and Pinterest posts: type must be "static" (owner provides image manually)
- All YouTube posts: needs_heygen=false, needs_elevenlabs=false (owner creates Canva video)
- All Reddit posts: manual_only=true, no images
- Spread posts across Mon-Sat (avoid Sunday — low engagement)
- Include at least 4 educational, 3 entertaining/inspirational, 2 promotional across the week

Return ONLY valid JSON in this exact structure — no extra text, no markdown fences:

{{
  "week": "{week_label}",
  "week_start": "{week_start}",
  "week_end": "{week_end}",
  "brand_slug": "{brand_slug}",
  "posts": [
    {{
      "post_id": "{brand_slug}_w{week_num}_{platform_short}_{day_abbr}_01",
      "platform": "instagram",
      "type": "carousel",
      "content_pillar": "educational",
      "topic": "Specific topic description",
      "hook": "Opening line that makes someone stop scrolling",
      "key_points": ["point 1", "point 2", "point 3"],
      "cta": "What should the audience do after seeing this?",
      "scheduled_est": "Monday 9:00 AM EST",
      "scheduled_utc": "2026-04-27T14:00:00Z",
      "needs_heygen": false,
      "needs_elevenlabs": false,
      "manual_only": false,
      "status": "planned"
    }}
  ],
  "week_goal": "What this week must accomplish",
  "content_mix": {{
    "educational": 0,
    "entertaining": 0,
    "inspirational": 0,
    "promotional": 0
  }},
  "notes": "Any important notes for the creative studio"
}}

IMPORTANT: Any post on Reddit must always have "manual_only": true — Reddit bans
automated posting. The content will still be generated for the owner to post manually.
All other platforms should have "manual_only": false.

Generate all {post_count} posts for the week. Be specific with topics and hooks — the creative
studio will use this directly to generate content."""


def generate_monthly_plan(brand_slug: str, month_offset: int = 0) -> str:
    """
    Generate a monthly content strategy plan.
    month_offset: 0 = current month, 1 = next month
    Saves to output/{brand_slug}/MONTHLY_PLAN.md
    Returns the plan text.
    """
    profile = load_brand_profile(brand_slug)
    brand_ctx = brand_context_string(brand_slug)

    brand = profile.get("brand", {})
    brand_name = brand.get("name", brand_slug.replace("-", " ").title())
    niche = brand.get("niche", "")
    content_pillars = "\n".join(profile.get("content_pillars", []))
    products = "\n".join(
        f"- {p['name']}: {p.get('description', '')} (${p.get('price', 0)})"
        for p in profile.get("products", [])
    )
    active_platforms = [
        k for k, v in profile.get("platforms", {}).items()
        if isinstance(v, dict) and v.get("active")
    ]

    now = datetime.now()
    target = now.replace(day=1) + timedelta(days=32 * month_offset)
    target = target.replace(day=1)

    month_names = [
        "", "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"
    ]
    next_month = month_names[(target.month % 12) + 1]

    # Estimate brand journey month (months since first activity log entry)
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

    # Load research summary
    research = load_report(f"output/{brand_slug}/research/ONBOARDING_RESEARCH_REPORT.md")
    research_summary = research[-2000:] if len(research) > 2000 else research

    # Load previous month's analytics if available
    prev_month = (target.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    prev_analytics = load_report(f"output/{brand_slug}/analytics/WEEKLY_REPORT_{prev_month}.md")
    previous_performance = prev_analytics[-1000:] if prev_analytics else "No previous data yet — Month 1."

    console.print(f"\n[bold cyan]Content Calendar Agent[/bold cyan]")
    console.print(f"Generating monthly plan: [italic]{month_names[target.month]} {target.year}[/italic]\n")

    prompt = MONTHLY_PLAN_PROMPT.format(
        brand_name=brand_name,
        niche=niche,
        month_name=month_names[target.month],
        year=target.year,
        brand_month=brand_month,
        platforms=", ".join(active_platforms),
        content_pillars=content_pillars,
        products=products,
        research_summary=research_summary,
        previous_performance=previous_performance,
        date=now.strftime("%Y-%m-%d"),
        next_month=next_month,
    )

    plan = ask(
        task_type="content_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": prompt}],
        brand_context=brand_ctx,
        stream=True,
    )

    output_path = f"output/{brand_slug}/MONTHLY_PLAN.md"
    save_report(output_path, plan)

    from utils.excel_reports import monthly_plan_to_excel
    try:
        excel_path = monthly_plan_to_excel(
            brand_slug, plan, f"{month_names[target.month]} {target.year}"
        )
        console.print(f"[green]✓ Monthly plan Excel → {excel_path}[/green]")
    except Exception as e:
        console.print(f"[yellow]⚠ Excel export skipped: {e}[/yellow]")

    log_decision(
        brand_slug=brand_slug,
        agent="Content Calendar",
        action=f"Generated monthly content plan for {month_names[target.month]} {target.year}",
        reasoning=(
            "Content without a plan is random noise. A monthly plan ensures every post "
            "serves the brand's current stage — Month 1 content looks completely different "
            "from Month 4 content. Planning upfront also allows batching content creation, "
            "which is far more efficient than deciding what to post each day."
        ),
        marketing_principle=(
            "Editorial calendaring: the practice of mapping content to audience journey stages. "
            "Month 1 is almost entirely Know-building (educational + entertaining). "
            "Promotional content before trust is built generates friction, not sales."
        ),
        alternative_considered=(
            "Post ad hoc based on daily inspiration. Risk: inconsistent content mix, "
            "missed platform timing windows, and no coherent narrative across the month."
        ),
        what_to_watch=(
            "Which content pillar drives the most profile visits — that signals "
            "what's bringing new people into the funnel."
        ),
    )

    append_activity_log(brand_slug, {
        "type": "content_calendar",
        "subtype": "monthly_plan",
        "month": target.strftime("%Y-%m"),
        "output": output_path,
    })

    notify(
        f"📅 *Monthly Plan Ready — {month_names[target.month]} {target.year}*\n"
        f"Brand: {brand_name}\n"
        f"Month {brand_month} | {len(active_platforms)} platforms\n"
        f"📂 `{output_path}`"
    )

    console.print(f"\n[green]✓ Monthly plan saved to {output_path}[/green]")
    return plan


def generate_weekly_calendar(brand_slug: str, week_start: datetime = None) -> dict:
    """
    Generate execution-ready weekly calendar as structured JSON.
    week_start: Monday of target week (defaults to current/next Monday)
    Saves to output/{brand_slug}/calendar/week_{YYYY-WW}.json
    Returns the calendar dict.
    """
    profile = load_brand_profile(brand_slug)
    brand_ctx = brand_context_string(brand_slug)

    brand = profile.get("brand", {})
    brand_name = brand.get("name", brand_slug.replace("-", " ").title())
    content_pillars = "\n".join(profile.get("content_pillars", []))
    products = ", ".join(p.get("name", "") for p in profile.get("products", []))
    active_platforms = [
        k for k, v in profile.get("platforms", {}).items()
        if isinstance(v, dict) and v.get("active")
    ]

    # Default to next Monday if not specified
    if week_start is None:
        today = datetime.now()
        days_ahead = (7 - today.weekday()) % 7  # days until Monday
        if days_ahead == 0:
            days_ahead = 7
        week_start = today + timedelta(days=days_ahead)

    week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
    week_end = week_start + timedelta(days=6)
    week_num = week_start.strftime("%U")
    week_label = f"Week {week_num} ({week_start.strftime('%b %d')} – {week_end.strftime('%b %d, %Y')})"

    # Load monthly plan context
    monthly_plan = load_report(f"output/{brand_slug}/MONTHLY_PLAN.md")
    monthly_context = monthly_plan[-2000:] if len(monthly_plan) > 2000 else monthly_plan or "No monthly plan yet."

    # Load previous week performance
    prev_week = week_start - timedelta(days=7)
    prev_week_num = prev_week.strftime("%U")
    prev_perf_path = f"output/{brand_slug}/calendar/week_{prev_week.strftime('%Y')}-{prev_week_num}.json"
    prev_perf_raw = load_report(prev_perf_path)
    previous_performance = "First week — no previous data." if not prev_perf_raw else prev_perf_raw[-500:]

    console.print(f"\n[bold cyan]Content Calendar — Weekly[/bold cyan]")
    console.print(f"Planning: [italic]{week_label}[/italic]\n")

    prompt = WEEKLY_CALENDAR_PROMPT.format(
        brand_name=brand_name,
        week_label=week_label,
        week_start=week_start.strftime("%Y-%m-%d"),
        week_end=week_end.strftime("%Y-%m-%d"),
        platforms=", ".join(active_platforms),
        content_pillars=content_pillars,
        products=products,
        monthly_plan_context=monthly_context,
        previous_performance=previous_performance,
        post_count=10,
        brand_slug=brand_slug,
        week_num=week_num,
        platform_short="ig",
        day_abbr="mon",
    )

    raw = ask(
        task_type="content_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": prompt}],
        brand_context=brand_ctx,
        stream=False,
    )

    calendar = _parse_json(raw)
    if not calendar:
        console.print("[red]Failed to parse weekly calendar JSON — saving raw output.[/red]")
        calendar = {"raw": raw, "parse_error": True}

    # Always force manual_only on Reddit — Zernio cannot post there
    for post in calendar.get("posts", []):
        if post.get("platform") == "reddit":
            post["manual_only"] = True
        # Never generate Facebook posts
        if post.get("platform") == "facebook":
            calendar["posts"].remove(post)

    output_path = f"output/{brand_slug}/calendar/week_{week_start.strftime('%Y')}-{week_num}.json"
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(calendar, f, indent=2)

    from utils.excel_reports import weekly_calendar_to_excel
    try:
        cal_excel = weekly_calendar_to_excel(brand_slug, calendar)
        console.print(f"[green]✓ Weekly calendar Excel → {cal_excel}[/green]")
    except Exception as e:
        console.print(f"[yellow]⚠ Calendar Excel skipped: {e}[/yellow]")

    # Human-readable summary in terminal
    if "posts" in calendar:
        _print_week_table(calendar)

    log_decision(
        brand_slug=brand_slug,
        agent="Content Calendar",
        action=f"Generated weekly calendar: {week_label}",
        reasoning=(
            "Weekly planning translates the monthly strategy into specific, schedulable actions. "
            "The creative studio needs clear briefs — topic, hook, type, timing — not vague ideas."
        ),
        marketing_principle=(
            "Content batching: planning a week at once and briefing all posts in one session "
            "is 3-4x more efficient than deciding daily. It also ensures consistent "
            "narrative flow across the week."
        ),
        what_to_watch=(
            "Compare this week's scheduled post times against engagement peaks from "
            "the previous week's analytics — refine timing as data comes in."
        ),
    )

    append_activity_log(brand_slug, {
        "type": "content_calendar",
        "subtype": "weekly",
        "week": week_start.strftime("%Y-%W"),
        "output": output_path,
        "post_count": len(calendar.get("posts", [])),
    })

    notify(
        f"📋 *Weekly Calendar Ready*\n"
        f"Brand: {brand_name}\n"
        f"{week_label}\n"
        f"{len(calendar.get('posts', []))} posts planned\n"
        f"📂 `{output_path}`"
    )

    console.print(f"\n[green]✓ Weekly calendar saved to {output_path}[/green]")
    return calendar


def get_pending_posts(brand_slug: str) -> list[dict]:
    """Return all planned posts from the current week's calendar that haven't been published."""
    now = datetime.now()
    week_num = now.strftime("%U")
    cal_path = Path(f"output/{brand_slug}/calendar/week_{now.strftime('%Y')}-{week_num}.json")
    if not cal_path.exists():
        return []
    with open(cal_path) as f:
        calendar = json.load(f)
    return [p for p in calendar.get("posts", []) if p.get("status") == "planned"]


def mark_post_status(brand_slug: str, post_id: str, status: str):
    """Update a post's status in its weekly calendar JSON (planned → published / failed)."""
    now = datetime.now()
    week_num = now.strftime("%U")
    cal_path = Path(f"output/{brand_slug}/calendar/week_{now.strftime('%Y')}-{week_num}.json")
    if not cal_path.exists():
        return
    with open(cal_path) as f:
        calendar = json.load(f)
    for post in calendar.get("posts", []):
        if post.get("post_id") == post_id:
            post["status"] = status
            break
    with open(cal_path, "w") as f:
        json.dump(calendar, f, indent=2)


# ── HELPERS ───────────────────────────────────────────────────────────────────

def _parse_json(text: str) -> dict | None:
    text = re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("`").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return None


def _print_week_table(calendar: dict):
    table = Table(title=calendar.get("week", "Weekly Calendar"), show_lines=True)
    table.add_column("Post ID", style="dim", max_width=30)
    table.add_column("Platform", style="cyan")
    table.add_column("Type", style="yellow")
    table.add_column("Pillar", style="green")
    table.add_column("Hook", max_width=50)
    table.add_column("Time (EST)")

    for post in calendar.get("posts", []):
        table.add_row(
            post.get("post_id", ""),
            post.get("platform", ""),
            post.get("type", ""),
            post.get("content_pillar", ""),
            post.get("hook", ""),
            post.get("scheduled_est", ""),
        )
    console.print(table)
