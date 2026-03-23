# ResponsibilityBoundaryAgent/api/routes_targets.py
"""
ターゲット管理エンドポイント。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from rba.service.audit_service import AuditService


class RegisterTargetRequest(BaseModel):
    base_url: str
    name: str
    ownership_token: str
    target_id: Optional[str] = None


class TargetResponse(BaseModel):
    target_id: str
    base_url: str
    name: str
    verified: bool


def create_targets_router(service: AuditService) -> APIRouter:
    router = APIRouter()

    @router.post("", response_model=TargetResponse)
    async def register_target(req: RegisterTargetRequest) -> dict:
        outcome = service.register_target(
            base_url=req.base_url,
            name=req.name,
            ownership_token=req.ownership_token,
            target_id=req.target_id,
        )
        if not outcome.ok:
            raise HTTPException(400, detail=outcome.error.message if outcome.error else "Unknown error")

        entry = outcome.unwrap()
        return {
            "target_id": entry.target_id,
            "base_url": entry.base_url,
            "name": entry.name,
            "verified": entry.verified,
        }

    @router.get("")
    async def list_targets() -> list[dict]:
        entries = service.list_targets()
        return [
            {
                "target_id": e.target_id,
                "base_url": e.base_url,
                "name": e.name,
                "verified": e.verified,
            }
            for e in entries
        ]

    @router.post("/{target_id}/verify")
    async def verify_target(target_id: str) -> dict:
        outcome = service.verify_target(target_id)
        if not outcome.ok:
            raise HTTPException(
                403,
                detail=outcome.error.message if outcome.error else "Verification failed",
            )
        return {"target_id": target_id, "verified": True}

    return router
