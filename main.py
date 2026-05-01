"""
MAIN CLI — Brand Building Agents
Usage:
  python main.py prospects "{idea}"  → Business viability report before building
  python main.py create              → Build a brand from scratch (idea → full brand)
  python main.py run {slug}          → Run daily orchestrator for a brand
  python main.py ideate              → Business ideation (discover → brainstorm → launch)
  python main.py report {slug}       → Generate weekly analytics report now
  python main.py tokens              → Show token usage + cost summary
  python main.py mentor {slug}       → Interactive mentor session for a brand
  python main.py campaign {slug}     → Generate Meta ad campaign brief
  python main.py research {slug}     → Run market research now
  python main.py calendar {slug}     → Generate content calendar (monthly + weekly)
  python main.py media {slug} {post_id} {url}  → Set media URL for a post, then publish
"""

import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()

HELP_TEXT = """
[bold cyan]Brand Building Agents[/bold cyan] — Autonomous Social Media Brand Builder

[bold]Commands:[/bold]

  [cyan]python main.py prospects "{idea}"[/cyan]
    Run before building anything. Get a market sizing + revenue projection report.
    Example: python main.py prospects "Notion templates for personal finance"

  [cyan]python main.py create[/cyan]
    Build a complete brand from your business idea.
    Generates: name, tagline, positioning, AI persona, content pillars.

  [cyan]python main.py run {slug}[/cyan]
    Run the daily orchestrator for an existing brand.
    Generates content → publishes → checks for viral posts.

  [cyan]python main.py ideate[/cyan]
    Business ideation branch: discover niches → brainstorm → launch.
    Use this when you don't have a business idea yet.

  [cyan]python main.py report {slug}[/cyan]
    Generate the weekly analytics report + mentor lesson right now.

  [cyan]python main.py tokens[/cyan]
    Show token usage and cost estimates across all brands.

  [cyan]python main.py mentor {slug}[/cyan]
    Open an interactive mentor session. Ask anything about your brand.

  [cyan]python main.py campaign {slug}[/cyan]
    Generate a Meta (Facebook/Instagram) ad campaign brief.
    Owner sets up the campaign manually in Meta Ads Manager.

  [cyan]python main.py research {slug}[/cyan]
    Run market research right now (onboarding or monthly update).

  [cyan]python main.py calendar {slug}[/cyan]
    Generate the monthly content plan + this week's calendar.

  [cyan]python main.py media {slug} {post_id} {url}[/cyan]
    Set the media URL for a post and trigger publishing.
    Use ImgBB Direct links for images (i.ibb.co/...), YouTube URLs for videos.
    Example: python main.py media velora velora_w17_pt_fri_05 https://i.ibb.co/abc/image.png
"""


def cmd_prospects(args: list):
    if not args:
        console.print("[red]Usage: python main.py prospects \"your business idea\"[/red]")
        return
    idea = " ".join(args)
    from agents.business_prospects import run_prospects_report
    run_prospects_report(idea)


def cmd_create(_args: list):
    from agents.brand_creation import run_brand_creation
    brand_slug = run_brand_creation()
    if brand_slug:
        # Auto-trigger onboarding research after brand creation
        console.print("\n[yellow]Auto-triggering market research...[/yellow]")
        try:
            from agents.market_research import run_onboarding_research
            run_onboarding_research(brand_slug)
        except Exception as e:
            console.print(f"[yellow]Market research can be run manually: {e}[/yellow]")

        # Generate initial monthly plan
        console.print("\n[yellow]Generating initial monthly plan...[/yellow]")
        try:
            from agents.content_calendar import generate_monthly_plan
            generate_monthly_plan(brand_slug)
        except Exception as e:
            console.print(f"[yellow]Monthly plan can be run manually: {e}[/yellow]")


def cmd_run(args: list):
    if not args:
        console.print("[red]Usage: python main.py run {brand-slug}[/red]")
        _list_brands()
        return
    from orchestrator import run
    run(args[0])


def cmd_ideate(_args: list):
    console.print(Panel(
        "[bold cyan]Business Ideation Branch[/bold cyan]\n"
        "Three stages:\n"
        "  1. [bold]Discover[/bold] — Research niches that match your skills and interests\n"
        "  2. [bold]Brainstorm[/bold] — Stress-test your idea with a 30-year business coach\n"
        "  3. [bold]Launch[/bold] — Run the full brand building pipeline on your chosen idea",
        expand=False
    ))

    console.print("\nWhat would you like to do?")
    console.print("  [cyan]1[/cyan] — Discover new niche opportunities")
    console.print("  [cyan]2[/cyan] — Brainstorm / stress-test an idea I have")
    console.print("  [cyan]3[/cyan] — Launch a validated idea into brand pipeline")

    from rich.prompt import Prompt
    choice = Prompt.ask("\nChoose", choices=["1", "2", "3"]).strip()

    if choice == "1":
        from agents.business_ideation.discovery import run_discovery
        run_discovery()
    elif choice == "2":
        from agents.business_ideation.brainstorm import run_brainstorm
        idea = Prompt.ask("What's your idea?").strip()
        run_brainstorm(idea)
    elif choice == "3":
        from agents.business_ideation.launch_bridge import run_launch_bridge
        run_launch_bridge()


def cmd_report(args: list):
    if not args:
        console.print("[red]Usage: python main.py report {brand-slug}[/red]")
        _list_brands()
        return
    from agents.analytics import generate_weekly_report
    generate_weekly_report(args[0])


def cmd_tokens(_args: list):
    import json
    from pathlib import Path
    from utils.token_tracker import TokenTracker
    from utils.file_manager import get_all_active_brands

    tracker = TokenTracker()

    # Per-brand monthly cost table
    brands = get_all_active_brands()
    brand_table = Table(title="Monthly Token Cost by Brand", show_lines=True)
    brand_table.add_column("Brand", style="cyan")
    brand_table.add_column("This Month Cost", justify="right")
    brand_table.add_column("Status")

    total_cost = 0.0
    for slug in brands:
        cost = tracker.brand_monthly_cost(slug)
        total_cost += cost
        status = "[red]⚠ Over $5[/red]" if cost > 5.0 else "[green]✓ OK[/green]"
        brand_table.add_row(slug, f"${cost:.4f}", status)

    if not brands:
        brand_table.add_row("[dim]No brands yet[/dim]", "—", "—")

    console.print(brand_table)
    console.print(f"\n[bold]Total this month across all brands: ${total_cost:.4f}[/bold]")

    if total_cost > 5.0:
        console.print("[yellow]⚠ Monthly cost exceeds $5 threshold.[/yellow]")

    # Recent call log from first brand (if any)
    if brands:
        log_path = Path(f"output/{brands[0]}/token_usage.jsonl")
        if log_path.exists():
            console.print(f"\n[dim]Recent calls for {brands[0]}:[/dim]")
            lines = log_path.read_text().strip().splitlines()[-10:]
            call_table = Table(show_lines=False, show_header=True)
            call_table.add_column("Time", style="dim")
            call_table.add_column("Task")
            call_table.add_column("Model", style="cyan")
            call_table.add_column("In", justify="right")
            call_table.add_column("Out", justify="right")
            call_table.add_column("Cost", justify="right")
            for line in lines:
                try:
                    e = json.loads(line)
                    call_table.add_row(
                        e.get("ts", "")[:16],
                        e.get("task", ""),
                        e.get("model", "").split("-")[1] if "-" in e.get("model", "") else e.get("model", ""),
                        f"{e.get('input_tokens', 0):,}",
                        f"{e.get('output_tokens', 0):,}",
                        f"${e.get('cost_usd', 0):.4f}",
                    )
                except Exception:
                    pass
            console.print(call_table)


def cmd_mentor(args: list):
    if not args:
        console.print("[red]Usage: python main.py mentor {brand-slug}[/red]")
        _list_brands()
        return
    from agents.mentor import run_interactive_session
    run_interactive_session(args[0])


def cmd_campaign(args: list):
    if not args:
        console.print("[red]Usage: python main.py campaign {brand-slug}[/red]")
        _list_brands()
        return
    from agents.campaign_builder import generate_campaign_brief
    brand_slug = args[0]
    product_id = args[1] if len(args) > 1 else None
    generate_campaign_brief(brand_slug, product_id)


def cmd_research(args: list):
    if not args:
        console.print("[red]Usage: python main.py research {brand-slug}[/red]")
        _list_brands()
        return
    brand_slug = args[0]
    from pathlib import Path
    from rich.prompt import Prompt

    onboarding_exists = Path(f"output/{brand_slug}/research/ONBOARDING_RESEARCH_REPORT.md").exists()

    if not onboarding_exists:
        console.print("No onboarding research found — running initial research...")
        from agents.market_research import run_onboarding_research
        run_onboarding_research(brand_slug)
    else:
        choice = Prompt.ask(
            "Onboarding research already exists. Run [bold]monthly[/bold] update or [bold]redo[/bold] onboarding?",
            choices=["monthly", "redo"],
            default="monthly",
        )
        if choice == "monthly":
            from agents.market_research import run_monthly_research
            run_monthly_research(brand_slug)
        else:
            from agents.market_research import run_onboarding_research
            run_onboarding_research(brand_slug)


def cmd_media(args: list):
    if len(args) < 3:
        console.print("[red]Usage: python main.py media {slug} {post_id} {url}[/red]")
        console.print("[dim]Example: python main.py media velora velora_w17_pt_fri_05 https://i.ibb.co/abc/image.png[/dim]")
        return

    brand_slug, post_id, url = args[0], args[1], args[2]

    import json
    from pathlib import Path
    from datetime import datetime, timezone

    # Find the post directory by searching all platform subdirs
    output_root = Path(f"output/{brand_slug}")
    status_file = None
    for candidate in output_root.rglob(f"{post_id}/status.json"):
        status_file = candidate
        break

    if not status_file:
        console.print(f"[red]Post '{post_id}' not found under output/{brand_slug}/[/red]")
        return

    data = json.loads(status_file.read_text())
    platform = data.get("platform", "")

    is_youtube = "youtube.com/watch" in url or "youtu.be/" in url

    data["media_url"] = url
    data["updated_at"] = datetime.now(timezone.utc).isoformat()

    if is_youtube:
        data["status"] = "published"
        data.pop("error", None)
        console.print(f"[green]✓ YouTube URL set — marked as published (no Zernio needed)[/green]")
    else:
        # Reset to ready unless already published — handles needs_media, error, or
        # scheduled-with-empty-zernio_post_id (URL was missing when first scheduled)
        if data.get("status") != "published":
            data["status"] = "ready"
        data.pop("error", None)
        console.print(f"[green]✓ Media URL set for {post_id}[/green]")

    status_file.write_text(json.dumps(data, indent=2))
    console.print(f"[dim]Updated: {status_file}[/dim]")

    if not is_youtube:
        console.print(f"\n[yellow]Now run:[/yellow] python main.py run {brand_slug}")
        from orchestrator import run
        run(brand_slug)


def cmd_calendar(args: list):
    if not args:
        console.print("[red]Usage: python main.py calendar {brand-slug}[/red]")
        _list_brands()
        return
    brand_slug = args[0]
    from rich.prompt import Prompt

    choice = Prompt.ask(
        "Generate [bold]monthly plan[/bold], [bold]weekly calendar[/bold], or [bold]both[/bold]?",
        choices=["monthly", "weekly", "both"],
        default="both",
    )

    from agents.content_calendar import generate_monthly_plan, generate_weekly_calendar

    if choice in ("monthly", "both"):
        generate_monthly_plan(brand_slug)

    if choice in ("weekly", "both"):
        calendar = generate_weekly_calendar(brand_slug)
        if calendar.get("posts"):
            from datetime import datetime, timezone
            from agents.creative_studio import generate_week_content
            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            todays_posts = [
                p for p in calendar["posts"]
                if not p.get("scheduled_utc") or p["scheduled_utc"][:10] == today_str
            ]
            if todays_posts:
                if Prompt.ask(
                    f"\nGenerate content for today's {len(todays_posts)} post(s) now?",
                    choices=["yes", "no"],
                    default="yes",
                ) == "yes":
                    generate_week_content(brand_slug, {"posts": todays_posts, "week": calendar.get("week", "")})
            else:
                console.print(f"\n[dim]No posts scheduled for today. Run 'python main.py run {brand_slug}' daily.[/dim]")


def _list_brands():
    from utils.file_manager import get_all_active_brands
    brands = get_all_active_brands()
    if brands:
        console.print(f"\n[dim]Active brands: {', '.join(brands)}[/dim]")
    else:
        console.print("[dim]No active brands. Run 'python main.py create' to get started.[/dim]")


COMMANDS = {
    "prospects": cmd_prospects,
    "create": cmd_create,
    "run": cmd_run,
    "ideate": cmd_ideate,
    "report": cmd_report,
    "tokens": cmd_tokens,
    "mentor": cmd_mentor,
    "campaign": cmd_campaign,
    "research": cmd_research,
    "calendar": cmd_calendar,
    "media": cmd_media,
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        console.print(HELP_TEXT)
        return

    command = sys.argv[1].lower()
    args = sys.argv[2:]

    if command not in COMMANDS:
        console.print(f"[red]Unknown command: {command}[/red]")
        console.print(HELP_TEXT)
        sys.exit(1)

    COMMANDS[command](args)


if __name__ == "__main__":
    main()
