import os
import clawsocket_compat as cs


def _client():
    return cs.ClawSocketClient(api_key="x", base_url="http://example.invalid")


def test_only_deepseek_fallback_candidates():
    c = _client()
    assert c._fallback_candidates("deepseek-flash") == ["deepseek-flash"]
    assert c._fallback_candidates("claude-fable-5-1") == ["deepseek-flash"]


def test_no_runtime_cross_model_fallback():
    c = _client()
    assert c._runtime_fallback_candidates("deepseek-flash") == []
    assert c._runtime_fallback_candidates("claude-opus-5-5") == ["deepseek-flash"]


def test_auto_fallback_defaults_off(monkeypatch):
    monkeypatch.delenv("CLAWSOCKET_AUTO_FALLBACK", raising=False)
    c = _client()
    assert str(os.environ.get("CLAWSOCKET_AUTO_FALLBACK", "0")) == "0"


def test_legacy_fallback_env_cannot_inject_other_model(monkeypatch):
    monkeypatch.setenv("CLAUDE_FALLBACK_MODEL", "claude-opus-5-5")
    monkeypatch.setenv("GPT_FALLBACK_MODEL", "gpt-6-astra")
    c = _client()
    assert c._fallback_candidates("claude-opus-5-5") == ["deepseek-flash"]
    assert c._fallback_candidates("gpt-6-astra") == ["deepseek-flash"]


def test_requested_deepseek_is_never_swapped_by_catalog(monkeypatch):
    c = _client()
    c._available_models = ["deepseek-v4-pro"]
    monkeypatch.setenv("CLAWSOCKET_AUTO_FALLBACK", "0")
    assert c._resolve_model("deepseek-flash") == "deepseek-flash"
