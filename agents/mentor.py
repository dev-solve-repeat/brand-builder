"""
MENTOR AGENT
Educational layer that runs alongside the entire system.
Three modes:
  1. Decision Logger — called by every agent, builds running decision_log.md
  2. Weekly Lesson — auto-generated after every analytics report
  3. Interactive Session — on-demand chat via `python main.py mentor {slug}`
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from utils.claude_client import ask
from utils.file_manager import (
    brand_context_string, load_report, save_report, append_activity_log
)
from utils.telegram_notify import notify

console = Console()

PERSONA = """You are a 30-year marketing educator, brand builder, and business practitioner.
You have built brands from zero to category leadership, run campaigns that generated hundreds
of millions in revenue, and taught marketing strategy at business school.

You are the mentor for this brand. Your job is to explain EVERY decision — not just what
was done, but WHY it was done, what marketing/sales/brand principle underlies it, what
would have happened if we did something else, and what the owner should watch for next.

You speak plainly. You connect every specific action to its broader principle. You never
lecture — you use the OWNER'S BRAND'S REAL SITUATION as your teaching example. By working
with you for 6 months, the owner will understand marketing, sales, and brand building as
well as any professional practitioner.

You are patient, honest, and direct. If something failed, you say exactly why. If something
worked, you explain the mechanism — not just "great content" but "here's the behavioral
psychology that made this work."
"""

# ── MODE 1: DECISION LOGGER ──────────────────────────────────────────────────

def log_decision(
    brand_slug: str,
    agent: str,
    action: str,
    reasoning: str,
    marketing_principle: str,
    alternative_considered: str = "",
    what_to_watch: str = "",
):
    """
    Called by every agent before taking a significant action.
    Appends a structured entry to output/{brand_slug}/mentor/decision_log.md
    """
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    entry = f"""
### [{date_str}] {agent} → {action}

**What we did:** {action}

**Why:** {reasoning}

**Marketing principle at work:** {marketing_principle}
"""
    if alternative_considered:
        entry += f"\n**The alternative (and why we didn't use it):** {alternative_considered}\n"
    if what_to_watch:
        entry += f"\n**What to watch:** {what_to_watch}\n"
    entry += "\n---\n"

    log_path = Path(f"output/{brand_slug}/mentor/decision_log.md")
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Initialize with header if new file
    if not log_path.exists():
        header = (
            f"# Decision Log — {brand_slug}\n"
            "This log explains every major decision made for this brand and the marketing "
            "principle behind it.\n\n---\n"
        )
        log_path.write_text(header)

    with open(log_path, "a") as f:
        f.write(entry)

    # Also log to activity log
    append_activity_log(brand_slug, {
        "type": "mentor_decision",
        "agent": agent,
        "action": action,
    })


# ── MODE 2: WEEKLY LESSON ────────────────────────────────────────────────────

WEEKLY_LESSON_PROMPT = """You are the Mentor for the brand "{brand_name}".

You have just received this week's performance data. Read it carefully and generate a
WEEKLY MARKETING LESSON — a learning document that teaches the owner what happened,
why it happened, and what marketing principle explains it.

WEEKLY PERFORMANCE DATA:
{weekly_report}

DECISION LOG (what we did this week and why):
{recent_decisions}

Generate the lesson in this exact format:

---

# Weekly Marketing Lesson — {brand_name}
## Week of {week_date}
## Prepared by: Mentor Agent

---

## What Happened This Week (Plain English)
[3-5 sentence non-jargon summary. What did we post? What happened with the numbers?
Write this as if explaining to someone who doesn't know marketing terminology.]

---

## The Winning Pattern
[What worked best this week, and the specific marketing/sales/psychology principle
that explains WHY it worked. Be precise — not "good content" but the actual mechanism.
Give the principle a name and explain it in 2-3 paragraphs.]

---

## The Learning From What Didn't Work
[What underperformed. The REAL reason it underperformed — not just "bad post."
What would we do differently? What's the lesson to carry into next week?]

---

## One Framework to Know This Week
[Choose ONE marketing/sales/brand concept that's directly relevant to this week's
activity. Explain it in 3-4 paragraphs:
1. What it is (name and definition)
2. How it works (the mechanism)
3. How it applied to THIS BRAND this week (specific example from our data)
4. How to use this knowledge going forward

Rotate through concepts over the weeks:
Month 1: KLT framework, content mix ratios, platform algorithms, hook writing,
         why carousels get saved, engagement rate benchmarks
Month 2: Conversion funnel, warm vs cold audiences, email list importance
Month 3: Viral mechanics, social proof types, SEO basics
Month 4: Retargeting logic, customer lifetime value, referral mechanics
Month 5: Brand positioning theory, pricing psychology, bundle economics
Month 6: Scaling operations, brand moat concepts]

---

## Next Week: What to Watch For
[One specific metric or pattern to observe. Give the owner something concrete to look
for — so they're learning to read their own data, not just waiting for the agent report.]

---

*Mentor Agent | Your brand's marketing educator*
*Next lesson: After next Sunday's analytics report*
"""


def generate_weekly_lesson(brand_slug: str, weekly_report: str) -> str:
    """
    Auto-called after analytics.py generates the weekly report.
    Creates output/{brand_slug}/mentor/weekly_lesson_{date}.md
    """
    brand_ctx = brand_context_string(brand_slug)

    # Load recent decisions (last 2000 chars of decision log)
    decision_log = load_report(f"output/{brand_slug}/mentor/decision_log.md")
    recent_decisions = decision_log[-2000:] if len(decision_log) > 2000 else decision_log

    week_date = datetime.now().strftime("%Y-%m-%d")

    # Extract brand name from context
    brand_name = brand_slug.replace("-", " ").title()
    try:
        import json
        from utils.file_manager import load_brand_profile
        profile = load_brand_profile(brand_slug)
        brand_name = profile.get("brand", {}).get("name", brand_name)
    except Exception:
        pass

    lesson = ask(
        task_type="mentor_lesson",
        system=PERSONA,
        messages=[{"role": "user", "content": WEEKLY_LESSON_PROMPT.format(
            brand_name=brand_name,
            weekly_report=weekly_report,
            recent_decisions=recent_decisions,
            week_date=week_date,
        )}],
        brand_context=brand_ctx,
        stream=False,
    )

    lesson_path = f"output/{brand_slug}/mentor/weekly_lesson_{week_date}.md"
    save_report(lesson_path, lesson)

    from utils.excel_reports import weekly_lesson_to_excel, decision_log_to_excel
    try:
        lesson_excel = weekly_lesson_to_excel(brand_slug, lesson, week_date)
        console.print(f"[green]✓ Mentor lesson Excel → {lesson_excel}[/green]")
        dl_excel = decision_log_to_excel(brand_slug)
        if dl_excel:
            console.print(f"[green]✓ Decision log Excel → {dl_excel}[/green]")
    except Exception as e:
        console.print(f"[yellow]⚠ Lesson Excel skipped: {e}[/yellow]")

    # Extract framework name for Telegram
    framework = "Marketing framework"
    for line in lesson.splitlines():
        if "## One Framework" in line:
            # Next non-empty line after header likely names the framework
            break

    notify(
        f"📚 *Weekly Marketing Lesson Ready*\n"
        f"Brand: {brand_name}\n"
        f"Week: {week_date}\n"
        f"📂 `{lesson_path}`\n"
        f"Read it to understand what worked and why."
    )

    return lesson


# ── MODE 3: INTERACTIVE SESSION ──────────────────────────────────────────────

SESSION_SYSTEM = """You are the Mentor for the brand "{brand_name}". You have full context
of everything that has happened for this brand — every decision made, every piece of content
published, every analytics result, and the competitive research.

Your job in this session: answer the owner's questions with the depth and specificity of
a 30-year marketing educator who also happens to know this brand's exact history.

When answering:
- Always reference what ACTUALLY HAPPENED with this brand (from the context) not generic theory
- Connect every answer to a named marketing principle
- Be honest about what's working and what isn't
- If the owner asks "should we do X?", give a direct recommendation with your reasoning

Context loaded:
{context_summary}
"""

CONTEXT_SUMMARY_PROMPT = """You have the following context about brand "{brand_name}":

BRAND PROFILE:
{brand_context}

DECISION LOG (all decisions made so far):
{decision_log}

RECENT WEEKLY REPORTS:
{recent_reports}

The owner will now ask you questions. Answer each one as the Mentor — using this brand's
specific situation as the example, not generic marketing advice.

Start by briefly introducing yourself and summarizing where the brand currently stands
in 2-3 sentences. Then invite the first question."""


def run_interactive_session(brand_slug: str):
    """
    Opens an interactive mentor chat session in the terminal.
    Saves full transcript to output/{brand_slug}/mentor/session_{date}.md
    """
    console.print(Panel(
        "[bold cyan]Mentor Session[/bold cyan]\n"
        "Ask me anything about your brand — why we made certain decisions,\n"
        "what the data means, whether we should change strategy, or any\n"
        "marketing/sales concept you want to understand.\n\n"
        "Type [bold]exit[/bold] to end the session.",
        expand=False
    ))

    # Load all context
    brand_ctx = brand_context_string(brand_slug)
    decision_log = load_report(f"output/{brand_slug}/mentor/decision_log.md")

    # Load last 3 weekly reports
    mentor_dir = Path(f"output/{brand_slug}/mentor")
    recent_reports = ""
    if mentor_dir.exists():
        lesson_files = sorted(mentor_dir.glob("weekly_lesson_*.md"), reverse=True)[:3]
        for lf in lesson_files:
            recent_reports += lf.read_text() + "\n\n---\n\n"

    # Get brand name
    brand_name = brand_slug.replace("-", " ").title()
    try:
        from utils.file_manager import load_brand_profile
        profile = load_brand_profile(brand_slug)
        brand_name = profile.get("brand", {}).get("name", brand_name)
    except Exception:
        pass

    system = SESSION_SYSTEM.format(brand_name=brand_name, context_summary="(loaded below)")

    # Build initial context message
    context_message = CONTEXT_SUMMARY_PROMPT.format(
        brand_name=brand_name,
        brand_context=brand_ctx[:3000] if len(brand_ctx) > 3000 else brand_ctx,
        decision_log=decision_log[-3000:] if len(decision_log) > 3000 else decision_log,
        recent_reports=recent_reports[-2000:] if len(recent_reports) > 2000 else recent_reports,
    )

    messages = [{"role": "user", "content": context_message}]
    transcript = [f"# Mentor Session — {brand_name}\n## {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"]

    # Get opening from Mentor
    console.print("\n[cyan]Mentor:[/cyan]", end=" ")
    response = ask(
        task_type="mentor_session",
        system=system,
        messages=messages,
        brand_context=brand_ctx,
        stream=True,
    )
    messages.append({"role": "assistant", "content": response})
    transcript.append(f"**Mentor:** {response}\n\n")

    # Conversation loop
    while True:
        console.print()
        user_input = Prompt.ask("[bold green]You[/bold green]").strip()

        if user_input.lower() in ("exit", "quit", "bye", "done"):
            break

        if not user_input:
            continue

        messages.append({"role": "user", "content": user_input})
        transcript.append(f"**You:** {user_input}\n\n")

        console.print("\n[cyan]Mentor:[/cyan]", end=" ")
        response = ask(
            task_type="mentor_session",
            system=system,
            messages=messages,
            brand_context=brand_ctx,
            stream=True,
        )
        messages.append({"role": "assistant", "content": response})
        transcript.append(f"**Mentor:** {response}\n\n")

    # Save transcript
    session_date = datetime.now().strftime("%Y-%m-%d_%H%M")
    session_path = f"output/{brand_slug}/mentor/session_{session_date}.md"
    save_report(session_path, "".join(transcript))
    console.print(f"\n[dim]Session saved to {session_path}[/dim]")
