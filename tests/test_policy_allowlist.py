# ResponsibilityBoundaryAgent/tests/test_policy_allowlist.py
"""
Allowlist / Policy テスト — 未踏提出向け。

検証項目:
  - allowlist 未登録ターゲットが拒否される
  - 登録済みターゲットが許可される
  - 所有未証明ターゲットの状態が正しい
  - AuditRunner が allowlist 未登録で拒否する
"""

from __future__ import annotations

import pytest
from pathlib import Path

from rba.core.policy.allowlist import Allowlist, TargetEntry
from rba.core.runner.audit_runner import AuditRunner, AuditRunConfig
from rba.adapters.browser.driver_protocol import DummyDriver


class TestAllowlist:
    def test_empty_allowlist_rejects(self, empty_allowlist: Allowlist) -> None:
        assert not empty_allowlist.is_allowed("unknown.com/")

    def test_registered_target_is_allowed(self, populated_allowlist: Allowlist) -> None:
        assert populated_allowlist.is_allowed("example.com/")

    def test_verified_flag(self, populated_allowlist: Allowlist) -> None:
        assert populated_allowlist.is_verified("example.com/")
        assert not populated_allowlist.is_verified("unverified.com/")

    def test_mark_verified(self, populated_allowlist: Allowlist) -> None:
        populated_allowlist.mark_verified("unverified.com/")
        assert populated_allowlist.is_verified("unverified.com/")

    def test_remove(self, populated_allowlist: Allowlist) -> None:
        assert populated_allowlist.remove("example.com/")
        assert not populated_allowlist.is_allowed("example.com/")

    def test_persistence(self, tmp_path: Path) -> None:
        """allowlist が JSON に永続化され、reload で復元される。"""
        path = tmp_path / "al.json"
        al1 = Allowlist(path=path)
        al1.register(TargetEntry(
            target_id="test.com/",
            base_url="https://test.com",
            name="Test",
            ownership_token="t123",
        ))

        # 別インスタンスで再ロード
        al2 = Allowlist(path=path)
        assert al2.is_allowed("test.com/")


class TestAuditRunnerPolicyGate:
    def test_unregistered_target_is_rejected(
        self, dummy_driver: DummyDriver, empty_allowlist: Allowlist, tmp_path: Path,
    ) -> None:
        runner = AuditRunner(driver=dummy_driver, allowlist=empty_allowlist)
        cfg = AuditRunConfig(
            target_url="https://evil.com",
            target_id="evil.com/",
            output_dir=str(tmp_path / "runs"),
        )
        result = runner.run(cfg)

        assert not result.ok
        assert result.error is not None
        assert result.error.code == "TARGET_NOT_ALLOWED"

    def test_registered_target_is_accepted(
        self, dummy_driver: DummyDriver, populated_allowlist: Allowlist, tmp_path: Path,
    ) -> None:
        runner = AuditRunner(driver=dummy_driver, allowlist=populated_allowlist)
        cfg = AuditRunConfig(
            target_url="https://example.com",
            target_id="example.com/",
            output_dir=str(tmp_path / "runs"),
        )
        result = runner.run(cfg)

        assert result.ok

    def test_target_id_empty_is_derived_and_rejected_when_unregistered(
        self, dummy_driver: DummyDriver, empty_allowlist: Allowlist, tmp_path: Path,
    ) -> None:
        runner = AuditRunner(driver=dummy_driver, allowlist=empty_allowlist)
        cfg = AuditRunConfig(
            target_url="https://evil.com/path",
            target_id="",
            output_dir=str(tmp_path / "runs"),
        )
        result = runner.run(cfg)
        assert not result.ok
        assert result.error is not None
        assert result.error.code == "TARGET_NOT_ALLOWED"

    def test_target_id_mismatch_is_rejected(
        self, dummy_driver: DummyDriver, populated_allowlist: Allowlist, tmp_path: Path,
    ) -> None:
        runner = AuditRunner(driver=dummy_driver, allowlist=populated_allowlist)
        cfg = AuditRunConfig(
            target_url="https://example.com",
            target_id="evil.com/",
            output_dir=str(tmp_path / "runs"),
        )
        result = runner.run(cfg)
        assert not result.ok
        assert result.error is not None
        assert result.error.code == "TARGET_ID_MISMATCH"
