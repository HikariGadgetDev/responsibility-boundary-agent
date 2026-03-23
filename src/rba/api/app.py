# ResponsibilityBoundaryAgent/api/app.py
"""
FastAPI アプリケーション。

エンドポイント:
  - POST /targets       : ターゲット登録
  - GET  /targets       : ターゲット一覧
  - POST /targets/{id}/verify : 所有証明
  - POST /runs          : 監査実行
  - GET  /runs/{run_id}/bundle : bundle.zip 取得
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from rba.core.policy.allowlist import Allowlist
from rba.core.policy.ownership import OwnershipVerifier
from rba.service.audit_service import AuditService

from rba.api.routes_targets import create_targets_router
from rba.api.routes_runs import create_runs_router

TARGETS_FILE = Path("data/targets.json")
RUNS_DIR = "data/runs"


def create_app() -> FastAPI:
    app = FastAPI(
        title="Responsibility Boundary Agent",
        version="0.1.0",
        description="Evidence-first synthetic monitor — 責任境界を固定する運用エージェント",
    )

    # --- Shared dependencies ---
    allowlist = Allowlist(path=TARGETS_FILE)
    verifier = OwnershipVerifier()
    service = AuditService(
        allowlist=allowlist,
        ownership_verifier=verifier,
        output_dir=RUNS_DIR,
    )

    # --- Mount routers ---
    app.include_router(create_targets_router(service), prefix="/targets", tags=["targets"])
    app.include_router(create_runs_router(service), prefix="/runs", tags=["runs"])

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "version": "0.1.0"}

    return app


app = create_app()
