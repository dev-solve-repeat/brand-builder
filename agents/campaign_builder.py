"""
CAMPAIGN BUILDER AGENT
Generates Meta (Facebook/Instagram) ad campaign briefs.
Owner reviews and launches ads manually — this agent produces the brief, copy, and targeting.

Triggered: manually via `python main.py campaign {slug}` OR when analytics show
           organic content is ready to amplify (Month 2+ with proven content).

Output: output/{slug}/campaigns/meta_{date}/
  - CAMPAIGN_BRIEF.md  — full brief for Meta Ads Manager setup
  - ad_copy.md         — primary text, headline, description variants (A/B)
  - targeting.md       — audience setup instructions
  - budget.md          — recommended budget and bidding strategy
"""

from datetime import datetime
from pathlib import Path

from rich.console import Console

from agents.mentor import log_decision
from utils.claude_client import ask
from utils.file_manager import (
    append_activity_log, brand_context_string,
    load_brand_profile, load_report, save_report,
)
from utils.telegram_notify import notify

console = Console()

PERSONA = """You are a 30-year performance marketing strategist who has managed over
$500 million in Meta ad spend across Facebook and Instagram. You have built campaigns
that acquired customers for under $5 CAC and scaled brands from $1K to $1M/month.

You know that most ad accounts fail because: wrong audience targeting, weak creative,
or launching too early (before organic validation). You never recommend paid spend
before there is organic proof of concept — ads amplify what already works.

You produce briefs that a founder can execute in Meta Ads Manager in under 2 hours.
Specific, actionable, nothing vague."""

CAMPAIGN_BRIEF_PROMPT = """Generate a META AD CAMPAIGN BRIEF for this brand.

BRAND: {brand_name}
NICHE: {niche}
PRODUCT TO PROMOTE: {product}
PRODUCT PRICE: ${price}
REVENUE TARGET: $1,000/month
CURRENT STATUS: {organic_status}

TOP PERFORMING ORGANIC CONTENT (to use as ad creative):
{top_performers}

AUDIENCE DATA FROM ORGANIC (what we know so far):
{audience_insights}

BRAND VOICE: {brand_voice}
TARGET MARKETS: US (primary), Canada, UK/Europe, Gulf

Generate a complete campaign brief:

---

# META AD CAMPAIGN BRIEF
## Brand: {brand_name}
## Product: {product}
## Date: {date}
## Campaign Type: {campaign_type}

---

## CAMPAIGN OVERVIEW

**Objective:** [Conversions / Traffic / Awareness — and why this objective for this stage]
**Budget Recommendation:** ${daily_budget}/day for {duration} days = ${total_budget} total
**Expected CPC:** $[X] — [reasoning based on niche benchmarks]
**Expected ROAS:** [X]x — [what would make this campaign successful]

**Why Now?**
[Is this the right time to run paid ads? What organic signals justify spending?
If it's too early, say so — and what milestone to wait for.]

---

## AUDIENCE TARGETING

### Primary Audience (Best Bet)
**Location:** [Specific countries/regions — not just "US"]
**Age:** [Range]
**Gender:** [if relevant]
**Detailed Targeting — Interests:**
- [Specific interest 1 — estimated audience size]
- [Specific interest 2]
- [Specific interest 3]
- [Specific interest 4]
- [Specific interest 5]

**Detailed Targeting — Behaviors:**
- [Behavior 1]
- [Behavior 2]

**Exclude:** [Who to exclude to avoid wasting money]

### Secondary Audience (A/B Test)
[Different targeting approach to test against primary]

### Lookalike Audience (if applicable)
[When to create lookalike and from what source — only relevant if email list or pixel has data]

---

## AD CREATIVE STRATEGY

### Winning Organic Content to Boost
[Which specific post(s) from organic to use as ad creative — and why these work as ads]
Post ID(s): [list]
Why these work as ads: [specific reasoning]

### Ad Format Recommendations
| Format | Placement | Why | Priority |
|--------|-----------|-----|----------|
| | Feed | | |
| | Stories | | |
| | Reels | | |

---

## AD COPY (3 Variants for A/B Testing)

### Variant A — Pain Point Lead
**Primary Text (125 chars for mobile):**
[...]

**Headline (27 chars):**
[...]

**Description (27 chars):**
[...]

**CTA Button:** [Shop Now / Learn More / Get Offer / Sign Up]

---

### Variant B — Benefit Lead
**Primary Text:**
[...]

**Headline:**
[...]

**Description:**
[...]

**CTA Button:** [...]

---

### Variant C — Social Proof Lead
**Primary Text:**
[...]

**Headline:**
[...]

**Description:**
[...]

**CTA Button:** [...]

---

## LANDING PAGE BRIEF
**Destination URL:** [product page or specific landing page]
**Landing Page Must-Haves:**
1. [What must be above the fold]
2. [Social proof requirement]
3. [CTA placement]
4. [Mobile optimization requirement]

**Current landing page gaps (if any):**
[What needs to be fixed before running ads to maximize conversion]

---

## CAMPAIGN STRUCTURE IN META ADS MANAGER

```
Campaign: {brand_name} — [Objective]
├── Ad Set 1: Primary Audience
│   ├── Ad A: Pain Point variant
│   ├── Ad B: Benefit variant
│   └── Ad C: Social Proof variant
└── Ad Set 2: Secondary Audience (lookalike or different interest cluster)
    ├── Ad A: [best performing creative from Ad Set 1]
    └── Ad B: [video if available]
```

**How to set this up in Meta Ads Manager:**
[Step-by-step setup instructions for a founder who hasn't run Meta ads before]

---

## BUDGET ALLOCATION BY MARKET
| Market | Daily Budget | % of Total | Why |
|--------|-------------|------------|-----|
| US | | | |
| Canada | | | |
| UK/Europe | | | |
| Gulf | | | |

---

## SUCCESS METRICS AND KILL SWITCHES

**Day 3 check:** If CTR < [X]%, pause and test new creative
**Day 7 check:** If CPC > $[X], pause and narrow audience
**ROAS target:** If below [X]x after $[Y] spend, stop and review
**Scale trigger:** If ROAS > [X]x for 3 consecutive days, increase budget 20%

---

## WHAT TO WATCH IN FIRST 48 HOURS
1. [Metric 1 — what it means and what to do]
2. [Metric 2]
3. [Metric 3]

---

## MENTOR NOTE ON PAID ADS
[1-2 paragraphs: When is organic vs paid the right tool? Why did we wait until now?
What's the relationship between organic content performance and ad creative performance?
What does "amplifying what works" actually mean in practice?]

---

*Campaign Builder Agent | Meta Ads Brief*
*Owner action required: Set up in Meta Ads Manager at ads.facebook.com*
*Estimated setup time: 90 minutes*
"""


def generate_campaign_brief(brand_slug: str, product_id: str = None) -> str:
    """
    Generate a Meta ad campaign brief for the brand.
    Saves to output/{brand_slug}/campaigns/meta_{date}/CAMPAIGN_BRIEF.md
    Returns the brief text.
    """
    profile = load_brand_profile(brand_slug)
    brand_ctx = brand_context_string(brand_slug)

    brand = profile.get("brand", {})
    brand_name = brand.get("name", brand_slug.replace("-", " ").title())
    niche = brand.get("niche", "")
    brand_voice = brand.get("brand_voice", {}).get("tone", "")

    # Pick product to promote
    products = profile.get("products", [])
    if product_id:
        product = next((p for p in products if p.get("id") == product_id), products[0] if products else {})
    else:
        product = products[0] if products else {}
    product_name = product.get("name", "Main product")
    product_price = product.get("price", 0)

    # Load analytics for top performers
    analytics_dir = Path(f"output/{brand_slug}/analytics")
    recent_report = ""
    if analytics_dir.exists():
        reports = sorted(analytics_dir.glob("WEEKLY_REPORT_*.md"), reverse=True)
        if reports:
            recent_report = reports[0].read_text()[-2000:]

    # Load monthly plan for organic status
    monthly_plan = load_report(f"output/{brand_slug}/MONTHLY_PLAN.md")
    organic_status = monthly_plan[-500:] if monthly_plan else "Early stage — check analytics report for current status."

    # Determine campaign type based on stage
    activity_path = Path(f"output/{brand_slug}/activity_log.jsonl")
    brand_month = 1
    if activity_path.exists():
        lines = activity_path.read_text().strip().splitlines()
        if lines:
            try:
                import json
                first = json.loads(lines[0])
                from datetime import timezone
                first_ts = datetime.fromisoformat(first.get("ts", datetime.now().isoformat()))
                now = datetime.now(timezone.utc)
                brand_month = max(1, (now.year - first_ts.year) * 12 + now.month - first_ts.month + 1)
            except Exception:
                pass

    campaign_type = "Traffic + Conversions" if brand_month >= 2 else "Awareness (too early for conversions)"
    daily_budget = max(5, 10 * brand_month)
    duration = 14
    total_budget = daily_budget * duration

    console.print(f"\n[bold cyan]Campaign Builder Agent[/bold cyan]")
    console.print(f"Building Meta campaign brief for: [italic]{brand_name}[/italic]")
    console.print(f"Product: {product_name} | Budget estimate: ${daily_budget}/day\n")

    prompt = CAMPAIGN_BRIEF_PROMPT.format(
        brand_name=brand_name,
        niche=niche,
        product=product_name,
        price=product_price,
        organic_status=organic_status,
        top_performers=recent_report or "No analytics data yet — run analytics first.",
        audience_insights=recent_report[-500:] if recent_report else "Build organic audience first.",
        brand_voice=brand_voice,
        campaign_type=campaign_type,
        daily_budget=daily_budget,
        duration=duration,
        total_budget=total_budget,
        date=datetime.now().strftime("%Y-%m-%d"),
    )

    brief = ask(
        task_type="content_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": prompt}],
        brand_context=brand_ctx,
        stream=True,
    )

    date_str = datetime.now().strftime("%Y-%m-%d")
    campaign_dir = f"output/{brand_slug}/campaigns/meta_{date_str}"
    Path(campaign_dir).mkdir(parents=True, exist_ok=True)

    output_path = f"{campaign_dir}/CAMPAIGN_BRIEF.md"
    save_report(output_path, brief)

    log_decision(
        brand_slug=brand_slug,
        agent="Campaign Builder",
        action=f"Generated Meta ad campaign brief for {product_name}",
        reasoning=(
            "Paid ads are built on this brief — the targeting, creative, and budget "
            "strategy here determines whether the spend generates positive ROAS or burns money. "
            "A brief forces the right questions before any money is spent."
        ),
        marketing_principle=(
            "Paid amplification: ads don't fix bad organic content — they amplify it. "
            "The best Meta campaigns take content that already proved itself organically "
            "(high saves, high shares, comments that say 'I need this') and pay to "
            "show it to more of the same audience. Ads without organic proof are a gamble."
        ),
        alternative_considered=(
            "Launch ads immediately without organic validation. Risk: unknown creative "
            "performance = high CPCs, wasted budget, and no data on what resonates."
        ),
        what_to_watch=(
            "First 48h CTR on each ad variant — if below 1%, the creative or targeting "
            "is wrong. Pause and fix before spending more."
        ),
    )

    append_activity_log(brand_slug, {
        "type": "campaign_builder",
        "product": product_name,
        "output": output_path,
    })

    notify(
        f"📣 *Campaign Brief Ready*\n"
        f"Brand: {brand_name}\n"
        f"Product: {product_name}\n"
        f"Est. budget: ${daily_budget}/day × {duration} days\n"
        f"📂 `{output_path}`\n"
        f"*Owner action: Set up in Meta Ads Manager*"
    )

    console.print(f"\n[green]✓ Campaign brief saved to {output_path}[/green]")
    console.print("[yellow]Next step: Open Meta Ads Manager → Create campaign → Follow the brief[/yellow]")
    return brief
