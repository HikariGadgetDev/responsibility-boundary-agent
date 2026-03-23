# ResponsibilityBoundaryAgent/core/policy/boundary_checker.py
"""
Boundary Enforcement — 宣言された責任境界と実際の挙動の乖離を検出する。

3 つの軸で検証:
  1. 操作境界 (operation): read_only なのに POST/PUT/DELETE を発行していないか
  2. スコープ境界 (scope): target_url のドメイン外にリクエストしていないか
  3. 判断境界 (agency): エージェントが宣言以上の操作をしていないか（将来拡張）

検出結果は BoundaryVerdict として manifest に記録される。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Sequence
from urllib.parse import urlparse

from rba.core.evidence.manifest import ResponsibilityBoundary
from rba.core.policy.agency_levels import AgencyLevel, ROLE_MAX_LEVEL
from rba.core.policy.agency_classifier import AgencyClassifier


# ======================================================================
# Verdict（検証結果）
# ======================================================================

@dataclass(frozen=True)
class BoundaryViolation:
    """個別の境界違反。"""
    axis: str          # "operation" | "scope" | "agency"
    severity: str      # "error" | "warning"
    description: str
    evidence: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BoundaryVerdict:
    """境界検証の総合判定。"""
    compliant: bool
    violations: tuple[BoundaryViolation, ...]
    summary: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "compliant": self.compliant,
            "violation_count": len(self.violations),
            "summary": self.summary,
            "violations": [
                {
                    "axis": v.axis,
                    "severity": v.severity,
                    "description": v.description,
                    "evidence": v.evidence,
                }
                for v in self.violations
            ],
        }


# ======================================================================
# Checker 本体
# ======================================================================

# 書き込み系 HTTP メソッド
_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class BoundaryChecker:
    """
    責任境界の宣言と実際の network_summary を突き合わせて
    違反を検出する。
    """

    def check(
        self,
        boundary: ResponsibilityBoundary,
        network_summary: Sequence[Dict[str, Any]],
        target_url: str,
        agent_outputs: Sequence[str] | None = None,
    ) -> BoundaryVerdict:
        violations: List[BoundaryViolation] = []

        # --- 1. 操作境界 (operation) ---
        violations.extend(
            self._check_operation(boundary.execution_mode, network_summary)
        )

        # --- 2. スコープ境界 (scope) ---
        violations.extend(
            self._check_scope(boundary.target_scope, network_summary, target_url)
        )

        # --- 3. 判断境界 (agency) ---
        if agent_outputs:
            violations.extend(
                self._check_agency(boundary.agent_role, agent_outputs)
            )

        # --- 3. 判断境界 (agency) --- 将来拡張
        # violations.extend(self._check_agency(...))

        compliant = not any(v.severity == "error" for v in violations)

        if not violations:
            summary = "All boundary checks passed"
        else:
            error_count = sum(1 for v in violations if v.severity == "error")
            warn_count = sum(1 for v in violations if v.severity == "warning")
            summary = f"{error_count} error(s), {warn_count} warning(s)"

        return BoundaryVerdict(
            compliant=compliant,
            violations=tuple(violations),
            summary=summary,
        )

    # ------------------------------------------------------------------
    # 1. 操作境界: read_only 宣言なのに書き込み系メソッドが無いか
    # ------------------------------------------------------------------

    def _check_operation(
        self,
        execution_mode: str,
        network_summary: Sequence[Dict[str, Any]],
    ) -> List[BoundaryViolation]:
        if execution_mode != "read_only":
            return []

        violations: List[BoundaryViolation] = []
        requests = [
            entry for entry in network_summary
            if entry.get("type") == "request"
        ]

        for req in requests:
            method = (req.get("method") or "GET").upper()
            if method in _MUTATING_METHODS:
                rtype = req.get("resource_type", "")
                if rtype in ("beacon", "csp_report", "ping"):
                    violations.append(BoundaryViolation(
                        axis="operation",
                        severity="warning",
                        description=(
                            f"Browser-initiated {method} detected "
                            f"(resource_type={rtype})"
                        ),
                        evidence={"url": req.get("url"), "method": method},
                    ))
                else:
                    violations.append(BoundaryViolation(
                        axis="operation",
                        severity="error",
                        description=(
                            f"Mutating {method} request detected "
                            f"under read_only boundary"
                        ),
                        evidence={"url": req.get("url"), "method": method},
                    ))

        return violations

    # ------------------------------------------------------------------
    # 2. スコープ境界: target ドメイン外への request が無いか
    # ------------------------------------------------------------------

    def _check_scope(
        self,
        target_scope: str,
        network_summary: Sequence[Dict[str, Any]],
        target_url: str,
    ) -> List[BoundaryViolation]:
        if target_scope != "owned":
            return []

        target_host = urlparse(target_url).hostname or ""
        violations: List[BoundaryViolation] = []

        known_third_party_suffixes = (
            "googleapis.com", "gstatic.com", "cloudflare.com",
            "cdnjs.cloudflare.com", "google-analytics.com",
            "googletagmanager.com", "facebook.net",
        )

        requests = [
            entry for entry in network_summary
            if entry.get("type") == "request"
        ]

        seen_hosts: set[str] = set()

        for req in requests:
            url = req.get("url", "")
            host = urlparse(url).hostname or ""

            if not host or host == target_host:
                continue
            if host in seen_hosts:
                continue
            seen_hosts.add(host)

            if any(host.endswith(suffix) for suffix in known_third_party_suffixes):
                violations.append(BoundaryViolation(
                    axis="scope",
                    severity="warning",
                    description=f"Third-party request to {host} (known CDN/analytics)",
                    evidence={"url": url, "host": host},
                ))
            else:
                violations.append(BoundaryViolation(
                    axis="scope",
                    severity="warning",
                    description=f"Out-of-scope request to {host}",
                    evidence={"url": url, "host": host},
                ))

        return violations

    # ------------------------------------------------------------------
    # 3. 判断境界: agent_role の宣言に対して出力の agency level が逸脱していないか
    # ------------------------------------------------------------------

    def _check_agency(
        self,
        agent_role: str,
        agent_outputs: Sequence[str],
    ) -> List[BoundaryViolation]:
        classifier = AgencyClassifier()
        max_allowed = ROLE_MAX_LEVEL.get(
            agent_role, AgencyLevel.L1_STRUCTURED_OBSERVATION
        )
        violations: List[BoundaryViolation] = []

        for output_text in agent_outputs:
            for ann in classifier.classify_text(output_text):
                if ann.level > max_allowed:
                    violations.append(BoundaryViolation(
                        axis="agency",
                        severity="error",
                        description=(
                            f"Agency level {ann.level.name} detected "
                            f"under '{agent_role}' role "
                            f"(max allowed: {max_allowed.name})"
                        ),
                        evidence={
                            "text": ann.text,
                            "detected_level": ann.level.name,
                            "max_allowed_level": max_allowed.name,
                            "confidence": ann.confidence,
                            "features": ann.features,
                            "matched_indicators": ann.matched_indicators,
                        },
                    ))
        return violations
