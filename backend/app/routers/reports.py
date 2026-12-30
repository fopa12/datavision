import asyncio
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user, require_roles
from app.models import Report, Role, User
from app.routers.analytics import get_period
from app.services import analytics, report_pdf, reports

router = APIRouter(prefix="/reports", tags=["Rapports PDF"])
can_create = require_roles(Role.ANALYST)
Language = Literal["fr", "en"]


class ReportIn(BaseModel):
    start: date
    end: date
    language: Language = "fr"
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""  # vide = titre automatique


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    language: str
    period_start: date
    period_end: date
    created_at: datetime


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
async def create(data: ReportIn, user: User = Depends(can_create), session: AsyncSession = Depends(get_session)):
    """Fige les chiffres de la période. Le PDF se télécharge ensuite, en français ou en anglais."""
    period = get_period(data.start, data.end)
    if period.end > analytics.today():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La période ne peut pas finir dans le futur")
    report = Report(title=data.title or report_pdf.default_title(period.start, period.end, data.language), language=data.language,
                    period_start=period.start, period_end=period.end, figures=await reports.collect(session, period), created_by=user.id)
    session.add(report)
    await session.commit()
    await session.refresh(report)
    return report


@router.get("", response_model=list[ReportOut])
async def list_reports(_: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    return (await session.scalars(select(Report).order_by(Report.id.desc()).limit(200))).all()


@router.get("/{report_id}/pdf", response_class=Response)
async def download(report_id: int, lang: Language | None = Query(None, description="Langue du rapport si vide"),
                   _: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """Le PDF, redessiné à partir des chiffres figés."""
    report = await session.get(Report, report_id)
    if not report:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rapport introuvable")
    lang = lang or report.language
    # Un titre automatique suit la langue demandée ; un titre écrit par une personne ne change pas
    automatic = report.title == report_pdf.default_title(report.period_start, report.period_end, report.language)
    title = report_pdf.default_title(report.period_start, report.period_end, lang) if automatic else report.title
    content = await asyncio.to_thread(report_pdf.build, title, report.period_start, report.period_end, report.figures, lang)
    name = f"{'rapport' if lang == 'fr' else 'report'}-{report.period_start}-{report.period_end}-{lang}.pdf"
    return Response(content, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(report_id: int, _: User = Depends(can_create), session: AsyncSession = Depends(get_session)):
    report = await session.get(Report, report_id)
    if not report:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rapport introuvable")
    await session.delete(report)
    await session.commit()
