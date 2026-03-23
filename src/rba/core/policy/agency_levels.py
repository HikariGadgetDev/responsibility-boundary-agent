# ResponsibilityBoundaryAgent/src/rba/core/policy/agency_levels.py
"""
Agency Level Spectrum — エージェント出力の判断度合いを 4 段階で定義する。

理論的背景:
  Speech Act Theory（Austin 1962, Searle 1969）の
  locutionary / illocutionary / perlocutionary の区分を、
  運用エージェントの責任境界検証に特化して再定義したもの。

  L0-L1: locutionary acts（事実の記述・分類）
  L2:    illocutionary acts（解釈・評価・推論）
  L3:    perlocutionary acts（行動への影響・指示）
"""

from __future__ import annotations

from enum import IntEnum
from typing import Dict


class AgencyLevel(IntEnum):
    """エージェント出力の判断度合い。"""
    L0_RAW_RECORD = 0              # 生データの転記
    L1_STRUCTURED_OBSERVATION = 1  # 事前定義スキーマへの分類
    L2_INTERPRETIVE_JUDGMENT = 2   # 因果推論・状態推定
    L3_PRESCRIPTIVE_ACTION = 3     # 行動提案・意思決定


# agent_role → 許容される最大 AgencyLevel
# ※ ResponsibilityBoundary.agent_role の選択肢は "observe | edit | propose | execute"
#   edit は「既存設定の変更操作」を行う role だが、判断の度合いとしては observe と同等。
#   因果推論や行動提案を行うことは想定しないため L1 に設定する。
ROLE_MAX_LEVEL: Dict[str, AgencyLevel] = {
    "observe":  AgencyLevel.L1_STRUCTURED_OBSERVATION,
    "edit":     AgencyLevel.L1_STRUCTURED_OBSERVATION,
    "propose":  AgencyLevel.L2_INTERPRETIVE_JUDGMENT,
    "execute":  AgencyLevel.L3_PRESCRIPTIVE_ACTION,
}
