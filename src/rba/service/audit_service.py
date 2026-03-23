# ResponsibilityBoundaryAgent/service/audit_service.py
"""
Audit Service — 外部（API / CLI）から監査を実行するための Facade。

移植元: MCP app_service.py
変更点:
  - 旧エンジン・偽装系の参照を完全除去
  - AuditRunner + Allowlist + OwnershipVerifier に差し替え
  - セッション管理は v1 では省略（ステートレス）
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional

from rba.core.contracts.outcome import OutcomeDTO
from rba.core.policy.allowlist import Allowlist, TargetEntry
from rba.core.policy.ownership import OwnershipVerifier
from rba.core.runner.audit_runner import AuditRunner, AuditRunConfig
from rba.core.evidence.manifest import ResponsibilityBoundary

logger = logging.getLogger(__name__)


class AuditService:
    """
    Application Service: 監査実行のユースケースを束ねる。

    責務:
    - ターゲット登録・所有証明
    - 監査実行（AuditRunner に委譲）
    - 結果の Outcome 返却
    """

    def __init__(
        self,
        *,
        allowlist: Allowlist,
        ownership_verifier: Optional[OwnershipVerifier] = None,
        output_dir: str = "runs",
    ) -> None:
        self._allowlist = allowlist
        self._verifier = ownership_verifier or OwnershipVerifier()
        self._output_dir = output_dir

    # --- Target Management ---

    def register_target(
        self,
        base_url: str,
        name: str,
        ownership_token: str,
        target_id: Optional[str] = None,
    ) -> OutcomeDTO[TargetEntry]:
        """ターゲットを allowlist に登録する。"""
        from rba.core.targets.url_normalize import normalize_url, extract_target_key

        normalized = normalize_url(base_url)
        derived = extract_target_key(normalized)
        if target_id and target_id != derived:
            return OutcomeDTO.fail(
                code="TARGET_ID_MISMATCH",
                message=f"Target id mismatch: provided='{target_id}', derived='{derived}'",
            )
        tid = target_id or derived
        entry = TargetEntry(
            target_id=tid,
            base_url=base_url,
            name=name,
            ownership_token=ownership_token,
        )
        self._allowlist.register(entry)
        return OutcomeDTO.success(entry)

    def verify_target(self, target_id: str) -> OutcomeDTO[bool]:
        """ターゲットの所有証明を検証する。"""
        entry = self._allowlist.get(target_id)
        if entry is None:
            return OutcomeDTO.fail(
                code="TARGET_NOT_FOUND",
                message=f"Target '{target_id}' not in allowlist",
            )

        result = self._verifier.verify(
            base_url=entry.base_url,
            expected_token=entry.ownership_token,
        )

        if result.verified:
            self._allowlist.mark_verified(target_id)
            return OutcomeDTO.success(True)

        return OutcomeDTO.fail(
            code="OWNERSHIP_NOT_VERIFIED",
            message=result.detail,
        )

    def list_targets(self) -> list[TargetEntry]:
        return self._allowlist.all_entries()

    # --- Audit Execution ---

    def execute_audit(
        self,
        *,
        driver: Any,
        target_url: str,
        target_id: str = "",
    ) -> OutcomeDTO[str]:
        """
        監査を実行し、Evidence Bundle のパスを返す。

        driver は呼び出し側が生成・管理する（DI）。
        """
        from rba.core.targets.url_normalize import normalize_url, extract_target_key

        normalized = normalize_url(target_url)
        derived = extract_target_key(normalized)
        tid = derived if not target_id else target_id

        runner = AuditRunner(
            driver=driver,
            allowlist=self._allowlist,
        )
        cfg = AuditRunConfig(
            target_url=target_url,
            target_id=tid,
            output_dir=self._output_dir,
            responsibility=ResponsibilityBoundary(
                execution_mode="read_only",
                agent_role="observe",
            ),
        )
        return runner.run(cfg)
