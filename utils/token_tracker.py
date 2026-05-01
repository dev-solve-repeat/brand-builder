"""
Tracks LLM token usage per session and per brand.
Logs to output/{brand}/token_usage.jsonl
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path


# Groq free tier — $0 cost. Paid tier pricing shown for reference.
PRICING = {
    "llama-3.3-70b-versatile": {"input": 0.0, "output": 0.0},
    "llama-3.1-8b-instant":    {"input": 0.0, "output": 0.0},
}

_session_log: list = []


class TokenTracker:
    def __init__(self):
        self._session: list = []

    def log(self, task_type: str, model: str, usage, brand_slug: str = None):
        # Groq usage object uses prompt_tokens / completion_tokens
        input_tokens = (
            getattr(usage, "prompt_tokens", None)
            or getattr(usage, "input_tokens", 0)
        )
        output_tokens = (
            getattr(usage, "completion_tokens", None)
            or getattr(usage, "output_tokens", 0)
        )

        price = PRICING.get(model, {"input": 0.0, "output": 0.0})
        cost = (
            (input_tokens / 1_000_000) * price["input"]
            + (output_tokens / 1_000_000) * price["output"]
        )

        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "task": task_type,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
            "cost_usd": round(cost, 6),
            "brand": brand_slug,
        }
        self._session.append(entry)

        # Persist to brand log if brand known
        if brand_slug:
            log_path = Path(f"output/{brand_slug}/token_usage.jsonl")
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a") as f:
                f.write(json.dumps(entry) + "\n")

    def session_summary(self) -> dict:
        total_cost = sum(e["cost_usd"] for e in self._session)
        total_input = sum(e["input_tokens"] for e in self._session)
        total_output = sum(e["output_tokens"] for e in self._session)
        return {
            "calls": len(self._session),
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_cache_read_tokens": 0,
            "estimated_cost_usd": round(total_cost, 4),
        }

    def brand_monthly_cost(self, brand_slug: str) -> float:
        log_path = Path(f"output/{brand_slug}/token_usage.jsonl")
        if not log_path.exists():
            return 0.0
        now = datetime.now(timezone.utc)
        month_prefix = now.strftime("%Y-%m")
        total = 0.0
        with open(log_path) as f:
            for line in f:
                entry = json.loads(line)
                if entry["ts"].startswith(month_prefix):
                    total += entry["cost_usd"]
        return round(total, 4)


def print_summary(tracker: TokenTracker):
    """Print session usage summary to terminal."""
    from rich.console import Console
    from rich.table import Table

    console = Console()
    s = tracker.session_summary()

    table = Table(title="Token Usage — This Session", show_header=True, header_style="bold cyan")
    table.add_column("Metric", style="dim")
    table.add_column("Value", justify="right")

    table.add_row("API calls", str(s["calls"]))
    table.add_row("Input tokens", f"{s['total_input_tokens']:,}")
    table.add_row("Output tokens", f"{s['total_output_tokens']:,}")
    table.add_row("Cache read tokens", f"{s['total_cache_read_tokens']:,}")
    table.add_row("Estimated cost", f"${s['estimated_cost_usd']:.4f}")

    console.print(table)
