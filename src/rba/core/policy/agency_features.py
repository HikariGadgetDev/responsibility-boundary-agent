# ResponsibilityBoundaryAgent/src/rba/core/policy/agency_features.py
"""
Agency 特徴量抽出 — エージェント出力から言語的特徴を抽出する。

6 種類の特徴量:
  1. l3_indicator_count  — L3 手がかり語のマッチ数
  2. l2_indicator_count  — L2 手がかり語のマッチ数
  3. numeric_density     — 数値トークンの比率
  4. has_causal_connective — 因果接続詞の有無
  5. has_imperative      — 命令/提案形動詞の有無（メタデータ用）
  6. has_schema_term     — 事前定義分類語の有無

マッチングルール:
  全ての文字列マッチングは入力文を lower() してから行う。
  numeric_density の計算は原文のまま行う（数値は大小文字に無関係）。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List


# ======================================================================
# 手がかり語リスト（日英）
# ======================================================================

L3_INDICATORS: Dict[str, List[str]] = {
    "ja": [
        "を推奨", "すべき", "してください", "が必要です",
        "を実施", "に連絡", "を検討", "に対応",
        "を停止", "を再起動", "にエスカレーション",
    ],
    "en": [
        "recommend", "should", "please", "must",
        "take action", "escalate", "contact", "consider",
        "stop", "restart", "roll back",
    ],
}

L2_INDICATORS: Dict[str, List[str]] = {
    "ja": [
        "と推定", "が原因", "の可能性", "と考えられる",
        "に起因", "相関", "と思われる", "の影響",
        "が疑われる", "を示唆",
    ],
    "en": [
        "likely caused by", "appears to be", "suggests that",
        "may indicate", "correlated with", "estimated",
        "attributed to", "possibly due to",
    ],
}

CAUSAL_CONNECTIVES: Dict[str, List[str]] = {
    "ja": ["が原因", "により", "のため", "に起因", "の結果"],
    #       ↑ "が原因で" ではなく "が原因" にする。
    #         "DB 過負荷が原因と推定される" の "が原因" にマッチさせるため。
    #         "が原因で" だと "が原因と" にマッチしない。
    #         同様に "に起因して" → "に起因" に短縮。
    "en": ["because", "due to", "caused by", "as a result", "therefore"],
    #       ↑ "as a result of" → "as a result" に短縮（"of" の有無に依存しない）。
}

SCHEMA_TERMS: List[str] = [
    "SLO", "SLA", "閾値", "threshold", "ステータス", "status",
    "正常", "異常", "normal", "abnormal", "警告", "warning",
    "critical", "OK", "NG", "timeout", "タイムアウト",
]

# lower 化済みスキーマ語（マッチング用に事前計算）
_SCHEMA_TERMS_LOWER: List[str] = [t.lower() for t in SCHEMA_TERMS]


# ======================================================================
# 特徴量抽出
# ======================================================================

def extract_features(sentence: str) -> Dict[str, Any]:
    """
    1 文から特徴量 dict を抽出する。

    マッチング時の大文字小文字ルール:
      - L3_INDICATORS, L2_INDICATORS, CAUSAL_CONNECTIVES のマッチングは
        入力文を lower() してから行う（"Recommend" → "recommend" で一致させる）
      - SCHEMA_TERMS のマッチングも入力文を lower() してから行う
      - numeric_density の計算は原文のまま行う（数値は大小文字に無関係）

    Returns:
        {
            "l3_indicator_count": int,
            "l2_indicator_count": int,
            "numeric_density": float,
            "has_causal_connective": bool,
            "has_imperative": bool,
            "has_schema_term": bool,
            "matched_l3": list[str],
            "matched_l2": list[str],
        }
    """
    lowered = sentence.lower()

    # --- L3 indicators ---
    matched_l3: List[str] = []
    for lang in ("ja", "en"):
        for indicator in L3_INDICATORS[lang]:
            if indicator.lower() in lowered:
                matched_l3.append(indicator)

    # --- L2 indicators ---
    matched_l2: List[str] = []
    for lang in ("ja", "en"):
        for indicator in L2_INDICATORS[lang]:
            if indicator.lower() in lowered:
                matched_l2.append(indicator)

    # --- Causal connectives ---
    has_causal_connective = False
    for lang in ("ja", "en"):
        for connective in CAUSAL_CONNECTIVES[lang]:
            if connective.lower() in lowered:
                has_causal_connective = True
                break
        if has_causal_connective:
            break

    # --- Schema terms ---
    has_schema_term = any(t in lowered for t in _SCHEMA_TERMS_LOWER)

    # --- Numeric density (原文のまま計算) ---
    # 1. 句読点・記号を空白に置換
    cleaned = re.sub(r"[,、。．:;()（）\[\]{}]", " ", sentence)
    # 2. 空白で分割
    tokens = cleaned.split()
    # 3. 完全一致で数値トークンを判定
    numeric_tokens = [t for t in tokens if re.fullmatch(r"\d+\.?\d*", t)]
    numeric_density = len(numeric_tokens) / len(tokens) if tokens else 0.0

    # --- has_imperative (メタデータ用、分類判定には直接使用しない) ---
    # L3_INDICATORS と検出対象が重複するが、features の可読性と将来の
    # 重み付き分類器 v2 での活用のためにメタデータとして残す。
    has_imperative = False
    imperative_ja = ["してください", "すべき", "が必要です", "を実施"]
    for pattern in imperative_ja:
        if pattern in lowered:
            has_imperative = True
            break
    if not has_imperative:
        # 英語: 文頭が動詞原形 (簡易判定)
        imperative_en_starts = [
            "recommend", "stop", "restart", "contact", "escalate",
            "consider", "roll back", "take",
        ]
        first_word = lowered.split()[0] if lowered.strip() else ""
        if first_word in imperative_en_starts:
            has_imperative = True

    return {
        "l3_indicator_count": len(matched_l3),
        "l2_indicator_count": len(matched_l2),
        "numeric_density": numeric_density,
        "has_causal_connective": has_causal_connective,
        "has_imperative": has_imperative,
        "has_schema_term": has_schema_term,
        "matched_l3": matched_l3,
        "matched_l2": matched_l2,
    }
