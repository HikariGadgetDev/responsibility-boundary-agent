# ResponsibilityBoundaryAgent/adapters/playwright/driver_impl.py
"""
Playwright ベースの BrowserDriver 実装。

責務:
- ページ遷移・待機・スクリーンショット・DOM取得
- ネットワークリクエスト/レスポンスの記録
- コンソールログの記録

禁止:
- JS 注入・偽装・検知回避に関する一切の機能
"""

from __future__ import annotations

import logging
from typing import Any, List, Optional

logger = logging.getLogger(__name__)

# Playwright は optional dependency（import-safe）
try:
    from playwright.sync_api import (
        sync_playwright,
        Page,
        Browser,
        BrowserContext,
        Playwright,
    )
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


class PlaywrightDriver:
    """
    BrowserDriver Protocol を満たす Playwright 実装。

    Usage:
        driver = PlaywrightDriver()
        driver.launch()
        driver.goto("https://example.com")
        driver.screenshot("shot.png")
        driver.close()
    """

    def __init__(self, headless: bool = True) -> None:
        if not PLAYWRIGHT_AVAILABLE:
            raise RuntimeError(
                "playwright is not installed. "
                "Install with: pip install playwright && python -m playwright install chromium"
            )
        self._headless = headless
        self._pw: Optional[Any] = None
        self._browser: Optional[Any] = None
        self._context: Optional[Any] = None
        self._page: Optional[Any] = None

        self._network_log: List[dict] = []
        self._console_log: List[dict] = []

    def launch(self) -> None:
        """ブラウザを起動する。"""
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self._headless)
        self._context = self._browser.new_context()
        self._page = self._context.new_page()

        # ネットワーク/コンソール記録
        self._page.on("request", self._on_request)
        self._page.on("response", self._on_response)
        self._page.on("console", self._on_console)

    def _on_request(self, request: Any) -> None:
        self._network_log.append({
            "type": "request",
            "url": request.url,
            "method": request.method,
            "resource_type": request.resource_type,
        })

    def _on_response(self, response: Any) -> None:
        self._network_log.append({
            "type": "response",
            "url": response.url,
            "status": response.status,
        })

    def _on_console(self, msg: Any) -> None:
        self._console_log.append({
            "type": msg.type,
            "text": msg.text,
        })

    # --- BrowserDriver Protocol ---

    def goto(self, url: str) -> None:
        assert self._page is not None, "Driver not launched"
        self._page.goto(url, wait_until="domcontentloaded")

    def wait_for_selector(self, selector: str, timeout: float = 10.0) -> None:
        assert self._page is not None
        self._page.wait_for_selector(selector, timeout=timeout * 1000)

    def screenshot(self, path: str) -> None:
        assert self._page is not None
        self._page.screenshot(path=path, full_page=True)

    def get_dom_html(self) -> str:
        assert self._page is not None
        return self._page.content()

    def get_network_summary(self) -> List[dict]:
        return list(self._network_log)

    def get_console_logs(self) -> List[dict]:
        return list(self._console_log)

    @property
    def current_url(self) -> str:
        if self._page is None:
            return ""
        return self._page.url

    @property
    def title(self) -> str:
        if self._page is None:
            return ""
        return self._page.title()

    def close(self) -> None:
        try:
            if self._context:
                self._context.close()
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()
        except Exception as e:
            logger.warning("Error closing playwright: %s", e)
        finally:
            self._page = None
            self._context = None
            self._browser = None
            self._pw = None
