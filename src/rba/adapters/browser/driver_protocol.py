# ResponsibilityBoundaryAgent/adapters/browser/driver_protocol.py
"""
BrowserDriver Protocol — 監査実行に必要な最小ブラウザ操作。

移植元: MCP browser_driver.py
変更点: inject_js を完全除去。監査に必要な操作のみ残す。
"""

from __future__ import annotations

from typing import Any, List, Protocol, runtime_checkable


@runtime_checkable
class BrowserDriver(Protocol):
    """
    AuditRunner / Evidence Recorder が期待するブラウザドライバの最小インターフェース。

    実装例:
    - PlaywrightDriver (adapters/playwright/)
    - テスト用の DummyDriver
    """

    def goto(self, url: str) -> None:
        """指定 URL に遷移する。"""
        ...

    def wait_for_selector(self, selector: str, timeout: float = 10.0) -> None:
        """selector が現れるまで待機する。"""
        ...

    def screenshot(self, path: str) -> None:
        """スクリーンショットをファイルに保存する。"""
        ...

    def get_dom_html(self) -> str:
        """現在のページの完全な DOM HTML を返す。"""
        ...

    def get_network_summary(self) -> List[dict]:
        """収集済みのネットワークリクエスト/レスポンス概要を返す。"""
        ...

    def get_console_logs(self) -> List[dict]:
        """ブラウザコンソールログを返す。"""
        ...

    @property
    def current_url(self) -> str:
        """現在表示中の URL。"""
        ...

    @property
    def title(self) -> str:
        """現在ページのタイトル。"""
        ...

    def close(self) -> None:
        """ブラウザを閉じる。"""
        ...


class DummyDriver:
    """テスト用の最小ドライバ実装。"""

    def __init__(self) -> None:
        self._url = ""
        self._title = "Dummy Page"
        self._network: List[dict] = []
        self._console: List[dict] = []

    def goto(self, url: str) -> None:
        self._url = url

    def wait_for_selector(self, selector: str, timeout: float = 10.0) -> None:
        pass

    def screenshot(self, path: str) -> None:
        # テスト用: 1x1 白 PNG を書き出す
        import base64
        png_1x1 = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVQI12NgAAIABQAB"
            "Nl7BcQAAAABJRU5ErkJggg=="
        )
        with open(path, "wb") as f:
            f.write(png_1x1)

    def get_dom_html(self) -> str:
        return "<html><body><p>dummy</p></body></html>"

    def get_network_summary(self) -> List[dict]:
        return list(self._network)

    def get_console_logs(self) -> List[dict]:
        return list(self._console)

    @property
    def current_url(self) -> str:
        return self._url

    @property
    def title(self) -> str:
        return self._title

    def close(self) -> None:
        pass
