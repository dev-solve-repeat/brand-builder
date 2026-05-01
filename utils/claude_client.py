"""
LLM Client — Groq (Free Tier)
Drop-in replacement for the Anthropic client.

Free tiers used:
  Groq:        14,400 requests/day, 30 req/min — llama-3.3-70b + llama-3.1-8b
  DuckDuckGo:  No API key required — used for all web_search tool calls

Get a free Groq key at: https://console.groq.com
"""

import json
import os
import re
import time

from dotenv import load_dotenv
from groq import RateLimitError
from rich.console import Console

from utils.token_tracker import TokenTracker

load_dotenv()

console = Console()

SMART_MODEL = "llama-3.3-70b-versatile"   # Sonnet equivalent — research, strategy, content
CHEAP_MODEL = "llama-3.1-8b-instant"       # Haiku equivalent — validation, formatting

CHEAP_TASKS = {
    "validate", "format_json", "classify", "summarize_short",
    "check_status", "extract_slug", "parse_input"
}

_client = None
_tracker = TokenTracker()


def get_client():
    global _client
    if _client is None:
        from groq import Groq
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GROQ_API_KEY not set in .env\n"
                "Get a free key at: https://console.groq.com\n"
                "Then add to .env: GROQ_API_KEY=gsk_..."
            )
        _client = Groq(api_key=api_key)
    return _client


# ── Groq tool definition for web search ──────────────────────────────────────

_SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": (
            "Search the web for current information. Use for market sizing, "
            "competitor analysis, pricing data, platform statistics, and any "
            "topic requiring up-to-date facts."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query. Be specific for best results."
                }
            },
            "required": ["query"],
        },
    },
}


def _run_search(query: str, max_results: int = 5) -> str:
    """Execute DuckDuckGo search — no API key required."""
    try:
        from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        if not results:
            return f"No results found for: {query}"
        lines = [f"Search results for: {query}\n"]
        for i, r in enumerate(results, 1):
            lines.append(
                f"{i}. {r.get('title', '')}\n"
                f"   {r.get('body', '')}\n"
                f"   URL: {r.get('href', '')}\n"
            )
        return "\n".join(lines)
    except Exception as e:
        return f"Search error for '{query}': {e}"


# ── Main entry point ──────────────────────────────────────────────────────────

def ask(
    task_type: str,
    system: str,
    messages: list,
    brand_context: str = None,
    stream: bool = False,
    tools: list = None,
) -> str:
    """
    Same signature as the old Anthropic client — all agents call this unchanged.

    task_type:     picks model (cheap tasks → llama-8b, complex → llama-70b)
    brand_context: prepended to system prompt (no caching needed on free tier)
    stream:        prints tokens to terminal in real-time
    tools:         pass the old Anthropic WEB_SEARCH_TOOL — handled automatically
    """
    client = get_client()
    model = CHEAP_MODEL if task_type in CHEAP_TASKS else SMART_MODEL

    # Merge brand context into system prompt
    full_system = f"{brand_context}\n\n{system}" if brand_context else system

    groq_messages = [{"role": "system", "content": full_system}] + messages

    # Detect if web search was requested (accepts old Anthropic format or new format)
    wants_search = tools and any(
        t.get("type") == "web_search_20250305" or t.get("name") == "web_search"
        for t in tools
    )
    max_uses = 10
    if tools:
        for t in tools:
            if t.get("max_uses"):
                max_uses = t["max_uses"]

    if wants_search:
        return _ask_with_search(client, model, groq_messages, max_uses, stream, task_type)
    else:
        return _ask_simple(client, model, groq_messages, stream, task_type)


# ── Tool-use loop ─────────────────────────────────────────────────────────────

def _ask_with_search(
    client,
    model: str,
    messages: list,
    max_uses: int,
    stream: bool,
    task_type: str,
) -> str:
    """Run the model in a tool-use loop until it produces a final answer."""
    searches_done = 0

    fallback_model = CHEAP_MODEL if model == SMART_MODEL else None

    while True:
        use_tools = searches_done < max_uses
        kwargs = {
            "model": model,
            "messages": messages,
            "max_tokens": 8192,
        }
        if use_tools:
            kwargs["tools"] = [_SEARCH_TOOL]
            kwargs["tool_choice"] = "auto"

        try:
            response = client.chat.completions.create(**kwargs)
        except RateLimitError as e:
            msg = str(e)
            is_daily = "tokens per day" in msg or "TPD" in msg
            if is_daily and fallback_model:
                console.print(
                    f"[yellow]⚠ Daily token limit hit on {model}. "
                    f"Falling back to {fallback_model}.[/yellow]"
                )
                model = fallback_model
                fallback_model = None
                continue
            wait = _parse_retry_seconds(msg) or 60
            console.print(f"[yellow]⚠ Rate limit — waiting {int(wait)}s...[/yellow]")
            time.sleep(wait)
            continue
        choice = response.choices[0]

        # No tool calls → final answer
        if not choice.message.tool_calls:
            text = choice.message.content or ""
            _tracker.log(task_type, model, response.usage)
            if stream:
                print(text)
            return text

        # Execute each tool call
        tool_calls_payload = []
        for tc in choice.message.tool_calls:
            tool_calls_payload.append({
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                },
            })

        messages.append({
            "role": "assistant",
            "content": choice.message.content,
            "tool_calls": tool_calls_payload,
        })

        for tc in choice.message.tool_calls:
            if tc.function.name == "web_search":
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                query = args.get("query", "")
                console.print(f"  [dim]🔍 Searching: {query}[/dim]")
                result = _run_search(query)
                searches_done += 1
                time.sleep(0.3)  # gentle rate limiting for DuckDuckGo
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })

        # If max searches reached, force a final answer on next pass
        if searches_done >= max_uses:
            messages.append({
                "role": "user",
                "content": "You have now done enough research. Write the complete final report based on what you found.",
            })


# ── Rate-limit helpers ────────────────────────────────────────────────────────

def _parse_retry_seconds(error_message: str) -> float | None:
    """Extract the suggested wait time from a Groq rate-limit error message."""
    m = re.search(r"try again in ([\d.]+)([smh])", error_message)
    if not m:
        return None
    value, unit = float(m.group(1)), m.group(2)
    return value * {"s": 1, "m": 60, "h": 3600}[unit]


def _call_with_retry(client, model: str, messages: list, stream: bool, task_type: str) -> str:
    """
    Call the model, retrying on per-minute rate limits (RPM).
    On a daily token limit (TPD) for the smart model, falls back to the cheap model.
    """
    fallback_model = CHEAP_MODEL if model == SMART_MODEL else None
    max_retries = 4

    for attempt in range(max_retries):
        try:
            if stream:
                return _stream_response(client, model, messages, task_type)
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=8192,
            )
            text = response.choices[0].message.content or ""
            _tracker.log(task_type, model, response.usage)
            return text

        except RateLimitError as e:
            msg = str(e)
            is_daily = "tokens per day" in msg or "TPD" in msg

            if is_daily and fallback_model:
                console.print(
                    f"[yellow]⚠ Daily token limit hit on {model}. "
                    f"Falling back to {fallback_model}.[/yellow]"
                )
                model = fallback_model
                fallback_model = None  # no further fallback
                continue

            wait = _parse_retry_seconds(msg)
            if wait is None:
                wait = 60 * (2 ** attempt)  # exponential backoff

            if attempt < max_retries - 1:
                console.print(
                    f"[yellow]⚠ Rate limit hit. Retrying in {int(wait)}s "
                    f"(attempt {attempt + 1}/{max_retries - 1})...[/yellow]"
                )
                time.sleep(wait)
            else:
                wait_min = int(wait / 60) + 1
                raise RuntimeError(
                    f"Groq rate limit exceeded and all retries exhausted.\n"
                    f"Suggested wait: ~{wait_min} minute(s).\n"
                    f"Run the command again after waiting, or upgrade at "
                    f"https://console.groq.com/settings/billing"
                ) from e


# ── Simple completion ─────────────────────────────────────────────────────────

def _ask_simple(
    client,
    model: str,
    messages: list,
    stream: bool,
    task_type: str,
) -> str:
    return _call_with_retry(client, model, messages, stream, task_type)


def _stream_response(client, model: str, messages: list, task_type: str) -> str:
    stream = client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=8192,
        stream=True,
    )
    parts = []
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            print(delta, end="", flush=True)
            parts.append(delta)
    print()  # trailing newline
    return "".join(parts)
