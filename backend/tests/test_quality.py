"""Les règles de qualité, une par une, sur de petits tableaux, puis l'ensemble dans la base."""
import pandas as pd
import pytest
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal
from app.practice import fill
from app.services import quality
from tests.test_stockmaster import fake, run as run_stockmaster  # noqa: F401


def sales(*changes, count=6):
    """Des ventes normales, dont les premières reçoivent les changements demandés."""
    rows = [{"sale_ref": f"SM-{i}", "reference": f"SM-{i} ligne 1", "sold_at": pd.Timestamp("2026-12-01 12:00", tz="UTC") + pd.Timedelta(days=i),
             "customer_id": i, "channel": "store", "province": "MB", "sku": "BONANJO-42", "quantity": 1, "unit_price": 129.99,
             "unit_cost": 45.0} for i in range(count)]
    for row, change in zip(rows, changes):
        row.update(change)
    return pd.DataFrame(rows)


@pytest.mark.parametrize("rule,change,found", [
    (quality.price_zero, {"unit_price": 0}, 1), (quality.price_zero, {}, 0),
    (quality.below_cost, {"unit_price": 40.0}, 1), (quality.below_cost, {"unit_price": 0}, 0),  # 0 $ a déjà sa règle
    (quality.price_unusual, {"unit_price": 1299.90}, 1), (quality.price_unusual, {"unit_price": 99.99}, 0),  # une remise est normale
    (quality.quantity_unusual, {"quantity": 24}, 1), (quality.quantity_unusual, {"quantity": 10}, 0),
    (quality.province_missing, {"province": None, "channel": "online"}, 1), (quality.province_missing, {"province": None}, 0),
])
def test_one_rule(rule, change, found):
    assert len(rule(sales=sales(change))) == found


def test_price_needs_some_history():
    assert quality.price_unusual(sales=sales({"unit_price": 1299.90}, count=4)).empty


@pytest.mark.parametrize("minutes,customer,ref,found", [(3, 0, "SM-1", 1), (30, 0, "SM-1", 0), (3, 5, "SM-1", 0), (3, None, "SM-1", 0), (0, 0, "SM-0", 0)])
def test_possible_duplicate(minutes, customer, ref, found):
    first = pd.Timestamp("2026-12-01 12:00", tz="UTC")
    data = sales({}, {"sold_at": first + pd.Timedelta(minutes=minutes), "customer_id": customer, "sale_ref": ref}, count=2)
    assert len(quality.possible_duplicate(sales=data)) == found


def stock(*rows):
    data = pd.DataFrame(rows, columns=["day", "sku", "warehouse", "quantity", "reserved"])
    return data.assign(day=pd.to_datetime(data.day))


def test_stock_rules():
    data = stock(("2026-12-01", "A", "WPG", -1, 0), ("2026-12-04", "A", "WPG", 5, 0), ("2026-12-04", "B", "WPG", 1, 2))
    assert list(quality.stock_impossible(stock=data).reference) == ["B"]  # l'erreur du 1er a déjà été corrigée
    assert list(quality.snapshot_missing(stock=data).reference) == ["2026-12-02", "2026-12-03"]


def test_model_without_cost_is_reported_once():
    products = pd.DataFrame({"sku": ["A-1", "A-2", "B-1"], "model_code": ["A", "A", "B"], "cost_price": [0, 0, 0], "is_active": [True, True, False]})
    assert list(quality.cost_missing(products=products).reference) == ["A"]


async def test_empty_database(client, auth):
    assert (await client.get("/api/quality", headers=await auth("lecteur"))).json()["score"] is None
    r = await client.post("/api/quality/check", headers=await auth("analyste"))
    assert r.status_code == 200 and r.json()["groups"] == [] and r.json()["checked_at"]


async def test_report_roles_and_language(client, auth, fake):  # noqa: F811
    fake["sales"][0]["lines"][0]["unit_price"] = "0.00"
    await run_stockmaster(fake)
    assert (await client.post("/api/quality/check", headers=await auth("lecteur"))).status_code == 403
    for _ in range(2):  # relancer remplace, n'ajoute pas
        r = (await client.post("/api/quality/check", headers=await auth("analyste"))).json()
    assert (r["score"], r["lines_checked"], len(r["groups"])) == (50.0, 2, 1)
    assert r["groups"][0]["title"] == "Vente à 0 $" and r["groups"][0]["count"] == 1
    await client.patch("/api/users/3", headers=await auth("admin"), json={"language": "en"})
    assert (await client.get("/api/quality", headers=await auth("lecteur"))).json()["groups"][0]["title"] == "Sale at $0"


async def test_practice_never_touches_the_real_database(fake):  # noqa: F811
    await run_stockmaster(fake)
    async with SessionLocal() as session:
        with pytest.raises(SystemExit):
            await fill(session, pd.Timestamp("2026-12-30").date())
        assert await session.scalar(text("SELECT count(*) FROM sales")) == 2


@pytest.mark.parametrize("today", ["2026-12-30", "2027-03-01", "2028-02-29"])
async def test_every_planted_error_is_found(monkeypatch, today):
    monkeypatch.setattr(settings, "datavision_db", "entrainement")
    async with SessionLocal() as session:
        done = await fill(session, pd.Timestamp(today).date())
        found = quality.check(**await quality.load(session)).rule.value_counts().to_dict()
    assert done["ventes"] > 500
    assert found == {"price_zero": 2, "below_cost": 2, "price_unusual": 3, "quantity_unusual": 1, "province_missing": 3,
                     "possible_duplicate": 2, "stock_impossible": 1, "snapshot_missing": 2}


async def test_real_data_never_enters_practice(fake, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "datavision_db", "entrainement")
    r = await run_stockmaster(fake)
    assert r.status == "failed" and "entraînement" in r.message
