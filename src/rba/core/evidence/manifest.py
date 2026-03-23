# ResponsibilityBoundaryAgent/src/rba/core/evidence/manifest.py
"""
Manifest — 実行のメタデータと責任境界を記録する。

manifest.json に含む情報:
- run_id / started_at / ended_at
- target_url / target_id
- responsibility_boundary（read-only / no destructive 等）
- environment_snapshot
- evidence_files（生成したファイル一覧）
- outcome（成功/失敗/エラー）
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4


@dataclass
class ResponsibilityBoundary:
    """責任境界の明示的宣言。"""
    execution_mode: str = "read_only"      # read_only | interactive | destructive
    initiated_by: str = "automated"        # automated | manual | approved
    target_scope: str = "owned"            # owned | delegated
    agent_role: str = "observe"            # observe | edit | propose | execute


@dataclass
class ManifestData:
    """manifest.json のデータモデル。"""
    run_id: str = field(default_factory=lambda: str(uuid4()))
    started_at: str = ""
    ended_at: str = ""
    target_url: str = ""
    target_id: str = ""
    responsibility: ResponsibilityBoundary = field(default_factory=ResponsibilityBoundary)
    environment: Dict[str, Any] = field(default_factory=dict)
    evidence_files: List[str] = field(default_factory=list)
    outcome: str = ""         # success | failure | error
    error_message: str = ""
    steps: List[Dict[str, Any]] = field(default_factory=list)
    boundary_verdict: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d


class ManifestBuilder:
    """Manifest を段階的に組み立てるビルダー。"""

    def __init__(self) -> None:
        self._data = ManifestData()

    def start(
        self,
        target_url: str,
        target_id: str = "",
        run_id: Optional[str] = None,
    ) -> ManifestBuilder:
        self._data.target_url = target_url
        self._data.target_id = target_id
        if run_id:
            self._data.run_id = run_id
        self._data.started_at = datetime.now(timezone.utc).isoformat()
        return self

    def set_environment(self, env_dict: Dict[str, Any]) -> ManifestBuilder:
        self._data.environment = env_dict
        return self

    def set_responsibility(self, boundary: ResponsibilityBoundary) -> ManifestBuilder:
        self._data.responsibility = boundary
        return self

    def add_step(
        self,
        name: str,
        status: str = "ok",
        detail: str = "",
    ) -> ManifestBuilder:
        self._data.steps.append({
            "name": name,
            "status": status,
            "detail": detail,
            "at": datetime.now(timezone.utc).isoformat(),
        })
        return self

    def add_evidence_file(self, path: str) -> ManifestBuilder:
        self._data.evidence_files.append(path)
        return self

    def finish(
        self,
        outcome: str = "success",
        error_message: str = "",
    ) -> ManifestData:
        self._data.ended_at = datetime.now(timezone.utc).isoformat()
        self._data.outcome = outcome
        self._data.error_message = error_message
        return self._data

    def build_data(self) -> ManifestData:
        return self._data

    @staticmethod
    def save(data: ManifestData, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(data.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
