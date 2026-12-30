"""
Contrôle de la qualité des données avec pandas.

- Chaque règle est une petite fonction : des tableaux en entrée, les lignes suspectes en sortie.
- Rien n'est corrigé ni retiré : une vente suspecte reste comptée, sinon le total ne serait plus celui de StockMaster.
  On la montre, et une personne décide.
- Les nombres à virgule suffisent ici, car on compare des ordres de grandeur. Les totaux, eux, sont calculés par PostgreSQL.
"""
import json
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import QualityIssue, RunStatus, Severity, SyncRun

SOURCE = "quality"
MIN_HISTORY = 5         # il faut au moins 5 ventes d'un article pour dire qu'un prix est inhabituel
PRICE_FACTOR = 2        # plus du double, ou moins de la moitié, du prix médian
BIG_QUANTITY = 10       # au-delà, une ligne mérite un coup d'œil
DUPLICATE_MINUTES = 10

# règle : (titre français, titre anglais, détail français, détail anglais)
RULES = {
    "price_zero": ("Vente à 0 $", "Sale at $0", "{sku} vendu 0 $", "{sku} sold for $0"),
    "below_cost": ("Vente à perte", "Sold below cost", "{sku} vendu {price} $, coût {cost} $", "{sku} sold for ${price}, cost ${cost}"),
    "price_unusual": ("Prix inhabituel", "Unusual price", "{sku} vendu {price} $, d'habitude {usual} $", "{sku} sold for ${price}, usually ${usual}"),
    "quantity_unusual": ("Grande quantité", "Large quantity", "{quantity} × {sku}", "{quantity} × {sku}"),
    "possible_duplicate": ("Doublon possible", "Possible duplicate", "Même client, même article que {other}, à {minutes} min d'écart",
                           "Same customer, same item as {other}, {minutes} min apart"),
    "province_missing": ("Province absente", "Missing province", "Commande du site sans province", "Online order without a province"),
    "cost_missing": ("Coût absent", "Missing cost", "Le bénéfice de cet article sera trop élevé", "Profit on this item will be overstated"),
    "stock_impossible": ("Stock impossible", "Impossible stock", "{warehouse} : {quantity} en stock, {reserved} réservé(s)",
                         "{warehouse}: {quantity} in stock, {reserved} reserved"),
    "snapshot_missing": ("Jour sans photo du stock", "Day without a stock snapshot", "La mise à jour n'a pas eu lieu ce jour-là", "No update ran on that day"),
}


def _money(value: float) -> str:
    return f"{value:.2f}"


def _found(rule: str, rows: pd.DataFrame, reference: str, **details) -> pd.DataFrame:
    """Met les lignes trouvées au même format, quelle que soit la règle."""
    if rows.empty:
        return pd.DataFrame(columns=["rule", "reference", "detail"])
    texts = [json.dumps({name: make(row) for name, make in details.items()}, ensure_ascii=False) for row in rows.itertuples()]
    return pd.DataFrame({"rule": rule, "reference": rows[reference].astype(str).to_numpy(), "detail": texts})


# ---------- Les règles ----------

def price_zero(sales: pd.DataFrame, **_) -> pd.DataFrame:
    return _found("price_zero", sales[sales.unit_price == 0], "reference", sku=lambda r: r.sku)


def below_cost(sales: pd.DataFrame, **_) -> pd.DataFrame:
    rows = sales[(sales.unit_price > 0) & (sales.unit_price < sales.unit_cost)]
    return _found("below_cost", rows, "reference", sku=lambda r: r.sku,
                  price=lambda r: _money(r.unit_price), cost=lambda r: _money(r.unit_cost))


def price_unusual(sales: pd.DataFrame, **_) -> pd.DataFrame:
    """La médiane, et non la moyenne : une seule erreur de frappe à 1 299 $ fausserait la moyenne, pas la médiane."""
    paid = sales[sales.unit_price > 0].copy()
    groups = paid.groupby("sku")["unit_price"]
    paid["usual"], paid["count"] = groups.transform("median"), groups.transform("size")
    rows = paid[(paid["count"] >= MIN_HISTORY)
                & ((paid.unit_price > paid.usual * PRICE_FACTOR) | (paid.unit_price < paid.usual / PRICE_FACTOR))]
    return _found("price_unusual", rows, "reference", sku=lambda r: r.sku,
                  price=lambda r: _money(r.unit_price), usual=lambda r: _money(r.usual))


def quantity_unusual(sales: pd.DataFrame, **_) -> pd.DataFrame:
    return _found("quantity_unusual", sales[sales.quantity > BIG_QUANTITY], "reference",
                  sku=lambda r: r.sku, quantity=lambda r: int(r.quantity))


def possible_duplicate(sales: pd.DataFrame, **_) -> pd.DataFrame:
    """Même client, même article, même quantité, à quelques minutes, mais deux numéros de vente."""
    known = sales.dropna(subset=["customer_id"]).sort_values(["sold_at", "sale_ref"]).copy()
    groups = known.groupby(["customer_id", "sku", "quantity"])
    known["other"] = groups["sale_ref"].shift()
    known["minutes"] = (known.sold_at - groups["sold_at"].shift()).dt.total_seconds() / 60
    rows = known[known.other.notna() & (known.other != known.sale_ref) & (known.minutes <= DUPLICATE_MINUTES)]
    return _found("possible_duplicate", rows, "reference", other=lambda r: r.other, minutes=lambda r: round(r.minutes))


def province_missing(sales: pd.DataFrame, **_) -> pd.DataFrame:
    rows = sales[(sales.channel == "online") & sales.province.isna()].drop_duplicates("sale_ref")
    return _found("province_missing", rows, "sale_ref")


def cost_missing(products: pd.DataFrame, **_) -> pd.DataFrame:
    rows = products[products.is_active.astype(bool) & (products.cost_price == 0)].drop_duplicates("model_code")
    return _found("cost_missing", rows, "model_code")


def stock_impossible(stock: pd.DataFrame, **_) -> pd.DataFrame:
    """Seulement la dernière photo : une ancienne erreur déjà corrigée n'intéresse plus personne."""
    last = stock[stock.day == stock.day.max()]
    rows = last[(last.quantity < 0) | (last.reserved > last.quantity.clip(lower=0))]
    return _found("stock_impossible", rows, "sku", warehouse=lambda r: r.warehouse,
                  quantity=lambda r: int(r.quantity), reserved=lambda r: int(r.reserved))


def snapshot_missing(stock: pd.DataFrame, **_) -> pd.DataFrame:
    if stock.empty:
        return _found("snapshot_missing", stock, "day")
    seen = pd.DatetimeIndex(stock.day.unique())
    gaps = pd.date_range(seen.min(), seen.max()).difference(seen)
    return _found("snapshot_missing", pd.DataFrame({"day": gaps.strftime("%Y-%m-%d")}), "day")


CHECKS = (price_zero, below_cost, price_unusual, quantity_unusual, possible_duplicate, province_missing,
          cost_missing, stock_impossible, snapshot_missing)


def check(sales: pd.DataFrame, products: pd.DataFrame, stock: pd.DataFrame) -> pd.DataFrame:
    """Applique toutes les règles. Colonnes : rule, reference, detail."""
    return pd.concat([rule(sales=sales, products=products, stock=stock) for rule in CHECKS], ignore_index=True)


# ---------- Lecture et enregistrement ----------

async def _frame(session: AsyncSession, query: str, numbers: tuple[str, ...] = (), dates: tuple[str, ...] = ()) -> pd.DataFrame:
    result = await session.execute(text(query))
    frame = pd.DataFrame(result.all(), columns=list(result.keys()))
    for name in numbers:
        frame[name] = pd.to_numeric(frame[name])
    for name in dates:
        frame[name] = pd.to_datetime(frame[name], utc=name.endswith("_at"))
    return frame


async def load(session: AsyncSession) -> dict[str, pd.DataFrame]:
    """Les ventes annulées sont laissées de côté : elles ne comptent déjà plus."""
    return {
        "sales": await _frame(session, """
            SELECT s.sale_ref, s.sale_ref || ' ligne ' || s.line_no AS reference, s.sold_at, s.customer_id, s.channel, s.province,
                   p.sku, s.quantity, s.unit_price, s.unit_cost
            FROM sales s JOIN products p ON p.id = s.product_id WHERE s.status = 'confirmed' ORDER BY s.sold_at, s.id""",
            ("quantity", "unit_price", "unit_cost"), ("sold_at",)),
        "products": await _frame(session, "SELECT sku, model_code, cost_price, is_active FROM products ORDER BY sku", ("cost_price",)),
        "stock": await _frame(session, """
            SELECT k.day, k.warehouse, k.quantity, k.reserved, p.sku
            FROM stock_snapshots k JOIN products p ON p.id = k.product_id ORDER BY k.day, p.sku""",
            ("quantity", "reserved"), ("day",)),
    }


async def run_check(session: AsyncSession) -> SyncRun:
    """Contrôle tout et remplace les anomalies du contrôle précédent."""
    data = await load(session)
    found = check(**data)
    suspicious = found[found.reference.isin(data["sales"].reference)].reference.nunique()
    await session.execute(delete(QualityIssue).where(
        QualityIssue.run_id.in_(select(SyncRun.id).where(SyncRun.source == SOURCE))))
    run = SyncRun(source=SOURCE, status=RunStatus.OK, rows_read=len(data["sales"]), rows_saved=len(data["sales"]) - suspicious,
                  message=f"{len(found)} point(s) à vérifier", finished_at=datetime.now(timezone.utc))
    session.add(run)
    await session.flush()
    session.add_all(QualityIssue(run_id=run.id, severity=Severity.WARNING, rule=r.rule, reference=r.reference[:100], detail=r.detail)
                    for r in found.itertuples())
    await session.commit()
    return run


def score(run: SyncRun) -> float | None:
    """Part des lignes de vente sans rien à signaler, en %. Arrondie vers le bas : 100 % veut vraiment dire « tout »."""
    return int(run.rows_saved / run.rows_read * 1000) / 10 if run.rows_read else None


def describe(issue: QualityIssue, lang: str) -> tuple[str, str]:
    """Titre et détail, dans la langue demandée."""
    title_fr, title_en, detail_fr, detail_en = RULES[issue.rule]
    values = json.loads(issue.detail)
    return (title_en, detail_en.format(**values)) if lang == "en" else (title_fr, detail_fr.format(**values))
