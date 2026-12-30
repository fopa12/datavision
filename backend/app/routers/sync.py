from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user, require_roles
from app.models import QualityIssue, Role, RunStatus, Severity, SyncRun, User
from app.services import clientflow, stockmaster

router = APIRouter(prefix="/sync", tags=["Mises à jour"])
SOURCES = {"stockmaster": stockmaster, "clientflow": clientflow}


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source: str
    status: RunStatus
    rows_read: int
    rows_saved: int
    rows_rejected: int
    message: str | None
    started_at: datetime
    finished_at: datetime | None


class IssueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    severity: Severity
    rule: str
    reference: str | None
    detail: str


@router.post("/{source}", response_model=RunOut)
async def sync_source(source: Literal["stockmaster", "clientflow"], _: User = Depends(require_roles(Role.ANALYST)),
                      session: AsyncSession = Depends(get_session)):
    """Lit les données d'une application. Peut être relancé sans créer de doublon."""
    run = await SOURCES[source].sync(session)
    if run.status == RunStatus.FAILED:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, run.message)
    return run


@router.get("/runs", response_model=list[RunOut])
async def list_runs(limit: int = Query(20, ge=1, le=100), _: User = Depends(get_current_user),
                    session: AsyncSession = Depends(get_session)):
    """Les dernières mises à jour, réussies ou non."""
    return (await session.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(limit))).all()


@router.get("/runs/{run_id}/issues", response_model=list[IssueOut])
async def list_issues(run_id: int, _: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """Les anomalies trouvées pendant une mise à jour."""
    if not await session.get(SyncRun, run_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mise à jour introuvable")
    return (await session.scalars(select(QualityIssue).where(QualityIssue.run_id == run_id)
                                  .order_by(QualityIssue.id).limit(500))).all()
