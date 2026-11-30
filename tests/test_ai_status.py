from scripts.ai_status_core import classify

def test_one_success():
    r = classify(1, 1, "2026-11-26", "2026-11-27")
    assert r["status"] == "AI_CURRENT" and r["success"] == 1 and r["missing"] == 0
def test_one_failure_with_cache():
    r = classify(1, 0, "2026-10-26", "2026-11-27")
    assert r["status"] == "AI_FAILED" and r["success"] == 0 and r["missing"] == 1
def test_three_two():
    r = classify(3, 2, "2026-11-26", "2026-11-27")
    assert r["status"] == "AI_PARTIAL" and r["success"] == 2 and r["missing"] == 1
def test_ten_ten():
    r = classify(10, 10, "2026-11-26", "2026-11-27")
    assert r["status"] == "AI_CURRENT" and r["requested"] == 10
def test_no_candidates():
    r = classify(0, 0, "2026-10-26", "2026-11-27")
    assert r["status"] == "AI_STALE" and r["requested"] == 0 and r["missing"] == 0
def test_cache_missing():
    r = classify(2, 0, None, "2026-11-27")
    assert r["status"] == "AI_FAILED" and r["success"] == 0
def test_old_cache_never_current_on_failure():
    r = classify(5, 0, "2026-10-26", "2026-11-27")
    assert r["status"] == "AI_FAILED" and r["generated_at"] is None
