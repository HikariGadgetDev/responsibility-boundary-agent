# ResponsibilityBoundaryAgent/api/routes_runs.py
"""
監査実行エンドポイント。
"""

from __future__ import annotations

from pathlib import Path
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional

from rba.service.audit_service import AuditService
from rba.adapters.browser.driver_protocol import DummyDriver

# Playwright は optional dependency（import-safe）
try:
    from rba.adapters.playwright.driver_impl import PlaywrightDriver
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


class RunRequest(BaseModel):
    target_url: str
    target_id: str = ""


class RunResponse(BaseModel):
    run_id: str
    outcome: str
    bundle_path: str
    error: str = ""


def create_runs_router(service: AuditService) -> APIRouter:
    router = APIRouter()

    @router.post("", response_model=RunResponse)
    async def create_run(req: RunRequest) -> dict:
        """
        監査を実行する。
        # NOTE: sync driver in async handler — Phase 2 で run_in_executor に移行
        """
        # Playwright が使えれば実ブラウザ、失敗したら DummyDriver にフォールバック
        driver = None
        try:
            if PLAYWRIGHT_AVAILABLE:
                driver = PlaywrightDriver(headless=True)
                driver.launch()
        except Exception:
            driver = None

        if driver is None:
            driver = DummyDriver()

        try:
            result = service.execute_audit(
                driver=driver,
                target_url=req.target_url,
                target_id=req.target_id,
            )
        finally:
            try:
                driver.close()
            except Exception:
                pass

        if result.ok:
            bundle_path = result.unwrap()
            # run_id を bundle パスから抽出
            run_id = Path(bundle_path).parent.name
            return {
                "run_id": run_id,
                "outcome": "success",
                "bundle_path": bundle_path,
            }
        else:
            err = result.error
            bundle_path = ""
            if err and err.details:
                bundle_path = err.details.get("bundle_path", "")
            run_id = Path(bundle_path).parent.name if bundle_path else "unknown"
            return {
                "run_id": run_id,
                "outcome": "rejected" if err and err.code in {"TARGET_NOT_ALLOWED", "TARGET_ID_REQUIRED", "TARGET_ID_MISMATCH"} else "error",
                "bundle_path": bundle_path,
                "error": err.message if err else "",
            }

    @router.get("/{run_id}/bundle")
    async def get_bundle(run_id: str) -> FileResponse:
        """bundle.zip を返す。"""
        # run_id は UUID のみ許可（パストラバーサル防止）
        try:
            uuid.UUID(run_id)
        except Exception:
            raise HTTPException(400, detail="Invalid run_id")

        base_dir = Path("data/runs").resolve()
        bundle = (base_dir / run_id / "bundle.zip").resolve()

        try:
            is_inside = bundle.is_relative_to(base_dir)  # py3.9+
        except Exception:
            is_inside = str(bundle).startswith(str(base_dir) + "/")

        if not is_inside:
            raise HTTPException(400, detail="Invalid run_id")

        if not bundle.exists():
            raise HTTPException(404, detail=f"Bundle not found for run_id={run_id}")

        return FileResponse(
            path=str(bundle),
            media_type="application/zip",
            filename=f"evidence_{run_id}.zip",
        )
    return router
