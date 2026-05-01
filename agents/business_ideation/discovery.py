"""
BUSINESS IDEATION — DISCOVERY
Stage 1 of 3 in the ideation branch.
Takes user's skills, interests, time, and existing assets → researches niches →
scores 5-10 opportunities on market size × competition × monetization speed × personal fit.

Output: output/ideation/discovery_{date}.md
"""

from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.prompt import Prompt

from utils.claude_client import ask
from utils.file_manager import save_report
from utils.telegram_notify import notify

console = Console()

PERSONA = """You are a 30-year business opportunity analyst and venture scout. You have
evaluated thousands of digital business ideas and know exactly what separates a niche
that can generate $1,000/month in 90 days from one that takes 3 years.

You are systematic and honest. You use a scoring framework to remove emotion from the
evaluation. You are not a cheerleader — you tell founders which ideas to avoid and why,
and which ones to pursue and how.

You know the digital product market, coaching market, content creator economics, and
SaaS markets inside out. You specialize in ideas that require no upfront capital and
can be started with a laptop and a social media account."""

DISCOVERY_PROMPT = """Research niche business opportunities for this founder.

FOUNDER PROFILE:
Skills: {skills}
Interests / Passions: {interests}
Available Time: {time_available}
Existing Assets: {existing_assets}
Budget to Start: {budget}
Target Markets: US (primary), Canada, UK/Europe, Gulf
Revenue Target: $1,000/month in Month 1 via organic social media

Research the market for ideas that match this profile. Find niches where:
1. There is proven demand (people are already paying for this)
2. Competition exists but is not dominated by established brands
3. The founder's skills/interests create a genuine advantage
4. Digital products or services can be the monetization layer
5. Organic social content can drive sales without paid ads

Use web search to find real data on each opportunity.
Score each on the framework below.

Generate the report in this exact format:

---

# NICHE OPPORTUNITY DISCOVERY REPORT
## Founder Profile: {founder_summary}
## Date: {date}
## Markets: US | Canada | UK/Europe | Gulf

---

## TOP 5-10 NICHE OPPORTUNITIES

For each opportunity, use this scoring card:

### Opportunity {n}: [Niche Name]

**One-line description:** [What is this business?]

**Why it fits this founder:** [Specific connection to their skills/interests/assets]

**Evidence of demand:**
- Search volume: [specific keywords + estimated monthly searches]
- Existing businesses: [who's doing this + their rough revenue/following]
- Community size: [Reddit/Facebook group sizes, Discord members]
- Price evidence: [what people pay for this today]

**Scoring (1-10 each):**
| Factor | Score | Reasoning |
|--------|-------|-----------|
| Market size | /10 | |
| Competition level (10 = low competition) | /10 | |
| Monetization speed | /10 | |
| Personal fit for this founder | /10 | |
| **TOTAL** | **/40** | |

**Best product type:** [digital product / service / subscription / course / tool]
**Estimated price point:** $[X]
**Estimated time to first $1,000:** [X weeks/months] under [specific conditions]
**Biggest risk:** [The one thing that could kill this]
**The angle nobody is occupying:** [Specific positioning gap]

---

[Repeat for each opportunity]

---

## RANKING SUMMARY

| Rank | Niche | Score | Time-to-$1K | Founder Fit | Verdict |
|------|-------|-------|-------------|-------------|---------|
| 1 | | /40 | | | |
| 2 | | /40 | | | |
| 3 | | /40 | | | |
...

---

## RECOMMENDED TOP 3 TO EXPLORE

### First Choice: [Niche Name]
[2-3 sentences: why this is the strongest opportunity for this specific founder]

### Second Choice: [Niche Name]
[2-3 sentences]

### Third Choice: [Niche Name]
[2-3 sentences]

---

## WHAT TO DO NEXT
1. Review the top 3 options
2. Run `python main.py ideate` → Brainstorm to stress-test each idea
3. The brainstorm session will help you pick one and build the business concept

---

*Discovery Report | Business Ideation Agent*
*Based on market research as of {date}*
"""

WEB_SEARCH_TOOL = {
    "type": "web_search_20250305",
    "name": "web_search",
    "max_uses": 15,
}


def run_discovery() -> str:
    """
    Interactive discovery session: gather founder profile → research niches → score.
    Returns path to saved report.
    """
    console.print("\n[bold cyan]Business Ideation — Discovery[/bold cyan]")
    console.print("Let's find the right niche for you. Answer a few questions.\n")

    skills = Prompt.ask(
        "[bold]What are your skills?[/bold]\n"
        "(Examples: writing, design, Excel, coding, teaching, cooking, fitness, finance...)"
    ).strip()

    interests = Prompt.ask(
        "\n[bold]What topics genuinely interest you?[/bold]\n"
        "(These become your content — you'll talk about this daily for months)"
    ).strip()

    time_available = Prompt.ask(
        "\n[bold]How many hours per week can you dedicate to this?[/bold]",
        default="10-15 hours/week"
    ).strip()

    existing_assets = Prompt.ask(
        "\n[bold]What do you already have?[/bold]\n"
        "(Audience, email list, existing content, products, expertise, blog, social following — "
        "or 'nothing yet')",
        default="Nothing yet"
    ).strip()

    budget = Prompt.ask(
        "\n[bold]Budget to start?[/bold]\n"
        "(We'll plan for zero extra cost, but knowing helps with recommendations)",
        default="$0 — free tools only until first revenue"
    ).strip()

    founder_summary = f"{skills} | {interests} | {time_available} | {existing_assets}"

    console.print("\n[yellow]Researching niche opportunities...[/yellow]")
    console.print("[dim]Searching US, Canada, UK/Europe, and Gulf markets...[/dim]\n")

    prompt = DISCOVERY_PROMPT.format(
        skills=skills,
        interests=interests,
        time_available=time_available,
        existing_assets=existing_assets,
        budget=budget,
        founder_summary=founder_summary,
        date=datetime.now().strftime("%Y-%m-%d"),
    )

    report = ask(
        task_type="research_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": prompt}],
        tools=[WEB_SEARCH_TOOL],
        stream=True,
    )

    date_str = datetime.now().strftime("%Y-%m-%d_%H%M")
    output_path = f"output/ideation/discovery_{date_str}.md"
    save_report(output_path, report)

    notify(
        f"🔍 *Discovery Report Ready*\n"
        f"Niches researched for your profile.\n"
        f"📂 `{output_path}`\n"
        f"Review top opportunities, then run brainstorm."
    )

    console.print(f"\n[green]✓ Discovery report saved to {output_path}[/green]")
    console.print("\n[bold]Next step:[/bold] Run [cyan]python main.py ideate[/cyan] → choose Brainstorm")
    return output_path
