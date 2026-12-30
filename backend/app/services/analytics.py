"""
Les calculs de DataVision.

- PostgreSQL additionne l'argent (exact au cent) ; pandas s'occupe de ce que SQL fait mal : cohortes, médianes, segments.
- Une seule définition par chiffre, écrite ici : l'écran et le rapport PDF ne peuvent pas se contredire.
- Seules les ventes confirmées comptent. Tous les montants sont avant taxes.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings

Compare = Literal["previous", "year"]
Step = Literal["day", "week", "month"]
By = Literal["model", "category", "size", "channel", "province", "weekday"]

RECENT_DAYS = 60    # un premier achat est « récent » pendant 60 jours
ACTIVE_DAYS = 180   # au-delà, un client fidèle est « à reconquérir »
MAX_COHORTS = 12


def today() -> date:
    return datetime.now(ZoneInfo(settings.business_timezone)).date()


@dataclass(frozen=True)
class Period:
    start: date
    end: date  # compris

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def before(self, compare: Compare) -> "Period":
        """La période de comparaison : juste avant, de même durée, ou les mêmes dates un an plus tôt."""
        if compare == "previous":
            return Period(self.start - timedelta(days=self.days), self.start - timedelta(days=1))
        return Period(_year_before(self.start), _year_before(self.end))


def _year_before(day: date) -> date:
    try:
        return day.replace(year=day.year - 1)
    except ValueError:  # le 29 février n'existe pas l'année d'avant
        return day.replace(year=day.year - 1, day=28)


def percent(part, whole) -> float | None:
    """None, et non 0, quand il n'y a rien à diviser : « on ne sait pas » n'est pas « zéro »."""
    return round(float(part) / float(whole) * 100, 1) if whole else None


def change(now, before) -> float | None:
    return round((float(now) - float(before)) / float(before) * 100, 1) if before else None


def cents(value) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_UP)


# ---------- Vue d'ensemble ----------

async def _totals(session: AsyncSession, period: Period) -> dict:
    row = (await session.execute(text("""
        SELECT coalesce(sum(revenue), 0) AS revenue, coalesce(sum(profit), 0) AS profit,
               count(DISTINCT sale_ref) AS orders, coalesce(sum(quantity), 0) AS items
        FROM sales WHERE status = 'confirmed' AND day BETWEEN :start AND :end"""),
        {"start": period.start, "end": period.end})).one()
    return {"revenue": row.revenue, "profit": row.profit, "margin": percent(row.profit, row.revenue),
            "orders": row.orders, "items": row.items, "basket": cents(row.revenue / row.orders) if row.orders else None}


async def overview(session: AsyncSession, period: Period, compare: Compare = "previous") -> dict:
    other = period.before(compare)
    now, before = await _totals(session, period), await _totals(session, other)
    first_sale = await session.scalar(text("SELECT min(day) FROM sales WHERE status = 'confirmed'"))
    # Comparer avec une période où l'on n'avait pas encore de données donnerait une fausse hausse
    comparable = first_sale is not None and first_sale <= other.start
    changes = {name: change(now[name], before[name] or 0) for name in ("revenue", "profit", "orders", "items", "basket")} if comparable else None
    if changes:  # une marge qui passe de 60 % à 66 % gagne 6 points, pas 10 %
        changes["margin_points"] = round(now["margin"] - before["margin"], 1) if None not in (now["margin"], before["margin"]) else None
    return {"start": period.start, "end": period.end, "compared_start": other.start, "compared_end": other.end,
            "now": now, "before": before if comparable else None, "changes": changes}


async def timeline(session: AsyncSession, period: Period, step: Step | None = None) -> dict:
    """Une valeur par jour, semaine ou mois, y compris quand rien n'a été vendu."""
    step = step or ("day" if period.days <= 62 else "week" if period.days <= 200 else "month")
    rows = (await session.execute(text("""
        SELECT date_trunc(:step, d.day::timestamp)::date AS starts_on, coalesce(sum(s.revenue), 0) AS revenue,
               coalesce(sum(s.profit), 0) AS profit, count(DISTINCT s.sale_ref) AS orders
        FROM dates d LEFT JOIN sales s ON s.day = d.day AND s.status = 'confirmed'
        WHERE d.day BETWEEN :start AND :end GROUP BY 1 ORDER BY 1"""),
        {"step": step, "start": period.start, "end": period.end})).mappings()
    return {"step": step, "points": [dict(r) for r in rows]}


# ---------- Répartition ----------

GROUPS: dict[str, tuple[str, str, str]] = {  # critère : (clé, nom français, nom anglais)
    "model": ("p.model_code", "min(p.name)", "min(coalesce(p.name_en, p.name))"),
    "category": ("p.category", "min(p.category)", "min(coalesce(p.category_en, p.category))"),
    "size": ("p.size", "NULL", "NULL"),
    "channel": ("s.channel", "NULL", "NULL"),
    "province": ("s.province", "NULL", "NULL"),
    "weekday": ("d.weekday::text", "NULL", "NULL"),
}


async def breakdown(session: AsyncSession, period: Period, by: By, lang: str = "fr") -> list[dict]:
    """Qui rapporte quoi. La somme des parts redonne toujours le total : les « inconnus » ont leur ligne (key = null)."""
    key, name_fr, name_en = GROUPS[by]  # jamais un texte venu de l'extérieur : « by » est limité à cette liste
    rows = (await session.execute(text(f"""
        SELECT {key} AS key, {name_en if lang == "en" else name_fr} AS label, sum(s.revenue) AS revenue, sum(s.profit) AS profit,
               sum(s.quantity) AS items, count(DISTINCT s.sale_ref) AS orders
        FROM sales s JOIN products p ON p.id = s.product_id JOIN dates d ON d.day = s.day
        WHERE s.status = 'confirmed' AND s.day BETWEEN :start AND :end
        GROUP BY {key} ORDER BY revenue DESC, key"""), {"start": period.start, "end": period.end})).mappings().all()
    total = sum(r["revenue"] for r in rows)
    return [dict(r) | {"margin": percent(r["profit"], r["revenue"]), "share": percent(r["revenue"], total)} for r in rows]


# ---------- Fidélité ----------

async def _orders(session: AsyncSession, until: date) -> pd.DataFrame:
    """Une ligne par commande d'un client connu, depuis le début."""
    result = await session.execute(text("""
        SELECT customer_id, sale_ref, min(day) AS day, sum(revenue) AS revenue FROM sales
        WHERE status = 'confirmed' AND customer_id IS NOT NULL AND day <= :until
        GROUP BY customer_id, sale_ref ORDER BY day, sale_ref"""), {"until": until})
    frame = pd.DataFrame(result.all(), columns=["customer_id", "sale_ref", "day", "revenue"])
    return frame.assign(day=pd.to_datetime(frame.day), revenue=pd.to_numeric(frame.revenue).astype(float))


def cohorts(orders: pd.DataFrame, until: date) -> list[dict]:
    """
    Les clients groupés par mois de premier achat, puis la part qui a racheté 1, 2, 3… mois plus tard.
    Un mois qui n'est pas encore arrivé vaut None, pas 0 % : on ne reproche pas à un client l'avenir.
    """
    if orders.empty:
        return []
    month = orders.day.dt.year * 12 + orders.day.dt.month - 1
    first = month.groupby(orders.customer_id).transform("min")
    table = (pd.DataFrame({"first": first, "age": month - first, "customer": orders.customer_id})
             .groupby(["first", "age"])["customer"].nunique().unstack(fill_value=0))
    last = until.year * 12 + until.month - 1
    out = []
    for start, row in table.iterrows():
        size = int(row[0])
        back = [percent(int(row.get(age, 0)), size) if start + age <= last else None for age in range(1, MAX_COHORTS)]
        out.append({"month": date(int(start) // 12, int(start) % 12 + 1, 1), "customers": size, "returned": back})
    return out[-MAX_COHORTS:]


def segments(orders: pd.DataFrame, until: date) -> list[dict]:
    """Cinq groupes, avec des règles simples que l'équipe peut retenir."""
    names = ["loyal", "returning", "new", "one_time", "to_win_back"]
    if orders.empty:
        return []
    people = orders.groupby("customer_id").agg(orders=("sale_ref", "nunique"), last=("day", "max"), revenue=("revenue", "sum"))
    idle = (pd.Timestamp(until) - people["last"]).dt.days
    people["segment"] = "one_time"                                             # un seul achat, il y a plus de 60 jours
    people.loc[(people.orders == 1) & (idle <= RECENT_DAYS), "segment"] = "new"
    people.loc[people.orders == 2, "segment"] = "returning"
    people.loc[people.orders >= 3, "segment"] = "loyal"
    people.loc[(people.orders >= 2) & (idle > ACTIVE_DAYS), "segment"] = "to_win_back"
    groups = people.groupby("segment").agg(customers=("orders", "size"), revenue=("revenue", "sum"))
    total = people.revenue.sum()
    return [{"segment": n, "customers": int(groups.customers[n]), "revenue": cents(str(round(groups.revenue[n], 2))),
             "share": percent(groups.revenue[n], total)} for n in names if n in groups.index]


async def loyalty(session: AsyncSession, period: Period) -> dict:
    orders = await _orders(session, period.end)
    total = await _totals(session, period)
    if orders.empty:  # aucun client connu : que des ventes sans e-mail, ou aucune vente
        return {"customers": 0, "new": 0, "returning": 0, "returning_revenue_share": None, "anonymous_orders": total["orders"],
                "repeat_rate": None, "median_days_between_orders": None, "segments": [], "cohorts": []}
    inside = orders[orders.day >= pd.Timestamp(period.start)]
    first = orders.groupby("customer_id").day.min()
    active = inside.customer_id.unique()
    new = int((first[active] >= pd.Timestamp(period.start)).sum()) if len(active) else 0
    counts = orders.groupby("customer_id").sale_ref.nunique()
    # Le temps habituel entre deux achats d'une même personne ; deux achats le même jour ne comptent pas comme un retour
    days = orders.drop_duplicates(["customer_id", "day"]).sort_values(["customer_id", "day"])
    gaps = days.groupby("customer_id").day.diff().dt.days.dropna()
    returning_revenue = inside[inside.customer_id.map(first) < pd.Timestamp(period.start)].revenue.sum()
    return {
        "customers": len(active), "new": new, "returning": len(active) - new,
        "returning_revenue_share": percent(returning_revenue, total["revenue"]),
        "anonymous_orders": total["orders"] - inside.sale_ref.nunique(),  # ventes sans e-mail : on ne sait pas qui c'est
        "repeat_rate": percent(int((counts >= 2).sum()), len(counts)),
        "median_days_between_orders": float(gaps.median()) if len(gaps) else None,
        "segments": segments(orders, period.end), "cohorts": cohorts(orders, period.end),
    }


# ---------- Ventes en cours (ClientFlow) ----------

async def deals(session: AsyncSession, period: Period) -> dict:
    """Les ventes ouvertes aujourd'hui, et ce que sont devenues celles fermées pendant la période."""
    opened = (await session.execute(text("""
        SELECT stage, count(*) AS deals, sum(amount) AS amount FROM deals WHERE closed_on IS NULL
        GROUP BY stage ORDER BY array_position(ARRAY['new', 'contacted', 'proposal', 'negotiation'], stage::text)"""))).mappings().all()
    closed = (await session.execute(text("""
        SELECT count(*) FILTER (WHERE stage = 'won') AS won, count(*) FILTER (WHERE stage = 'lost') AS lost,
               coalesce(sum(amount) FILTER (WHERE stage = 'won'), 0) AS won_amount,
               avg(closed_on - opened_on) FILTER (WHERE stage = 'won') AS days
        FROM deals WHERE closed_on BETWEEN :start AND :end"""), {"start": period.start, "end": period.end})).one()
    reasons = (await session.execute(text("""
        SELECT coalesce(lost_reason, 'other') AS reason, count(*) AS deals FROM deals
        WHERE stage = 'lost' AND closed_on BETWEEN :start AND :end GROUP BY 1 ORDER BY 2 DESC, 1"""),
        {"start": period.start, "end": period.end})).mappings().all()
    return {"open": [dict(r) for r in opened], "open_amount": sum((r["amount"] for r in opened), Decimal("0")),
            "won": closed.won, "lost": closed.lost, "won_amount": closed.won_amount,
            "win_rate": percent(closed.won, closed.won + closed.lost),
            "average_days_to_win": round(float(closed.days), 1) if closed.days is not None else None,
            "lost_reasons": [dict(r) for r in reasons]}
