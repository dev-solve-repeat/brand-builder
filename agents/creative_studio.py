"""
CREATIVE STUDIO AGENT
Takes weekly calendar post briefs → generates full content for each post type.

Post types supported:
  carousel     — slide-by-slide content + caption
  static       — single image caption + visual brief
  reel         — voiceover script + caption (HeyGen renders)
  youtube      — full video script + title + description + tags
  linkedin     — long-form post (1000-1500 chars)
  twitter      — thread (5-7 tweets) or single tweet
  pinterest    — pin title + description + visual brief
  blog         — SEO-optimized article outline + intro

Token efficiency: posts grouped by platform and generated in batches of 3-5 per API call.
"""

import json
import re
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from agents.mentor import log_decision
from utils.claude_client import ask
from utils.file_manager import (
    append_activity_log, brand_context_string,
    load_brand_profile, make_post_dir, save_post_status,
)
from utils.telegram_notify import notify

console = Console()

PERSONA = """You are a 30-year creative director and copywriter who has produced content
across every major platform since the beginning of social media. You have written content
that has generated millions of followers, viral moments, and direct sales.

You understand what makes someone stop scrolling: a hook that triggers curiosity, emotion,
or urgency. You know how carousels build saves, how reels build reach, and how long-form
builds trust. You never produce generic content — every post you write is specific to this
brand's voice, audience, and current stage of growth.

You write with precision. Every word earns its place. You know the difference between
content that gets likes and content that gets sales — and you produce both strategically."""

# ── BATCH CONTENT PROMPT ──────────────────────────────────────────────────────

BATCH_PROMPT = """Generate content for the following {post_count} {platform} posts for {brand_name}.

BRAND VOICE: {brand_voice}
TARGET AUDIENCE: {audience}
PERSONA CATCHPHRASES: {catchphrases}

POSTS TO GENERATE:
{post_briefs}

For EACH post, generate the full content. Return ONLY valid JSON:

{{
  "posts": [
    {{
      "post_id": "the post_id from the brief",
      "platform": "{platform}",
      "type": "the post type",
      {type_specific_fields}
    }}
  ]
}}

{type_instructions}"""

# ── TYPE-SPECIFIC INSTRUCTIONS ────────────────────────────────────────────────

CAPTION_LIMITS = {
    "instagram": 2200,
    "youtube": 5000,
    "twitter_x": 280,
    "pinterest": 500,
    "reddit": 40000,
}

# Map calendar post types and platform names → TYPE_INSTRUCTIONS key
def _resolve_type(platform: str, post_type: str) -> str:
    if platform == "twitter_x":
        return "twitter"
    if platform == "pinterest":
        return "pinterest"
    if platform == "youtube":
        return "youtube"
    if platform == "linkedin":
        return "linkedin"
    aliases = {
        "thread": "twitter", "tweet": "twitter",
        "infographic": "pinterest", "pin": "pinterest",
        "video": "reel", "promotional": "static",
        "story": "static", "post": "static",
    }
    return aliases.get(post_type, post_type)


TYPE_INSTRUCTIONS = {
    "carousel": {
        "fields": '''"slides": [
        {{"slide_num": 1, "headline": "Hook headline (max 8 words)", "body": "Slide body text (max 40 words)", "visual_note": "What should this slide look like?"}},
        {{"slide_num": 2, "headline": "...", "body": "...", "visual_note": "..."}},
        ...add 5-10 slides total...
        {{"slide_num": -1, "headline": "CTA slide headline", "body": "Call to action text", "visual_note": "CTA visual"}}
      ],
      "caption": "Full Instagram/Facebook caption with hook, context, CTA. 150-300 words. End with 3-5 questions to drive comments.",
      "hashtags": "#tag1 #tag2 #tag3 ... (15-20 hashtags, mix of niche/broad/location)",
      "cover_slide_brief": "Describe the cover slide visual in detail — color, layout, text treatment",
      "alt_text": "Accessibility description of the carousel"''',
        "instructions": """CAROUSEL RULES:
- Slide 1 = hook. Must stop the scroll. Pose a question or make a bold statement.
- Slide 2 = promise. Tell them what they'll get if they swipe.
- Slides 3-8 = value delivery. Each slide = one insight, one tip, one stat.
- Second-to-last slide = "save this" prompt.
- Last slide = CTA (follow, comment, buy, link in bio).
- Keep slide text SHORT — this is read on mobile in 2 seconds per slide.
- Carousels get saved when they're reference material — make it save-worthy.""",
    },
    "static": {
        "fields": '''"caption": "Full caption with hook opening, 3-4 lines of value, CTA. 100-200 words.",
      "hashtags": "#tag1 #tag2 #tag3 ... (15-20 hashtags)",
      "visual_brief": "Detailed description for the designer/AI: colors, composition, text overlay, mood, style",
      "text_overlay": "Any text that appears ON the image (headline only, max 8 words)",
      "alt_text": "Accessibility description"''',
        "instructions": """STATIC IMAGE RULES:
- Caption opens with a hook — first line must work standalone (it's what shows before "more").
- Visual brief should be specific enough that Canva AI or Claude Design can execute it.
- Static images work best for quotes, stats, announcements, and simple tips.
- Text overlay on image should be minimal — let the caption do the work.""",
    },
    "reel": {
        "fields": '''"script": "Full voiceover script, 45-60 seconds spoken (approx 150-200 words). Natural spoken language, not written.",
      "caption": "Full Reel caption. Hook line first. 100-150 words. Include CTA.",
      "hashtags": "#tag1 #tag2 ... (20-25 hashtags for Reels — more reach potential)",
      "visual_direction": "Shot-by-shot or b-roll notes for what appears on screen while voiceover plays",
      "hook_line": "The exact first spoken line — must hook in under 3 seconds",
      "thumbnail_brief": "Description of the thumbnail frame to use for the Reel cover"''',
        "instructions": """REEL/SHORT VIDEO RULES:
- First 3 seconds = hook. If they don't stop, nothing else matters.
- Script is SPOKEN, not written — use contractions, short sentences, natural pauses.
- 45-60 seconds is the sweet spot for educational reels (enough depth, not too long).
- Script should be written so the AI avatar (HeyGen) can deliver it naturally.
- End with a clear verbal CTA: "follow for more", "comment below", "link in bio".""",
    },
    "youtube": {
        "fields": '''"title": "SEO-optimized YouTube title. Under 70 chars. Include primary keyword.",
      "description": "Full YouTube description. 3-4 paragraphs. Include keywords, timestamps placeholder, CTA, links section.",
      "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],
      "script": "Full video script. 5-8 minutes spoken (750-1200 words). Include [INTRO], [MAIN CONTENT], [CTA], [OUTRO] markers.",
      "thumbnail_brief": "Detailed thumbnail concept — what text, what visual, what emotion",
      "chapters": [
        {{"time": "0:00", "title": "Intro"}},
        {{"time": "0:45", "title": "Chapter 1"}},
        ...
      ]''',
        "instructions": """YOUTUBE RULES:
- Title must include primary keyword naturally. Curiosity gap or "How to" performs well.
- Script uses natural spoken language. YouTube audience expects depth — don't rush.
- Include pattern interrupts every 60-90 seconds (story, stat, question, visual change).
- End of video CTA: subscribe, watch next video, link in description.
- Thumbnail brief should specify: main text (max 4 words), emotion on face, background color.""",
    },
    "linkedin": {
        "fields": '''"post": "Full LinkedIn post. 800-1200 characters. Professional but human tone. Use line breaks aggressively — one idea per line. Hook first line. End with a question.",
      "hook_line": "The opening line — must work as a standalone hook without context",
      "cta": "The specific engagement prompt at the end"''',
        "instructions": """LINKEDIN RULES:
- LinkedIn rewards long-form text posts (500-1000 chars outperforms short posts).
- First line shows before "see more" — it must hook independently.
- Use single-line paragraphs (line breaks after every 1-2 sentences).
- Professional but vulnerable — share the lesson, not just the win.
- End with a question that invites professionals to comment with their experience.
- No hashtag spam — 3-5 relevant hashtags maximum.""",
    },
    "twitter": {
        "fields": '''"tweets": [
        {{"num": 1, "text": "Opening tweet (hook). Max 280 chars. This must hook independently."}},
        {{"num": 2, "text": "Tweet 2. Builds on the hook."}},
        {{"num": 3, "text": "Tweet 3. The core insight."}},
        {{"num": 4, "text": "Tweet 4. Evidence or example."}},
        {{"num": 5, "text": "Tweet 5. Practical takeaway."}},
        {{"num": 6, "text": "Final tweet. CTA + link or follow prompt."}}
      ],
      "standalone_tweet": "Single best tweet from the thread (if someone only RTs one tweet)"''',
        "instructions": """TWITTER/X THREAD RULES:
- Tweet 1 = hook. It must be so compelling that people want to read a thread.
- Each tweet must be complete — someone reading only that tweet gets value.
- Keep tweets punchy: max 200 chars per tweet (leave room for RT discussion).
- Thread should teach one concept across 5-7 tweets.
- Final tweet: CTA to follow, visit bio link, or comment.""",
    },
    "pinterest": {
        "fields": '''"title": "Pin title. Under 100 chars. Include main keyword.",
      "description": "Pin description. 150-300 words. SEO-rich, include 3-5 keywords naturally. Tell them what they'll learn/get.",
      "visual_brief": "Detailed pin image description. Pinterest is vertical (2:3 ratio). Include: color palette, text overlay, image style (flat lay, infographic, photo), mood.",
      "keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"],
      "board_suggestion": "Which board this should be pinned to"''',
        "instructions": """PINTEREST RULES:
- Pinterest is a search engine. Title and description must be keyword-rich.
- Vertical images (2:3 ratio) perform significantly better.
- Text overlay on the image should tell them what they get: "5 Ways to..." "The Complete Guide to..."
- Description should include natural keyword variations, not just the exact keyword.
- Pinterest pins have a long shelf life — they drive traffic for months or years.""",
    },
    "blog": {
        "fields": '''"title": "SEO blog post title. Include primary keyword. Under 60 chars.",
      "meta_description": "155-char meta description for SEO. Include keyword naturally.",
      "target_keyword": "Primary keyword to rank for",
      "secondary_keywords": ["kw1", "kw2", "kw3"],
      "intro": "Full blog post introduction. 150-200 words. Hook, context, what they'll learn.",
      "outline": [
        {{"heading": "H2 heading", "points": ["point 1", "point 2", "point 3"]}},
        {{"heading": "H2 heading", "points": ["..."]}},
        ...
      ],
      "cta_section": "End of post CTA — what do we want them to do next?",
      "word_count_target": 1200''',
        "instructions": """BLOG POST RULES:
- Title must include the primary keyword and be compelling to click from search.
- Meta description is the Google snippet — make it earn the click.
- Outline should have 4-6 H2 sections with 3-4 points each.
- Intro must hook immediately and state clearly what the reader will learn.
- Include natural placement for internal links and product mentions.
- Target keyword should appear in: title, first paragraph, at least 2 H2s, conclusion.""",
    },
}


def generate_week_content(brand_slug: str, calendar: dict) -> list[dict]:
    """
    Main entry: takes a weekly calendar dict and generates content for all posts.
    Groups posts by platform to batch API calls.
    Returns list of generated post dicts.
    """
    profile = load_brand_profile(brand_slug)
    brand_ctx = brand_context_string(brand_slug)

    brand = profile.get("brand", {})
    brand_name = brand.get("name", brand_slug.replace("-", " ").title())
    brand_voice = brand.get("brand_voice", {})
    voice_tone = brand_voice.get("tone", "")
    writing_style = brand_voice.get("writing_style", "")
    words_to_use = ", ".join(brand_voice.get("words_to_use", []))
    words_to_avoid = ", ".join(brand_voice.get("words_to_avoid", []))

    audience = brand.get("target_audience", {})
    audience_desc = f"{audience.get('lifestyle', '')} | {audience.get('age_range', '')} | Pain points: {', '.join(audience.get('pain_points', []))}"

    # Try to get persona catchphrases
    try:
        from utils.file_manager import load_ai_persona
        persona = load_ai_persona(brand_slug)
        catchphrases = " | ".join(persona.get("persona", {}).get("voice", {}).get("catchphrases", []))
    except Exception:
        catchphrases = "none defined yet"

    brand_voice_text = (
        f"Tone: {voice_tone}\n"
        f"Style: {writing_style}\n"
        f"Words to use: {words_to_use}\n"
        f"Words to avoid: {words_to_avoid}"
    )

    posts = calendar.get("posts", [])
    if not posts:
        console.print("[yellow]No posts in calendar to generate.[/yellow]")
        return []

    # Group by (platform, type) for batch generation
    groups: dict[tuple, list] = {}
    for post in posts:
        key = (post.get("platform", "instagram"), post.get("type", "static"))
        groups.setdefault(key, []).append(post)

    generated = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
    ) as progress:
        for (platform, post_type), batch in groups.items():
            task = progress.add_task(
                f"Generating {len(batch)} {platform} {post_type}(s)...", total=None
            )

            type_info = TYPE_INSTRUCTIONS.get(_resolve_type(platform, post_type), TYPE_INSTRUCTIONS["static"])

            post_briefs = "\n\n".join(
                f"POST {i+1}:\n"
                f"  post_id: {p['post_id']}\n"
                f"  topic: {p.get('topic', '')}\n"
                f"  hook: {p.get('hook', '')}\n"
                f"  key_points: {', '.join(p.get('key_points', []))}\n"
                f"  cta: {p.get('cta', '')}\n"
                f"  content_pillar: {p.get('content_pillar', '')}"
                for i, p in enumerate(batch)
            )

            prompt = BATCH_PROMPT.format(
                post_count=len(batch),
                platform=platform,
                brand_name=brand_name,
                brand_voice=brand_voice_text,
                audience=audience_desc,
                catchphrases=catchphrases,
                post_briefs=post_briefs,
                type_specific_fields=type_info["fields"],
                type_instructions=type_info["instructions"],
            )

            raw = ask(
                task_type="content_creation",
                system=PERSONA,
                messages=[{"role": "user", "content": prompt}],
                brand_context=brand_ctx,
                stream=False,
            )

            batch_result = _parse_json(raw)
            if not batch_result:
                console.print(f"[red]Parse error for {platform} {post_type} batch — saving raw.[/red]")
                for p in batch:
                    _save_post(brand_slug, p, {"raw_output": raw, "parse_error": True}, post_type)
                continue

            for post_content in batch_result.get("posts", []):
                post_id = post_content.get("post_id", "")
                original_brief = next((p for p in batch if p.get("post_id") == post_id), batch[0])
                merged = {**original_brief, **post_content}
                _save_post(brand_slug, merged, post_content, post_type)
                _generate_and_attach_image(brand_slug, merged)
                generated.append(merged)

            progress.remove_task(task)

    log_decision(
        brand_slug=brand_slug,
        agent="Creative Studio",
        action=f"Generated {len(generated)} posts for {calendar.get('week', 'weekly calendar')}",
        reasoning=(
            "Content generation happens after planning — not before. The calendar brief "
            "gives the studio a specific topic, hook angle, and content pillar. This ensures "
            "every post serves the weekly strategy rather than being generated in isolation."
        ),
        marketing_principle=(
            "Content-strategy alignment: the best-written post fails if it doesn't match "
            "the audience's current stage. An educational post in a promotional slot, or a "
            "promotional post before trust is built, both underperform regardless of quality."
        ),
        what_to_watch=(
            "Which post type (carousel vs reel vs static) drives the highest engagement "
            "rate this week — that tells us what format this audience prefers."
        ),
    )

    append_activity_log(brand_slug, {
        "type": "creative_studio",
        "week": calendar.get("week", ""),
        "posts_generated": len(generated),
    })

    notify(
        f"✍️ *Content Ready*\n"
        f"Brand: {brand_name}\n"
        f"{calendar.get('week', 'Weekly calendar')}\n"
        f"{len(generated)} posts generated\n"
        f"Ready for publishing review."
    )

    return generated


def generate_single_post(brand_slug: str, post_brief: dict) -> dict:
    """Generate content for a single post (used for viral follow-up posts)."""
    return generate_week_content(brand_slug, {"posts": [post_brief], "week": "on-demand"})[0] if post_brief else {}


# ── FILE SAVING ───────────────────────────────────────────────────────────────

def _save_post(brand_slug: str, brief: dict, content: dict, post_type: str):
    """Save all generated content files for a post."""
    post_id = brief.get("post_id", f"post_{datetime.now().strftime('%Y%m%d%H%M%S')}")
    platform = brief.get("platform", "instagram")
    post_dir = make_post_dir(brand_slug, platform, post_id)

    # POST.md — human-readable full content
    post_md_lines = [
        f"# {post_id}\n",
        f"**Platform:** {platform}  ",
        f"**Type:** {post_type}  ",
        f"**Pillar:** {brief.get('content_pillar', '')}  ",
        f"**Scheduled:** {brief.get('scheduled_est', '')}  ",
        f"**Topic:** {brief.get('topic', '')}  \n",
        "---\n",
    ]

    if post_type == "carousel":
        post_md_lines.append("## Slides\n")
        for slide in content.get("slides", []):
            n = slide.get("slide_num", "?")
            post_md_lines.append(f"### Slide {n}\n")
            post_md_lines.append(f"**Headline:** {slide.get('headline', '')}\n\n")
            post_md_lines.append(f"{slide.get('body', '')}\n\n")
            post_md_lines.append(f"*Visual: {slide.get('visual_note', '')}*\n\n")

    elif post_type == "reel":
        post_md_lines.append("## Script\n")
        post_md_lines.append(content.get("script", "") + "\n\n")
        post_md_lines.append("## Visual Direction\n")
        post_md_lines.append(content.get("visual_direction", "") + "\n\n")

    elif post_type == "youtube":
        post_md_lines.append(f"## Title\n{content.get('title', '')}\n\n")
        post_md_lines.append("## Script\n")
        post_md_lines.append(content.get("script", "") + "\n\n")
        post_md_lines.append("## Chapters\n")
        for ch in content.get("chapters", []):
            post_md_lines.append(f"- {ch.get('time', '')}: {ch.get('title', '')}\n")

    elif post_type == "twitter":
        post_md_lines.append("## Thread\n")
        for tweet in content.get("tweets", []):
            post_md_lines.append(f"{tweet.get('num', '')}/ {tweet.get('text', '')}\n\n")

    elif post_type == "linkedin":
        post_md_lines.append("## Post\n")
        post_md_lines.append(content.get("post", "") + "\n\n")

    elif post_type == "blog":
        post_md_lines.append(f"## Title\n{content.get('title', '')}\n\n")
        post_md_lines.append(f"## Meta Description\n{content.get('meta_description', '')}\n\n")
        post_md_lines.append("## Intro\n")
        post_md_lines.append(content.get("intro", "") + "\n\n")
        post_md_lines.append("## Outline\n")
        for section in content.get("outline", []):
            post_md_lines.append(f"### {section.get('heading', '')}\n")
            for point in section.get("points", []):
                post_md_lines.append(f"- {point}\n")
            post_md_lines.append("\n")

    (post_dir / "POST.md").write_text("".join(post_md_lines))

    # caption.txt — platform-appropriate text for Zernio scheduling
    if platform == "twitter_x":
        # Schedule the standalone tweet (≤280 chars), full thread lives in POST.md
        caption_for_file = (
            content.get("standalone_tweet")
            or (content.get("tweets", [{}])[0].get("text", "") if content.get("tweets") else "")
            or content.get("caption", "")
        )
    elif platform == "pinterest":
        # Pinterest: title + description, no hashtag spam
        pin_title = content.get("title", "")
        pin_desc = content.get("description", content.get("caption", ""))
        caption_for_file = f"{pin_title}\n\n{pin_desc}" if pin_title else pin_desc
    else:
        caption = content.get("caption", content.get("post", ""))
        hashtags = content.get("hashtags", "")
        if isinstance(hashtags, list):
            hashtags = " ".join(hashtags)
        caption_for_file = f"{caption}\n\n{hashtags}".strip() if hashtags else caption

    # Enforce hard character limit per platform
    limit = CAPTION_LIMITS.get(platform)
    if limit and len(caption_for_file) > limit:
        caption_for_file = caption_for_file[:limit - 1]

    (post_dir / "caption.txt").write_text(caption_for_file)

    # visual_brief.md — for designer/AI image generation
    visual = content.get("visual_brief", content.get("cover_slide_brief", content.get("thumbnail_brief", "")))
    if visual:
        (post_dir / "visual_brief.md").write_text(f"# Visual Brief — {post_id}\n\n{visual}")

    # script.md — voiceover/video script
    script = content.get("script", "")
    if script:
        (post_dir / "script.md").write_text(script)

    # status.json
    # IG/Pinterest need owner-provided image; YouTube needs owner-provided video
    media_required = platform in ("instagram", "pinterest", "youtube")
    save_post_status(brand_slug, platform, post_id, {
        "post_id": post_id,
        "platform": platform,
        "type": post_type,
        "content_pillar": brief.get("content_pillar", ""),
        "scheduled_utc": brief.get("scheduled_utc", ""),
        "scheduled_est": brief.get("scheduled_est", ""),
        "status": "needs_media" if media_required else "ready",
        "needs_heygen": brief.get("needs_heygen", False),
        "needs_elevenlabs": brief.get("needs_elevenlabs", False),
    })

    console.print(f"  [green]✓[/green] {post_id} → {post_dir}")


# ── IMAGE GENERATION ──────────────────────────────────────────────────────────

# Platforms that need a static image (not video — HeyGen handles those)
_IMAGE_PLATFORMS = {"instagram", "pinterest", "facebook"}
_VIDEO_TYPES = {"reel", "video"}


def _generate_and_attach_image(brand_slug: str, post: dict) -> bool:
    """
    Save image_prompt.txt for Instagram/Pinterest posts so owner can generate
    image in ChatGPT and provide the URL manually. No auto-generation.
    """
    platform = post.get("platform", "")
    post_id = post.get("post_id", "")
    post_type = post.get("type", "static")

    if platform not in _IMAGE_PLATFORMS or post_type in _VIDEO_TYPES:
        return False

    post_dir = Path(f"output/{brand_slug}/{platform}/{post_id}")

    import re as _re
    visual_brief_path = post_dir / "visual_brief.md"
    if visual_brief_path.exists():
        raw = visual_brief_path.read_text().strip()
        brief_text = "\n".join(
            line for line in raw.splitlines() if not line.startswith("#")
        ).strip()
        brief_text = _re.sub(
            r"(with |and )?(a |the )?(bold |large |prominent )?"
            r"(headline|text|title|caption|overlay|tagline|label|banner)"
            r"[^.]*?[\"'][^\"']*[\"'][^.]*\.",
            "", brief_text, flags=_re.IGNORECASE
        ).strip()
    else:
        brief_text = f"A clean professional illustration representing: {post.get('topic', 'financial management for freelancers')}."

    profile = load_brand_profile(brand_slug)
    visual_id = profile.get("brand", {}).get("visual_identity", {})
    primary_color = visual_id.get("primary_color", "#3498db")
    visual_style = visual_id.get("visual_style", "clean and modern")
    platform_format = "square (1:1)" if platform in ("instagram", "facebook") else "vertical portrait 2:3 ratio"

    image_prompt = (
        f"Professional {platform} social media image, {platform_format} format. "
        f"{brief_text} "
        f"Visual style: {visual_style}. Primary color: blue {primary_color}. "
        f"White or light background. Modern, clean, trustworthy financial brand aesthetic. "
        f"ABSOLUTE REQUIREMENT: zero text, zero words, zero numbers, zero letters, "
        f"zero writing of any kind anywhere in the image. Pure visual only."
    )

    (post_dir / "image_prompt.txt").write_text(image_prompt)
    console.print(f"  [cyan]📝[/cyan] {post_id}: image_prompt.txt saved — generate in ChatGPT and set media_url")
    return False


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
