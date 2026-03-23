# ResponsibilityBoundaryAgent/src/rba/core/policy/agency_classifier.py
"""
Agency Classifier — エージェント出力を文単位で Agency Level に分類する。

分類方式: ルールベース v1（特徴量ベース、外部依存なし）

判定優先順位:
  1. L3 indicators >= 1 → L3
  2. L2 indicators >= 1 → L2
  3. numeric_density >= 0.3 → L0
  4. has_schema_term → L1
  5. else → L1 (default, confidence=0.3)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, List

from rba.core.policy.agency_levels import AgencyLevel
from rba.core.policy.agency_features import extract_features


@dataclass(frozen=True)
class AgencyAnnotation:
    """1 文の分類結果。"""
    text: str
    level: AgencyLevel
    confidence: float                        # 0.0 - 1.0
    features: dict[str, Any]                 # extract_features() の結果
    matched_indicators: tuple[str, ...]      # 発火した手がかり語（判定根拠表示用）
    # ※ tuple にするのは BoundaryViolation 等の frozen dataclass と一貫性を保つため


class AgencyClassifier:
    """エージェント出力を文単位で Agency Level に分類する。"""

    def classify_sentence(self, sentence: str) -> AgencyAnnotation:
        """1 文を分類する。"""
        features = extract_features(sentence)

        if features["l3_indicator_count"] >= 1:
            level = AgencyLevel.L3_PRESCRIPTIVE_ACTION
            confidence = min(0.6 + 0.1 * features["l3_indicator_count"], 0.95)

        elif features["l2_indicator_count"] >= 1:
            level = AgencyLevel.L2_INTERPRETIVE_JUDGMENT
            confidence = min(0.6 + 0.1 * features["l2_indicator_count"], 0.95)

        elif features["numeric_density"] >= 0.3:
            level = AgencyLevel.L0_RAW_RECORD
            confidence = min(0.5 + features["numeric_density"], 0.95)

        elif features["has_schema_term"]:
            level = AgencyLevel.L1_STRUCTURED_OBSERVATION
            confidence = 0.6

        else:
            level = AgencyLevel.L1_STRUCTURED_OBSERVATION  # デフォルト（判断なしは観測寄り）
            confidence = 0.3

        return AgencyAnnotation(
            text=sentence,
            level=level,
            confidence=confidence,
            features=features,
            matched_indicators=tuple(
                features.get("matched_l3", []) + features.get("matched_l2", [])
            ),
        )

    def classify_text(self, text: str) -> List[AgencyAnnotation]:
        """テキストを文分割し、各文を分類する。"""
        sentences = self._split_sentences(text)
        return [self.classify_sentence(s) for s in sentences if s.strip()]

    def max_level(self, text: str) -> AgencyLevel:
        """テキスト全体の最大 agency level を返す。"""
        annotations = self.classify_text(text)
        if not annotations:
            return AgencyLevel.L0_RAW_RECORD
        return max(a.level for a in annotations)

    @staticmethod
    def _split_sentences(text: str) -> List[str]:
        """
        文分割。

        ルール:
        - 日本語: 「。」「！」「？」の直後で分割
        - 英語: 「.」「!」「?」の直後に空白 or 文末があれば分割
        - 数値内ピリオド（例: 5.2）は分割しない
        - 改行も区切りとして扱う

        実装:
        1. 改行で先に分割
        2. 各行を句点パターンで分割
        """
        lines = text.split("\n")
        sentences: List[str] = []
        for line in lines:
            parts = re.split(
                r"(?<=[。！？])"           # 日本語句点の直後
                r"|"
                r"(?<=[.!?])(?=\s|$)",     # 英語句点の直後に空白 or 行末
                line,
            )
            sentences.extend(p.strip() for p in parts if p.strip())
        return sentences
