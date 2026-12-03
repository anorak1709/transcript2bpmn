import logging
import os
import random
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any, TypeVar

import litellm
from litellm.types.llms.openai import ResponsesAPIResponse
from openai.lib._pydantic import (
    to_strict_json_schema,  # ponytail: private but maintained; same helper the OpenAI SDK uses
)
from pydantic import BaseModel

from app.core.config import ModelRole, Settings, get_settings
from app.llm import usage
from app.metrics import timed_llm_call

T = TypeVar("T", bound=BaseModel)
R = TypeVar("R")
log = logging.getLogger(__name__)

# Worth another try: the provider was busy or the network hiccuped. Anything else (bad request,
# auth, schema violation) fails the same way again, so it surfaces at once.
TRANSIENT: tuple[type[Exception], ...] = (
    litellm.exceptions.RateLimitError,
    litellm.exceptions.Timeout,
    litellm.exceptions.APIConnectionError,
    litellm.exceptions.InternalServerError,
    litellm.exceptions.ServiceUnavailableError,
    litellm.exceptions.BadGatewayError,
)


def with_retries(call: Callable[[], R], retries: int, base_s: float = 2.0, cap_s: float = 30.0) -> R:
    """Run `call`, retrying transient provider errors with exponential backoff and full jitter."""
    for attempt in range(retries + 1):
        try:
            return call()
        except TRANSIENT as e:
            if attempt == retries:
                raise
            delay = random.uniform(0, min(cap_s, base_s * 2**attempt))
            log.warning("LLM call failed (%s); retry %d/%d in %.1fs", type(e).__name__, attempt + 1, retries, delay)
            time.sleep(delay)
    raise AssertionError("unreachable")


class LLMProvider(ABC):
    @abstractmethod
    def structured(
        self, prompt: str, input: str, schema: type[T], model_role: ModelRole, metadata: dict[str, Any] | None = None
    ) -> T:
        """Run `prompt` (instructions) over `input` and return a validated `schema` instance.

        `metadata` is attached to the trace (e.g. repair attempt number, error codes)."""

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """One embedding vector per text (model: MODEL_EMBED)."""


class LiteLLMProvider(LLMProvider):
    """OpenAI Responses API with strict JSON Schema output, via LiteLLM.

    Provider, base URL, key and per-role model names all come from Settings,
    so OpenAI -> Azure OpenAI is an env change only.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        _enable_tracing(self.settings)

    def structured(
        self, prompt: str, input: str, schema: type[T], model_role: ModelRole, metadata: dict[str, Any] | None = None
    ) -> T:
        with timed_llm_call(model_role):
            resp = self._retry(lambda: litellm.responses(
                model=self.settings.model_for(model_role),
                instructions=prompt,
                input=input,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": schema.__name__,
                        "schema": to_strict_json_schema(schema),
                        "strict": True,
                    }
                },
                metadata={"model_role": model_role, **(metadata or {})},
                timeout=self.settings.llm_timeout_s,
                **self._effort(model_role),
                **({"service_tier": tier} if (tier := self.settings.tier_for(model_role)) else {}),
                **self._conn(),
            ))  # fmt: skip
        assert isinstance(resp, ResponsesAPIResponse)  # sync, non-streaming call
        tier = self.settings.tier_for(model_role) or "default"
        usage.record(model_role, self.settings.model_for(model_role), tier, resp.usage)
        return schema.model_validate_json(resp.output_text)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with timed_llm_call("embed"):
            resp = self._retry(
                lambda: litellm.embedding(
                    model=self.settings.model_for("embed"), input=texts, timeout=self.settings.llm_timeout_s,
                    **self._conn(),
                )
            )  # fmt: skip
        usage.record("embed", self.settings.model_for("embed"), "default", getattr(resp, "usage", None))
        return [list(d["embedding"]) for d in resp.data]

    def _effort(self, role: ModelRole) -> dict[str, Any]:
        effort = self.settings.effort_for(role)
        return {"reasoning": {"effort": effort}} if effort else {}  # unset: the model's default

    def _retry(self, call: Callable[[], R]) -> R:
        return with_retries(call, self.settings.llm_retries)

    def _conn(self) -> dict[str, Any]:
        s = self.settings
        return {
            k: v
            for k, v in {"api_base": s.llm_api_base, "api_key": s.llm_api_key, "api_version": s.llm_api_version}.items()
            if v
        }


def _enable_tracing(s: Settings) -> None:
    """Send every LiteLLM call (prompt, model, tokens, latency, cost) to Langfuse when keys are set."""
    if not (s.langfuse_public_key and s.langfuse_secret_key):
        return
    # LiteLLM's Langfuse logger reads these from the process env, not from Settings.
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", s.langfuse_public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", s.langfuse_secret_key)
    os.environ.setdefault("LANGFUSE_HOST", s.langfuse_host)
    if "langfuse_otel" not in litellm.callbacks:
        litellm.callbacks.append("langfuse_otel")
