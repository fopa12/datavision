from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user, get_language
from app.services import analytics
from app.services.analytics import By, Compare, Period, Step

router = APIRouter(prefix="/analytics", tags=["Analyses"], dependencies=[Depends(get_current_user)])
MAX_DAYS = 366 * 5


def get_period(start: date | None = Query(None, description="Premier jour (30 derniers jours si vide)"),
               end: date | None = Query(None, description="Dernier jour, compris (aujourd'hui si vide)")) -> Period:
    end = end or analytics.today()
    start = start or end - timedelta(days=29)
    if start > end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le premier jour doit être avant le dernier")
    if (end - start).days > MAX_DAYS or start.year < 2000 or end.year > 2100:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Période trop longue ou hors limites (5 ans au plus)")
    return Period(start, end)


class Totals(BaseModel):
    revenue: Decimal
    profit: Decimal
    margin: float | None
    orders: int
    items: int
    basket: Decimal | None


class Changes(BaseModel):
    """En %, sauf la marge, en points."""
    revenue: float | None
    profit: float | None
    orders: float | None
    items: float | None
    basket: float | None
    margin_points: float | None


class Overview(BaseModel):
    start: date
    end: date
    compared_start: date
    compared_end: date
    now: Totals
    before: Totals | None   # null : pas encore assez d'historique pour comparer
    changes: Changes | None


class Point(BaseModel):
    starts_on: date
    revenue: Decimal
    profit: Decimal
    orders: int


class Timeline(BaseModel):
    step: Step
    points: list[Point]


class Slice(BaseModel):
    key: str | None
    label: str | None
    revenue: Decimal
    profit: Decimal
    margin: float | None
    share: float | None
    items: int
    orders: int


class Segment(BaseModel):
    segment: str
    customers: int
    revenue: Decimal
    share: float | None


class Cohort(BaseModel):
    month: date
    customers: int
    returned: list[float | None]  # % revenus 1, 2, 3… mois après ; null = pas encore arrivé


class Loyalty(BaseModel):
    customers: int
    new: int
    returning: int
    returning_revenue_share: float | None
    anonymous_orders: int
    repeat_rate: float | None
    median_days_between_orders: float | None
    segments: list[Segment]
    cohorts: list[Cohort]


class OpenStage(BaseModel):
    stage: str
    deals: int
    amount: Decimal


class LostReason(BaseModel):
    reason: str
    deals: int


class Deals(BaseModel):
    open: list[OpenStage]
    open_amount: Decimal
    won: int
    lost: int
    won_amount: Decimal
    win_rate: float | None
    average_days_to_win: float | None
    lost_reasons: list[LostReason]


@router.get("/overview", response_model=Overview)
async def overview(period: Period = Depends(get_period), compare: Compare = "previous", session: AsyncSession = Depends(get_session)):
    """Chiffre d'affaires, bénéfice, marge, commandes et panier moyen, comparés à une autre période."""
    return await analytics.overview(session, period, compare)


@router.get("/timeline", response_model=Timeline)
async def timeline(period: Period = Depends(get_period), step: Step | None = None, session: AsyncSession = Depends(get_session)):
    """La courbe des ventes. Un jour sans vente vaut 0, il ne disparaît pas."""
    return await analytics.timeline(session, period, step)


@router.get("/breakdown", response_model=list[Slice])
async def breakdown(by: By, period: Period = Depends(get_period), lang: str = Depends(get_language),
                    session: AsyncSession = Depends(get_session)):
    """La répartition par modèle, catégorie, taille, canal, province ou jour de la semaine."""
    return await analytics.breakdown(session, period, by, lang)


@router.get("/loyalty", response_model=Loyalty)
async def loyalty(period: Period = Depends(get_period), session: AsyncSession = Depends(get_session)):
    """Nouveaux clients, clients qui reviennent, segments et cohortes."""
    return await analytics.loyalty(session, period)


@router.get("/deals", response_model=Deals)
async def deals(period: Period = Depends(get_period), session: AsyncSession = Depends(get_session)):
    """Les ventes en cours de ClientFlow et le taux de réussite."""
    return await analytics.deals(session, period)
