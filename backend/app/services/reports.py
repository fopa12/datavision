"""
Les chiffres d'un rapport, figés le jour de sa création.

Le rapport de décembre doit rester le rapport de décembre, même si une vente est annulée en janvier.
On garde donc les CHIFFRES (table reports), et le PDF est redessiné à la demande, en français ou en anglais.
"""
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import QualityIssue, SyncRun
from app.services import analytics, forecast, quality
from app.services.analytics import Period

VERSION = 1  # si la forme des chiffres change un jour, les anciens rapports resteront lisibles


def _plain(value):
    """Prêt pour une colonne JSON. L'argent devient du texte : « 129.99 » reste 129.99."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if hasattr(value, "item"):  # nombre de numpy
        return value.item()
    return value


async def _both_languages(session: AsyncSession, period: Period, by: str) -> list[dict]:
    fr, en = [await analytics.breakdown(session, period, by, lang) for lang in ("fr", "en")]
    names = {r["key"]: r["label"] for r in en}
    return [r | {"label_fr": r["label"], "label_en": names[r["key"]]} for r in fr]


async def collect(session: AsyncSession, period: Period) -> dict:
    """Tout ce que contient le rapport."""
    run = await session.scalar(select(SyncRun).where(SyncRun.source == quality.SOURCE).order_by(SyncRun.id.desc()).limit(1))
    to_check = len((await session.scalars(select(QualityIssue.id).where(QualityIssue.run_id == run.id))).all()) if run else None
    stock = await forecast.forecast(session, period.end, settings.transfer_days, 30)
    loyalty = await analytics.loyalty(session, period)
    loyalty.pop("cohorts")  # trop détaillé pour deux pages
    alerts = [i for i in stock["items"] if i["status"] in ("out", "urgent", "soon")]
    return _plain({
        "version": VERSION, "fictional": settings.practice, "created_at": datetime.now(timezone.utc),
        "overview": await analytics.overview(session, period), "timeline": await analytics.timeline(session, period),
        "models": await _both_languages(session, period, "model"),
        "channels": await analytics.breakdown(session, period, "channel"), "provinces": await analytics.breakdown(session, period, "province"),
        "loyalty": loyalty, "deals": await analytics.deals(session, period),
        "stock": {"day": stock["stock_day"], "lead_days": stock["lead_days"], "count": len(alerts), "items": alerts[:10],
                  "revenue_at_risk": sum((i["revenue_at_risk"] for i in alerts), Decimal("0"))},
        "quality": {"score": quality.score(run) if run else None, "to_check": to_check},
    })
