"""Estimate call cost from a pricing table."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PRICING_PATH = Path(__file__).with_name("pricing.json")


def load_pricing(path: Path | None = None) -> dict[str, dict[str, float]]:
    raw = json.loads((path or PRICING_PATH).read_text(encoding="utf-8"))
    models = raw.get("models")
    if not isinstance(models, dict):
        raise ValueError("pricing.json must contain a models object")
    return models


def estimate_cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    pricing: dict[str, Any] | None = None,
) -> float | None:
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("tokens must be non-negative")
    table = pricing if pricing is not None else load_pricing()
    rates = table.get(model)
    if not isinstance(rates, dict):
        return None
    input_rate = float(rates["input_per_million_usd"])
    output_rate = float(rates["output_per_million_usd"])
    cost = (input_tokens / 1_000_000.0) * input_rate
    cost += (output_tokens / 1_000_000.0) * output_rate
    return round(cost, 8)
