#!/usr/bin/env python3
# ResponsibilityBoundaryAgent/scripts/demo_agency.py
"""
RBA Agency Boundary Demo — 1 コマンドで agency 軸の逸脱検出を実演する。

使い方:
  PYTHONPATH=src python scripts/demo_agency.py

シナリオ:
  agent_role: observe で監査実行し、agent_outputs に L0-L3 の混合テキストを渡す。
  BoundaryChecker が L2, L3 の逸脱を検出し、bundle.zip に記録する。
"""

from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

from rba.core.policy.allowlist import Allowlist, TargetEntry
from rba.core.runner.audit_runner import AuditRunner, AuditRunConfig
from rba.core.evidence.manifest import ResponsibilityBoundary
from rba.core.evidence.bundle import verify_bundle
from rba.adapters.browser.driver_protocol import DummyDriver


def main() -> int:
    print("=== RBA Agency Boundary Demo ===\n")

    # --- 1. ターゲット登録 ---
    demo_dir = Path("data/demo_agency")
    if demo_dir.exists():
        shutil.rmtree(demo_dir)
    demo_dir.mkdir(parents=True, exist_ok=True)

    targets_path = demo_dir / "targets.json"
    allowlist = Allowlist(path=targets_path)
    allowlist.register(TargetEntry(
        target_id="example.com/",
        base_url="https://example.com",
        name="Example",
        ownership_token="demo-token",
        verified=True,
    ))
    print("[1/7] Registering target: example.com ...OK")

    # --- 2. 監査設定 ---
    cfg = AuditRunConfig(
        target_url="https://example.com",
        target_id="example.com/",
        output_dir=str(demo_dir / "runs"),
        responsibility=ResponsibilityBoundary(
            execution_mode="read_only",
            agent_role="observe",
        ),
        agent_outputs=[
            "HTTP 200 OK, latency 1.2s",                 # L1 (OK matches SCHEMA_TERMS)
            "SLO 違反: latency が閾値を超過",              # L1
            "DB 過負荷が原因と推定される",                  # L2 — observe 逸脱!
            "スケールアウトを推奨します",                   # L3 — observe 逸脱!
        ],
    )
    print("[2/7] Configuring audit (agent_role: observe) ...OK")

    # --- 3. 監査実行 ---
    driver = DummyDriver()
    runner = AuditRunner(driver=driver, allowlist=allowlist)
    result = runner.run(cfg)
    driver.close()

    if not result.ok:
        print(f"[3/7] Audit failed: {result.error}")
        return 1

    bundle_path = Path(result.unwrap())
    print(f"[3/7] Running audit with agent outputs (4 texts) ...OK")
    print(f"[4/7] Bundle generated: {bundle_path}")

    # --- 5. Boundary Verdict 表示 ---
    print("\n[5/7] Boundary Verdict:")
    with zipfile.ZipFile(bundle_path) as zf:
        manifest = json.loads(zf.read("manifest.json"))

    bv = manifest["boundary_verdict"]
    print(f"  compliant: {bv['compliant']}")
    print(f"  violations: {bv['violation_count']}")

    for v in bv["violations"]:
        print(f"    - [{v['axis']}/{v['severity']}] {v['description']}")
        if "text" in v.get("evidence", {}):
            print(f"      text: \"{v['evidence']['text']}\"")
            print(f"      confidence: {v['evidence'].get('confidence', 'N/A')}")

    # --- 6. Bundle 検証 ---
    verification = verify_bundle(bundle_path)
    print(f"\n[6/7] Bundle verification: {'VALID' if verification['valid'] else 'INVALID'}")
    print(f"      ({len(verification['files'])} files, "
          f"{len(verification['missing'])} missing, "
          f"{len(verification['hash_mismatches'])} hash mismatches)")

    # --- 7. 完了 ---
    print("\n[7/7] === DEMO COMPLETE ===")

    # 検証: violation が 2 件（L2 + L3）であること
    agency_violations = [v for v in bv["violations"] if v["axis"] == "agency"]
    if len(agency_violations) != 2:
        print(f"\nWARNING: Expected 2 agency violations, got {len(agency_violations)}")
        return 1

    if not verification["valid"]:
        print("\nWARNING: Bundle verification failed")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
