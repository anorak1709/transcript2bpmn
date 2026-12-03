"""What each AI call cost: tokens and dollars, per call, summed per job.

`track()` opens a ledger for the current job (a context variable, so concurrent jobs in other
threads keep their own); the provider records every call into whichever ledger is open and logs it.
Prices come from LiteLLM's model table (per token, with flex/batch variants), so they follow its
updates; a model it doesn't know costs 0 and logs a warning rather than failing the job.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

import litellm

log = logging.getLogger(__name__)


@dataclass
class Call:
    role: str
    model: str
    tier: str  # "default" | "flex"
    input_tokens: int
    cached_tokens: int
    output_tokens: int  # includes reasoning tokens (billed as output)
    reasoning_tokens: int
    cost_usd: float


@dataclass
class Ledger:
    calls: list[Call] = field(default_factory=list)

    @property
    def total_usd(self) -> float:
        return sum(c.cost_usd for c in self.calls)

    def by_role(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        for c in self.calls:
            r = out.setdefault(c.role, {"calls": 0, "input": 0, "cached": 0, "output": 0, "reasoning": 0, "usd": 0.0})
            r["calls"] += 1
            r["input"] += c.input_tokens
            r["cached"] += c.cached_tokens
            r["output"] += c.output_tokens
            r["reasoning"] += c.reasoning_tokens
            r["usd"] = round(r["usd"] + c.cost_usd, 6)
        return out


_current: ContextVar[Ledger | None] = ContextVar("llm_ledger", default=None)


@contextmanager
def track() -> Iterator[Ledger]:
    ledger = Ledger()
    token = _current.set(ledger)
    try:
        yield ledger
    finally:
        _current.reset(token)


def price(model: str, tier: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    """Dollars for one call, from LiteLLM's per-token table. `model` may carry a provider prefix."""
    table: dict[str, Any] = litellm.model_cost.get(model) or litellm.model_cost.get(model.split("/", 1)[-1]) or {}
    if not table:
        log.warning("no price known for %s: counted as $0", model)
        return 0.0
    sfx = "_flex" if tier == "flex" else ""

    def rate(key: str) -> float:
        return float(table.get(key + sfx) or table.get(key) or 0.0)

    fresh = max(input_tokens - cached_tokens, 0)
    cached_rate = rate("cache_read_input_token_cost") or rate("input_cost_per_token")
    return (
        fresh * rate("input_cost_per_token")
        + cached_tokens * cached_rate
        + output_tokens * rate("output_cost_per_token")
    )


def record(role: str, model: str, tier: str, usage: Any) -> None:
    """Record one call's usage (a Responses or Embeddings usage object; missing fields count as 0)."""

    def get(obj: Any, name: str) -> int:
        v = getattr(obj, name, None) if obj is not None else None
        return int(v or 0)

    inp = get(usage, "input_tokens") or get(usage, "prompt_tokens")
    cached = get(getattr(usage, "input_tokens_details", None), "cached_tokens")
    out = get(usage, "output_tokens")
    reasoning = get(getattr(usage, "output_tokens_details", None), "reasoning_tokens")
    call = Call(role, model, tier, inp, cached, out, reasoning, price(model, tier, inp, cached, out))
    log.info(
        "llm %s %s [%s]: in %d (cached %d), out %d (reasoning %d): $%.4f",
        role, model, tier, inp, cached, out, reasoning, call.cost_usd,
    )  # fmt: skip
    if (ledger := _current.get()) is not None:
        ledger.calls.append(call)
