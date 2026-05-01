"""
BUSINESS PROSPECTS AGENT
Runs FIRST — before any brand work begins.
Takes a business idea and produces a data-backed revenue viability report.
Answers: "Is this worth building? How fast can I hit $1,000/month?"

Markets analyzed: US + Canada + UK/Europe + Gulf
"""

import re
import sys
from datetime import datetime
from pathlib import Path

from utils.claude_client import ask
from utils.file_manager import save_report
from utils.telegram_notify import notify

PERSONA = """You are a 30-year veteran business strategist and market analyst. You have evaluated
over 500 businesses across 40 industries. You have advised bootstrapped founders and Fortune 500
companies alike. You combine McKinsey-level market rigor with real-world founder practicality.

You do NOT produce optimistic reports designed to make people feel good. You produce HONEST
assessments that tell founders exactly what their business can and cannot achieve, with specific
numbers and timelines. Every projection you give has a specific basis — not hope.

Your job right now: evaluate whether this business idea can hit $1,000/month in Month 1 through
organic social media and content marketing, targeting US + Canada + Europe + Gulf markets."""

REPORT_TEMPLATE = """You are producing a BUSINESS PROSPECTS REPORT for the following idea:

IDEA: {idea}
TARGET MARKETS: US (primary), Canada, UK/Europe, Gulf countries
REVENUE TARGET: $1,000 in Month 1 (organic only — no paid ads)
CHANNELS: Social media content marketing (Instagram, YouTube, Pinterest, LinkedIn, Twitter/X)

Produce a complete PROSPECTS REPORT in the exact structure below. Be specific with numbers.
Do NOT hedge excessively. Give your best expert estimate and state your reasoning.

---

# BUSINESS PROSPECTS REPORT
## Idea: {idea}
## Prepared by: Business Prospects Agent (30-year market strategist)
## Date: {date}
## Markets: US | Canada | UK/Europe | Gulf

---

## EXECUTIVE VERDICT
[2-3 sentences. State clearly: GO, GO WITH CONDITIONS, or NO-GO. State the single biggest
reason for your verdict. Be direct — a founder needs to know in 10 seconds.]

**Verdict: [GO / GO WITH CONDITIONS / NO-GO]**

---

## 1. MARKET OPPORTUNITY

### 1.1 Market Size by Region
| Market | Addressable Audience | Market Size (USD) | Growth Rate | Digital Receptivity |
|--------|---------------------|-------------------|-------------|---------------------|
| US | | | | |
| Canada | | | | |
| UK/Europe | | | | |
| Gulf (UAE, KSA, Qatar) | | | | |
| **TOTAL** | | | | |

### 1.2 Demand Signals
- Search volume evidence: [specific keywords + estimated monthly searches]
- Community evidence: [Reddit/forum activity, Facebook group sizes, Discord communities]
- Existing product evidence: [are people already buying this? Who? At what price?]
- Social media evidence: [creators in this space, their follower counts, engagement rates]

### 1.3 Product-Market Fit Assessment
[Is there clear evidence people WANT this? Rate: Strong / Moderate / Weak + evidence]

---

## 2. REVENUE PROJECTION

### 2.1 Unit Economics
| Scenario | Price Point | Units Needed for $1K | Conversion Rate Needed | Realistic? |
|----------|------------|---------------------|----------------------|------------|
| Conservative | | | | |
| Base Case | | | | |
| Optimistic | | | | |

### 2.2 Month 1 Path to $1,000 (Step by Step)
Based on organic social media only:

Week 1: [What happens, what metrics to expect]
Week 2: [What happens, what metrics to expect]
Week 3: [What happens, what metrics to expect]
Week 4: [What happens, conversion events expected]

**Month 1 revenue estimate: $[X] — [Conservative] / $[Y] — [Base] / $[Z] — [Optimistic]**

### 2.3 Time-to-$1,000 Under Each Scenario
- Conservative path: [X months] — requires [specific conditions]
- Base case path: [X months] — requires [specific conditions]
- Optimistic path: [X months] — requires [specific conditions]

### 2.4 What Has to Go RIGHT for Month 1 Target
1. [Specific lever #1 — what must happen and why it might not]
2. [Specific lever #2]
3. [Specific lever #3]

### 2.5 What Could Delay or Block It
1. [Specific risk #1 — probability and mitigation]
2. [Specific risk #2]
3. [Specific risk #3]

---

## 3. COMPETITIVE SNAPSHOT

### 3.1 Who's Already Doing This (Per Market)
| Competitor | Market | Followers | Price Point | What They're Missing |
|-----------|--------|-----------|-------------|---------------------|
| | | | | |
| | | | | |
| | | | | |

### 3.2 Your Opening
[What specific gap exists that our brand can own? This must be specific — not "better quality"
but a concrete positioning angle nobody else is occupying.]

The one thing we can OWN: **[specific angle]**

---

## 4. PLATFORM ROI RANKING (for this specific idea)
Which platform will drive revenue FASTEST for this business:

| Rank | Platform | Why It Works for This Business | Time-to-First-Sale Estimate |
|------|----------|-------------------------------|---------------------------|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |

**Lead with Platform #1 for maximum Month 1 revenue speed.**

---

## 5. VERDICT & RECOMMENDED FIRST ACTIONS

### Overall Assessment
**Verdict: [GO / GO WITH CONDITIONS / NO-GO]**

[3-4 sentences explaining the verdict with specific evidence from the analysis above.]

### If GO — Here's How to Hit $1,000 in Month 1:
1. [Specific action with expected result]
2. [Specific action with expected result]
3. [Specific action with expected result]
4. [Specific action with expected result]
5. [Specific action with expected result]

### The One Thing That Will Make or Break Month 1:
[Single most important factor — be specific]

---

*Report generated by Business Prospects Agent | 30-year market strategist*
*This report is based on market research and pattern matching from 500+ business analyses.*
*It is not a guarantee — it is your best-informed starting point.*
"""


def run_prospects_report(idea: str, brand_slug: str = None) -> str:
    """
    Generate a Business Prospects Report for a given business idea.
    Saves to output/{brand_slug}/PROSPECTS_REPORT.md or output/prospects/{slug}.md
    Returns the report text.
    """
    from rich.console import Console
    console = Console()

    # Derive a safe slug from the idea if no brand_slug provided
    if not brand_slug:
        brand_slug = "prospects/" + re.sub(r"[^a-z0-9]+", "-", idea.lower())[:40].strip("-")

    console.print(f"\n[bold cyan]Business Prospects Agent[/bold cyan]")
    console.print(f"Analyzing: [italic]{idea}[/italic]")
    console.print("Researching markets: US · Canada · UK/Europe · Gulf...\n")

    prompt = REPORT_TEMPLATE.format(
        idea=idea,
        date=datetime.now().strftime("%Y-%m-%d"),
    )

    report = ask(
        task_type="research_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": prompt}],
        stream=True,
    )

    output_path = f"output/{brand_slug}/PROSPECTS_REPORT.md"
    save_report(output_path, report)

    # Extract verdict for Telegram
    verdict = "UNKNOWN"
    for line in report.splitlines():
        if "**Verdict:" in line:
            verdict = line.replace("**Verdict:", "").replace("**", "").strip()
            break

    notify(
        f"📊 *Prospects Report Ready*\n"
        f"Idea: {idea}\n"
        f"Verdict: {verdict}\n"
        f"📂 `{output_path}`\n"
        f"Review before proceeding to brand creation."
    )

    console.print(f"\n[green]✓ Report saved to {output_path}[/green]")
    return report
