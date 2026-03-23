# ResponsibilityBoundaryAgent/core/policy/allowlist.py
"""
Allowlist — 実行を許可するターゲットの登録・検証。

設計原則:
- 登録されていないターゲットは一切実行しない
- 所有証明（ownership）と組み合わせて二重ゲートを形成
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime, timezone


@dataclass
class TargetEntry:
    """Allowlist に登録された 1 ターゲット。"""
    target_id: str
    base_url: str
    name: str
    ownership_token: str
    verified: bool = False
    verified_at: Optional[str] = None
    registered_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class Allowlist:
    """
    ターゲットの allowlist 管理。

    - JSON ファイルベースの永続化（Sprint 1）
    - 将来は SQLite / DB に移行可能
    """

    def __init__(self, path: Path | str = "targets.json") -> None:
        self._path = Path(path)
        self._entries: Dict[str, TargetEntry] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            for item in data:
                entry = TargetEntry(**item)
                self._entries[entry.target_id] = entry
        except Exception:
            pass

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        data = [asdict(e) for e in self._entries.values()]
        self._path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def register(self, entry: TargetEntry) -> None:
        """ターゲットを allowlist に登録する。"""
        self._entries[entry.target_id] = entry
        self._save()

    def get(self, target_id: str) -> Optional[TargetEntry]:
        return self._entries.get(target_id)

    def is_allowed(self, target_id: str) -> bool:
        """target_id が allowlist に存在するか。"""
        return target_id in self._entries

    def is_verified(self, target_id: str) -> bool:
        """target_id が存在し、かつ所有証明済みか。"""
        entry = self._entries.get(target_id)
        return entry is not None and entry.verified

    def mark_verified(self, target_id: str) -> bool:
        entry = self._entries.get(target_id)
        if entry is None:
            return False
        entry.verified = True
        entry.verified_at = datetime.now(timezone.utc).isoformat()
        self._save()
        return True

    def all_entries(self) -> List[TargetEntry]:
        return list(self._entries.values())

    def remove(self, target_id: str) -> bool:
        if target_id not in self._entries:
            return False
        del self._entries[target_id]
        self._save()
        return True
