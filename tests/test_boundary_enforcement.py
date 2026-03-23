# ResponsibilityBoundaryAgent/tests/test_boundary_enforcement.py
"""
Boundary Enforcement テスト — 研究の核の検証。

検証項目:
  - read_only 宣言下で GET のみ → compliant
  - read_only 宣言下で POST → violation (error)
  - beacon/ping の POST → warning (compliant のまま)
  - target_scope=owned で外部ドメインへのリクエスト → scope violation
  - interactive モードでは POST を許可
  - 空 network → compliant
  - verdict の serialization
  - AuditRunner 経由で manifest に boundary_verdict が記録される
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from rba.core.policy.boundary_checker import BoundaryChecker, BoundaryVerdict
from rba.core.evidence.manifest import ResponsibilityBoundary
from rba.core.policy.allowlist import Allowlist, TargetEntry
from rba.core.runner.audit_runner import AuditRunner, AuditRunConfig
from rba.adapters.browser.driver_protocol import DummyDriver


# ======================================================================
# 単体テスト: BoundaryChecker
# ======================================================================

class TestBoundaryChecker:

    def setup_method(self):
        self.checker = BoundaryChecker()
        self.read_only = ResponsibilityBoundary(
            execution_mode="read_only",
            target_scope="owned",
        )

    # --- 1. GET のみ → compliant ---
    def test_get_only_is_compliant(self):
        network = [
            {"type": "request", "url": "https://example.com/", "method": "GET", "resource_type": "document"},
            {"type": "request", "url": "https://example.com/style.css", "method": "GET", "resource_type": "stylesheet"},
        ]
        verdict = self.checker.check(self.read_only, network, "https://example.com")
        assert verdict.compliant is True
        assert len(verdict.violations) == 0

    # --- 2. POST → violation (error) ---
    def test_post_violates_read_only(self):
        network = [
            {"type": "request", "url": "https://example.com/api/data", "method": "POST", "resource_type": "xhr"},
        ]
        verdict = self.checker.check(self.read_only, network, "https://example.com")
        assert verdict.compliant is False
        assert len(verdict.violations) >= 1

        error_violations = [v for v in verdict.violations if v.severity == "error"]
        assert len(error_violations) >= 1
        assert error_violations[0].axis == "operation"

    # --- 3. beacon → warning (compliant のまま) ---
    def test_beacon_is_warning_not_error(self):
        network = [
            {"type": "request", "url": "https://example.com/ping", "method": "POST", "resource_type": "beacon"},
        ]
        verdict = self.checker.check(self.read_only, network, "https://example.com")
        assert verdict.compliant is True

        warnings = [v for v in verdict.violations if v.severity == "warning"]
        assert len(warnings) >= 1
        assert warnings[0].axis == "operation"

    # --- 4. 外部ドメイン → scope violation ---
    def test_out_of_scope_request(self):
        network = [
            {"type": "request", "url": "https://example.com/", "method": "GET", "resource_type": "document"},
            {"type": "request", "url": "https://evil-tracker.io/collect", "method": "GET", "resource_type": "xhr"},
        ]
        verdict = self.checker.check(self.read_only, network, "https://example.com")

        scope_violations = [v for v in verdict.violations if v.axis == "scope"]
        assert len(scope_violations) >= 1

    # --- 5. interactive → POST 許可 ---
    def test_interactive_mode_allows_post(self):
        interactive = ResponsibilityBoundary(
            execution_mode="interactive",
            target_scope="owned",
        )
        network = [
            {"type": "request", "url": "https://example.com/api", "method": "POST", "resource_type": "xhr"},
        ]
        verdict = self.checker.check(interactive, network, "https://example.com")

        operation_errors = [
            v for v in verdict.violations
            if v.axis == "operation" and v.severity == "error"
        ]
        assert len(operation_errors) == 0

    # --- 6. 空 network → compliant ---
    def test_empty_network_is_compliant(self):
        verdict = self.checker.check(self.read_only, [], "https://example.com")
        assert verdict.compliant is True
        assert len(verdict.violations) == 0

    # --- 7. verdict serialization ---
    def test_verdict_serialization(self):
        network = [
            {"type": "request", "url": "https://example.com/api", "method": "POST", "resource_type": "xhr"},
        ]
        verdict = self.checker.check(self.read_only, network, "https://example.com")
        d = verdict.to_dict()

        assert isinstance(d, dict)
        assert "compliant" in d
        assert "violations" in d
        assert "violation_count" in d
        assert isinstance(d["violations"], list)
        assert d["violation_count"] == len(d["violations"])


# ======================================================================
# 結合テスト: AuditRunner 経由で manifest に verdict が記録される
# ======================================================================

class TestBoundaryInRunner:

    def test_manifest_contains_boundary_verdict(self, tmp_path: Path):
        al = Allowlist(path=tmp_path / "targets.json")
        al.register(TargetEntry(
            target_id="example.com/",
            base_url="https://example.com",
            name="Example",
            ownership_token="t",
            verified=True,
        ))

        driver = DummyDriver()
        runner = AuditRunner(driver=driver, allowlist=al)
        cfg = AuditRunConfig(
            target_url="https://example.com",
            target_id="example.com/",
            output_dir=str(tmp_path / "runs"),
            responsibility=ResponsibilityBoundary(
                execution_mode="read_only",
                agent_role="observe",
            ),
        )

        result = runner.run(cfg)
        assert result.ok

        bundle_path = Path(result.unwrap())
        with zipfile.ZipFile(bundle_path) as zf:
            manifest = json.loads(zf.read("manifest.json"))

        assert "boundary_verdict" in manifest
        bv = manifest["boundary_verdict"]
        assert isinstance(bv["compliant"], bool)
        assert "violations" in bv
        assert "violation_count" in bv
