from typing import Any

import litellm
import pytest
from litellm.types.llms.openai import ResponsesAPIResponse
from pydantic import BaseModel

from app.core.config import Settings
from app.llm.provider import LiteLLMProvider

REPLY = {
    "id": "r1",
    "created_at": 0,
    "output": [
        {
            "type": "message",
            "id": "m1",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": '{"text": "hi"}', "annotations": []}],
        }
    ],
}


class Answer(BaseModel):
    text: str


def _call(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> dict[str, Any]:
    for role in ("EXTRACT", "FILTER", "REPAIR", "EDIT", "MERGE"):  # the developer's own .env must not leak in
        monkeypatch.delenv(f"REASONING_{role}", raising=False)
        monkeypatch.delenv(f"TIER_{role}", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    captured: dict[str, Any] = {}

    def fake_responses(**kwargs: Any) -> ResponsesAPIResponse:
        captured.update(kwargs)
        return ResponsesAPIResponse.model_validate(REPLY)

    monkeypatch.setattr(litellm, "responses", fake_responses)
    out = LiteLLMProvider(Settings(_env_file=None)).structured("p", "i", Answer, "extract")
    assert out == Answer(text="hi")
    return captured


def test_env_config_selects_model_and_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    openai = _call(monkeypatch, {"LLM_PROVIDER": "openai", "MODEL_EXTRACT": "model-a"})
    assert openai["model"] == "openai/model-a"
    assert "api_version" not in openai

    azure = _call(
        monkeypatch,
        {
            "LLM_PROVIDER": "azure",
            "MODEL_EXTRACT": "my-extract-deployment",
            "LLM_API_BASE": "https://example.openai.azure.com",
            "LLM_API_VERSION": "2025-04-01-preview",
        },
    )
    assert azure["model"] == "azure/my-extract-deployment"
    assert azure["api_base"] == "https://example.openai.azure.com"
    assert azure["api_version"] == "2025-04-01-preview"


def test_strict_schema_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    fmt = _call(monkeypatch, {"MODEL_EXTRACT": "m"})["text"]["format"]
    assert fmt["strict"] is True
    assert fmt["schema"]["additionalProperties"] is False
    assert fmt["schema"]["required"] == ["text"]


def test_missing_model_role_fails_loudly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MODEL_EDIT", raising=False)
    with pytest.raises(ValueError, match="MODEL_EDIT"):
        Settings(_env_file=None).model_for("edit")


AZURE_ENV = {
    "LLM_PROVIDER": "azure",
    "LLM_API_BASE": "https://acme.openai.azure.com",
    "LLM_API_VERSION": "2025-04-01-preview",
    "LLM_API_KEY": "azure-key",
    "MODEL_EXTRACT": "extract-deploy",
    "MODEL_EMBED": "embed-deploy",
    "TRANSCRIBE_PROVIDER": "azure",
    "TRANSCRIBE_MODEL": "transcribe-deploy",
}


def test_azure_is_config_only_for_every_model_call(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    """Every outbound model call (structured LLM, embeddings, transcription) goes to Azure
    deployments when only the env changes."""
    for k, v in AZURE_ENV.items():
        monkeypatch.setenv(k, v)
    s = Settings(_env_file=None)

    calls: dict[str, dict[str, Any]] = {}
    monkeypatch.setattr(
        litellm,
        "responses",
        lambda **kw: calls.setdefault("responses", kw) and ResponsesAPIResponse.model_validate(REPLY),
    )
    monkeypatch.setattr(
        litellm,
        "embedding",
        lambda **kw: calls.setdefault("embedding", kw) and type("E", (), {"data": [{"embedding": [1.0]}]})(),
    )
    provider = LiteLLMProvider(s)
    provider.structured("p", "i", Answer, "extract")
    provider.embed(["x"])
    for name in ("responses", "embedding"):
        assert calls[name]["api_base"] == "https://acme.openai.azure.com"
        assert calls[name]["api_version"] == "2025-04-01-preview"
    assert calls["responses"]["model"] == "azure/extract-deploy"
    assert calls["embedding"]["model"] == "azure/embed-deploy"

    from app.pipeline.transcribe import get_transcriber
    from app.pipeline.transcribe import openai as adapter

    made: dict[str, Any] = {}
    monkeypatch.setattr(adapter, "AzureOpenAI", lambda **kw: made.update(kw) or object())
    t = get_transcriber(s)
    assert made == {
        "api_key": "azure-key",
        "azure_endpoint": "https://acme.openai.azure.com",
        "api_version": "2025-04-01-preview",
    }
    assert t.model == "transcribe-deploy"  # type: ignore[attr-defined]


def test_incomplete_azure_config_fails_at_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "azure")
    monkeypatch.setenv("LLM_API_BASE", "https://acme.openai.azure.com")
    monkeypatch.delenv("LLM_API_VERSION", raising=False)
    with pytest.raises(ValueError, match="LLM_PROVIDER=azure needs"):
        Settings(_env_file=None)


def test_transient_errors_are_retried_and_others_are_not(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.llm import provider

    monkeypatch.setattr(provider.time, "sleep", lambda s: None)
    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise litellm.exceptions.RateLimitError("busy", llm_provider="openai", model="m")
        return "ok"

    assert provider.with_retries(flaky, retries=4) == "ok" and calls["n"] == 3

    def bad() -> str:
        calls["n"] += 1
        raise litellm.exceptions.BadRequestError("nope", llm_provider="openai", model="m")

    calls["n"] = 0
    with pytest.raises(litellm.exceptions.BadRequestError):
        provider.with_retries(bad, retries=4)
    assert calls["n"] == 1  # a bad request fails the same way again: no retries

    def always_down() -> str:
        calls["n"] += 1
        raise litellm.exceptions.Timeout("slow", llm_provider="openai", model="m")

    calls["n"] = 0
    with pytest.raises(litellm.exceptions.Timeout):
        provider.with_retries(always_down, retries=2)
    assert calls["n"] == 3  # first try + 2 retries, then it gives up


def test_calls_carry_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _call(monkeypatch, {})["timeout"] == 600


def test_reasoning_effort_is_set_per_role(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "reasoning" not in _call(monkeypatch, {})  # unset: the model's own default
    sent = _call(monkeypatch, {"REASONING_EXTRACT": "high", "REASONING_FILTER": "low"})
    assert sent["reasoning"] == {"effort": "high"}  # _call runs the "extract" role


def test_an_unknown_effort_is_refused_at_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REASONING_EXTRACT", "extreme")
    with pytest.raises(ValueError, match="reasoning_extract"):
        Settings(_env_file=None)


def test_flex_tier_is_set_per_role(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "service_tier" not in _call(monkeypatch, {})
    assert _call(monkeypatch, {"TIER_EXTRACT": "flex"})["service_tier"] == "flex"


def test_each_call_is_priced_and_summed_per_job() -> None:
    from types import SimpleNamespace as NS

    from app.llm import usage

    u = NS(input_tokens=10_000, input_tokens_details=NS(cached_tokens=4_000), output_tokens=2_000,
           output_tokens_details=NS(reasoning_tokens=1_500))  # fmt: skip
    with usage.track() as ledger:
        usage.record("extract", "openai/gpt-6.1-terra", "default", u)
        usage.record("extract", "openai/gpt-6.1-terra", "flex", u)
    full = 6_000 * 1e-6 + 4_000 * 0.05e-6 + 2_000 * 5e-6  # terra: $1 in, $0.05 cached, $5 out per 1M
    assert ledger.calls[0].cost_usd == pytest.approx(full)
    assert ledger.calls[1].cost_usd == pytest.approx(full / 2)  # flex: half price
    assert ledger.by_role()["extract"]["calls"] == 2 and ledger.by_role()["extract"]["reasoning"] == 3_000
