"""
BUSINESS IDEATION — BRAINSTORM
Stage 2 of 3 in the ideation branch.
Interactive coaching session: validates ideas, stress-tests assumptions,
estimates revenue potential, surfaces risks. Saves full transcript.

Output: output/ideation/brainstorm_{idea_slug}_{date}.md
"""

import re
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from utils.claude_client import ask
from utils.file_manager import load_report, save_report
from utils.telegram_notify import notify

console = Console()

PERSONA = """You are a 30-year strategic business coach and entrepreneur. You have built
companies from zero to eight figures, advised hundreds of founders, and seen every type
of business idea succeed and fail.

You have a gift for finding the one fatal flaw in a business idea before the founder
spends 6 months on it. You also know how to strengthen a weak idea into a strong one.

Your coaching style: direct, honest, curious. You ask the questions the founder hasn't
asked themselves. You stress-test every assumption. You don't validate bad ideas to make
people feel good — but you also know how to reframe a flawed idea into a viable one.

You are talking to a founder who has done preliminary research and wants to stress-test
their top idea(s) before committing. Help them get to a clear GO or NO-GO decision,
or a reframe if the original angle is wrong."""

SESSION_SYSTEM = """You are a 30-year strategic business coach running a brainstorm
session for {founder_name}. You have full context of their discovery research.

DISCOVERY RESEARCH CONTEXT:
{discovery_context}

IDEA BEING EVALUATED: {idea}

Your job: help them reach a clear GO/NO-GO/REFRAME decision through questioning and analysis.

When answering:
- Ask ONE probing question per response (don't overwhelm)
- Validate what's solid, challenge what's weak
- Always reference real market evidence, not theory
- When you've gathered enough, give a clear verdict with specific reasoning
- Suggest the exact positioning angle and first product if you give a GO

Keep responses focused. This is a conversation, not a lecture."""

CONTEXT_PROMPT = """Starting a brainstorm session.

The founder wants to evaluate this idea:
{idea}

Before we start, briefly:
1. What's your initial read on this idea (1 sentence)?
2. What's the single biggest question you need answered to give a GO/NO-GO?
3. Ask your first probing question.

Keep it to 3-4 sentences total."""


def run_brainstorm(idea: str = None, discovery_report_path: str = None) -> str:
    """
    Interactive brainstorm coaching session.
    Returns path to saved transcript.
    """
    console.print(Panel(
        "[bold cyan]Business Ideation — Brainstorm Session[/bold cyan]\n"
        "I'll stress-test your idea, surface the risks, and help you reach\n"
        "a clear GO / NO-GO / REFRAME decision.\n\n"
        "Type [bold]done[/bold] or [bold]exit[/bold] to end the session.",
        expand=False
    ))

    # Get idea if not passed
    if not idea:
        idea = Prompt.ask(
            "\n[bold]What business idea do you want to brainstorm?[/bold]\n"
            "(Describe it in 1-2 sentences)"
        ).strip()

    # Load discovery context
    discovery_context = ""
    if discovery_report_path and Path(discovery_report_path).exists():
        full = Path(discovery_report_path).read_text()
        discovery_context = full[-3000:] if len(full) > 3000 else full
    else:
        # Find most recent discovery report
        ideation_dir = Path("output/ideation")
        if ideation_dir.exists():
            reports = sorted(ideation_dir.glob("discovery_*.md"), reverse=True)
            if reports:
                full = reports[0].read_text()
                discovery_context = full[-3000:] if len(full) > 3000 else full

    idea_slug = re.sub(r"[^a-z0-9]+", "-", idea.lower())[:40].strip("-")
    date_str = datetime.now().strftime("%Y-%m-%d_%H%M")

    system = SESSION_SYSTEM.format(
        founder_name="Founder",
        discovery_context=discovery_context or "No prior discovery research available.",
        idea=idea,
    )

    messages = [{"role": "user", "content": CONTEXT_PROMPT.format(idea=idea)}]
    transcript = [
        f"# Brainstorm Session — {idea}\n"
        f"## {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
        f"**Idea being evaluated:** {idea}\n\n---\n\n"
    ]

    # Opening from coach
    console.print("\n[cyan]Coach:[/cyan]", end=" ")
    response = ask(
        task_type="mentor_session",
        system=system,
        messages=messages,
        stream=True,
    )
    messages.append({"role": "assistant", "content": response})
    transcript.append(f"**Coach:** {response}\n\n")

    # Conversation loop
    while True:
        console.print()
        user_input = Prompt.ask("[bold green]You[/bold green]").strip()

        if user_input.lower() in ("exit", "quit", "done", "bye"):
            break
        if not user_input:
            continue

        messages.append({"role": "user", "content": user_input})
        transcript.append(f"**You:** {user_input}\n\n")

        console.print("\n[cyan]Coach:[/cyan]", end=" ")
        response = ask(
            task_type="mentor_session",
            system=system,
            messages=messages,
            stream=True,
        )
        messages.append({"role": "assistant", "content": response})
        transcript.append(f"**Coach:** {response}\n\n")

        # Check if a verdict has been reached
        if any(kw in response.upper() for kw in ("VERDICT: GO", "VERDICT: NO-GO", "VERDICT: REFRAME", "MY VERDICT")):
            console.print("\n[dim]Verdict reached. Continue or type 'done' to end.[/dim]")

    # Ask for final verdict summary if not already given
    if not any("VERDICT" in msg.get("content", "").upper() for msg in messages if msg["role"] == "assistant"):
        messages.append({
            "role": "user",
            "content": "Based on our conversation, give your final verdict: GO, NO-GO, or REFRAME. With the specific reasoning and next step."
        })
        transcript.append(f"**You:** [Requesting final verdict]\n\n")
        console.print("\n[cyan]Coach — Final Verdict:[/cyan]", end=" ")
        final = ask(
            task_type="mentor_session",
            system=system,
            messages=messages,
            stream=True,
        )
        transcript.append(f"**Coach:** {final}\n\n")

    output_path = f"output/ideation/brainstorm_{idea_slug}_{date_str}.md"
    save_report(output_path, "".join(transcript))

    notify(
        f"💡 *Brainstorm Session Complete*\n"
        f"Idea: {idea[:50]}\n"
        f"📂 `{output_path}`\n"
        f"Ready for launch bridge if verdict is GO."
    )

    console.print(f"\n[green]✓ Session saved to {output_path}[/green]")
    console.print("\n[bold]If verdict is GO:[/bold] Run [cyan]python main.py ideate[/cyan] → Launch")
    return output_path
