"""USD cost of one model_call from its token counts.

input_tokens is the full prompt. cached_input_tokens is the subset billed at
the cached rate (cheaper than the uncached input rate). The rest of the prompt
is uncached. Output tokens use the output rate.

cost_usd =
    (uncached * input + cached * cached_input + output * output) / 1_000_000

Rates come from budget.PRICE_TABLE. Long-context rates apply to every token
once input_tokens reaches the model's threshold (200_000 for the priced models).
"""

from __future__ import annotations

from decimal import Decimal

from .budget import rates_for

_MILLION = Decimal(1_000_000)


def _tokens(model_call: dict, name: str) -> int:
    if name not in model_call:
        raise ValueError(f"missing field: model_call.{name}")
    value = model_call[name]
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"invalid field: model_call.{name}")
    return value


def cost(model_call: dict) -> float:
    """Return the USD cost of one model_call dict.

    Recomputed from token counts. Any cost_usd already on the dict is ignored.
    """
    if not isinstance(model_call, dict):
        raise ValueError("invalid field: model_call")
    if "model" not in model_call:
        raise ValueError("missing field: model_call.model")
    model = model_call["model"]
    if not isinstance(model, str) or not model:
        raise ValueError("invalid field: model_call.model")
    input_tokens = _tokens(model_call, "input_tokens")
    cached = _tokens(model_call, "cached_input_tokens")
    output = _tokens(model_call, "output_tokens")
    if cached > input_tokens:
        raise ValueError("cached_input_tokens exceeds input_tokens")
    input_rate, cached_rate, output_rate = rates_for(model, input_tokens)
    uncached = input_tokens - cached
    total = (
        Decimal(uncached) * input_rate
        + Decimal(cached) * cached_rate
        + Decimal(output) * output_rate
    ) / _MILLION
    return float(total)
