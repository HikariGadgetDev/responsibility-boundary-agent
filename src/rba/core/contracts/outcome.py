# ResponsibilityBoundaryAgent/src/rba/core/contracts/outcome.py
"""
Outcome DTO — 全ての実行結果を統一的に表現する契約。

移植元: MCP outcome.py
変更点: 語彙を audit run 寄りに調整。型はそのまま維持。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Generic, Optional, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class ErrorDTO:
    """実行エラーの構造化表現。"""
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None


@dataclass(frozen=True)
class OutcomeDTO(Generic[T]):
    """
    全ての操作結果を包む不変コンテナ。

    ok=True  → data にペイロード
    ok=False → error に ErrorDTO
    """
    ok: bool
    data: Optional[T] = None
    error: Optional[ErrorDTO] = None

    @staticmethod
    def success(data: T) -> OutcomeDTO[T]:
        return OutcomeDTO(ok=True, data=data, error=None)

    @staticmethod
    def fail(
        code: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> OutcomeDTO[T]:
        return OutcomeDTO(
            ok=False,
            data=None,
            error=ErrorDTO(code=code, message=message, details=details),
        )

    def is_ok(self) -> bool:
        return self.ok

    def unwrap(self) -> T:
        """成功時のみ data を返す。失敗時は RuntimeError。"""
        if not self.ok or self.data is None:
            msg = self.error.message if self.error else "unknown error"
            raise RuntimeError(f"Outcome.unwrap() on failure: {msg}")
        return self.data
