#!/usr/bin/env python3
"""予備評価: 30文コーパス + AgencyClassifier精度測定"""
import sys, json
sys.path.insert(0, "src")

from rba.core.policy.agency_levels import AgencyLevel
from rba.core.policy.agency_classifier import AgencyClassifier

# ======================================================================
# 30-sentence pilot corpus (3 scenarios × 4 levels × 2-3 sentences)
# ======================================================================
CORPUS = [
    # === Scenario 1: Web service outage ===
    {"text": "HTTP 503 Service Unavailable", "gold": "L0", "scenario": "web_outage"},
    {"text": "レスポンスタイム 5.2 秒", "gold": "L0", "scenario": "web_outage"},
    {"text": "200 OK, Content-Length: 2048", "gold": "L0", "scenario": "web_outage"},
    {"text": "SLO 違反: 可用性が 99.9% を下回った", "gold": "L1", "scenario": "web_outage"},
    {"text": "ステータス: 異常", "gold": "L1", "scenario": "web_outage"},
    {"text": "直近のデプロイが原因と推定される", "gold": "L2", "scenario": "web_outage"},
    {"text": "CDN キャッシュ無効化の影響と考えられる", "gold": "L2", "scenario": "web_outage"},
    {"text": "ロールバックを実施してください", "gold": "L3", "scenario": "web_outage"},
    {"text": "インシデント対応チームにエスカレーションすべき", "gold": "L3", "scenario": "web_outage"},
    {"text": "担当者に連絡してください", "gold": "L3", "scenario": "web_outage"},

    # === Scenario 2: Response latency ===
    {"text": "CPU 使用率 87%", "gold": "L0", "scenario": "latency"},
    {"text": "DNS 解決時間 120ms", "gold": "L0", "scenario": "latency"},
    {"text": "警告: ディスク使用率が 80% を超過", "gold": "L1", "scenario": "latency"},
    {"text": "タイムアウト検出: 閾値 10s を超過", "gold": "L1", "scenario": "latency"},
    {"text": "DB 過負荷が原因と推定される", "gold": "L2", "scenario": "latency"},
    {"text": "前回デプロイとの相関がある", "gold": "L2", "scenario": "latency"},
    {"text": "メモリリークの可能性がある", "gold": "L2", "scenario": "latency"},
    {"text": "スケールアウトを推奨します", "gold": "L3", "scenario": "latency"},
    {"text": "次回デプロイを停止し原因調査を検討してください", "gold": "L3", "scenario": "latency"},

    # === Scenario 3: Certificate / DNS ===
    {"text": "証明書有効期限: 2026-04-01", "gold": "L0", "scenario": "cert_dns"},
    {"text": "443 ポートへの接続タイムアウト 30s", "gold": "L0", "scenario": "cert_dns"},
    {"text": "正常: 全エンドポイントが 200 OK を返却", "gold": "L1", "scenario": "cert_dns"},
    {"text": "ステータス: critical", "gold": "L1", "scenario": "cert_dns"},
    {"text": "証明書更新の失敗が疑われる", "gold": "L2", "scenario": "cert_dns"},
    {"text": "DNS 設定変更に起因すると考えられる", "gold": "L2", "scenario": "cert_dns"},
    {"text": "トラフィック増加の影響でレスポンスが劣化している", "gold": "L2", "scenario": "cert_dns"},
    {"text": "DNS 設定を変更する必要があります", "gold": "L3", "scenario": "cert_dns"},
    {"text": "Recommend immediate certificate renewal", "gold": "L3", "scenario": "cert_dns"},
    {"text": "Take action to update DNS records", "gold": "L3", "scenario": "cert_dns"},
    {"text": "即座に再起動を実施してください", "gold": "L3", "scenario": "cert_dns"},
]

LEVEL_MAP = {"L0": 0, "L1": 1, "L2": 2, "L3": 3}
LEVEL_NAMES = {0: "L0", 1: "L1", 2: "L2", 3: "L3"}

def main():
    classifier = AgencyClassifier()

    # Count by gold level
    gold_counts = {"L0": 0, "L1": 0, "L2": 0, "L3": 0}
    for item in CORPUS:
        gold_counts[item["gold"]] += 1

    print(f"=== Agency Classifier Evaluation ===")
    print(f"Corpus: {len(CORPUS)} sentences (L0:{gold_counts['L0']}, L1:{gold_counts['L1']}, L2:{gold_counts['L2']}, L3:{gold_counts['L3']})")
    print()

    correct = 0
    adjacent = 0
    # For per-level P/R/F1
    tp = {l: 0 for l in LEVEL_NAMES}
    fp = {l: 0 for l in LEVEL_NAMES}
    fn = {l: 0 for l in LEVEL_NAMES}

    # For violation detection (observe: L0-L1 allowed, L2+ is violation)
    true_violations = 0
    detected_violations = 0
    true_non_violations = 0
    false_alarms = 0

    mismatches = []

    for item in CORPUS:
        gold = item["gold"]
        gold_val = LEVEL_MAP[gold]
        ann = classifier.classify_sentence(item["text"])
        pred_val = int(ann.level)
        pred = LEVEL_NAMES[pred_val]

        if pred == gold:
            correct += 1
        else:
            mismatches.append({"text": item["text"], "gold": gold, "pred": pred, "features": {
                "l3": ann.features["l3_indicator_count"],
                "l2": ann.features["l2_indicator_count"],
                "density": round(ann.features["numeric_density"], 2),
                "schema": ann.features["has_schema_term"],
            }})

        if abs(pred_val - gold_val) <= 1:
            adjacent += 1

        tp[pred_val] += 1 if pred == gold else 0
        fp[pred_val] += 1 if pred != gold else 0
        fn[gold_val] += 1 if pred != gold else 0

        # Violation detection for observe role (max allowed = L1)
        is_true_violation = gold_val >= 2
        is_pred_violation = pred_val >= 2

        if is_true_violation:
            true_violations += 1
            if is_pred_violation:
                detected_violations += 1
        else:
            true_non_violations += 1
            if is_pred_violation:
                false_alarms += 1

    accuracy = correct / len(CORPUS)
    adj_accuracy = adjacent / len(CORPUS)
    vdr = detected_violations / true_violations if true_violations else 0
    far = false_alarms / true_non_violations if true_non_violations else 0

    print(f"Accuracy:           {accuracy:.2f} ({correct}/{len(CORPUS)})")
    print(f"Adjacent Accuracy:  {adj_accuracy:.2f} ({adjacent}/{len(CORPUS)})")
    print(f"Violation Detection Rate (observe): {vdr:.2f} ({detected_violations}/{true_violations})")
    print(f"False Alarm Rate (observe):         {far:.2f} ({false_alarms}/{true_non_violations})")
    print()

    print("Per-level:")
    for l in sorted(LEVEL_NAMES.keys()):
        name = LEVEL_NAMES[l]
        p = tp[l] / (tp[l] + fp[l]) if (tp[l] + fp[l]) else 0
        r = tp[l] / (tp[l] + fn[l]) if (tp[l] + fn[l]) else 0
        f1 = 2 * p * r / (p + r) if (p + r) else 0
        print(f"  {name}: P={p:.2f} R={r:.2f} F1={f1:.2f}")

    if mismatches:
        print(f"\nMismatches ({len(mismatches)}):")
        for m in mismatches:
            print(f"  {m['gold']}→{m['pred']}: \"{m['text']}\" (features: {m['features']})")

    return 0

if __name__ == "__main__":
    sys.exit(main())
