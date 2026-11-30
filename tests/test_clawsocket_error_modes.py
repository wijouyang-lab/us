from pathlib import Path
from clawsocket_compat import ClawSocketClient

def test_model_route_errors():
    c = ClawSocketClient(api_key="test", base_url="https://example.invalid")
    assert c._looks_like_model_route_error("HTTP 400: Request is missing a model")
    assert c._looks_like_model_route_error("HTTP 404: model not found")
    assert not c._looks_like_model_route_error("HTTP 401: unauthorized")
    assert not c._looks_like_model_route_error("HTTP 403: forbidden")
    assert not c._looks_like_model_route_error("HTTP 429: rate limit")
    assert not c._looks_like_model_route_error("HTTP 500: gateway error")
    assert not c._looks_like_model_route_error("Read timed out")


def test_available_model_names_are_not_hardcoded_in_test():
    # The production fix must route to a gateway-advertised model; this test
    # intentionally only guards the failure-classification helper.
    assert "deepseek-flash" in (Path(__file__).resolve().parents[1]/".github/workflows/scan.yml").read_text(encoding="utf-8")
