from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.deps import get_current_user, get_language
from app.models import User
from app.services import analytics, forecast

router = APIRouter(prefix="/forecast", tags=["Prévision du stock"])


class Advice(BaseModel):
    sku: str
    name: str
    size: str | None
    status: Literal["out", "urgent", "soon", "ok", "dormant"]
    winnipeg: int
    workshop: int
    sold_90_days: int
    per_month: float
    days_left: int | None
    risk: int                 # % de risque de manquer avant le prochain envoi
    send: int                 # à envoyer de Douala, dans la limite de son stock
    make: int                 # à fabriquer
    revenue_at_risk: Decimal  # ventes perdues en moyenne si l'on ne fait rien
    confidence: Literal["good", "low"]


class Forecast(BaseModel):
    stock_day: date | None
    stock_is_old: bool
    lead_days: int
    cover_days: int
    items: list[Advice]


class PastPeriod(BaseModel):
    start: date
    end: date
    predicted: int
    sold: int


class Accuracy(BaseModel):
    """Erreurs en % des articles réellement vendus. Plus c'est bas, mieux c'est."""
    error_by_size: float
    error_simple_method: float
    error_whole_shop: float
    bias: float  # négatif : on prévoit trop peu
    periods: list[PastPeriod]


@router.get("", response_model=Forecast)
async def stock_forecast(
    lead_days: int = Query(settings.transfer_days, ge=1, le=120, description="Jours pour recevoir un envoi de Douala"),
    cover_days: int = Query(30, ge=1, le=180, description="Jours de vente à couvrir après son arrivée"),
    lang: str = Depends(get_language), session: AsyncSession = Depends(get_session),
):
    """Les tailles qui vont manquer à Winnipeg, les plus coûteuses d'abord, et combien en envoyer."""
    result = await forecast.forecast(session, analytics.today(), lead_days, cover_days)
    if lang == "en":
        for item in result["items"]:
            item["name"] = item["name_en"] or item["name"]
    return result


@router.get("/accuracy", response_model=Accuracy | None)
async def forecast_accuracy(_: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """La méthode essayée sur le passé. null : moins de 4 mois d'historique."""
    until = analytics.today()
    return forecast.accuracy(**await forecast.load(session, until), until=until)
