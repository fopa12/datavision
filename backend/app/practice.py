"""
Données fictives : 18 mois de ventes d'une boutique qui n'existe pas, avec des erreurs glissées exprès.
Toujours les mêmes pour un même jour (hasard « fixé ») : on peut comparer deux résultats.
"""
import hashlib
import random
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Customer, Deal, Product, SaleLine, StockSnapshot
from app.services.source import upsert

DAYS = 548
STOCK_DAYS = 120
# code, nom, nom anglais, catégorie, catégorie anglaise, coût, prix, tailles, popularité
MODELS = [
    ("BONANJO", "Bonanjo", "Bonanjo", "Mocassins", "Loafers", "45.00", "129.99", ("40", "41", "42", "43", "44"), 10),
    ("AKWA", "Akwa", "Akwa", "Mocassins", "Loafers", "48.00", "139.99", ("41", "42", "43", "44"), 6),
    ("DEIDO", "Deïdo", "Deido", "Babouches", "Babouches", "22.00", "69.99", ("38", "39", "40", "41"), 8),
    ("LIMBE", "Limbé", "Limbe", "Sandales", "Sandals", "25.00", "79.99", ("38", "39", "40", "41"), 5),
    ("KRIBI", "Sac Kribi", "Kribi bag", "Sacs", "Bags", "70.00", "219.99", (None,), 3),
    ("BEPANDA", "Portefeuille Bepanda", "Bepanda wallet", "Portefeuilles", "Wallets", "14.00", "49.99", (None,), 4),
    ("BALI", "Ceinture Bali", "Bali belt", "Ceintures", "Belts", "18.00", "59.99", ("85", "90", "95", "100"), 5),
    ("FOUMBAN", "Foumban", "Foumban", "Babouches", "Babouches", "26.00", "74.99", ("39", "40", "41"), 1),
]
SIZE_WEIGHT = {"40": 2, "41": 4, "42": 6, "43": 5, "44": 2, "38": 3, "39": 5, "85": 2, "90": 4, "95": 4, "100": 2, None: 5}
PROVINCES = [("MB", 40), ("ON", 22), ("QC", 20), ("AB", 8), ("BC", 7), ("NS", 3)]
MONTH_WEIGHT = {1: .7, 2: .8, 3: .9, 4: 1, 5: 1.15, 6: 1.1, 7: .95, 8: .95, 9: 1, 10: 1.05, 11: 1.35, 12: 1.9}


async def fill(session: AsyncSession, today: date) -> dict[str, int]:
    """Vide la base d'entraînement puis la remplit. Refuse toute autre base."""
    if not settings.practice:
        raise SystemExit("ARRÊT : ce n'est pas la base d'entraînement. Je n'efface rien.")
    dice, zone = random.Random(2026), ZoneInfo(settings.business_timezone)
    await session.execute(text("TRUNCATE sales, stock_snapshots, deals, customers, products, quality_issues, sync_runs RESTART IDENTITY CASCADE"))

    products, weights = [], []
    for code, name, name_en, category, category_en, cost, price, sizes, popularity in MODELS:
        for size in sizes:
            products.append({"sku": f"{code}-{size or 'TU'}", "model_code": code, "name": name, "name_en": name_en, "category": category,
                             "category_en": category_en, "size": size, "cost_price": Decimal(cost), "sale_price": Decimal(price),
                             "reorder_level": 3, "is_active": True})
            weights.append(popularity * SIZE_WEIGHT[size] / sum(SIZE_WEIGHT[s] for s in sizes))
    await upsert(session, Product, products, ["sku"])
    ids = dict((await session.execute(text("SELECT sku, id FROM products"))).all())

    sales, customers, year, number = [], [], None, 0
    first_day = today - timedelta(days=DAYS - 1)
    for offset in range(DAYS):
        day = first_day + timedelta(days=offset)
        if day.year != year:
            year, number = day.year, 0
        rhythm = 1.6 * (0.7 + 0.6 * offset / DAYS) * MONTH_WEIGHT[day.month] * (1.4 if day.weekday() >= 5 else 0.9)
        for _ in range(sum(dice.random() < rhythm / 8 for _ in range(8))):  # 0 à 8 ventes, autour du rythme du jour
            number += 1
            if customers and dice.random() < 0.34:  # un client qui revient
                buyer = dice.choice(customers[-250:])
            else:
                province = dice.choices(*zip(*PROVINCES))[0]
                language = "fr" if dice.random() < (0.85 if province == "QC" else 0.12) else "en"
                key = hashlib.sha256(f"client fictif {len(customers)}".encode()).hexdigest()
                buyer = {"id": len(customers) + 1, "customer_key": key, "province": province, "language": language, "first_seen_on": day}
                customers.append(buyer)
            online = buyer["province"] != "MB" or dice.random() < 0.35
            moment = datetime.combine(day, time(dice.randint(9, 21), dice.randint(0, 59)), zone).astimezone(timezone.utc)
            status = "cancelled" if dice.random() < 0.03 else "confirmed"
            basket = dice.choices(products, weights, k=dice.choices((1, 2, 3), (76, 19, 5))[0])
            for line_no, item in enumerate({p["sku"]: p for p in basket}.values(), 1):
                sales.append({"sale_ref": f"SM-{year}-{number:05d}", "line_no": line_no,
                              "order_ref": f"ATK-{offset:03d}{number}" if online else None, "sold_at": moment, "day": day,
                              "product_id": ids[item["sku"]], "customer_id": buyer["id"], "channel": "online" if online else "store",
                              "status": status, "province": buyer["province"], "quantity": 2 if dice.random() < 0.06 else 1,
                              "unit_price": item["sale_price"], "unit_cost": item["cost_price"]})
    planted = _plant_errors(sales, ids)
    await upsert(session, Customer, customers, ["customer_key"])
    await upsert(session, SaleLine, sales, ["sale_ref", "line_no"])
    await upsert(session, StockSnapshot, _stock(dice, sales, products, ids, today), ["day", "product_id", "warehouse"])
    await upsert(session, Deal, _deals(dice, customers, today), ["source_id"])
    # Les numéros des clients ont été choisis ici : la séquence doit suivre
    await session.execute(text("SELECT setval('customers_id_seq', (SELECT max(id) FROM customers))"))
    await session.commit()
    return {"ventes": len({s["sale_ref"] for s in sales}), "lignes": len(sales), "clients": len(customers), "erreurs": planted}


def _plant_errors(sales: list[dict], ids: dict) -> int:
    """11 ventes abîmées exprès, réparties dans l'historique."""
    good = [s for s in sales if s["status"] == "confirmed" and s["quantity"] == 1 and s["product_id"] == ids["BONANJO-42"]]
    spread = [good[len(good) * k // 12] for k in range(1, 12)]
    for line in spread[0:2]:
        line["unit_price"] = Decimal("0.00")
    for line in spread[2:4]:
        line["unit_price"] = Decimal("40.00")     # sous le coût (45 $), et moins de la moitié du prix : 2 règles
    line = spread[4]
    line["unit_price"] = Decimal("1299.90")       # la virgule au mauvais endroit
    spread[5]["quantity"] = 24
    for line in spread[6:9]:
        for same in (s for s in sales if s["sale_ref"] == line["sale_ref"]):
            same |= {"province": None, "channel": "online", "order_ref": same["order_ref"] or "ATK-9" + same["sale_ref"][-4:]}
    for line in spread[9:11]:                     # la même vente enregistrée deux fois, à 3 minutes d'écart
        sales.append(line | {"sale_ref": line["sale_ref"] + "-B", "line_no": 1, "order_ref": None,
                             "sold_at": line["sold_at"] + timedelta(minutes=3)})
    return 11


def _stock(dice, sales, products, ids, today) -> list[dict]:
    """On remonte le temps à partir du stock d'aujourd'hui, en remettant chaque jour ce qui a été vendu."""
    sold: dict[tuple, int] = {}
    for s in sales:
        if s["status"] == "confirmed":
            sold[s["day"], s["product_id"]] = sold.get((s["day"], s["product_id"]), 0) + s["quantity"]
    skipped = {today - timedelta(days=37), today - timedelta(days=74)}  # deux jours sans mise à jour
    rows = []
    for p in products:
        level, workshop = dice.randint(1, 9), dice.randint(4, 14)
        for back in range(STOCK_DAYS):
            day = today - timedelta(days=back)
            if day not in skipped:
                rows += [{"day": day, "product_id": ids[p["sku"]], "warehouse": code, "quantity": quantity, "reserved": 0}
                         for code, quantity in (("WPG", level), ("DLA", workshop))]
            level += sold.get((day, ids[p["sku"]]), 0)
            if level > 18:                        # ce jour-là, un envoi était arrivé de Douala
                level, workshop = level - 12, workshop + 12
            if workshop > 30:
                workshop -= 20                    # production terminée à l'atelier
    rows[0]["quantity"] = -2                      # un stock impossible, aujourd'hui, à Winnipeg
    return rows


def _deals(dice, customers, today) -> list[dict]:
    rows = []
    for n in range(1, 61):
        opened = today - timedelta(days=dice.randint(1, 400))
        age = (today - opened).days
        stage = dice.choices(("won", "lost"), (45, 55))[0] if age > 45 else dice.choice(("new", "contacted", "proposal", "negotiation"))
        closed = opened + timedelta(days=dice.randint(4, 45)) if stage in ("won", "lost") else None
        rows.append({"source_id": n, "customer_id": dice.choice(customers)["id"], "stage": stage, "amount": Decimal(dice.randint(4, 60) * 75),
                     "opened_on": opened, "closed_on": closed,
                     "lost_reason": dice.choices(("price", "delay", "size", "no_answer", "other"), (30, 25, 10, 30, 5))[0] if stage == "lost" else None})
    return rows
