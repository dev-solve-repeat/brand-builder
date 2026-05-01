"""
MARKET RESEARCH AGENT
Two modes:
  Type A — Onboarding Research: runs once after brand creation, deep competitive intel
  Type B — Monthly Research: runs on 1st of each month, tracks competitive evolution

Markets: US + Canada + UK/Europe + Gulf
"""

import json
from calendar import month_name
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

PERSONA = """You are a 30-year veteran competitive intelligence analyst and market strategist.
You have tracked market dynamics across digital products, consumer brands, and services for
Fortune 500 companies and bootstrapped founders alike.

You produce intelligence that is ACTIONABLE — not lists of facts, but analysis that tells
a founder exactly what competitors are doing right, what they're missing, and where the
specific opening is. You are thorough, specific, and direct.

Every insight is backed by evidence. Every recommendation is tied to a specific opportunity.
You always search for current, real data — not what you remember from training."""

WEB_SEARCH_TOOL = {
    "type": "web_search_20250305",
    "name": "web_search",
    "max_uses": 10,
}

# ── TYPE A: ONBOARDING RESEARCH ──────────────────────────────────────────────

ONBOARDING_PROMPT = """You are producing a COMPETITIVE INTELLIGENCE REPORT for this brand.
Search the web for current, real data on each market.

BRAND: {brand_name}
NICHE: {niche}
PRODUCTS: {products}
TARGET AUDIENCE: {audience}
ACTIVE PLATFORMS: {platforms}
KNOWN COMPETITORS: {competitors}
CONTENT PILLARS:
{content_pillars}

MARKETS TO ANALYZE: US (primary), Canada, UK/Europe, Gulf (UAE, KSA, Qatar)

Search each market. Find real competitors, real engagement rates, real price points.
Then produce the full report in this exact structure:

---

# ONBOARDING MARKET INTELLIGENCE REPORT
## Brand: {brand_name}
## Date: {date}
## Type: Onboarding (Initial Research)
## Markets: US | Canada | UK/Europe | Gulf

---

## EXECUTIVE SUMMARY
[3-4 sentences. Where does this brand fit in the current market? What is the single biggest
opportunity? What is the single biggest threat? What is the one most important action in Month 1?]

---

## 1. COMPETITIVE LANDSCAPE BY MARKET

### 1.1 United States
**Market Overview:**
[2-3 sentences on the current state of this niche in the US. Is it growing, saturated, fragmented?]

**Key Competitors:**
| Creator / Brand | Followers | Engagement Rate | Price Point | Content Style | What They're Missing |
|-----------------|-----------|-----------------|-------------|---------------|----------------------|
| (search for real ones) | | | | | |

**US Market Opening:**
[The specific angle nobody is occupying. Not "be better" — a concrete, ownable position.]

---

### 1.2 Canada
**Market Overview:**
[How does this niche perform in Canada vs US? Any behavioral or cultural differences?]

**Key Competitors:**
| Creator / Brand | Followers | Platform | Price Point | What They're Missing |
|-----------------|-----------|----------|-------------|----------------------|
| | | | | |

**Canada Market Opening:**
[Specific gap. Often: US brands that ignore Canadian context, or underserved French-Canadian audience.]

---

### 1.3 UK / Europe
**Market Overview:**
[UK market vs broader Europe. Cultural nuances for content and pricing (VAT, currency, tone).]

**Key Competitors:**
| Creator / Brand | Country | Followers | Platform | What They're Missing |
|-----------------|---------|-----------|----------|----------------------|
| | | | | |

**UK/Europe Opening:**
[Specific opportunity. Note: UK ASA rules, GDPR implications, European content preferences.]

---

### 1.4 Gulf (UAE, KSA, Qatar)
**Market Overview:**
[State of digital products in the Gulf. Platform dominance (Instagram, Snapchat, TikTok).
Note high purchasing power but cultural content considerations.]

**Key Competitors:**
| Creator / Brand | Country | Followers | Platform | What They're Missing |
|-----------------|---------|-----------|----------|----------------------|
| | | | | |

**Gulf Opening:**
[Specific opportunity. Consider: Arabic content gaps, Gulf-specific buying occasions, platform mix.]

---

## 2. PLATFORM INTELLIGENCE

### 2.1 Platform Priority by Market
| Platform | US | Canada | UK/Europe | Gulf | Notes |
|----------|----|--------|-----------|------|-------|
| Instagram | | | | | |
| YouTube | | | | | |
| Pinterest | | | | | |
| LinkedIn | | | | | |
| Twitter/X | | | | | |
| Facebook | | | | | |
| TikTok | | | | | |

Rating: 🔥 Primary | ✅ Active | 🔸 Secondary | ⬜ Skip for now

### 2.2 Content Format Performance in This Niche
| Format | Best Markets | Typical Engagement | Best Use Case |
|--------|-------------|-------------------|---------------|
| Carousel | | | |
| Short Video (Reels/Shorts) | | | |
| Static Image | | | |
| Long-form Video | | | |
| Text Post / Thread | | | |
| Stories | | | |

### 2.3 Optimal Posting Times
[Based on current research in this niche. Be specific.]
- US/Canada best times (EST):
- UK/Europe best times (GMT/CET):
- Gulf best times (GST/AST):

---

## 3. CONTENT GAP ANALYSIS

### 3.1 Topics Nobody Is Covering Well
[5-7 specific content angles competitors are neglecting. Include evidence.]
1.
2.
3.
4.
5.

### 3.2 Content Style Gaps
[Specific formats or styles not being done well. E.g., no one does carousels on X topic,
all videos are too long, nobody uses threads for Y subject.]

### 3.3 Keyword and Hashtag Opportunities
**High-volume, lower-competition hashtags to target:**
- #[tag] — [estimated reach / competition level]
- #[tag] — [...]

**Search terms nobody is ranking for well:**
- [keyword] — [estimated monthly searches]
- [keyword] — [...]

---

## 4. PRICING INTELLIGENCE

### 4.1 Current Price Points by Market
| Product Type | US Range | Canada Range | UK/EU Range | Gulf Range | Notes |
|-------------|---------|--------------|-------------|------------|-------|
| | | | | | |

### 4.2 Pricing Recommendation for {brand_name}
[Specific recommended price point(s) with reasoning. Is there a premium gap or a budget gap?
What price maximizes conversion × volume for this brand's audience?]

---

## 5. REGULATORY AND PLATFORM POLICY FLAGS

- **US**: [Content, product, or advertising rules relevant to this niche]
- **Canada**: [CASL implications, bilingual considerations if applicable]
- **UK/Europe**: [GDPR, UK ASA rules, EU consumer protection relevant to this niche]
- **Gulf**: [Content restrictions or cultural requirements for this niche in Gulf markets]

**Platform Policy Notes:**
[Any platform rules affecting this niche — financial content disclosures, health claims,
affiliate disclosure requirements, etc.]

---

## 6. MONTH 1 STRATEGIC RECOMMENDATIONS

### 6.1 The Single Biggest Opportunity Right Now
[One paragraph. The most actionable insight from the entire research above. Be specific.]

### 6.2 Top 3 Competitors to Study Closely
1. [Name + handle] — [What specifically to copy, and what to avoid]
2.
3.

### 6.3 First 30 Days Priority Actions
1. [Action → expected outcome]
2. [Action → expected outcome]
3. [Action → expected outcome]
4. [Action → expected outcome]
5. [Action → expected outcome]

### 6.4 Early Warning Signals
[2-3 things that would indicate a competitor is responding to your entry. What to watch for.]

---

*Report: Market Research Agent | Onboarding Research*
*Date: {date} | Next research: 1st of next month*
"""

# ── TYPE B: MONTHLY RESEARCH ─────────────────────────────────────────────────

MONTHLY_PROMPT = """You are producing a MONTHLY COMPETITIVE INTELLIGENCE UPDATE.
Search for what has actually changed this month. Focus on NEW developments, not a repeat
of the onboarding report.

BRAND: {brand_name}
NICHE: {niche}
MONTH: {month_year}
ACTIVE PLATFORMS: {platforms}
KNOWN COMPETITORS: {competitors}

WHAT WE'VE DONE SO FAR:
{recent_activity}

PREVIOUS RESEARCH SUMMARY (last 1500 chars of onboarding report):
{previous_summary}

Search for current data. Then produce the monthly update:

---

# MONTHLY RESEARCH REPORT — {month_year}
## Brand: {brand_name}
## Date: {date}
## Markets: US | Canada | UK/Europe | Gulf

---

## WHAT CHANGED THIS MONTH

### Competitor Moves
[What did key competitors do differently? New products, new content strategies, new platforms,
price changes, viral moments? Be specific — name the competitor and what they did.]

### Market Shifts
[Platform algorithm changes? Trending topics in this niche? New content formats gaining traction?]

### New Entrants to Watch
[Any new creators or brands entering this niche? Who should we watch and why?]

---

## OPPORTUNITY UPDATES

### New Gaps That Opened Up
[Topics or angles that became available this month that weren't before. Why now?]

### Closing Gaps — Act Fast
[Opportunities that competitors are starting to fill. If we want them, move this week.]

---

## CONTENT INTELLIGENCE UPDATE

### Top Performing Content This Month (In Our Niche)
[5 specific pieces of content that performed well across our target markets.
What made them work — mechanism, not just "good content".]

### Trending Topics to Capitalize On
[3-5 topics trending in this niche right now, with evidence and our specific angle]
1. [Topic] — [evidence] — [our angle]
2.
3.

---

## PLATFORM UPDATES

### Algorithm or Policy Changes
[Anything affecting our posting strategy, content format choices, or organic reach.]

---

## MONTHLY RECOMMENDATIONS

### One Thing to Copy From Competitors This Month
[Specific tactic, format, or angle — with evidence it's working for them]

### One Competitor Gap We Can Exploit Right Now
[Specific opening — what they're getting wrong that we can own]

### Strategy Check: Adjust or Stay the Course?
[Based on this month's intelligence: any changes needed to our current strategy?
Reference what we've been doing (from the recent activity above) and whether it still fits.]

---

*Monthly Research — {month_year} | Generated by Market Research Agent*
*Next monthly research: 1st of {next_month}*
"""


# ── PUBLIC FUNCTIONS ──────────────────────────────────────────────────────────

def run_onboarding_research(brand_slug: str) -> str:
    """
    Type A — runs once after brand creation.
    Deep competitive intel across US/CA/EU/Gulf.
    Saves to output/{brand_slug}/research/ONBOARDING_RESEARCH_REPORT.md
    """
    console.print(f"\n[bold cyan]Market Research Agent[/bold cyan]")
    console.print(f"Onboarding research: [italic]{brand_slug}[/italic]")
    console.print("Searching: US · Canada · UK/Europe · Gulf...\n")

    profile = load_brand_profile(brand_slug)
    brand_ctx = brand_context_string(brand_slug)

    brand = profile.get("brand", {})
    brand_name = brand.get("name", brand_slug.replace("-", " ").title())
    niche = brand.get("niche", "")
    audience = brand.get("target_audience", {}).get("lifestyle", "")
    products = ", ".join(p.get("name", "") for p in profile.get("products", [])) or "digital products"
    active_platforms = [
        k for k, v in profile.get("platforms", {}).items()
        if isinstance(v, dict) and v.get("active")
    ]
    competitors = ", ".join(profile.get("competitors", []))
    content_pillars = "\n".join(profile.get("content_pillars", []))

    prompt = ONBOARDING_PROMPT.format(
        brand_name=brand_name,
        niche=niche,
        products=products,
        audience=audience,
        platforms=", ".join(active_platforms),
        competitors=competitors,
        content_pillars=content_pillars,
        date=datetime.now().strftime("%Y-%m-%d"),
    )

    report = ask(
        task_type="research_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": prompt}],
        brand_context=brand_ctx,
        tools=[WEB_SEARCH_TOOL],
        stream=True,
    )

    output_path = f"output/{brand_slug}/research/ONBOARDING_RESEARCH_REPORT.md"
    save_report(output_path, report)

    log_decision(
        brand_slug=brand_slug,
        agent="Market Research",
        action=f"Completed onboarding competitive research for {brand_name}",
        reasoning=(
            "Before generating any content, we need to know who we're competing with, "
            "what content is working in the niche, and where the gaps are. "
            "Launching without this intelligence means publishing into a void."
        ),
        marketing_principle=(
            "Competitive intelligence is the foundation of positioning. "
            "You cannot differentiate what you haven't analyzed. "
            "David Ogilvy's first rule: know your competition before you speak."
        ),
        alternative_considered=(
            "Skip research and go straight to content. Risk: we'd likely replicate "
            "what already exists and fail to stand out."
        ),
        what_to_watch=(
            "Which competitor has the best engagement rate (not follower count) — "
            "that is the one to study most carefully. Engagement rate reveals what the "
            "audience actually values, not just what they stumble across."
        ),
    )

    append_activity_log(brand_slug, {
        "type": "market_research",
        "subtype": "onboarding",
        "output": output_path,
    })

    notify(
        f"🔍 *Onboarding Research Complete*\n"
        f"Brand: {brand_name}\n"
        f"Markets: US · Canada · UK/Europe · Gulf\n"
        f"📂 `{output_path}`\n"
        f"Review before content planning begins."
    )

    console.print(f"\n[green]✓ Saved to {output_path}[/green]")
    return report


def run_monthly_research(brand_slug: str) -> str:
    """
    Type B — runs on 1st of each month.
    Tracks competitive evolution, new opportunities, algorithm changes.
    Saves to output/{brand_slug}/research/MONTHLY_RESEARCH_{YYYY-MM}.md
    """
    console.print(f"\n[bold cyan]Market Research Agent — Monthly Update[/bold cyan]")

    profile = load_brand_profile(brand_slug)
    brand_ctx = brand_context_string(brand_slug)

    brand = profile.get("brand", {})
    brand_name = brand.get("name", brand_slug.replace("-", " ").title())
    niche = brand.get("niche", "")
    active_platforms = [
        k for k, v in profile.get("platforms", {}).items()
        if isinstance(v, dict) and v.get("active")
    ]
    competitors = ", ".join(profile.get("competitors", []))

    now = datetime.now()
    month_year = now.strftime("%B %Y")
    date_str = now.strftime("%Y-%m")
    next_month_name = month_name[(now.month % 12) + 1]

    # Tail of onboarding report as context
    onboarding = load_report(f"output/{brand_slug}/research/ONBOARDING_RESEARCH_REPORT.md")
    previous_summary = onboarding[-1500:] if len(onboarding) > 1500 else onboarding

    # Recent 30 activity log entries
    activity_path = Path(f"output/{brand_slug}/activity_log.jsonl")
    recent_activity = "No activity logged yet."
    if activity_path.exists():
        lines = activity_path.read_text().strip().splitlines()[-30:]
        entries = []
        for line in lines:
            try:
                e = json.loads(line)
                entries.append(f"- {e.get('type', 'action')}: {e.get('action', e.get('subtype', ''))}")
            except Exception:
                pass
        if entries:
            recent_activity = "\n".join(entries)

    prompt = MONTHLY_PROMPT.format(
        brand_name=brand_name,
        niche=niche,
        month_year=month_year,
        platforms=", ".join(active_platforms),
        competitors=competitors,
        recent_activity=recent_activity,
        previous_summary=previous_summary,
        date=now.strftime("%Y-%m-%d"),
        next_month=next_month_name,
    )

    console.print(f"Researching competitive landscape for {month_year}...\n")

    report = ask(
        task_type="research_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": prompt}],
        brand_context=brand_ctx,
        tools=[WEB_SEARCH_TOOL],
        stream=True,
    )

    output_path = f"output/{brand_slug}/research/MONTHLY_RESEARCH_{date_str}.md"
    save_report(output_path, report)

    log_decision(
        brand_slug=brand_slug,
        agent="Market Research",
        action=f"Monthly competitive research completed for {month_year}",
        reasoning=(
            "Markets evolve. Competitors change strategy. Algorithms shift. "
            "Monthly research ensures our content strategy stays calibrated to "
            "current reality, not last month's landscape."
        ),
        marketing_principle=(
            "Marketing agility: the brands that adapt fastest to market signals win. "
            "Monthly intel separates reactive brands (who notice change 3 months late) "
            "from proactive ones who move before competitors do."
        ),
        what_to_watch=(
            "Any competitor who dramatically changed their content strategy this month — "
            "that signals they found something working, or realized something failed."
        ),
    )

    append_activity_log(brand_slug, {
        "type": "market_research",
        "subtype": "monthly",
        "month": date_str,
        "output": output_path,
    })

    notify(
        f"📊 *Monthly Research Complete — {month_year}*\n"
        f"Brand: {brand_name}\n"
        f"📂 `{output_path}`\n"
        f"Check for new opportunities and competitor moves."
    )

    console.print(f"\n[green]✓ Saved to {output_path}[/green]")
    return report
