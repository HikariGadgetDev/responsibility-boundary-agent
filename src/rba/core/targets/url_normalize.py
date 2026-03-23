# rba/src/rba/core/targets/url_normalize.py
"""
URL 正規化ユーティリティ。

移植元: MCP site_download_profile_manager.py
変更点: download/site_profile 語彙を完全除去。純粋な URL 正規化のみ。
"""

from __future__ import annotations

from typing import Mapping, Optional, Set
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode


DEFAULT_PORTS: Mapping[str, int] = {
    "http": 80,
    "https": 443,
}

DEFAULT_TRACKING_PARAMS: Set[str] = {
    "utm_source", "utm_medium", "utm_campaign",
    "utm_term", "utm_content", "gclid", "fbclid",
}


def normalize_url(
    url: str,
    tracking_params: Optional[Set[str]] = None,
    host_aliases: Optional[Mapping[str, str]] = None,
) -> str:
    """
    URL を正規化する。

    - scheme / host 小文字化
    - デフォルトポート削除
    - host_aliases による正規化
    - トラッキングパラメータ除外 + ソート
    - fragment 削除
    """
    if tracking_params is None:
        tracking_params = DEFAULT_TRACKING_PARAMS
    if host_aliases is None:
        host_aliases = {}

    parsed = urlparse(url)
    scheme = (parsed.scheme or "https").lower()
    hostname = (parsed.hostname or "").lower()
    port = parsed.port

    if port and port != DEFAULT_PORTS.get(scheme):
        netloc = f"{hostname}:{port}"
    else:
        netloc = hostname

    netloc = host_aliases.get(netloc, netloc)
    path = parsed.path or "/"

    if parsed.query:
        params = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if k not in tracking_params
        ]
        params.sort()
        query = urlencode(params)
    else:
        query = ""

    return urlunparse((scheme, netloc, path, "", query, ""))


def extract_target_key(normalized_url: str) -> str:
    """
    正規化済み URL から target_key を抽出する。

    例: https://example.com/app/page → example.com/app
    """
    parsed = urlparse(normalized_url)
    host = parsed.hostname or ""
    segments = parsed.path.split("/")

    if len(segments) > 1 and segments[1]:
        return f"{host}/{segments[1]}"
    return f"{host}/"
