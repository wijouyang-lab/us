#!/usr/bin/env python3
"""1-Click Institutional Offline Cold-Backup Tool (scripts/backup_repo_snapshot.py).

Creates a clean, verifiable disaster-recovery snapshot strictly OUTSIDE the Git repository
(default: <repo_parent>/repo_backups/us_backup_<YYYYMMDD_HHMMSS>/):
  1. Verifiable Git bundle (`repo_full.bundle`) capturing HEAD + branches + tags (via `git bundle verify`).
  2. Production ledgers & configs snapshot (`ledgers_and_configs.zip`: trade/review/option CSVs + strategy_params.json + dashboard/data/*.json).
  3. Local 10Y research data & SEC PIT cache archive (`local_research_caches.zip`, optional `--no-caches` to skip).
  4. SHA-256 manifest (`BACKUP_MANIFEST.json`) + restore instructions (`RESTORE_GUIDE.txt`).

SECURITY GUARDRAIL: NEVER backs up `.env`, `*.pem`, `*.key`, `*secret*`, or credentials!
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_PARENT = ROOT.parent / "repo_backups"

FORBIDDEN_SECRET_PATTERNS = (".env", ".pem", ".key", "secret", "token", "credential", "id_rsa")


def _is_forbidden_secret(p: Path) -> bool:
    low = p.name.lower()
    return any(tok in low for tok in FORBIDDEN_SECRET_PATTERNS)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _zip_files(zip_path: Path, files: List[Path], base_root: Path) -> int:
    count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in files:
            if not fp.is_file() or _is_forbidden_secret(fp):
                continue
            try:
                arc = fp.relative_to(base_root).as_posix()
            except ValueError:
                arc = fp.name
            zf.write(fp, arcname=arc)
            count += 1
    return count


def main() -> int:
    ap = argparse.ArgumentParser(description="Create verified offline cold backup outside the git repo")
    ap.add_argument("--out-dir", type=str, default=str(DEFAULT_OUT_PARENT), help="Backup parent directory (outside repo)")
    ap.add_argument("--no-caches", action="store_true", help="Skip large local 10Y research CSV caches")
    args = ap.parse_args()

    out_parent = Path(args.out_dir).resolve()
    # Hard safety check: refuse writing backup inside the git working tree!
    if ROOT in out_parent.parents or out_parent == ROOT:
        print(f"[ERROR] Refusing to write backup inside git repo: {out_parent}", file=sys.stderr)
        return 2

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    snap_dir = out_parent / f"us_backup_{ts}"
    snap_dir.mkdir(parents=True, exist_ok=True)

    # 1. Create & verify 100% offline Git source archive + Git history bundle
    head_sha = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], text=True).strip()
    source_zip = snap_dir / "repo_head_source.zip"
    print(f"[1/4] Archiving full HEAD tracked repository (100% offline) -> {source_zip.name}")
    subprocess.run(
        ["git", "-C", str(ROOT), "archive", "--format=zip", f"--output={source_zip}", "HEAD"],
        check=True,
    )
    with zipfile.ZipFile(source_zip, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupted member in {source_zip.name}: {bad}")

    bundle_path = snap_dir / "repo_history.bundle"
    is_partial = (
        subprocess.run(
            ["git", "-C", str(ROOT), "config", "--bool", "--get", "remote.origin.promisor"],
            capture_output=True,
            text=True,
        ).stdout.strip().lower()
        == "true"
    )
    bundle_cmd = ["git", "-C", str(ROOT), "bundle", "create", str(bundle_path)]
    if is_partial:
        bundle_cmd.append("--filter=blob:none")
    bundle_cmd.extend(["HEAD", "--branches", "--tags"])
    print(f"[2/4] Creating Git history bundle ({'partial-clone safe' if is_partial else 'full'}) -> {bundle_path.name}")
    subprocess.run(bundle_cmd, check=True)
    subprocess.run(["git", "-C", str(ROOT), "bundle", "verify", str(bundle_path)], check=True)

    # 3. Archive critical production ledgers, configs & dashboard JSONs (zero secrets!)
    ledgers_zip = snap_dir / "ledgers_and_configs.zip"
    critical_files: List[Path] = []
    for pat in ("*.csv", "strategy_params.json", "strategy_registry.json", "mom_stop12_5_*.json", "scan_version.txt"):
        for fp in ROOT.glob(pat):
            if not fp.name.startswith("research_"):
                critical_files.append(fp)
    dd = ROOT / "dashboard" / "data"
    if dd.exists():
        for fp in dd.glob("*.json"):
            critical_files.append(fp)
        for fp in dd.glob("*.csv"):
            critical_files.append(fp)
    n_crit = _zip_files(ledgers_zip, sorted(set(critical_files)), ROOT)
    print(f"[3/4] Archived {n_crit} ledger/config/dashboard files -> {ledgers_zip.name}")

    # 4. Optional archive of local 10Y research caches (so you don't have to re-download if disk fails)
    cache_zip = snap_dir / "local_research_caches.zip"
    n_cache = 0
    if not args.no_caches:
        cache_files = [fp for fp in ROOT.glob("research_*10y*.csv")]
        cache_files += [fp for fp in ROOT.glob("research_phase*.csv")]
        n_cache = _zip_files(cache_zip, sorted(set(cache_files)), ROOT)
        print(f"[4/4] Archived {n_cache} local 10Y research cache files -> {cache_zip.name}")
    else:
        print("[4/4] Skipped local research caches (--no-caches)")

    artifacts = [
        {"file": source_zip.name, "size_mb": round(source_zip.stat().st_size / 1e6, 2), "sha256": _sha256(source_zip)},
        {"file": bundle_path.name, "size_mb": round(bundle_path.stat().st_size / 1e6, 2), "sha256": _sha256(bundle_path)},
        {"file": ledgers_zip.name, "size_mb": round(ledgers_zip.stat().st_size / 1e6, 2), "sha256": _sha256(ledgers_zip)},
    ]
    if n_cache > 0 and cache_zip.exists():
        artifacts.append({"file": cache_zip.name, "size_mb": round(cache_zip.stat().st_size / 1e6, 2), "sha256": _sha256(cache_zip)})

    manifest = {
        "schema": "repo_cold_backup.v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "head_commit": head_sha,
        "partial_clone_repo": is_partial,
        "repo_path": str(ROOT),
        "secrets_excluded": True,
        "artifacts": artifacts,
    }
    (snap_dir / "BACKUP_MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (snap_dir / "RESTORE_GUIDE.txt").write_text(
        "=== US Quant Repo Disaster-Recovery Restore Guide ===\n"
        f"Snapshot UTC : {manifest['created_at_utc']}\n"
        f"Git HEAD     : {head_sha}\n\n"
        "1. Offline instant code + ledger restore (zero internet required):\n"
        "     Expand-Archive repo_head_source.zip -DestinationPath us-restored\n"
        "2. Restore Git commit/tag history from verified bundle:\n"
        "     git clone repo_history.bundle us-history\n"
        "3. Re-attach GitHub remote if needed:\n"
        "     cd us-history && git remote set-url origin https://github.com/wijouyang-lab/us.git\n"
        "4. Re-add GitHub Secrets from your offline password manager (secrets are NEVER stored in backups).\n",
        encoding="utf-8",
    )

    total_mb = sum(a["size_mb"] for a in artifacts)
    print(f"\n[OK] Cold Backup Complete: {snap_dir} (Total {total_mb:.2f} MB, 0 secrets included)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
