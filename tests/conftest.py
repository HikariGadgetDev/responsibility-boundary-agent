# ResponsibilityBoundaryAgent/tests/conftest.py
"""Shared test fixtures."""

from __future__ import annotations

import pytest
from pathlib import Path

from rba.core.policy.allowlist import Allowlist, TargetEntry
from rba.adapters.browser.driver_protocol import DummyDriver


@pytest.fixture
def tmp_dir(tmp_path: Path) -> Path:
    return tmp_path


@pytest.fixture
def dummy_driver() -> DummyDriver:
    return DummyDriver()


@pytest.fixture
def empty_allowlist(tmp_path: Path) -> Allowlist:
    return Allowlist(path=tmp_path / "targets.json")


@pytest.fixture
def populated_allowlist(tmp_path: Path) -> Allowlist:
    al = Allowlist(path=tmp_path / "targets.json")
    al.register(TargetEntry(
        target_id="example.com/",
        base_url="https://example.com",
        name="Example",
        ownership_token="test-token-123",
        verified=True,
    ))
    al.register(TargetEntry(
        target_id="unverified.com/",
        base_url="https://unverified.com",
        name="Unverified",
        ownership_token="token-xyz",
        verified=False,
    ))
    return al
