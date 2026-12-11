#!/usr/bin/env python3
"""Safe One-Command Strategy Switcher & Pre-Switch Snapshot Backup Tool.

Default mode is --dry-run (strictly read-only preview). Passing --apply:
  1. Enforces production guardrails (refuses leveraged/margin strategies like X15_LEV14).
  2. Saves an atomic timestamped backup of strategy_registry.json & mom_stop12_5_meta.json
     under backups/switch_<timestamp>/.
  3. Updates active_strategy_id & archive ACTIVE/CHALLENGER badges cleanly in strategy_registry.json
     and mom_stop12_5_meta.json (never touches historical positions/transactions).
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_LIVE_IDS = {"X15_LEV14"}


def switch_strategy(
    target_id: str,
    root: Path = ROOT,
    apply: bool = False,
    allowed_ids: Optional[set] = None,
) -> Dict[str, object]:
    tid = target_id.strip().upper()
    if tid in FORBIDDEN_LIVE_IDS:
        raise RuntimeError(f"SAFETY_BLOCK: '{tid}' is a margin/leveraged research benchmark and cannot be activated on 1.0x live paper.")

    reg_path = root / "strategy_registry.json"
    meta_path = root / "mom_stop12_5_meta.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    archive: List[Dict[str, object]] = reg.get("strategy_archive") or []
    by_id = {str(s.get("id")): s for s in archive if isinstance(s, dict)}
    if tid not in by_id:
        raise ValueError(f"Unknown strategy_id '{tid}'. Available: {sorted(by_id.keys())}")
    if allowed_ids is not None and tid not in allowed_ids:
        raise RuntimeError(f"SAFETY_BLOCK: '{tid}' is not in approved live-switch allowlist {sorted(allowed_ids)}.")
    if str(by_id[tid].get("status", "")).upper() == "RESEARCH_MARGIN":
        raise RuntimeError(f"SAFETY_BLOCK: Refusing RESEARCH_MARGIN strategy '{tid}' on 1.0x account.")

    prev_id = str(reg.get("active_strategy_id") or "")
    plan = {
        "previous_strategy_id": prev_id,
        "target_strategy_id": tid,
        "applied": False,
        "backup_dir": None,
        "target_metrics": {
            "sharpe_20bps": by_id[tid].get("sharpe_20bps"),
            "mdd_20bps": by_id[tid].get("mdd_20bps"),
            "clean_pit_sharpe": by_id[tid].get("clean_pit_sharpe"),
        },
    }
    if not apply:
        return plan

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bdir = root / "backups" / f"switch_{ts}_{prev_id}_to_{tid}"
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(reg_path, bdir / "strategy_registry.json")
    shutil.copy2(meta_path, bdir / "mom_stop12_5_meta.json")

    reg["active_strategy_id"] = tid
    reg["strategy_name"] = tid
    reg["upgraded_at"] = datetime.now(timezone.utc).date().isoformat()
    for s in archive:
        sid = str(s.get("id"))
        if sid == tid:
            s["status"] = "ACTIVE_PAPER_STRATEGY"
        elif sid == prev_id and s.get("status") == "ACTIVE_PAPER_STRATEGY":
            s["status"] = "CHALLENGER"

    meta["active_strategy_id"] = tid
    meta["strategy_id"] = tid
    meta["switched_from"] = prev_id
    meta["switched_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    reg_path.write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    plan["applied"] = True
    plan["backup_dir"] = str(bdir)
    return plan


def main() -> int:
    ap = argparse.ArgumentParser(description="Safe Strategy Switcher (defaults to --dry-run)")
    ap.add_argument("--to", required=True, help="Target strategy ID (e.g. X15_APEX, X16_THERM)")
    ap.add_argument("--apply", action="store_true", help="Actually apply changes after creating backup snapshot")
    args = ap.parse_args()
    res = switch_strategy(args.to, apply=args.apply)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if not args.apply:
        print("\nDRY-RUN ONLY: pass --apply to commit the switch (backup will be created automatically).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
