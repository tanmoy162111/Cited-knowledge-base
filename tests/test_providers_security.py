import httpx
import pytest

from kb.llm import AnthropicProvider, LLMResult, OllamaProvider, ProviderError, make_provider
from kb.security import DailyCap, InvalidQuestion, RateLimiter, redact, validate_question


def test_ollama_timeout_maps_to_provider_timeout(monkeypatch):
    def boom(*a, **k):
        raise httpx.ReadTimeout("slow")
    monkeypatch.setattr(httpx, "post", boom)
    with pytest.raises(ProviderError) as e:
        OllamaProvider("http://x", "m", 1).generate("s", "u")
    assert e.value.code == "provider_timeout"


def test_ollama_connection_refused_is_friendly(monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    with pytest.raises(ProviderError) as e:
        OllamaProvider("http://x", "m", 1).generate("s", "u")
    assert e.value.code == "provider_unavailable" and "ollama serve" in e.value.message


def test_ollama_http_error(monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(404, text="model not found"))
    with pytest.raises(ProviderError) as e:
        OllamaProvider("http://x", "m", 1).generate("s", "u")
    assert e.value.code == "provider_unavailable"


def test_ollama_success_reports_usage(monkeypatch):
    body = {"message": {"content": "{}"}, "prompt_eval_count": 12, "eval_count": 3}
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(200, json=body))
    r = OllamaProvider("http://x", "m", 1).generate("s", "u")
    assert (r.input_tokens, r.output_tokens, r.provider) == (12, 3, "ollama")


def test_anthropic_without_key_fails_with_setup_message():
    with pytest.raises(ProviderError) as e:
        AnthropicProvider("", "m", 1, None, None)
    assert e.value.code == "provider_not_configured" and "ANTHROPIC_API_KEY" in e.value.message


def test_anthropic_error_does_not_leak_key(monkeypatch):
    secret = "sk-ant-SECRET-VALUE-12345"
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(401, text=f"bad key {secret}"))
    with pytest.raises(ProviderError) as e:
        AnthropicProvider(secret, "m", 1, None, None).generate("s", "u")
    assert secret not in e.value.message and secret not in str(e.value)


def test_anthropic_usage_and_cost(monkeypatch):
    body = {"content": [{"type": "text", "text": "hi"}], "usage": {"input_tokens": 1000, "output_tokens": 200}}
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(200, json=body))
    p = AnthropicProvider("k", "m", 1, 1.0, 5.0)
    r = p.generate("s", "u")
    assert (r.input_tokens, r.output_tokens) == (1000, 200)
    assert p.cost_usd(r) == pytest.approx(0.002)
    assert AnthropicProvider("k", "m", 1, None, None).cost_usd(r) is None   # unknown price: say so, don't guess


def test_unknown_provider_name(settings):
    import dataclasses
    with pytest.raises(ProviderError):
        make_provider(dataclasses.replace(settings, llm_provider="nonsense"))


def test_validate_question():
    assert validate_question("  how   deep \n should pins go? ", 500) == "how deep should pins go?"
    for bad in ("", "  ", "hi", None, 123, ["x"]):
        with pytest.raises(InvalidQuestion):
            validate_question(bad, 500)
    with pytest.raises(InvalidQuestion, match="too long"):
        validate_question("a" * 501, 500)
    assert "\x00" not in validate_question("abc\x00def ghi", 500)


def test_rate_limiter_window():
    t = [0.0]
    rl = RateLimiter(2, clock=lambda: t[0])
    assert rl.allow("a") and rl.allow("a") and not rl.allow("a")
    assert rl.allow("b")                  # separate client
    t[0] = 61
    assert rl.allow("a")


def test_daily_cap_persists_and_resets(tmp_path):
    day = ["2026-01-01"]
    from datetime import date
    today = lambda: date.fromisoformat(day[0])
    cap = DailyCap(2, tmp_path / "u.json", today)
    assert cap.try_consume() and cap.try_consume() and not cap.try_consume()
    assert not DailyCap(2, tmp_path / "u.json", today).try_consume()   # a restart does not reset the cap
    day[0] = "2026-01-02"
    assert DailyCap(2, tmp_path / "u.json", today).try_consume()


def test_redact_hides_key_like_strings():
    assert "sk-ant-abcdefghij" not in redact("error with sk-ant-abcdefghij inside")
    assert "hunter2" not in redact("ANTHROPIC_API_KEY=hunter2")
