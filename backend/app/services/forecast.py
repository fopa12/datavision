"""
Prévision des ruptures de stock à Winnipeg.

1. Combien d'articles se vendent par jour ? On part du MODÈLE (beaucoup de ventes, donc un rythme fiable),
   puis on répartit entre ses tailles selon leur part habituelle. Cette méthode a été choisie en comparant
   plusieurs méthodes sur le passé : voir accuracy().
2. Quel est le risque de manquer avant le prochain envoi de Douala ? Les ventes d'une taille sont rares et
   irrégulières : on calcule une probabilité (loi de Poisson), pas une date faussement précise.
3. Combien envoyer, et combien fabriquer ?

Limites assumées : pas de saison (décembre et janvier sont à lire avec prudence), et toutes les ventes sont
comptées à Winnipeg, d'où partent les colis.
"""
import math
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.analytics import cents
from app.services.quality import BIG_QUANTITY

SHORT, LONG, YEAR = 30, 90, 365  # le rythme récent, le rythme de fond, et la répartition entre les tailles
MIN_DAYS = 14        # on ne divise jamais par moins de 14 jours : 2 ventes hier ne font pas 60 ventes par mois
SMOOTHING = 0.5      # une taille jamais vendue garde une petite chance de l'être
URGENT, SOON = 0.5, 0.2   # risque de rupture avant le prochain envoi
SERVICE = 0.9        # on envoie de quoi satisfaire la demande 9 fois sur 10
HORIZON = 30         # la vérification sur le passé prévoit 30 jours


# ---------- Loi de Poisson (sans bibliothèque de plus) ----------

def at_most(k: int, mean: float) -> float:
    """Probabilité de vendre k articles ou moins, quand on en vend « mean » en moyenne."""
    if k < 0:
        return 0.0
    term = total = math.exp(-mean)
    for i in range(1, k + 1):
        term *= mean / i
        total += term
    return min(total, 1.0)


def needed(mean: float, service: float = SERVICE) -> int:
    """La plus petite quantité qui suffit dans « service » des cas."""
    k = 0
    while at_most(k, mean) < service:
        k += 1
    return k


def expected_shortage(stock: int, mean: float) -> float:
    """Combien d'articles manqueront, en moyenne."""
    return max(mean - sum(1 - at_most(k, mean) for k in range(stock)), 0.0)


# ---------- Le rythme de vente ----------

def daily_rates(sold: pd.DataFrame, countable: pd.DataFrame, model: pd.Series) -> pd.Series:
    """
    Ventes prévues par jour et par SKU. « sold » et « countable » : une ligne par jour, une colonne par SKU.
    Un jour où l'étagère était vide n'est pas un jour sans demande : il n'est pas compté.
    """
    def rate(days: int) -> pd.Series:
        return sold.iloc[-days:].sum() / countable.iloc[-days:].sum().clip(lower=MIN_DAYS)

    of_model = ((rate(SHORT) + rate(LONG)) / 2).groupby(model).transform("sum")
    habit = sold.iloc[-YEAR:].sum() + SMOOTHING
    return of_model * habit / habit.groupby(model).transform("sum")


def prepare(sales: pd.DataFrame, stock: pd.DataFrame, products: pd.DataFrame, until: date) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Trois tableaux jour × SKU : toutes les ventes, les ventes habituelles (sans les très grosses commandes,
    qui ne se répètent pas chaque mois), et les jours qui comptent.
    """
    starts = [pd.Timestamp(until) - pd.Timedelta(days=YEAR - 1)] + [f.day.min() for f in (sales, stock) if not f.empty]
    calendar = pd.date_range(min(starts), until)

    def grid(rows: pd.DataFrame) -> pd.DataFrame:
        if rows.empty:
            return pd.DataFrame(0, index=calendar, columns=products.sku)
        return (rows.pivot_table(index="day", columns="sku", values="quantity", aggfunc="sum")
                .reindex(index=calendar, columns=products.sku).fillna(0).astype(int))

    everything, usual = grid(sales), grid(sales[sales.quantity <= BIG_QUANTITY])
    winnipeg = stock[stock.warehouse == "WPG"]
    empty_shelf = pd.DataFrame(False, index=calendar, columns=products.sku)
    seen = everything > 0
    if not winnipeg.empty:
        photo = winnipeg.pivot_table(index="day", columns="sku", values="quantity", aggfunc="sum").reindex(index=calendar, columns=products.sku)
        empty_shelf = photo.le(0)       # sans photo ce jour-là (NaN), le jour compte
        seen |= photo.notna()
    known = seen.cummax()               # avant sa première apparition, un article n'existait pas encore
    return everything, usual, known & (~empty_shelf | (everything > 0))


# ---------- Les conseils ----------

def advise(sales: pd.DataFrame, stock: pd.DataFrame, products: pd.DataFrame, until: date, lead_days: int, cover_days: int) -> list[dict]:
    products = products[products.is_active.astype(bool)].reset_index(drop=True)
    if products.empty or stock.empty:
        return []
    model = products.set_index("sku").model_code
    _, usual, countable = prepare(sales, stock, products, until)
    rates = daily_rates(usual, countable, model)
    last = stock[stock.day == stock.day.max()].pivot_table(index="sku", columns="warehouse", values="quantity", aggfunc="sum")
    recent, days = usual.iloc[-LONG:].sum(), countable.iloc[-LONG:].sum()
    model_recent = recent.groupby(model).transform("sum")

    out = []
    for p in products.itertuples():
        there = {code: max(int(last[code].get(p.sku, 0) or 0), 0) if code in last and p.sku in last.index and pd.notna(last.at[p.sku, code]) else 0
                 for code in ("WPG", "DLA")}
        winnipeg, workshop, rate = there["WPG"], there["DLA"], float(rates[p.sku])
        risk = 1 - at_most(winnipeg, rate * lead_days)  # la demande dépasse le stock
        if winnipeg == 0:
            status = "out"
        elif risk >= URGENT:
            status = "urgent"
        elif risk >= SOON:
            status = "soon"
        elif recent[p.sku] == 0:
            status = "dormant"
        else:
            status = "ok"
        missing = max(needed(rate * (lead_days + cover_days)) - winnipeg, 0) if status != "dormant" else 0
        out.append({
            # pandas remplace une case vide par NaN : un sac n'a pas de taille, pas une taille « nan »
            "sku": p.sku, "name": p.name, "name_en": p.name_en if pd.notna(p.name_en) else None,
            "size": p.size if pd.notna(p.size) else None, "status": status,
            "winnipeg": winnipeg, "workshop": workshop, "sold_90_days": int(recent[p.sku]), "per_month": round(rate * 30, 1),
            "days_left": int(winnipeg / rate) if rate > 0 and winnipeg / rate < 1000 else None,
            "risk": round(risk * 100), "send": min(missing, workshop), "make": max(missing - workshop, 0),
            "revenue_at_risk": cents(str(round(expected_shortage(winnipeg, rate * lead_days) * float(p.sale_price), 2))),
            # Peu de ventes ou un historique court : l'ordre de grandeur est bon, le chiffre exact ne l'est pas
            "confidence": "low" if model_recent[p.sku] < 10 or days[p.sku] < SHORT else "good",
        })
    order = {"out": 0, "urgent": 0, "soon": 1, "ok": 2, "dormant": 3}
    return sorted(out, key=lambda r: (order[r["status"]], -r["revenue_at_risk"], r["sku"]))


def accuracy(sales: pd.DataFrame, stock: pd.DataFrame, products: pd.DataFrame, until: date) -> dict | None:
    """
    La méthode, essayée sur le passé : à la fin de chaque période de 30 jours, on prévoit la suivante avec ce qu'on
    savait ALORS, puis on compare avec ce qui s'est vendu. « simple » : supposer que les 30 derniers jours se répètent.
    """
    if sales.empty:
        return None
    model = products.set_index("sku").model_code
    everything, usual, countable = prepare(sales, stock, products, until)
    history = everything.loc[sales.day.min():]
    skip = len(everything) - len(history)
    totals = {"sold": 0.0, "ours": 0.0, "simple": 0.0, "ours_total": 0.0, "bias": 0.0}
    periods = []
    for k in range(1, 13):
        cut = len(everything) - HORIZON * k
        if cut - skip < LONG:  # il faut au moins 90 jours d'historique avant chaque essai
            break
        real = everything.iloc[cut:cut + HORIZON].sum()
        ours = daily_rates(usual.iloc[:cut], countable.iloc[:cut], model) * HORIZON
        simple = everything.iloc[cut - HORIZON:cut].sum()
        totals["sold"] += real.sum()
        totals["ours"] += (ours - real).abs().sum()
        totals["simple"] += (simple - real).abs().sum()
        totals["ours_total"] += abs(ours.sum() - real.sum())
        totals["bias"] += ours.sum() - real.sum()
        periods.append({"start": everything.index[cut].date(), "end": everything.index[cut + HORIZON - 1].date(),
                        "predicted": round(float(ours.sum())), "sold": int(real.sum())})
    if not totals["sold"]:
        return None
    share = {name: round(value / totals["sold"] * 100, 1) for name, value in totals.items()}
    return {"error_by_size": share["ours"], "error_simple_method": share["simple"], "error_whole_shop": share["ours_total"],
            "bias": share["bias"], "periods": periods[::-1]}


# ---------- Lecture ----------

async def load(session: AsyncSession, until: date) -> dict[str, pd.DataFrame]:
    async def frame(query: str) -> pd.DataFrame:
        result = await session.execute(text(query), {"until": until} if ":until" in query else {})
        return pd.DataFrame(result.all(), columns=list(result.keys()))

    sales = await frame("""SELECT s.day, p.sku, s.quantity FROM sales s JOIN products p ON p.id = s.product_id
                           WHERE s.status = 'confirmed' AND s.day <= :until""")
    stock = await frame("""SELECT k.day, p.sku, k.warehouse, k.quantity FROM stock_snapshots k JOIN products p ON p.id = k.product_id
                           WHERE k.day <= :until""")
    products = await frame("SELECT sku, model_code, name, name_en, size, sale_price, is_active FROM products ORDER BY sku")
    return {"sales": sales.assign(day=pd.to_datetime(sales.day)), "stock": stock.assign(day=pd.to_datetime(stock.day)), "products": products}


async def forecast(session: AsyncSession, until: date, lead_days: int, cover_days: int) -> dict:
    data = await load(session, until)
    stock_day = None if data["stock"].empty else data["stock"].day.max().date()
    return {"stock_day": stock_day, "stock_is_old": stock_day is not None and until - stock_day > timedelta(days=1),
            "lead_days": lead_days, "cover_days": cover_days, "items": advise(**data, until=until, lead_days=lead_days, cover_days=cover_days)}
