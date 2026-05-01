"""
BUSINESS IDEATION — LAUNCH BRIDGE
Stage 3 of 3 in the ideation branch.
Takes a validated idea → runs Business Prospects Agent → runs Brand Creation Agent.
Connects the ideation branch to the main brand building pipeline.
"""

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt

from utils.telegram_notify import notify

console = Console()


def run_launch_bridge(idea: str = None, brainstorm_path: str = None) -> str | None:
    """
    Bridge from ideation to brand pipeline.
    Returns brand_slug if brand was created, None otherwise.
    """
    console.print(Panel(
        "[bold cyan]Launch Bridge[/bold cyan]\n"
        "You've validated your idea. Now let's build the brand.\n\n"
        "This will:\n"
        "  1. Run Business Prospects Agent (market sizing + revenue projection)\n"
        "  2. Run Brand Creation Agent (idea → full brand package)\n"
        "  3. Auto-trigger Market Research\n\n"
        "The whole process takes about 10-15 minutes.",
        expand=False
    ))

    if not idea:
        idea = Prompt.ask(
            "\n[bold]What's the business idea to launch?[/bold]\n"
            "(From your brainstorm session — be specific about the angle)"
        ).strip()

    if not idea:
        console.print("[red]No idea provided. Exiting.[/red]")
        return None

    console.print(f"\n[yellow]Launching pipeline for:[/yellow] {idea}\n")

    # Step 1: Business Prospects Report
    console.print("[bold]Step 1/2 — Business Prospects Report[/bold]")
    console.print("[dim]Analyzing market size, revenue projection, and GO/NO-GO verdict...[/dim]\n")

    from agents.business_prospects import run_prospects_report
    prospects_report = run_prospects_report(idea)

    # Extract verdict
    verdict = "UNKNOWN"
    for line in prospects_report.splitlines():
        if "**Verdict:" in line:
            verdict = line.replace("**Verdict:", "").replace("**", "").strip()
            break

    console.print(f"\n[bold]Prospects Verdict:[/bold] {verdict}\n")

    if "NO-GO" in verdict.upper():
        console.print(
            "[red]The prospects report returned a NO-GO verdict.[/red]\n"
            "Review the report for the specific reason.\n"
        )
        if not Confirm.ask("Override and proceed anyway?"):
            console.print("[yellow]Launch cancelled. Consider brainstorming a different angle.[/yellow]")
            return None

    if "CONDITIONS" in verdict.upper():
        console.print(
            "[yellow]The report recommends fixing some conditions first.[/yellow]\n"
            "Check the prospects report for what needs to be in place.\n"
        )
        if not Confirm.ask("Proceed to brand creation anyway?"):
            console.print("[yellow]Review the conditions in the report and come back when ready.[/yellow]")
            return None

    # Step 2: Brand Creation
    console.print("\n[bold]Step 2/2 — Brand Creation[/bold]")
    console.print("[dim]Building your complete brand from this idea...[/dim]\n")

    from agents.brand_creation import run_brand_creation
    brand_slug = run_brand_creation()

    if not brand_slug:
        console.print("[yellow]Brand creation was cancelled or failed.[/yellow]")
        return None

    # Step 3: Auto-trigger market research
    console.print("\n[yellow]Auto-triggering market research...[/yellow]\n")
    try:
        from agents.market_research import run_onboarding_research
        run_onboarding_research(brand_slug)
    except Exception as e:
        console.print(f"[yellow]Market research failed (run manually): {e}[/yellow]")

    notify(
        f"🚀 *New Brand Launched via Ideation*\n"
        f"Idea: {idea[:60]}\n"
        f"Brand slug: `{brand_slug}`\n"
        f"Prospects verdict: {verdict}\n"
        f"Market research: running\n"
        f"Next: `python main.py run {brand_slug}`"
    )

    console.print(f"\n[bold green]✓ Brand '{brand_slug}' is live and research is underway![/bold green]")
    console.print(f"\n[yellow]Next step:[/yellow] [cyan]python main.py run {brand_slug}[/cyan]")
    return brand_slug
