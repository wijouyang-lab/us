def classify(requested, success, cache_latest=None, scan_date=None, error=""):
    """Pure AI freshness classification. Old cache never makes a failed run current."""
    requested = int(requested or 0); success = int(success or 0)
    if requested <= 0:
        return {"status": "AI_STALE", "requested": 0, "success": 0, "missing": 0,
                "generated_at": None, "last_error": error or "no candidates requested this scan"}
    missing = max(0, requested - success)
    if success == 0:
        return {"status": "AI_FAILED", "requested": requested, "success": 0, "missing": missing,
                "generated_at": None, "last_error": error or "all AI generations failed"}
    if success >= requested:
        return {"status": "AI_CURRENT", "requested": requested, "success": requested, "missing": 0,
                "generated_at": scan_date, "last_error": ""}
    return {"status": "AI_PARTIAL", "requested": requested, "success": success, "missing": missing,
            "generated_at": scan_date, "last_error": error or ""}
