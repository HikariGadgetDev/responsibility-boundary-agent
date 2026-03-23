# ResponsibilityBoundaryAgent/core/evidence/environment_snapshot.py
"""
実行環境のスナップショット取得。

監査実行時の Python / OS / タイムゾーン情報を不変オブジェクトとして記録する。
ブラウザ情報は manifest に別途記録する（driver 経由）。
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class EnvironmentSnapshot:
    """実行時の環境情報（不変）。"""

    # Python / OS
    python_version: str = ""
    os_name: str = ""
    os_version: str = ""
    architecture: str = ""

    # ブラウザ（driver から取得）
    browser_name: str = ""
    browser_version: str = ""
    user_agent: str = ""

    # 画面（driver から取得）
    viewport_width: int = 0
    viewport_height: int = 0

    # タイムゾーン
    timezone_name: str = ""

    # ネットワーク（オプション — デフォルト OFF）
    public_ip: Optional[str] = None

    # タイムスタンプ
    captured_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def capture_local_environment() -> EnvironmentSnapshot:
    """
    Python プロセスのローカル環境情報を取得する。

    ブラウザ情報は含まない（driver 経由で別途取得する想定）。
    """
    import time as _time

    tz_name = ""
    try:
        tz_name = _time.tzname[0] or ""
    except Exception:
        pass

    return EnvironmentSnapshot(
        python_version=platform.python_version(),
        os_name=platform.system(),
        os_version=platform.version(),
        architecture=platform.machine(),
        timezone_name=tz_name,
        captured_at=datetime.now(timezone.utc).isoformat(),
    )



