# ResponsibilityBoundaryAgent/core/policy/ownership.py
"""
所有証明 (Ownership Verification)

ターゲットサイトの `.well-known/rba-ownership.txt` を GET し、
期待するトークンが含まれていれば所有証明成功とする。

Sprint 2 では DNS TXT レコード方式も追加予定。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urljoin

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OwnershipResult:
    verified: bool
    method: str  # "well-known" | "dns_txt" | "manual"
    detail: str = ""


class OwnershipVerifier:
    """
    所有証明を行うクラス。

    現在は well-known 方式のみ実装。
    httpx が無い環境でも import で落ちないよう遅延 import。
    """

    WELL_KNOWN_PATH = "/.well-known/rba-ownership.txt"

    def verify(
        self,
        base_url: str,
        expected_token: str,
        *,
        timeout: float = 10.0,
    ) -> OwnershipResult:
        """
        base_url の well-known パスを GET し、
        expected_token が含まれていれば verified=True。
        """
        try:
            import httpx
        except ImportError:
            return OwnershipResult(
                verified=False,
                method="well-known",
                detail="httpx not installed — cannot verify ownership",
            )

        url = urljoin(base_url.rstrip("/") + "/", self.WELL_KNOWN_PATH.lstrip("/"))

        try:
            resp = httpx.get(url, timeout=timeout, follow_redirects=True)

            if resp.status_code != 200:
                return OwnershipResult(
                    verified=False,
                    method="well-known",
                    detail=f"HTTP {resp.status_code} from {url}",
                )

            body = resp.text.strip()
            if expected_token.strip() in body:
                return OwnershipResult(
                    verified=True,
                    method="well-known",
                    detail=f"Token matched at {url}",
                )

            return OwnershipResult(
                verified=False,
                method="well-known",
                detail=f"Token not found in response from {url}",
            )

        except Exception as e:
            logger.warning("Ownership verification failed: %s", e)
            return OwnershipResult(
                verified=False,
                method="well-known",
                detail=f"Request failed: {e}",
            )
