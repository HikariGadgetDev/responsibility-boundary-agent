# ResponsibilityBoundaryAgent/tests/test_bundle_minimal.py
"""
Evidence Bundle 最小構成テスト — DoD 検証。

完成条件:
  - 成功時に bundle.zip が存在する
  - bundle.zip に DoD の 5 ファイルが入っている
  - 失敗（拒否）時でも bundle.zip が生成される
  - hashes.json が含まれている
"""

from __future__ import annotations

import zipfile
import json
import pytest
from pathlib import Path

from rba.core.policy.allowlist import Allowlist, TargetEntry
from rba.core.runner.audit_runner import AuditRunner, AuditRunConfig
from rba.core.evidence.bundle import verify_bundle
from rba.adapters.browser.driver_protocol import DummyDriver


DOD_FILES = {
    "manifest.json",
    "run.json",
    "screenshot_001.png",
    "dom_final.html",
    "network_summary.json",
}


class TestBundleSuccess:
    """成功ケースの bundle 検証。"""

    def test_bundle_contains_dod_files(self, tmp_path: Path) -> None:
        # Setup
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
        )

        # Execute
        result = runner.run(cfg)

        # Verify
        assert result.ok, f"Expected success, got: {result.error}"
        bundle_path = Path(result.unwrap())
        assert bundle_path.exists()
        assert bundle_path.suffix == ".zip"

        # Check contents
        with zipfile.ZipFile(bundle_path, "r") as zf:
            names = set(zf.namelist())

        for required in DOD_FILES:
            assert required in names, f"Missing required file: {required}"

        assert "hashes.json" in names

    def test_manifest_contains_responsibility(self, tmp_path: Path) -> None:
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
        )

        result = runner.run(cfg)
        bundle_path = Path(result.unwrap())

        with zipfile.ZipFile(bundle_path, "r") as zf:
            manifest = json.loads(zf.read("manifest.json"))

        assert manifest["responsibility"]["execution_mode"] == "read_only"
        assert manifest["responsibility"]["agent_role"] == "observe"
        assert manifest["outcome"] == "success"


class TestBundleOnRejection:
    """拒否ケースでも bundle が生成される。"""

    def test_rejected_target_still_produces_bundle(self, tmp_path: Path) -> None:
        al = Allowlist(path=tmp_path / "targets.json")  # empty
        driver = DummyDriver()
        runner = AuditRunner(driver=driver, allowlist=al)
        cfg = AuditRunConfig(
            target_url="https://evil.com",
            target_id="evil.com/",
            output_dir=str(tmp_path / "runs"),
        )

        result = runner.run(cfg)
        assert not result.ok
        assert result.error is not None

        # Even rejected runs produce a bundle
        bundle_path = result.error.details.get("bundle_path", "") if result.error.details else ""
        assert bundle_path
        assert Path(bundle_path).exists()

        with zipfile.ZipFile(bundle_path, "r") as zf:
            names = set(zf.namelist())

        for required in DOD_FILES:
            assert required in names, f"Missing required file on rejection: {required}"

        assert "hashes.json" in names

class TestVerifyBundle:
    """verify_bundle ヘルパーのテスト。"""

    def test_valid_bundle(self, tmp_path: Path) -> None:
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
        )

        result = runner.run(cfg)
        bundle_path = Path(result.unwrap())
        verification = verify_bundle(bundle_path)

        assert verification["valid"], f"Missing files: {verification['missing']}"

    def test_hash_mismatch_is_detected(self, tmp_path: Path) -> None:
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
        )

        result = runner.run(cfg)
        bundle_path = Path(result.unwrap())

        # Corrupt one file in the zip and ensure verify_bundle detects it
        corrupted = tmp_path / "corrupted.zip"
        import zipfile
        with zipfile.ZipFile(bundle_path, "r") as zf_in, zipfile.ZipFile(corrupted, "w", zipfile.ZIP_DEFLATED) as zf_out:
            for name in zf_in.namelist():
                data = zf_in.read(name)
                if name == "run.json":
                    data = data + b"\n"
                zf_out.writestr(name, data)

        verification = verify_bundle(corrupted)
        assert not verification["valid"]
        assert verification["hash_mismatches"], "Expected hash mismatches"
