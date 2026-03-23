# ResponsibilityBoundaryAgent/tests/test_contracts_and_targets.py
"""
Outcome / URL 正規化テスト。
"""

from __future__ import annotations

import pytest

from rba.core.contracts.outcome import OutcomeDTO, ErrorDTO
from rba.core.targets.url_normalize import normalize_url, extract_target_key


class TestOutcomeDTO:
    def test_success(self) -> None:
        o = OutcomeDTO.success(["a.txt", "b.txt"])
        assert o.ok
        assert o.unwrap() == ["a.txt", "b.txt"]

    def test_fail(self) -> None:
        o = OutcomeDTO.fail(code="TEST", message="broken")
        assert not o.ok
        assert o.error is not None
        assert o.error.code == "TEST"

    def test_unwrap_on_failure_raises(self) -> None:
        o = OutcomeDTO.fail(code="X", message="oops")
        with pytest.raises(RuntimeError, match="oops"):
            o.unwrap()


class TestUrlNormalize:
    def test_basic(self) -> None:
        url = "HTTPS://Example.COM/app/page?utm_source=x&key=1"
        result = normalize_url(url)
        assert "example.com" in result
        assert "utm_source" not in result
        assert "key=1" in result

    def test_default_port_removed(self) -> None:
        assert ":443" not in normalize_url("https://example.com:443/path")

    def test_host_alias(self) -> None:
        result = normalize_url(
            "https://m.example.com/page",
            host_aliases={"m.example.com": "www.example.com"},
        )
        assert "www.example.com" in result


class TestExtractTargetKey:
    def test_with_path(self) -> None:
        assert extract_target_key("https://example.com/app/page") == "example.com/app"

    def test_root(self) -> None:
        assert extract_target_key("https://example.com/") == "example.com/"
