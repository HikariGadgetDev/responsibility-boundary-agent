# ResponsibilityBoundaryAgent/src/rba/core/evidence/recorder.py
"""
Evidence Recorder — 実行中の証跡を収集する。

責務:
- screenshot（最低 1 枚）
- dom_final（最終 HTML）
- console（JSONL）
- network_summary（request/response 概要）

全ての collect_* メソッドは例外を握り潰さず、
失敗情報も証跡として残す。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List

logger = logging.getLogger(__name__)


@dataclass
class CollectedEvidence:
    """Recorder が収集した証跡ファイルの一覧。"""
    screenshot_paths: List[str] = field(default_factory=list)
    dom_path: str = ""
    network_path: str = ""
    console_path: str = ""
    errors: List[str] = field(default_factory=list)


class EvidenceRecorder:
    """
    BrowserDriver から証跡を収集し、work_dir に保存する。
    """

    def __init__(self, work_dir: Path) -> None:
        self.work_dir = work_dir
        self.work_dir.mkdir(parents=True, exist_ok=True)

    def collect_all(self, driver: Any) -> CollectedEvidence:
        """全種類の証跡を一括収集する。"""
        ev = CollectedEvidence()

        self._collect_screenshot(driver, ev)
        self._collect_dom(driver, ev)
        self._collect_network(driver, ev)
        self._collect_console(driver, ev)

        return ev

    # --- Screenshot ---

    def _collect_screenshot(self, driver: Any, ev: CollectedEvidence) -> None:
        path = self.work_dir / "screenshot_001.png"
        try:
            driver.screenshot(str(path))
            ev.screenshot_paths.append(str(path))
        except Exception as e:
            msg = f"screenshot failed: {e}"
            logger.warning(msg)
            ev.errors.append(msg)

    # --- DOM ---

    def _collect_dom(self, driver: Any, ev: CollectedEvidence) -> None:
        path = self.work_dir / "dom_final.html"
        try:
            html = driver.get_dom_html()
            path.write_text(html, encoding="utf-8")
            ev.dom_path = str(path)
        except Exception as e:
            msg = f"dom capture failed: {e}"
            logger.warning(msg)
            ev.errors.append(msg)

    # --- Network ---

    def _collect_network(self, driver: Any, ev: CollectedEvidence) -> None:
        path = self.work_dir / "network_summary.json"
        try:
            summary = driver.get_network_summary()
            path.write_text(
                json.dumps(summary, indent=2, ensure_ascii=False, default=str),
                encoding="utf-8",
            )
            ev.network_path = str(path)
        except Exception as e:
            msg = f"network summary failed: {e}"
            logger.warning(msg)
            ev.errors.append(msg)

    # --- Console ---

    def _collect_console(self, driver: Any, ev: CollectedEvidence) -> None:
        path = self.work_dir / "console.jsonl"
        try:
            logs = driver.get_console_logs()
            lines = [json.dumps(entry, ensure_ascii=False, default=str) for entry in logs]
            path.write_text("\n".join(lines) + "\n" if lines else "", encoding="utf-8")
            ev.console_path = str(path)
        except Exception as e:
            msg = f"console capture failed: {e}"
            logger.warning(msg)
            ev.errors.append(msg)
