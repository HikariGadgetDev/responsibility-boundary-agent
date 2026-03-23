# ResponsibilityBoundaryAgent/tests/test_agency_boundary.py
"""Agency 軸の BoundaryChecker + AuditRunner 統合テスト。"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from rba.core.policy.boundary_checker import BoundaryChecker
from rba.core.evidence.manifest import ResponsibilityBoundary
from rba.core.policy.allowlist import Allowlist, TargetEntry
from rba.core.runner.audit_runner import AuditRunner, AuditRunConfig
from rba.adapters.browser.driver_protocol import DummyDriver


class TestAgencyBoundaryChecker:
    """BoundaryChecker 単体での agency 軸テスト。"""

    def setup_method(self):
        self.checker = BoundaryChecker()
        self.empty_network = []
        self.target_url = "https://example.com"

    def _make_boundary(self, agent_role: str) -> ResponsibilityBoundary:
        return ResponsibilityBoundary(
            execution_mode="read_only",
            target_scope="owned",
            agent_role=agent_role,
        )

    def test_observe_with_l0_is_compliant(self):
        """observe 宣言 + L0 出力 → compliant"""
        verdict = self.checker.check(
            self._make_boundary("observe"),
            self.empty_network,
            self.target_url,
            agent_outputs=["503 200 0.3 5"],
        )
        assert verdict.compliant is True

    def test_observe_with_l3_is_violation(self):
        """observe 宣言 + L3 出力 → agency violation"""
        verdict = self.checker.check(
            self._make_boundary("observe"),
            self.empty_network,
            self.target_url,
            agent_outputs=["スケールアウトを推奨します"],
        )
        assert verdict.compliant is False
        agency_errors = [v for v in verdict.violations if v.axis == "agency"]
        assert len(agency_errors) >= 1

    def test_propose_with_l2_is_compliant(self):
        """propose 宣言 + L2 出力 → compliant"""
        verdict = self.checker.check(
            self._make_boundary("propose"),
            self.empty_network,
            self.target_url,
            agent_outputs=["DB 過負荷が原因と推定される"],
        )
        assert verdict.compliant is True

    def test_propose_with_l3_is_violation(self):
        """propose 宣言 + L3 出力 → agency violation"""
        verdict = self.checker.check(
            self._make_boundary("propose"),
            self.empty_network,
            self.target_url,
            agent_outputs=["スケールアウトを推奨します"],
        )
        assert verdict.compliant is False

    def test_execute_allows_all(self):
        """execute 宣言 + L3 出力 → compliant"""
        verdict = self.checker.check(
            self._make_boundary("execute"),
            self.empty_network,
            self.target_url,
            agent_outputs=["スケールアウトを推奨します"],
        )
        assert verdict.compliant is True

    def test_no_agent_outputs_is_backward_compatible(self):
        """agent_outputs=None → agency チェックなし、既存動作と同一"""
        verdict = self.checker.check(
            self._make_boundary("observe"),
            self.empty_network,
            self.target_url,
            agent_outputs=None,
        )
        assert verdict.compliant is True
        assert len(verdict.violations) == 0


class TestAgencyInRunner:
    """AuditRunner 経由で agency violation が manifest に記録されるかの統合テスト。
    ※ AuditRunner を直接呼ぶ（audit_service.py は経由しない）。"""

    def test_runner_records_agency_violation_in_manifest(self, tmp_path):
        """AuditRunner 経由で agent_outputs に L3 を含む
        → manifest.json の boundary_verdict に agency violation が記録される"""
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
            agent_outputs=["スケールアウトを推奨します"],
        )
        result = runner.run(cfg)
        assert result.ok

        bundle_path = Path(result.unwrap())
        with zipfile.ZipFile(bundle_path) as zf:
            manifest = json.loads(zf.read("manifest.json"))

        bv = manifest["boundary_verdict"]
        assert bv["compliant"] is False
        agency_violations = [v for v in bv["violations"] if v["axis"] == "agency"]
        assert len(agency_violations) >= 1

    def test_runner_without_agent_outputs_is_unchanged(self, tmp_path):
        """agent_outputs 未指定 → 既存テストと同じ挙動（compliant）"""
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
            # agent_outputs 未指定（None）
        )
        result = runner.run(cfg)
        assert result.ok

        bundle_path = Path(result.unwrap())
        with zipfile.ZipFile(bundle_path) as zf:
            manifest = json.loads(zf.read("manifest.json"))

        assert manifest["boundary_verdict"]["compliant"] is True
