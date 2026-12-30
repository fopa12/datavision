"""Les calculs : chaque chiffre est vérifié à la main sur quelques ventes, puis les totaux sur 18 mois."""
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal
from app.practice import fill
from app.services import analytics
from app.services.analytics import Period, cohorts, segments

DECEMBER = {"start": "2026-12-01", "end": "2026-12-31"}


@pytest.fixture
async def shop():
    """2 articles, 3 clients, 6 commandes dont 1 annulée et 1 sans client."""
    async with SessionLocal() as s:
        await s.execute(text("""INSERT INTO products (id, sku, model_code, name, name_en, category, category_en, size, cost_price, sale_price, reorder_level, is_active)
            VALUES (1, 'A-42', 'A', 'Bonanjo', 'Bonanjo', 'Mocassins', 'Loafers', '42', 40, 100, 2, true),
                   (2, 'B-TU', 'B', 'Sac Kribi', 'Kribi bag', 'Sacs', 'Bags', NULL, 50, 200, 2, true)"""))
        await s.execute(text("INSERT INTO customers (id, customer_key) VALUES (1, 'x'), (2, 'y'), (3, 'z')"))
        await s.execute(text("""INSERT INTO sales (sale_ref, line_no, sold_at, day, product_id, customer_id, channel, status, province, quantity, unit_price, unit_cost)
            VALUES ('S1', 1, now(), '2026-10-10', 1, 1, 'store',  'confirmed', 'MB', 1, 100, 40),
                   ('S2', 1, now(), '2026-11-15', 1, 2, 'store',  'confirmed', 'MB', 2, 100, 40),
                   ('S3', 1, now(), '2026-12-05', 1, 1, 'online', 'confirmed', 'QC', 1, 100, 40),
                   ('S3', 2, now(), '2026-12-05', 2, 1, 'online', 'confirmed', 'QC', 1, 200, 50),
                   ('S4', 1, now(), '2026-12-06', 2, 3, 'store',  'confirmed', NULL, 1, 200, 50),
                   ('S5', 1, now(), '2026-12-07', 2, 2, 'store',  'cancelled', 'MB', 5, 200, 50),
                   ('S6', 1, now(), '2026-12-08', 1, NULL, 'store', 'confirmed', 'MB', 1, 100, 40)"""))
        await s.execute(text("""INSERT INTO deals (source_id, stage, amount, opened_on, closed_on, lost_reason) VALUES
            (1, 'won', 1000, '2026-11-20', '2026-12-10', NULL), (2, 'lost', 500, '2026-12-01', '2026-12-09', 'price'),
            (3, 'proposal', 700, '2026-12-02', NULL, NULL), (4, 'new', 300, '2026-12-03', NULL, NULL), (5, 'lost', 900, '2026-09-01', '2026-10-01', 'delay')"""))
        await s.commit()


@pytest.fixture
def ask(client, auth, shop):
    async def _ask(path, who="lecteur", **params):
        r = await client.get(f"/api/analytics/{path}", headers=await auth(who), params=DECEMBER | params)
        assert r.status_code == 200, r.text
        return r.json()
    return _ask


async def test_overview(ask):
    r = await ask("overview", start="2026-12-05", end="2026-12-08")
    assert r["now"] == {"revenue": "600.00", "profit": "420.00", "margin": 70.0, "orders": 3, "items": 4, "basket": "200.00"}
    assert (r["compared_start"], r["compared_end"]) == ("2026-12-01", "2026-12-04")
    assert r["changes"]["revenue"] is None  # rien vendu avant : une hausse en % n'a pas de sens


async def test_comparison(ask):
    r = await ask("overview")
    assert (r["compared_start"], r["before"]["revenue"], r["changes"]["revenue"]) == ("2026-10-31", "200.00", 200.0)
    assert r["changes"]["margin_points"] == 10.0  # de 60 % à 70 %


async def test_no_false_growth_without_history(ask):
    r = await ask("overview", compare="year")
    assert r["compared_start"] == "2025-12-01" and r["before"] is None and r["changes"] is None


def test_periods():
    assert Period(date(2028, 2, 29), date(2028, 2, 29)).before("year").start == date(2027, 2, 28)
    before = Period(date(2026, 3, 1), date(2026, 3, 31)).before("previous")
    assert (before.start, before.end, before.days) == (date(2026, 1, 29), date(2026, 2, 28), 31)


async def test_timeline_keeps_empty_days(ask):
    r = await ask("timeline")
    assert r["step"] == "day" and len(r["points"]) == 31
    assert [p["revenue"] for p in r["points"][3:8]] == ["0", "300.00", "200.00", "0", "100.00"]
    months = await ask("timeline", start="2026-09-15", step="month")
    assert [(p["starts_on"], p["orders"]) for p in months["points"]] == [("2026-09-01", 0), ("2026-10-01", 1), ("2026-11-01", 1), ("2026-12-01", 3)]


async def test_breakdown(ask):
    models = await ask("breakdown", by="model")
    assert [(m["key"], m["label"], m["revenue"], m["share"], m["margin"], m["orders"]) for m in models] == [
        ("B", "Sac Kribi", "400.00", 66.7, 75.0, 2), ("A", "Bonanjo", "200.00", 33.3, 60.0, 2)]
    provinces = await ask("breakdown", by="province")
    assert {p["key"]: p["revenue"] for p in provinces} == {"QC": "300.00", None: "200.00", "MB": "100.00"}


async def test_names_follow_the_language(ask, client, auth):
    await client.patch("/api/users/3", headers=await auth("admin"), json={"language": "en"})
    assert [m["label"] for m in await ask("breakdown", by="category")] == ["Bags", "Loafers"]


async def test_loyalty(ask):
    r = await ask("loyalty")
    assert (r["customers"], r["new"], r["returning"], r["anonymous_orders"]) == (2, 1, 1, 1)
    assert r["returning_revenue_share"] == 50.0  # 300 $ sur 600 $
    assert r["repeat_rate"] == 33.3 and r["median_days_between_orders"] == 56.0
    assert {s["segment"]: s["customers"] for s in r["segments"]} == {"returning": 1, "new": 2}
    october = r["cohorts"][0]
    assert (october["month"], october["customers"], october["returned"][:3]) == ("2026-10-01", 1, [0.0, 100.0, None])


async def test_deals(ask):
    r = await ask("deals")
    assert (r["open_amount"], r["won"], r["lost"], r["win_rate"], r["average_days_to_win"]) == ("1000.00", 1, 1, 50.0, 20.0)
    assert [o["stage"] for o in r["open"]] == ["new", "proposal"] and r["lost_reasons"] == [{"reason": "price", "deals": 1}]


def orders(*rows):
    data = pd.DataFrame(rows, columns=["customer_id", "day", "revenue"])
    return data.assign(day=pd.to_datetime(data.day), sale_ref=[f"S{i}" for i in range(len(rows))])


def test_segments():
    data = orders((1, "2026-12-01", 10), (2, "2026-01-01", 10), (3, "2026-11-01", 10), (3, "2026-12-01", 10),
                  *[(4, f"2026-{m}-01", 10) for m in ("10", "11", "12")], (5, "2026-01-01", 10), (5, "2026-02-01", 10))
    assert {s["segment"]: s["customers"] for s in segments(data, date(2026, 12, 31))} == {
        "loyal": 1, "returning": 1, "new": 1, "one_time": 1, "to_win_back": 1}


def test_cohort_across_new_year():
    r = cohorts(orders((1, "2026-12-31", 10), (1, "2027-01-01", 10), (2, "2026-12-02", 10)), date(2027, 1, 15))
    assert (r[0]["customers"], r[0]["returned"][0], r[0]["returned"][1]) == (2, 50.0, None)


async def test_empty_database(client, auth):
    for path in ("overview", "timeline", "breakdown?by=model", "loyalty", "deals"):
        r = await client.get(f"/api/analytics/{path}", headers=await auth("lecteur"))
        assert r.status_code == 200, (path, r.text)


@pytest.mark.parametrize("params", [{"start": "2026-12-31", "end": "2026-12-01"}, {"start": "1900-01-01", "end": "2026-12-01"},
                                    {"start": "0001-01-01", "end": "0001-01-02"}, {"start": "hier"}])
async def test_bad_period_refused(client, auth, params):
    assert (await client.get("/api/analytics/overview", headers=await auth("lecteur"), params=params)).status_code == 422


async def test_bad_breakdown_and_no_access(client, auth):
    assert (await client.get("/api/analytics/breakdown", headers=await auth("lecteur"), params={"by": "1; DROP TABLE sales"})).status_code == 422
    assert (await client.get("/api/analytics/overview")).status_code == 401


async def test_every_view_gives_the_same_total(monkeypatch):
    """Sur 18 mois de ventes : la courbe, chaque répartition et la vue d'ensemble tombent d'accord au cent près."""
    monkeypatch.setattr(settings, "datavision_db", "entrainement")
    async with SessionLocal() as session:
        await fill(session, date(2026, 12, 30))
        period = Period(date(2025, 7, 1), date(2026, 12, 30))
        view = (await analytics.overview(session, period))["now"]
        assert view["revenue"] > 100_000
        for step in ("day", "week", "month"):
            points = (await analytics.timeline(session, period, step))["points"]
            assert sum(p["revenue"] for p in points) == view["revenue"] and sum(p["orders"] for p in points) == view["orders"]
        for by in analytics.GROUPS:
            rows = await analytics.breakdown(session, period, by)
            assert sum(r["revenue"] for r in rows) == view["revenue"] and sum(r["profit"] for r in rows) == view["profit"]
        people = await analytics.loyalty(session, period)
        assert sum(s["revenue"] for s in people["segments"]) == view["revenue"]
        assert sum(s["customers"] for s in people["segments"]) == people["customers"] == people["new"]
        assert isinstance(view["basket"], Decimal)
