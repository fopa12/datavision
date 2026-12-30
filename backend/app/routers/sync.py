import hmac
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.deps import get_current_user, require_roles
from app.models import QualityIssue, Role, RunStatus, Severity, SyncRun, User
from app.services import clientflow, quality, stockmaster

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


@router.get("/cron", include_in_schema=False)
async def every_night(response: Response, authorization: str = Header(""), session: AsyncSession = Depends(get_session)):
    """
    Appelée chaque nuit par Vercel, avec « Authorization: Bearer CRON_SECRET ».
    Une application en panne n'empêche pas de lire l'autre. Le contrôle des données se fait toujours à la fin.
    """
    if not settings.cron_secret or not hmac.compare_digest(authorization.encode(), f"Bearer {settings.cron_secret}".encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Non autorisé")
    runs = {name: await source.sync(session) for name, source in SOURCES.items()}
    results = {name: run.message if run.status == RunStatus.FAILED else "ok" for name, run in runs.items()}
    await quality.run_check(session)
    if any(value != "ok" for value in results.values()):
        response.status_code = status.HTTP_502_BAD_GATEWAY  # visible en rouge dans le journal de Vercel
    return results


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
