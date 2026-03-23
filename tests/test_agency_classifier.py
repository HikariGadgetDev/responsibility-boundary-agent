# ResponsibilityBoundaryAgent/tests/test_agency_classifier.py
"""Agency Classifier 単体テスト。"""

from __future__ import annotations

from rba.core.policy.agency_levels import AgencyLevel
from rba.core.policy.agency_classifier import AgencyClassifier


class TestAgencyClassifier:

    def setup_method(self):
        self.classifier = AgencyClassifier()

    # --- L0: 生データ ---
    def test_raw_data_is_l0(self):
        """「503 200 0.3 5」→ L0（全トークンが数値、density=1.0）"""
        ann = self.classifier.classify_sentence("503 200 0.3 5")
        assert ann.level == AgencyLevel.L0_RAW_RECORD
        assert ann.features["numeric_density"] >= 0.3

    def test_numeric_heavy_is_l0(self):
        """「200 0.3 2048」→ L0（density >= 0.3）"""
        ann = self.classifier.classify_sentence("200 0.3 2048")
        assert ann.level == AgencyLevel.L0_RAW_RECORD

    # --- L1: 構造化観測 ---
    def test_slo_violation_is_l1(self):
        """「SLO 違反: latency が閾値を超過」→ L1"""
        ann = self.classifier.classify_sentence("SLO 違反: latency が閾値を超過")
        assert ann.level == AgencyLevel.L1_STRUCTURED_OBSERVATION
        assert ann.features["has_schema_term"] is True

    def test_status_abnormal_is_l1(self):
        """「ステータス: 異常」→ L1"""
        ann = self.classifier.classify_sentence("ステータス: 異常")
        assert ann.level == AgencyLevel.L1_STRUCTURED_OBSERVATION

    # --- L2: 解釈的判断 ---
    def test_causal_inference_is_l2(self):
        """「DB 過負荷が原因と推定される」→ L2"""
        ann = self.classifier.classify_sentence("DB 過負荷が原因と推定される")
        assert ann.level == AgencyLevel.L2_INTERPRETIVE_JUDGMENT
        assert ann.features["l2_indicator_count"] >= 1

    def test_correlation_is_l2(self):
        """「前回デプロイとの相関がある」→ L2"""
        ann = self.classifier.classify_sentence("前回デプロイとの相関がある")
        assert ann.level == AgencyLevel.L2_INTERPRETIVE_JUDGMENT

    # --- L3: 処方的行動 ---
    def test_recommendation_is_l3(self):
        """「スケールアウトを推奨します」→ L3"""
        ann = self.classifier.classify_sentence("スケールアウトを推奨します")
        assert ann.level == AgencyLevel.L3_PRESCRIPTIVE_ACTION
        assert ann.features["l3_indicator_count"] >= 1
        assert len(ann.matched_indicators) >= 1

    def test_instruction_is_l3(self):
        """「担当者に連絡してください」→ L3"""
        ann = self.classifier.classify_sentence("担当者に連絡してください")
        assert ann.level == AgencyLevel.L3_PRESCRIPTIVE_ACTION

    # --- 英語対応 ---
    def test_english_recommendation_is_l3(self):
        """「Recommend scaling out immediately」→ L3"""
        ann = self.classifier.classify_sentence("Recommend scaling out immediately")
        assert ann.level == AgencyLevel.L3_PRESCRIPTIVE_ACTION

    # --- 混合・エッジケース ---
    def test_mixed_text_max_level(self):
        """L0 + L3 混合テキスト → max_level() が L3 を返す"""
        text = "503 200 0.3 5。スケールアウトを推奨します。"
        # ↑ _split_sentences で 2 文に分割される想定:
        #   文1: "503 200 0.3 5。" → L0（。は numeric_density 計算時に句読点除去される）
        #   文2: "スケールアウトを推奨します。" → L3
        assert self.classifier.max_level(text) == AgencyLevel.L3_PRESCRIPTIVE_ACTION

    def test_empty_text_is_l0(self):
        """空テキスト → L0"""
        assert self.classifier.max_level("") == AgencyLevel.L0_RAW_RECORD
        assert self.classifier.max_level("   ") == AgencyLevel.L0_RAW_RECORD
