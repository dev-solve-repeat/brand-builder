"""
BRAND CREATION AGENT
Takes a rough business idea → generates a complete brand from scratch.
User reviews and approves each element before anything is saved.
Philosophy: "Tell me your idea. I'll build the brand. You review and approve."
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm

from utils.claude_client import ask
from utils.file_manager import save_brand_profile, save_ai_persona
from utils.telegram_notify import notify

console = Console()

PERSONA = """You are a 30-year brand architect who has built brand identities from zero to
household names. You have positioned brands in the most saturated markets and found the one
angle nobody else saw. You combine David Aaker's brand equity theory with platform-native
thinking. You never accept 'we're for everyone' as a positioning.

You build brands with precision. Every name you suggest has a reason. Every positioning
statement is differentiated. Every AI persona you create feels real, not generic.

You are now building a brand for a founder who has given you their business idea. Generate
everything — name, positioning, voice, persona, content pillars — with the depth and
specificity of someone who has done this 500 times."""

GENERATION_PROMPT = """Build a complete brand for the following business:

IDEA: {idea}
KNOWN DETAILS: {known_details}
TARGET MARKETS: US (primary), Canada, UK/Europe, Gulf
REVENUE TARGET: $1,000/month starting Month 1

Generate the following brand package in valid JSON format. Be specific and creative.
No generic names or vague positioning. Every choice must be defensible.

Return ONLY valid JSON in this exact structure:

{{
  "brand_names": [
    {{
      "name": "BrandName",
      "reasoning": "Why this name works — specific logic, not just 'it sounds good'",
      "domain_likely_available": true
    }},
    {{
      "name": "BrandName2",
      "reasoning": "...",
      "domain_likely_available": true
    }},
    {{
      "name": "BrandName3",
      "reasoning": "...",
      "domain_likely_available": true
    }},
    {{
      "name": "BrandName4",
      "reasoning": "...",
      "domain_likely_available": true
    }},
    {{
      "name": "BrandName5",
      "reasoning": "...",
      "domain_likely_available": true
    }},
    {{
      "name": "BrandName6",
      "reasoning": "...",
      "domain_likely_available": true
    }},
    {{
      "name": "BrandName7",
      "reasoning": "...",
      "domain_likely_available": true
    }},
    {{
      "name": "BrandName8",
      "reasoning": "...",
      "domain_likely_available": true
    }}
  ],
  "tagline": "6-10 word tagline that captures the brand's promise",
  "positioning_statement": "For [target audience] who [pain point], [brand name] is the [category] that [key benefit] because [reason to believe].",
  "brand": {{
    "description": "One sentence description of the brand",
    "niche": "specific niche keywords",
    "founding_story": "2-3 sentence founding story that makes the brand feel real and mission-driven",
    "target_audience": {{
      "age_range": "XX-XX",
      "gender_split": "XX% female, XX% male",
      "location": "United States primary, Canada/UK/Europe/Gulf secondary",
      "lifestyle": "3-4 word lifestyle descriptors",
      "income_level": "$XX,XXX-$XX,XXX/year",
      "pain_points": ["pain point 1", "pain point 2", "pain point 3"],
      "aspirations": ["aspiration 1", "aspiration 2", "aspiration 3"]
    }},
    "brand_voice": {{
      "tone": "2-3 adjective tone description",
      "personality": ["trait1", "trait2", "trait3", "trait4"],
      "writing_style": "one sentence describing how to write",
      "words_to_use": ["word1", "word2", "word3", "word4", "word5"],
      "words_to_avoid": ["word1", "word2", "word3"]
    }},
    "visual_identity": {{
      "primary_color": "#XXXXXX",
      "secondary_colors": ["#XXXXXX", "#XXXXXX", "#XXXXXX"],
      "font_primary": "Font Name Bold",
      "font_secondary": "Font Name Regular",
      "visual_style": "2-3 word visual style description"
    }},
    "markets": {{
      "primary": "US",
      "secondary": ["Canada", "UK", "Europe", "Gulf"],
      "content_language": "English",
      "posting_strategy": {{
        "us_canada": "EST timezone base",
        "europe": "+5h offset posts for peak UK/EU times",
        "gulf": "+9h offset — US morning posts hit Gulf evening"
      }}
    }}
  }},
  "products": [
    {{
      "id": "prod-001",
      "name": "Product Name",
      "type": "digital",
      "price": 0.00,
      "description": "What it is and what it does",
      "key_benefits": ["benefit 1", "benefit 2", "benefit 3"],
      "unique_selling_points": ["USP 1", "USP 2"],
      "link": "https://[domain].com/[product]"
    }}
  ],
  "platforms": {{
    "instagram": {{"active": true, "handle": "@[slug]"}},
    "facebook": {{"active": true, "handle": "[BrandName]"}},
    "youtube": {{"active": true, "handle": "@[slug]"}},
    "linkedin": {{"active": false}},
    "twitter_x": {{"active": true, "handle": "@[slug]"}},
    "pinterest": {{"active": true, "handle": "[slug]"}},
    "reddit": {{"active": true, "subreddits": ["r/relevant1", "r/relevant2", "r/relevant3"]}}
  }},
  "competitors": ["@competitor1", "@competitor2", "@competitor3"],
  "content_pillars": [
    "Pillar 1 — Educational (description)",
    "Pillar 2 — Entertaining (description)",
    "Pillar 3 — Inspirational (description)",
    "Pillar 4 — Social Proof (description)",
    "Pillar 5 — Promotional (description)"
  ],
  "hashtag_sets": {{
    "primary": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5"],
    "secondary": ["#tag6", "#tag7", "#tag8", "#tag9", "#tag10"],
    "broad": ["#tag11", "#tag12", "#tag13"]
  }},
  "milestones": {{
    "month_1": {{"followers_target": 5000, "revenue_target": 1000}},
    "month_6": {{"followers_target": 1000000, "revenue_target": 15000}},
    "reinvestment_rule": "After $1000: invest $500. Each additional $1000: invest $250."
  }}
}}"""

MORE_NAMES_PROMPT = """Generate 8 MORE brand name options for the following business.

IDEA: {idea}
KNOWN DETAILS: {known_details}
NAMES ALREADY SHOWN (do NOT repeat these): {already_shown}

Rules:
- Every name must be completely different in style and angle from names already shown.
- Try different directions: coined words, metaphors, action words, initials+word combos, foreign-word derivatives, portmanteau, etc.
- No generic names or vague positioning. Every choice must be defensible.

Return ONLY valid JSON:

{{
  "brand_names": [
    {{"name": "BrandName", "reasoning": "Specific logic for this name.", "domain_likely_available": true}},
    {{"name": "BrandName2", "reasoning": "...", "domain_likely_available": true}},
    {{"name": "BrandName3", "reasoning": "...", "domain_likely_available": true}},
    {{"name": "BrandName4", "reasoning": "...", "domain_likely_available": true}},
    {{"name": "BrandName5", "reasoning": "...", "domain_likely_available": true}},
    {{"name": "BrandName6", "reasoning": "...", "domain_likely_available": true}},
    {{"name": "BrandName7", "reasoning": "...", "domain_likely_available": true}},
    {{"name": "BrandName8", "reasoning": "...", "domain_likely_available": true}}
  ]
}}"""

PERSONA_PROMPT = """Now create the AI persona for this brand.

Brand name (chosen): {brand_name}
Brand niche: {niche}
Brand voice: {voice_tone}
Target audience: {audience}

The AI persona is a fictional spokesperson — NOT the owner's face or voice.
This persona will appear in all videos, carousels, and content.

Return ONLY valid JSON:

{{
  "persona": {{
    "name": "First Last",
    "role": "{brand_name}'s [role title]",
    "tagline": "One sentence about what this persona stands for",
    "appearance": {{
      "age": "early/mid/late 20s/30s/40s",
      "ethnicity": "describe naturally",
      "style": "clothing and overall look in 5-7 words",
      "heygen_avatar_id": "SET_AFTER_HEYGEN_SETUP"
    }},
    "voice": {{
      "elevenlabs_voice_id": "SET_AFTER_ELEVENLABS_SETUP",
      "tone": "2-3 adjective tone",
      "pace": "slow/medium/medium-fast/fast",
      "catchphrases": [
        "Catchphrase 1 — something this person always says",
        "Catchphrase 2",
        "Catchphrase 3"
      ]
    }},
    "personality": {{
      "traits": ["trait1", "trait2", "trait3", "trait4"],
      "expertise": ["expertise area 1", "expertise area 2", "expertise area 3"],
      "content_style": "One sentence: how do they present content?",
      "what_they_never_do": ["never does 1", "never does 2", "never does 3"]
    }},
    "content_persona_brief": "2-3 sentence character brief — who is this person in their audience's life? Why do people trust them?"
  }}
}}"""


def run_brand_creation() -> str:
    """
    Interactive brand creation session.
    Returns the brand slug of the created brand.
    """
    console.print(Panel(
        "[bold cyan]Brand Creation Agent[/bold cyan]\n"
        "Tell me your business idea. I'll build the complete brand.\n"
        "You review and approve before anything is saved.",
        expand=False
    ))

    # Step 1: Gather idea
    console.print("\n[bold]Step 1: Your Business Idea[/bold]")
    idea = Prompt.ask(
        "\nWhat's your business? Describe it like you'd tell a friend"
    ).strip()

    console.print("\nWhat do you already know about it?")
    console.print("[dim](Brand name, price, specific audience, colors — anything. "
                  "Press Enter to skip / generate everything)[/dim]")
    known_details = Prompt.ask("Known details").strip() or "Generate everything from scratch."

    # Step 2: Generate brand package
    console.print("\n[yellow]Generating your brand package...[/yellow]")

    brand_json_str = ask(
        task_type="brand_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": GENERATION_PROMPT.format(
            idea=idea,
            known_details=known_details,
        )}],
        stream=False,
    )

    brand_data = _parse_json_response(brand_json_str)
    if not brand_data:
        console.print("[red]Failed to generate brand. Please try again.[/red]")
        return None

    # Step 3: Review brand names — loop until user picks one
    console.print("\n[bold]Step 2: Choose Your Brand Name[/bold]")
    console.print("[dim]Keep asking for more batches until you find one you love.[/dim]\n")

    all_names = brand_data.get("brand_names", [])
    shown_names = [n["name"] for n in all_names]
    batch_start = 1
    chosen_name = None

    while chosen_name is None:
        # Display current batch
        batch = all_names[batch_start - 1:]
        for i, n in enumerate(batch, batch_start):
            console.print(f"  [cyan]{i}.[/cyan] [bold]{n['name']}[/bold]")
            console.print(f"     {n['reasoning']}")
            if n.get("domain_likely_available"):
                console.print("     [green]Domain likely available[/green]")
            console.print()

        console.print("[dim]Enter a number to pick · 'more' for 8 new options · or type your own name[/dim]")
        choice = Prompt.ask("Your choice").strip()

        if choice.lower() == "more":
            console.print("\n[yellow]Generating 8 more name options...[/yellow]")
            more_json_str = ask(
                task_type="brand_strategy",
                system=PERSONA,
                messages=[{"role": "user", "content": MORE_NAMES_PROMPT.format(
                    idea=idea,
                    known_details=known_details,
                    already_shown=", ".join(shown_names),
                )}],
                stream=False,
            )
            more_data = _parse_json_response(more_json_str)
            if more_data and "brand_names" in more_data:
                new_names = more_data["brand_names"]
                batch_start = len(all_names) + 1
                all_names.extend(new_names)
                shown_names.extend(n["name"] for n in new_names)
                console.print()
            else:
                console.print("[red]Could not generate more names. Try again or type your own.[/red]\n")
        elif choice.isdigit() and 1 <= int(choice) <= len(all_names):
            chosen_name = all_names[int(choice) - 1]["name"]
        elif choice == "":
            console.print("[dim]Enter a number, 'more', or your own name.[/dim]\n")
        else:
            # Treat as a custom name typed by the user
            chosen_name = choice

    brand_slug = re.sub(r"[^a-z0-9]+", "-", chosen_name.lower()).strip("-")

    # Step 4: Review key brand elements
    brand = brand_data.get("brand", {})
    console.print(f"\n[bold]Step 3: Review Your Brand — {chosen_name}[/bold]\n")

    elements = [
        ("Tagline", brand_data.get("tagline", "")),
        ("Positioning", brand_data.get("positioning_statement", "")),
        ("Target Audience", brand.get("target_audience", {}).get("lifestyle", "")),
        ("Brand Voice", brand.get("brand_voice", {}).get("tone", "")),
        ("Primary Color", brand.get("visual_identity", {}).get("primary_color", "")),
        ("Content Pillars", "\n  • ".join(brand_data.get("content_pillars", []))),
        ("Top Subreddits", ", ".join(
            brand_data.get("platforms", {}).get("reddit", {}).get("subreddits", [])
        )),
    ]

    for label, value in elements:
        console.print(f"  [cyan]{label}:[/cyan] {value}")

    console.print()
    if not Confirm.ask("Does this look good? (You can edit brand_profile.json manually after)"):
        console.print("[yellow]No problem — you can re-run 'python main.py create' anytime.[/yellow]")
        return None

    # Step 5: Generate AI persona
    console.print("\n[yellow]Generating AI persona...[/yellow]")
    voice_tone = brand.get("brand_voice", {}).get("tone", "")
    audience_lifestyle = brand.get("target_audience", {}).get("lifestyle", "")

    persona_json_str = ask(
        task_type="brand_strategy",
        system=PERSONA,
        messages=[{"role": "user", "content": PERSONA_PROMPT.format(
            brand_name=chosen_name,
            niche=brand_data.get("brand", {}).get("niche", ""),
            voice_tone=voice_tone,
            audience=audience_lifestyle,
        )}],
        stream=False,
    )

    persona_data = _parse_json_response(persona_json_str)

    # Step 6: Review persona
    if persona_data:
        p = persona_data.get("persona", {})
        console.print(f"\n[bold]Your AI Persona:[/bold]")
        console.print(f"  Name: [cyan]{p.get('name')}[/cyan]")
        console.print(f"  Role: {p.get('role')}")
        console.print(f"  Tagline: {p.get('tagline')}")
        console.print(f"  Style: {p.get('appearance', {}).get('style')}")
        console.print(f"  Voice: {p.get('voice', {}).get('tone')}")
        catchphrases = p.get("voice", {}).get("catchphrases", [])
        for cp in catchphrases:
            console.print(f"  • \"{cp}\"")
        console.print()

    # Step 7: Save everything
    # Finalize brand profile with chosen name
    brand_data["brand"]["slug"] = brand_slug
    brand_data["brand"]["name"] = chosen_name
    del brand_data["brand_names"]  # remove options list before saving

    save_brand_profile(brand_slug, brand_data)
    if persona_data:
        save_ai_persona(brand_slug, persona_data)

    # Create brand .env template
    _create_brand_env_template(brand_slug)

    notify(
        f"✅ *Brand Created: {chosen_name}*\n"
        f"Slug: `{brand_slug}`\n"
        f"Niche: {brand_data['brand'].get('niche', '')}\n"
        f"Market: US + Canada + EU + Gulf\n"
        f"📂 `brands/{brand_slug}/`\n"
        f"Next: Market Research starting now."
    )

    console.print(f"\n[green bold]✓ Brand '{chosen_name}' created![/green bold]")
    console.print(f"  Profile: [dim]brands/{brand_slug}/brand_profile.json[/dim]")
    console.print(f"  Persona: [dim]brands/{brand_slug}/ai_persona.json[/dim]")
    console.print(f"\n[yellow]Next steps:[/yellow]")
    console.print(f"  1. Fill in your API keys: [dim]brands/{brand_slug}/.env[/dim]")
    console.print(f"  2. Run: [cyan]python main.py run {brand_slug}[/cyan]")

    return brand_slug


def _parse_json_response(text: str) -> dict | None:
    """Extract and parse JSON from Claude's response (handles markdown code blocks)."""
    # Strip markdown code fences if present
    text = re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("```").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find JSON object within the text
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return None


def _create_brand_env_template(brand_slug: str):
    """Create a .env template in the brand folder for the owner to fill in."""
    env_path = Path(f"brands/{brand_slug}/.env")
    if env_path.exists():
        return  # Don't overwrite existing credentials
    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text(
        f"# {brand_slug} — Brand-specific API credentials\n"
        "# Fill these in before running the orchestrator\n\n"
        "# Zernio (connect social accounts at zernio.com first, then paste IDs here)\n"
        "ZERNIO_API_KEY=\n"
        "ZERNIO_ACCOUNT_INSTAGRAM=\n"
        "ZERNIO_ACCOUNT_FACEBOOK=\n"
        "ZERNIO_ACCOUNT_YOUTUBE=\n"
        "ZERNIO_ACCOUNT_LINKEDIN=\n"
        "ZERNIO_ACCOUNT_TWITTER=\n"
        "ZERNIO_ACCOUNT_PINTEREST=\n\n"
        "# HeyGen (AI avatar videos)\n"
        "HEYGEN_API_KEY=\n\n"
        "# ElevenLabs (AI voiceover)\n"
        "ELEVENLABS_API_KEY=\n\n"
        "# Telegram (owner notifications)\n"
        "TELEGRAM_BOT_TOKEN=\n"
        "TELEGRAM_CHAT_ID=\n"
    )
    console.print(f"  Credentials template: [dim]brands/{brand_slug}/.env[/dim]")
