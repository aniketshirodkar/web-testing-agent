"""Per-run USD and time budget, plus the xAI token price table.

A caller checks would_exceed(cost) and stops BEFORE a call that might pass
either cap. charge() records what a call actually cost, after it returns.

Rates are USD per 1,000,000 tokens, copied 2026-12-02 from the models and
pricing pages linked from https://docs.x.ai. That host redirects to
https://docs.grok.com/developers/models and
https://docs.grok.com/developers/pricing.

Cached input is cheaper than uncached input. For both models below, a request
whose prompt reaches 200,000 tokens (input_tokens, including cached tokens)
is billed at the long-context rates for every token in that request.

Global endpoint only (https://api.x.ai/v1). The US regional 1.1x premium,
batch discounts, and priority 2x multiplier are not applied.

    grok-4.6  <200k   input $2.00   cached input $0.50   output $6.00
    grok-4.6  >=200k  input $4.00   cached input $1.00   output $12.00
    grok-4.7  <200k   input $2.00   cached input $0.50   output $6.00
    grok-4.7  >=200k  input $4.00   cached input $1.00   output $12.00
    grok-4.3  <200k   input $1.25   cached input $0.20   output $2.50
    grok-4.3  >=200k  input $2.50   cached input $0.40   output $5.00
"""

from __future__ import annotations

import time
from decimal import Decimal

# input_tokens at or above this value use the "long" rates for that model.
# Both models on the pricing page use a 200k prompt threshold.
LONG_CONTEXT_FROM = 200_000

# model id -> short/long rates. Each rate triple is
# (input, cached_input, output) USD per 1,000,000 tokens.
PRICE_TABLE: dict[str, dict[str, tuple[Decimal, Decimal, Decimal]]] = {
    "grok-4.6": {
        "short": (Decimal("2.00"), Decimal("0.50"), Decimal("6.00")),
        "long": (Decimal("4.00"), Decimal("1.00"), Decimal("12.00")),
    },
    "grok-4.7": {
        "short": (Decimal("2.00"), Decimal("0.50"), Decimal("6.00")),
        "long": (Decimal("4.00"), Decimal("1.00"), Decimal("12.00")),
    },
    "grok-4.3": {
        "short": (Decimal("1.25"), Decimal("0.20"), Decimal("2.50")),
        "long": (Decimal("2.50"), Decimal("0.40"), Decimal("5.00")),
    },
}


def rates_for(model: str, input_tokens: int) -> tuple[Decimal, Decimal, Decimal]:
    """Return (input, cached_input, output) USD per 1M tokens for this call."""
    entry = PRICE_TABLE.get(model)
    if entry is None:
        known = ", ".join(sorted(PRICE_TABLE))
        raise ValueError(f"unknown model: {model} (known: {known})")
    band = "long" if input_tokens >= LONG_CONTEXT_FROM else "short"
    return entry[band]


def _money(value: float | Decimal, name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(f"invalid field: {name}")
    amount = value if isinstance(value, Decimal) else Decimal(str(value))
    if amount < 0:
        raise ValueError(f"invalid field: {name}")
    return amount


class Budget:
    """USD cap and wall-clock cap for one run.

    remaining() is the USD still unspent. It does not shrink because time
    passed. would_exceed is still true once the time cap has elapsed, so the
    caller stops before the next model call.
    """

    def __init__(
        self,
        cap_usd: float = 4.0,
        time_cap_s: float = 40 * 60,
        *,
        monotonic=None,
    ) -> None:
        if isinstance(cap_usd, bool) or not isinstance(cap_usd, (int, float)):
            raise ValueError("invalid field: cap_usd")
        if isinstance(time_cap_s, bool) or not isinstance(time_cap_s, (int, float)):
            raise ValueError("invalid field: time_cap_s")
        if cap_usd < 0 or time_cap_s < 0:
            raise ValueError("caps must be >= 0")
        self.cap_usd = float(cap_usd)
        self.time_cap_s = float(time_cap_s)
        self._cap = Decimal(str(cap_usd))
        self._spent = Decimal("0")
        self._monotonic = monotonic or time.monotonic
        self._t0 = self._monotonic()

    def remaining(self) -> float:
        """USD left under cap_usd (cap minus charged cost)."""
        return float(self._cap - self._spent)

    @property
    def spent(self) -> float:
        return float(self._spent)

    @property
    def elapsed_s(self) -> float:
        return float(self._monotonic() - self._t0)

    @property
    def time_remaining_s(self) -> float:
        return self.time_cap_s - self.elapsed_s

    def would_exceed(self, cost: float) -> bool:
        """True if this call should not start.

        True when cost would push spent USD past cap_usd, or the time cap has
        already elapsed. Equal-to-cap cost is allowed. Does not charge.
        """
        amount = _money(cost, "cost")
        if self.elapsed_s >= self.time_cap_s:
            return True
        return self._spent + amount > self._cap

    def charge(self, cost: float) -> None:
        """Record the USD a finished call actually cost."""
        self._spent += _money(cost, "cost")
