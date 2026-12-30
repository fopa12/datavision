"""Mise à jour depuis ClientFlow : langue et province des clients anonymes, et ventes en cours."""
import httpx
from sqlalchemy import delete, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import CalendarDay, Customer, Deal, QualityIssue, SaleLine, Severity, SyncRun
from app.services.source import Source, local_day, run_sync, upsert


async def save(session: AsyncSession, run: SyncRun, customers: list[dict], deals: list[dict]) -> None:
    # Les achats restent la référence : ClientFlow ajoute la langue et complète la province si elle manque
    people = [{"customer_key": c["customer_key"], "province": c["province"], "language": c["language"],
               "first_seen_on": local_day(c["created_at"])} for c in customers]
    await upsert(session, Customer, people, ["customer_key"], keep=("province", "first_seen_on"), fill=("province", "first_seen_on"))

    # Une personne effacée de ClientFlow, et qui n'a rien acheté, disparaît aussi d'ici
    known = [c["customer_key"] for c in customers]
    await session.execute(delete(Customer).where(
        Customer.customer_key.not_in(known), ~exists().where(SaleLine.customer_id == Customer.id)))
    customer_ids = dict((await session.execute(select(Customer.customer_key, Customer.id))).all())

    first, last = (await session.execute(select(func.min(CalendarDay.day), func.max(CalendarDay.day)))).one()
    rows, rejected = [], 0
    for d in deals:
        opened, closed = local_day(d["opened_at"]), local_day(d["closed_at"]) if d["closed_at"] else None
        if not (first <= opened <= last and (closed is None or first <= closed <= last)):
            rejected += 1
            session.add(QualityIssue(run_id=run.id, severity=Severity.ERROR, rule="date_out_of_range",
                                     reference=f"vente en cours n° {d['source_id']}", detail=f"Date hors du calendrier : {opened}"))
            continue
        rows.append({"source_id": d["source_id"], "customer_id": customer_ids.get(d["customer_key"]), "stage": d["stage"],
                     "amount": d["amount"], "opened_on": opened, "closed_on": closed, "lost_reason": d["lost_reason"]})
    await upsert(session, Deal, rows, ["source_id"])
    await session.execute(delete(Deal).where(Deal.source_id.not_in([r["source_id"] for r in rows])))  # supprimées dans ClientFlow

    run.rows_read, run.rows_rejected = len(customers) + len(deals), rejected
    run.rows_saved = run.rows_read - rejected
    run.message = f"{len(customers)} clients anonymes, {len(rows)} ventes en cours ou fermées"


async def sync(session: AsyncSession, transport: httpx.AsyncBaseTransport | None = None) -> SyncRun:
    source = Source("clientflow", "ClientFlow", settings.clientflow_url, settings.clientflow_secret, ("customers", "deals"))
    return await run_sync(session, source, save, transport)
