# ResponsibilityBoundaryAgent/src/rba/core/runner/audit_runner.py
"""
AuditRunner — 証跡生成を伴う監査実行エンジン。

移植元: MCP の実行エンジン
変更点:
  - 旧来の取得・偽装系の語彙・責務を完全除去
  - 代わりに evidence/policy/ownership を中心に据える
  - DI パターンはそのまま維持（driver, recorder 等を外から注入）

設計原則:
  - 所有証明 + allowlist を通過しないターゲットは実行拒否
  - 成功・失敗に関わらず必ず Evidence Bundle を生成
  - Runner は判断を代替しない（観測と証跡生成のみ）
"""

from __future__ import annotations

import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from rba.core.contracts.outcome import OutcomeDTO
from rba.core.policy.allowlist import Allowlist
from rba.core.evidence.recorder import EvidenceRecorder
from rba.core.evidence.manifest import (
    ManifestBuilder,
    ManifestData,
    ResponsibilityBoundary,
)
from rba.core.evidence.bundle import BundleBuilder
from rba.core.evidence.environment_snapshot import (
    capture_local_environment,
)
from rba.core.policy.boundary_checker import BoundaryChecker
from rba.core.targets.url_normalize import normalize_url, extract_target_key

logger = logging.getLogger(__name__)


@dataclass
class AuditRunConfig:
    """監査実行の設定。"""
    target_url: str
    target_id: str = ""
    output_dir: str = "runs"
    page_load_timeout: float = 15.0
    responsibility: ResponsibilityBoundary | None = None
    agent_outputs: list[str] | None = None


class AuditRunner:
    """
    監査実行のオーケストレータ。

    全てのコンポーネントは DI で受け取る。
    """

    def __init__(
        self,
        *,
        driver: Any,
        allowlist: Allowlist,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.driver = driver
        self.allowlist = allowlist
        self.logger = logger or logging.getLogger(self.__class__.__name__)

    def run(self, cfg: AuditRunConfig) -> OutcomeDTO[str]:
        """
        監査を実行し、Evidence Bundle のパスを返す。

        1. allowlist チェック（未登録 → 即拒否）
        2. ページ遷移
        3. 証跡収集
        4. Bundle 生成（成否に関わらず）
        """
        manifest = ManifestBuilder()

        # --- Derive target_id (Runner is source of truth) ---
        normalized = normalize_url(cfg.target_url)
        derived_id = extract_target_key(normalized)
        if not derived_id or derived_id == "/":
            manifest.start(target_url=cfg.target_url, target_id="")
            manifest.add_step("target_id_derive", "rejected", "unable to derive target_id")
            data = manifest.finish(outcome="rejected", error_message="Target id required")
            bundle_path = self._build_empty_bundle(data, cfg)
            return OutcomeDTO.fail(
                code="TARGET_ID_REQUIRED",
                message="Target id required",
                details={"bundle_path": str(bundle_path)},
            )

        # request が target_id を渡してきた場合は一致検証のみ行う（不一致は拒否）
        if cfg.target_id and cfg.target_id != derived_id:
            manifest.start(target_url=cfg.target_url, target_id=derived_id)
            manifest.add_step("target_id_check", "rejected", f"mismatch: provided={cfg.target_id}")
            data = manifest.finish(outcome="rejected", error_message="Target id mismatch")
            bundle_path = self._build_empty_bundle(data, cfg)
            return OutcomeDTO.fail(
                code="TARGET_ID_MISMATCH",
                message="Target id mismatch",
                details={"bundle_path": str(bundle_path)},
            )

        # manifest は derived_id を記録する（Runner が正）
        manifest.start(target_url=cfg.target_url, target_id=derived_id)

        if cfg.responsibility:
            manifest.set_responsibility(cfg.responsibility)

        # --- Policy gate ---
        if not self.allowlist.is_allowed(derived_id):
            manifest.add_step("policy_check", "rejected", "target not in allowlist")
            data = manifest.finish(outcome="rejected", error_message="Target not in allowlist")
            bundle_path = self._build_empty_bundle(data, cfg)
            return OutcomeDTO.fail(
                code="TARGET_NOT_ALLOWED",
                message=f"Target '{derived_id}' is not in allowlist",
                details={"bundle_path": str(bundle_path)},
            )

        manifest.add_step("policy_check", "ok")

        # --- Environment snapshot ---
        env = capture_local_environment()
        manifest.set_environment(env.to_dict())
        manifest.add_step("environment_capture", "ok")

        # --- Work directory ---
        run_dir = Path(cfg.output_dir) / manifest.build_data().run_id
        run_dir.mkdir(parents=True, exist_ok=True)

        recorder = EvidenceRecorder(work_dir=run_dir)
        bundle_builder = BundleBuilder(work_dir=run_dir)

        # --- Navigate ---
        try:
            self.driver.goto(cfg.target_url)
            manifest.add_step("navigate", "ok", cfg.target_url)
        except Exception as e:
            self.logger.error("Navigation failed: %s", e)
            manifest.add_step("navigate", "error", str(e))
            data = manifest.finish(outcome="error", error_message=str(e))
            evidence = recorder.collect_all(self.driver)
            return self._seal_bundle(bundle_builder, evidence, data)

        # --- Wait for load ---
        try:
            self.driver.wait_for_selector("body", timeout=cfg.page_load_timeout)
            manifest.add_step("wait_load", "ok")
        except Exception as e:
            self.logger.warning("Wait timeout: %s", e)
            manifest.add_step("wait_load", "timeout", str(e))

        # --- Collect evidence ---
        manifest.add_step("evidence_collect", "start")
        evidence = recorder.collect_all(self.driver)

        if evidence.errors:
            manifest.add_step("evidence_collect", "partial", "; ".join(evidence.errors))
        else:
            manifest.add_step("evidence_collect", "ok")

        # --- Boundary Enforcement ---
        boundary = cfg.responsibility or ResponsibilityBoundary()
        checker = BoundaryChecker()
        network = []
        try:
            network = self.driver.get_network_summary()
        except Exception:
            pass

        verdict = checker.check(
            boundary=boundary,
            network_summary=network,
            target_url=cfg.target_url,
            agent_outputs=cfg.agent_outputs,
        )

        if verdict.compliant:
            manifest.add_step("boundary_check", "ok", verdict.summary)
        else:
            manifest.add_step("boundary_check", "violation", verdict.summary)

        # --- Seal bundle ---
        if verdict.compliant:
            data = manifest.finish(outcome="success")
        else:
            data = manifest.finish(
                outcome="boundary_violation",
                error_message=verdict.summary,
            )
        data.boundary_verdict = verdict.to_dict()
        return self._seal_bundle(bundle_builder, evidence, data)

    # --- Internal helpers ---

    def _seal_bundle(
        self,
        builder: BundleBuilder,
        evidence: Any,
        manifest_data: ManifestData,
    ) -> OutcomeDTO[str]:
        """証跡ファイルを bundle に詰めて返す。"""
        # Add evidence files
        for sp in getattr(evidence, "screenshot_paths", []):
            builder.add_file(Path(sp))
            manifest_data.evidence_files.append(Path(sp).name)

        for attr in ("dom_path", "network_path", "console_path"):
            p = getattr(evidence, attr, "")
            if p:
                builder.add_file(Path(p))
                manifest_data.evidence_files.append(Path(p).name)

        try:
            bundle_path = builder.seal(manifest_data)
            return OutcomeDTO.success(str(bundle_path))
        except Exception as e:
            return OutcomeDTO.fail(
                code="BUNDLE_SEAL_FAILED",
                message=str(e),
            )

    def _build_empty_bundle(
        self,
        manifest_data: ManifestData,
        cfg: AuditRunConfig,
    ) -> Path:
        """Policy 拒否時など、証跡なしでも bundle を生成する。"""
        run_dir = Path(cfg.output_dir) / manifest_data.run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        builder = BundleBuilder(work_dir=run_dir)

        # --- Minimal DoD evidence (rejected runs also produce a valid bundle) ---
        # screenshot_001.png (1x1 PNG)
        screenshot_path = run_dir / "screenshot_001.png"
        if not screenshot_path.exists():
            import base64
            screenshot_path.write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVQI12NgAAIABQABNl7BcQAAAABJRU5ErkJggg=="))

        dom_path = run_dir / "dom_final.html"
        if not dom_path.exists():
            dom_path.write_text("<html><body><!-- rejected --></body></html>", encoding="utf-8")

        network_path = run_dir / "network_summary.json"
        if not network_path.exists():
            network_path.write_text("[]", encoding="utf-8")

        # Add placeholder files to bundle + manifest evidence list
        for p in (screenshot_path, dom_path, network_path):
            builder.add_file(p)
            if p.name not in manifest_data.evidence_files:
                manifest_data.evidence_files.append(p.name)

        return builder.seal(manifest_data)
