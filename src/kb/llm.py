"""Model adapter: one small interface, swappable providers. Retrieval never imports a provider SDK."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import httpx

from .config import Settings


class ProviderError(Exception):
    """A model-provider problem. `code` is safe to show; `detail` is for logs only (never contains secrets)."""

    def __init__(self, code: str, message: str, detail: str = ""):
        super().__init__(message)
        self.code, self.message, self.detail = code, message, detail


@dataclass
class LLMResult:
    text: str
    model: str
    provider: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_s: float = 0.0


class LLMProvider(Protocol):
    name: str
    model: str
    is_test_double: bool

    def generate(self, system: str, user: str) -> LLMResult: ...

    def cost_usd(self, r: LLMResult) -> float | None: ...


class OllamaProvider:
    name = "ollama"
    is_test_double = False

    def __init__(self, host: str, model: str, timeout_s: float):
        self.host, self.model, self.timeout_s = host.rstrip("/"), model, timeout_s

    def generate(self, system: str, user: str) -> LLMResult:
        t0 = time.perf_counter()
        try:
            r = httpx.post(
                f"{self.host}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0, "num_ctx": 6144},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                },
                timeout=self.timeout_s,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError("provider_timeout", "The language model took too long to respond.", repr(exc)) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "provider_unavailable",
                "The local language model (Ollama) is not reachable. Start it with `ollama serve`.",
                repr(exc),
            ) from exc
        if r.status_code != 200:
            raise ProviderError(
                "provider_unavailable",
                f"The language model returned an error (HTTP {r.status_code}). Check that model '{self.model}' is installed.",
                r.text[:200],
            )
        body = r.json()
        return LLMResult(
            text=body.get("message", {}).get("content", ""),
            model=self.model,
            provider=self.name,
            input_tokens=body.get("prompt_eval_count"),
            output_tokens=body.get("eval_count"),
            latency_s=time.perf_counter() - t0,
        )

    def cost_usd(self, r: LLMResult) -> float | None:
        return 0.0  # local inference: no per-token charge (electricity not counted)


class AnthropicProvider:
    name = "anthropic"
    is_test_double = False
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: str, model: str, timeout_s: float, in_price: float | None, out_price: float | None):
        if not api_key:
            raise ProviderError(
                "provider_not_configured", "No ANTHROPIC_API_KEY is set. Add it to your .env file (see .env.example)."
            )
        self._key, self.model, self.timeout_s = api_key, model, timeout_s
        self.in_price, self.out_price = in_price, out_price

    def generate(self, system: str, user: str) -> LLMResult:
        t0 = time.perf_counter()
        try:
            r = httpx.post(
                self.URL,
                headers={"x-api-key": self._key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={
                    "model": self.model,
                    "max_tokens": 700,
                    "temperature": 0,
                    "system": system,
                    "messages": [{"role": "user", "content": user}],
                },
                timeout=self.timeout_s,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "provider_timeout", "The language model took too long to respond.", type(exc).__name__
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "provider_unavailable", "The language model service could not be reached.", type(exc).__name__
            ) from exc
        if r.status_code in (401, 403):
            raise ProviderError(
                "provider_not_configured", "The API key was rejected. Check ANTHROPIC_API_KEY.", f"HTTP {r.status_code}"
            )
        if r.status_code != 200:
            raise ProviderError(
                "provider_unavailable", f"The language model returned an error (HTTP {r.status_code}).", r.text[:200]
            )
        body = r.json()
        text = "".join(b.get("text", "") for b in body.get("content", []) if b.get("type") == "text")
        u = body.get("usage", {})
        return LLMResult(
            text=text,
            model=self.model,
            provider=self.name,
            input_tokens=u.get("input_tokens"),
            output_tokens=u.get("output_tokens"),
            latency_s=time.perf_counter() - t0,
        )

    def cost_usd(self, r: LLMResult) -> float | None:
        if None in (self.in_price, self.out_price, r.input_tokens, r.output_tokens):
            return None
        return (r.input_tokens * self.in_price + r.output_tokens * self.out_price) / 1_000_000


class FakeProvider:
    """TEST DOUBLE. Never a real model. Used by unit tests and an explicit LLM_PROVIDER=fake demo mode."""

    name = "fake"
    model = "test-double"
    is_test_double = True

    def __init__(self, responder: Callable[[str, str], str] | None = None):
        self.responder = responder or self._default
        self.calls: list[tuple[str, str]] = []

    @staticmethod
    def _default(system: str, user: str) -> str:
        import re

        m = re.search(r'<source id="S1"[^>]*>\s*(.*?)\s*</source>', user, re.S)
        if not m:
            return '{"answerable": false, "answer": "", "citations": []}'
        quote = m.group(1)[:120]
        return (
            '{"answerable": true, "answer": "TEST MODE (not a real model): [S1]", "citations": [{"source": "S1", "quote": '
            + __import__("json").dumps(quote)
            + "}]}"
        )

    def generate(self, system: str, user: str) -> LLMResult:
        self.calls.append((system, user))
        out = self.responder(system, user)
        if isinstance(out, Exception):
            raise out
        return LLMResult(text=out, model=self.model, provider=self.name, input_tokens=0, output_tokens=0, latency_s=0.0)

    def cost_usd(self, r: LLMResult) -> float | None:
        return 0.0


def make_provider(s: Settings) -> LLMProvider:
    if s.llm_provider == "ollama":
        return OllamaProvider(s.ollama_host, s.ollama_model, s.llm_timeout_s)
    if s.llm_provider == "anthropic":
        return AnthropicProvider(
            s.anthropic_api_key, s.anthropic_model, s.llm_timeout_s, s.anthropic_in_price, s.anthropic_out_price
        )
    if s.llm_provider == "fake":
        return FakeProvider()
    raise ProviderError(
        "provider_not_configured", f"Unknown LLM_PROVIDER '{s.llm_provider}'. Use ollama, anthropic or fake."
    )
