import json, types
import pytest
import ai_provider as ap

class Resp:
    def __init__(self, status, payload): self.status_code=status; self._p=payload; self.ok=status<400; self.text=json.dumps(payload)
    def json(self): return self._p

def test_missing_key_blocks(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    c=ap.DeepSeekClient(api_key=None)
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        c._generate(model=ap.MODEL_ID, messages=[{"role":"user","content":"x"}])

def test_model_lock(monkeypatch):
    c=ap.DeepSeekClient(api_key="k")
    with pytest.raises(RuntimeError, match="模型锁定失败"):
        c._generate(model="deepseek-v4-pro", messages=[])

def test_json_validation():
    assert ap.extract_json_object('x {"a":1}') == {"a":1}
    assert ap.validate_response('{"a":1}', ["a"])["ok"] is True
    assert ap.validate_response('bad', ["a"])["ok"] is False

def test_success_records_actual_model(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY","k")
    payload={"model":"deepseek-flash","choices":[{"message":{"content":"hello"},"finish_reason":"stop"}]}
    monkeypatch.setattr(ap.requests,"post",lambda *a,**k: Resp(200,payload))
    c=ap.DeepSeekClient(api_key="k")
    out=c._generate(model=ap.MODEL_ID,messages=[{"role":"user","content":"x"}])
    assert out=="hello" and c.last_upstream_model=="deepseek-flash"

def test_empty_and_truncated_fail(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY","k")
    for payload in [{"model":"deepseek-flash","choices":[{"message":{"content":""}}]},
                    {"model":"deepseek-flash","choices":[{"message":{"content":"x"},"finish_reason":"length"}]}]:
        monkeypatch.setattr(ap.requests,"post",lambda *a,_p=payload,**k: Resp(200,_p))
        c=ap.DeepSeekClient(api_key="k")
        with pytest.raises(RuntimeError): c._generate(model=ap.MODEL_ID,messages=[])
