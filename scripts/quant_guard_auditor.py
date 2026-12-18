#!/usr/bin/env python3
"""Automated Quant Guard Auditor: AST Lookahead Linter + Rolling Factor IC Decay Monitor.

100% $0 Free, Zero-Network, Machine-Enforced Verification Gate:
  Part 1 — AST Static Lookahead Linter:
    Parses the Python AST of all production strategy, shadow-race, risk, and execution
    modules to mechanically block lookahead bugs before they can enter main:
      - L1 NEGATIVE_SHIFT        : `.shift(-k)` where k > 0 (future bar leak!)
      - L2 CENTERED_ROLLING      : `.rolling(..., center=True)` (uses future bars!)
      - L3 YFINANCE_STATIC_INFO  : `.info` snapshot access inside historical signal code
      - L4 LIVE_SHORT_SAFETY     : ensures broker_executor.py retains strict paper-only guard

  Part 2 — Rolling 12-Month Cross-Sectional Factor IC Decay Monitor:
    Computes monthly causal Spearman Rank IC (next-21d forward return vs T-bar factor)
    across S&P 500 stocks from local `quant_factor_price_history.csv` + official
    `dashboard/data/sec_pit_fundamentals.csv` for core equity factors:
      - RISK_ADJ_MOMENTUM (63d/126d risk-adjusted momentum)
      - LOW_VOLATILITY    (-60d realized vol)
      - SEC_PIT_SUE       (Official SEC EDGAR FiledDate YoY earnings surprise)

Output: dashboard/data/quant_guard_audit.json
"""
from __future__ import annotations

import ast
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "dashboard" / "data" / "quant_guard_audit.json"

CORE_STRATEGY_FILES = [
    "x15_engine.py",
    "x14_engine.py",
    "x12_engine.py",
    "x11_apex_engine.py",
    "math_sleeves.py",
    "shadow_race.py",
    "mom_stop12_5.py",
    "broker_executor.py",
    "ai_pm/risk_envelope.py",
]


def _const_neg_number(node: ast.AST) -> Optional[float]:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        if isinstance(node.operand, ast.Constant) and isinstance(node.operand.value, (int, float)):
            val = -float(node.operand.value)
            return val if val < 0 else None
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        val = float(node.value)
        return val if val < 0 else None
    return None


def scan_file_ast_lookahead(path: Path, repo: Path = ROOT) -> List[Dict[str, Any]]:
    """Return list of lookahead / safety violations found in a single Python file."""
    findings: List[Dict[str, Any]] = []
    if not path.exists():
        return findings
    src = path.read_text(encoding="utf-8", errors="replace")
    rel = str(path.relative_to(repo)).replace("\\", "/") if path.is_relative_to(repo) else path.name
    try:
        tree = ast.parse(src, filename=rel)
    except SyntaxError as exc:
        findings.append({
            "file": rel,
            "line": exc.lineno or 1,
            "rule": "SYNTAX_ERROR",
            "severity": "CRITICAL",
            "detail": str(exc),
        })
        return findings

    lines = src.splitlines()
    for node in ast.walk(tree):
        # Allow explicit suppression comment `# quant-guard: ignore` on intentional research/forward-return lines
        lineno = getattr(node, "lineno", 0)
        line_txt = lines[lineno - 1] if 1 <= lineno <= len(lines) else ""
        if "quant-guard: ignore" in line_txt:
            continue

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            # Rule L1: .shift(-k)
            if attr == "shift":
                arg_node = node.args[0] if node.args else None
                for kw in node.keywords:
                    if kw.arg == "periods":
                        arg_node = kw.value
                if arg_node is not None:
                    neg = _const_neg_number(arg_node)
                    if neg is not None:
                        findings.append({
                            "file": rel,
                            "line": lineno,
                            "rule": "NEGATIVE_SHIFT",
                            "severity": "CRITICAL",
                            "detail": f"Detected .shift({neg:g}) which leaks future bars",
                        })

            # Rule L2: .rolling(..., center=True)
            if attr == "rolling":
                for kw in node.keywords:
                    if kw.arg == "center" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        findings.append({
                            "file": rel,
                            "line": lineno,
                            "rule": "CENTERED_ROLLING",
                            "severity": "CRITICAL",
                            "detail": "Detected .rolling(..., center=True) which peeks into future bars",
                        })

            # Rule L3: yfinance Ticker(...).info static snapshot in strategy/engine code
            if attr == "Ticker":
                pass

        if isinstance(node, ast.Attribute) and node.attr == "info":
            # Only flag yfinance Ticker(...).info calls (not logging.info)
            val = node.value
            is_yf_ticker = isinstance(val, ast.Call) and (
                (isinstance(val.func, ast.Attribute) and val.func.attr == "Ticker")
                or (isinstance(val.func, ast.Name) and val.func.id == "Ticker")
            )
            if is_yf_ticker:
                findings.append({
                    "file": rel,
                    "line": lineno,
                    "rule": "YFINANCE_STATIC_INFO",
                    "severity": "CRITICAL",
                    "detail": "Detected yfinance Ticker().info static snapshot inside strategy engine",
                })

    # Rule L4: broker_executor.py must keep paper-only enforcement intact
    if rel == "broker_executor.py":
        if "not adapter.is_paper" not in src:
            findings.append({
                "file": rel,
                "line": 1,
                "rule": "LIVE_PAPER_GUARD_MISSING",
                "severity": "CRITICAL",
                "detail": "broker_executor.py missing mandatory `not adapter.is_paper` safety block",
            })

    return findings


def _spearman_ic(x: np.ndarray, y: np.ndarray) -> Optional[float]:
    ok = np.isfinite(x) & np.isfinite(y)
    if int(np.sum(ok)) < 30:
        return None
    rx = pd.Series(x[ok]).rank().to_numpy(dtype=float)
    ry = pd.Series(y[ok]).rank().to_numpy(dtype=float)
    sx, sy = float(np.std(rx)), float(np.std(ry))
    if sx < 1e-8 or sy < 1e-8:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def compute_factor_ic_decay(repo: Path = ROOT) -> Dict[str, Any]:
    """Compute monthly cross-sectional Spearman Rank IC & trailing 12m decay on local S&P 500 history."""
    price_csv = repo / "quant_factor_price_history.csv"
    sec_csv = repo / "dashboard" / "data" / "sec_pit_fundamentals.csv"
    if not price_csv.exists():
        return {"available": False, "reason": "quant_factor_price_history.csv not found", "factors": []}

    df = pd.read_csv(price_csv)
    df["Date"] = pd.to_datetime(df["Date"])
    close = df.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index()
    if "SPY" in close.columns:
        close = close.loc[close["SPY"].notna()]
    # Keep liquid S&P 500 equity tickers (exclude indices & core macro ETFs)
    etf_excl = {"SPY", "QQQ", "IWM", "EFA", "EEM", "VNQ", "GLD", "SLV", "DBC", "TLT", "IEF", "SHY", "TIP", "LQD", "UUP", "IBIT", "VTV", "VBR", "VIG", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC"}
    stk_cols = [c for c in close.columns if c not in etf_excl and not str(c).startswith("^")]
    if len(stk_cols) < 50 or len(close) < 200:
        return {"available": False, "reason": "insufficient stock panel", "factors": []}

    P = close[stk_cols].ffill().to_numpy(dtype=float)
    dates = close.index
    n_t, n_s = P.shape
    col_i = {c: i for i, c in enumerate(stk_cols)}

    # Load PIT SUE_YOY latest-filed map
    sec_rows: Dict[str, List[Tuple[pd.Timestamp, float]]] = {}
    if sec_csv.exists():
        try:
            sdf = pd.read_csv(sec_csv)
            sdf["FiledDate"] = pd.to_datetime(sdf["FiledDate"], errors="coerce")
            sdf["SUE_YOY"] = pd.to_numeric(sdf["SUE_YOY"], errors="coerce")
            sdf = sdf.dropna(subset=["Ticker", "FiledDate", "SUE_YOY"]).sort_values("FiledDate")
            for r in sdf.itertuples(index=False):
                if r.Ticker in col_i:
                    sec_rows.setdefault(str(r.Ticker), []).append((r.FiledDate, float(r.SUE_YOY)))
        except Exception:
            pass

    ic_hist: Dict[str, List[Tuple[str, float]]] = {
        "RISK_ADJ_MOMENTUM": [],
        "LOW_VOLATILITY": [],
        "SEC_PIT_SUE": [],
    }

    # Evaluate every 21 trading days strictly causally (forward 21d return ONLY for evaluation!)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for t in range(130, n_t - 22, 21):
            c_now = P[t]
            fwd21 = P[t + 21] / np.maximum(c_now, 1e-6) - 1.0
            r63 = c_now / np.maximum(P[t - 63], 1e-6) - 1.0
            r126 = c_now / np.maximum(P[t - 126], 1e-6) - 1.0
            dr = P[t - 60 : t + 1][1:] / np.maximum(P[t - 60 : t + 1][:-1], 1e-6) - 1.0
            vol60 = np.nanstd(dr, axis=0) * math.sqrt(252.0)
            mom_f = (0.5 * r63 + 0.5 * r126) / np.maximum(vol60, 0.12)
            lowv_f = -vol60

            dt_t = pd.Timestamp(dates[t])
            sue_f = np.full(n_s, np.nan)
            for tk, lst in sec_rows.items():
                # Strictly latest filing with FiledDate <= dt_t
                val = None
                for fdt, v in lst:
                    if fdt <= dt_t:
                        val = v
                    else:
                        break
                if val is not None:
                    sue_f[col_i[tk]] = val

            ds = dt_t.strftime("%Y-%m-%d")
            for fname, fac in [("RISK_ADJ_MOMENTUM", mom_f), ("LOW_VOLATILITY", lowv_f), ("SEC_PIT_SUE", sue_f)]:
                ic = _spearman_ic(fac, fwd21)
                if ic is not None:
                    ic_hist[fname].append((ds, ic))

    factors_out = []
    for fname, pts in ic_hist.items():
        if not pts:
            continue
        vals = np.array([v for _, v in pts], dtype=float)
        rec12 = vals[-12:] if len(vals) >= 12 else vals
        mean_all = float(np.mean(vals))
        ir_all = float(mean_all / max(float(np.std(vals, ddof=1)), 1e-6)) if len(vals) > 2 else 0.0
        mean_12m = float(np.mean(rec12))
        pos_pct = float(100.0 * np.mean(vals > 0))
        if mean_12m >= 0.01:
            status = "HEALTHY"
        elif mean_12m >= -0.015:
            status = "NEUTRAL_CHOP"
        else:
            status = "WATCH_DECAY"
        factors_out.append({
            "factor": fname,
            "months_evaluated": int(len(vals)),
            "mean_ic_full": round(mean_all, 4),
            "ic_ir_full": round(ir_all, 3),
            "mean_ic_12m": round(mean_12m, 4),
            "positive_ic_months_pct": round(pos_pct, 1),
            "status": status,
            "latest_month": pts[-1][0],
        })

    return {
        "available": True,
        "asof_date": str(dates[-1].date()),
        "stocks_scanned": int(len(stk_cols)),
        "factors": factors_out,
    }


def run_quant_guard_audit(repo: Path = ROOT, write_json: bool = True) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    scanned_files: List[str] = []
    for rel in CORE_STRATEGY_FILES:
        p = repo / rel
        if p.exists():
            scanned_files.append(rel)
            findings.extend(scan_file_ast_lookahead(p, repo=repo))

    critical_count = sum(1 for f in findings if f.get("severity") == "CRITICAL")
    ic_report = compute_factor_ic_decay(repo=repo)
    passed = critical_count == 0
    payload = {
        "schema": "quant_guard_audit.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "passed": passed,
        "ast_scanned_files": len(scanned_files),
        "ast_files": scanned_files,
        "critical_findings": critical_count,
        "findings": findings,
        "factor_ic_decay": ic_report,
    }
    if write_json:
        out_p = repo / "dashboard" / "data" / "quant_guard_audit.json"
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    res = run_quant_guard_audit(write_json=True)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res["passed"] else 1)
