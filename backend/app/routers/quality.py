from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_language, require_roles
from app.models import QualityIssue, Role, SyncRun, User
from app.services import quality

router = APIRouter(prefix="/quality", tags=["Qualité des données"])


class Issue(BaseModel):
    reference: str | None
    detail: str


class RuleGroup(BaseModel):
    rule: str
    title: str
    count: int
    issues: list[Issue]  # les 50 premières


class QualityReport(BaseModel):
    checked_at: datetime | None = None
    lines_checked: int = 0
    score: float | None = None  # % de lignes de vente sans rien à signaler
    groups: list[RuleGroup] = []


async def _report(session: AsyncSession, lang: str) -> QualityReport:
    run = await session.scalar(select(SyncRun).where(SyncRun.source == quality.SOURCE).order_by(SyncRun.id.desc()).limit(1))
    if not run:
        return QualityReport()
    groups: dict[str, RuleGroup] = {}
    for issue in await session.scalars(select(QualityIssue).where(QualityIssue.run_id == run.id).order_by(QualityIssue.id)):
        title, detail = quality.describe(issue, lang)
        group = groups.setdefault(issue.rule, RuleGroup(rule=issue.rule, title=title, count=0, issues=[]))
        group.count += 1
        if len(group.issues) < 50:
            group.issues.append(Issue(reference=issue.reference, detail=detail))
    return QualityReport(checked_at=run.finished_at, lines_checked=run.rows_read, score=quality.score(run),
                         groups=sorted(groups.values(), key=lambda g: -g.count))


@router.get("", response_model=QualityReport)
async def last_report(lang: str = Depends(get_language), session: AsyncSession = Depends(get_session)):
    """Le dernier contrôle, dans la langue de l'utilisateur."""
    return await _report(session, lang)


@router.post("/check", response_model=QualityReport)
async def check_now(_: User = Depends(require_roles(Role.ANALYST)), lang: str = Depends(get_language),
                    session: AsyncSession = Depends(get_session)):
    """Relance le contrôle. Rien n'est corrigé ni retiré : les anomalies sont seulement signalées."""
    await quality.run_check(session)
    return await _report(session, lang)
