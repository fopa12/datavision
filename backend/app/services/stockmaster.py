"""Mise à jour depuis StockMaster : produits, ventes et photo du stock."""
from datetime import datetime, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import CalendarDay, Customer, Product, QualityIssue, SaleLine, Severity, StockSnapshot, SyncRun
from app.services.source import Source, local_day, run_sync, upsert


async def save(session: AsyncSession, run: SyncRun, products: list[dict], sales: list[dict], stock: list[dict]) -> None:
    issues: list[QualityIssue] = []

    def reject(rule: str, reference: str, detail: str) -> None:
        issues.append(QualityIssue(run_id=run.id, severity=Severity.ERROR, rule=rule, reference=reference, detail=detail))

    # Produits
    await upsert(session, Product, products, ["sku"])
    product_ids = dict((await session.execute(select(Product.sku, Product.id))).all())

    # Clients anonymes : le premier achat, et la province du plus récent
    days = {s["sale_ref"]: local_day(s["sold_at"]) for s in sales}
    people: dict[str, dict] = {}
    for s in sorted(sales, key=lambda s: datetime.fromisoformat(s["sold_at"])):
        if key := s["customer_key"]:
            person = people.setdefault(key, {"customer_key": key, "province": None, "first_seen_on": days[s["sale_ref"]]})
            person["province"] = s["province"] or person["province"]
    await upsert(session, Customer, [p for p in people.values() if p["province"]], ["customer_key"])
    await upsert(session, Customer, [p for p in people.values() if not p["province"]], ["customer_key"], keep=("province",))
    customer_ids = dict((await session.execute(select(Customer.customer_key, Customer.id))).all())

    # Ventes : une ligne par article
    first, last = (await session.execute(select(func.min(CalendarDay.day), func.max(CalendarDay.day)))).one()
    lines = []
    for s in sales:
        for line in s["lines"]:
            reference = f"{s['sale_ref']} ligne {line['line_no']}"
            if line["sku"] not in product_ids:
                reject("unknown_sku", reference, f"Article inconnu : {line['sku']}")
            elif not first <= days[s["sale_ref"]] <= last:
                reject("date_out_of_range", reference, f"Date hors du calendrier : {days[s['sale_ref']]}")
            else:
                lines.append({
                    "sale_ref": s["sale_ref"], "line_no": line["line_no"], "order_ref": s["order_ref"],
                    "sold_at": datetime.fromisoformat(s["sold_at"]), "day": days[s["sale_ref"]],
                    "product_id": product_ids[line["sku"]], "customer_id": customer_ids.get(s["customer_key"]),
                    "channel": s["channel"], "status": s["status"], "province": s["province"],
                    "quantity": line["quantity"], "unit_price": line["unit_price"], "unit_cost": line["unit_cost"]})
    await upsert(session, SaleLine, lines, ["sale_ref", "line_no"])

    # Photo du stock du jour, à l'heure de Winnipeg
    today = local_day(datetime.now(timezone.utc).isoformat())
    photo = []
    for r in stock:
        if r["sku"] in product_ids:
            photo.append({"day": today, "product_id": product_ids[r["sku"]], "warehouse": r["warehouse"],
                          "quantity": r["quantity"], "reserved": r["reserved"]})
        else:
            reject("unknown_sku", f"{r['sku']} à {r['warehouse']}", "Stock d'un article inconnu")
    await upsert(session, StockSnapshot, photo, ["day", "product_id", "warehouse"])

    session.add_all(issues)
    run.rows_read = len(products) + sum(len(s["lines"]) for s in sales) + len(stock)
    run.rows_rejected = len(issues)
    run.rows_saved = run.rows_read - run.rows_rejected
    run.message = (f"{len(products)} articles, {len(sales)} ventes ({len(lines)} lignes), "
                   f"{len(people)} clients anonymes, {len(photo)} niveaux de stock")


async def sync(session: AsyncSession, transport: httpx.AsyncBaseTransport | None = None) -> SyncRun:
    source = Source("stockmaster", "StockMaster", settings.stockmaster_url, settings.stockmaster_secret,
                    ("products", "sales", "stock"))
    return await run_sync(session, source, save, transport)
