"""Prévision : la loi de Poisson, le rythme de vente, puis les conseils."""
from datetime import date

import pandas as pd
import pytest
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal
from app.practice import fill
from app.services import analytics, forecast
from app.services.forecast import accuracy, advise, at_most, expected_shortage, needed

TODAY = date(2026, 12, 30)


def test_poisson():
    assert at_most(0, 2) == pytest.approx(0.1353, abs=1e-4) and at_most(3, 2) == pytest.approx(0.8571, abs=1e-4)
    assert at_most(-1, 2) == 0 and at_most(0, 0) == 1
    assert needed(2) == 4 and needed(0) == 0
    assert expected_shortage(0, 3) == 3 and expected_shortage(50, 3) == pytest.approx(0, abs=1e-6)


def days(count, back=0):
    return [pd.Timestamp(TODAY) - pd.Timedelta(days=back + i) for i in range(count)]


def shop(sold=(), winnipeg=10, workshop=0, empty=0, active=True, skus=("A-42",)):
    """90 jours de photos du stock. sold : (SKU, il y a combien de jours, quantité). empty : derniers jours à étagère vide."""
    sales = pd.DataFrame([{"day": days(1, back)[0], "sku": sku, "quantity": q} for sku, back, q in sold], columns=["day", "sku", "quantity"])
    sales["day"] = pd.to_datetime(sales.day)
    rows = [{"day": d, "sku": s, "warehouse": w, "quantity": (0 if n < empty else winnipeg) if w == "WPG" else workshop}
            for s in skus for n, d in enumerate(days(90)) for w in ("WPG", "DLA")]
    products = pd.DataFrame([{"sku": s, "model_code": s.split("-")[0], "name": "Bonanjo", "name_en": None, "size": s.split("-")[1],
                              "sale_price": 100, "is_active": active} for s in skus])
    return {"sales": sales, "stock": pd.DataFrame(rows), "products": products, "until": TODAY}


def one(data, sku="A-42", lead_days=30, cover_days=30):
    return next(i for i in advise(**data, lead_days=lead_days, cover_days=cover_days) if i["sku"] == sku)


EVERY_3_DAYS = [("A-42", back, 1) for back in range(0, 90, 3)]  # 10 par mois


def test_rate_risk_and_advice():
    r = one(shop(EVERY_3_DAYS, winnipeg=5, workshop=8))
    assert (r["per_month"], r["status"], r["risk"], r["days_left"], r["confidence"]) == (10.0, "urgent", 93, 15, "good")
    assert r["send"] == 8 and r["send"] + r["make"] == needed(20) - 5  # l'atelier n'a que 8 paires : le reste est à fabriquer
    assert one(shop(EVERY_3_DAYS, winnipeg=40))["status"] == "ok"
    assert one(shop(EVERY_3_DAYS, winnipeg=40))["send"] == 0


def test_longer_delay_means_more_risk():
    data = shop(EVERY_3_DAYS, winnipeg=8)
    risks = [one(data, lead_days=d)["risk"] for d in (7, 21, 45)]
    assert risks == sorted(risks) and risks[0] < 5 and risks[2] > 90


def test_empty_shelf_is_not_zero_demand():
    """30 jours sans stock, donc sans vente : la demande n'a pas baissé pour autant."""
    sold = [s for s in EVERY_3_DAYS if s[1] >= 30]
    r = one(shop(sold, empty=30))
    assert r["status"] == "out" and r["winnipeg"] == 0 and r["send"] + r["make"] > 0
    believed_zero = one(shop(sold, winnipeg=10))["per_month"]  # mêmes ventes, mais l'étagère était pleine
    assert r["per_month"] > 0 and one(shop(sold, winnipeg=10))["status"] != "out"
    assert believed_zero == pytest.approx((0 + 20 / 90 * 30) / 2, abs=0.1)


def test_one_big_order_is_not_a_habit():
    assert one(shop(EVERY_3_DAYS + [("A-42", 5, 40)]))["per_month"] == 10.0


def test_two_sales_yesterday_are_not_a_trend():
    r = one(shop([("A-42", 1, 2)]) | {"stock": shop()["stock"].query("day >= '2026-12-29'")})
    assert r["per_month"] <= 5 and r["confidence"] == "low"


def test_sizes_share_the_rhythm_of_their_model():
    sold = [("A-42", back, 1) for back in range(0, 90, 3)] + [("A-43", 80, 1)]
    data = shop(sold, skus=("A-42", "A-43"))
    assert one(data, "A-42")["per_month"] > 9 and 0 < one(data, "A-43")["per_month"] < 1


def test_dormant_inactive_and_impossible_stock():
    r = one(shop(winnipeg=4, workshop=5))
    assert (r["status"], r["send"], r["make"], r["risk"], r["days_left"]) == ("dormant", 0, 0, 0, None)
    assert advise(**shop(active=False), lead_days=30, cover_days=30) == []
    assert one(shop(EVERY_3_DAYS, winnipeg=-2))["winnipeg"] == 0


def test_accuracy_uses_only_the_past():
    regular = shop([("A-42", back, 1) for back in range(0, 300, 3)], winnipeg=20)
    r = accuracy(**regular)
    assert r["error_by_size"] < 2 and len(r["periods"]) == 6
    assert accuracy(**shop(EVERY_3_DAYS)) is None and accuracy(**shop()) is None


async def test_on_18_months(monkeypatch):
    monkeypatch.setattr(settings, "datavision_db", "entrainement")
    async with SessionLocal() as session:
        await fill(session, TODAY)
        r = await forecast.forecast(session, TODAY, 21, 30)
        past = accuracy(**await forecast.load(session, TODAY), until=TODAY)
    assert len(r["items"]) == 26 and not r["stock_is_old"] and any(i["status"] == "out" for i in r["items"])
    assert all(i["send"] <= i["workshop"] for i in r["items"])
    assert past["error_by_size"] < past["error_simple_method"]  # sinon, notre méthode ne servirait à rien


async def test_routes(client, auth):
    headers = await auth("lecteur")
    r = await client.get("/api/forecast", headers=headers)
    assert r.status_code == 200 and r.json()["items"] == [] and r.json()["lead_days"] == 21
    assert (await client.get("/api/forecast/accuracy", headers=headers)).json() is None
    assert (await client.get("/api/forecast", headers=headers, params={"lead_days": 0})).status_code == 422
    assert (await client.get("/api/forecast")).status_code == 401


async def test_routes_with_articles_without_size(client, auth, monkeypatch):
    """Un sac n'a pas de taille, et parfois pas de nom anglais : l'API doit quand même répondre, dans les deux langues."""
    monkeypatch.setattr(settings, "datavision_db", "entrainement")
    async with SessionLocal() as session:
        await fill(session, analytics.today())
        await session.execute(text("UPDATE products SET name_en = NULL WHERE model_code = 'KRIBI'"))
        await session.commit()
    for language in ("fr", "en"):
        await client.patch("/api/users/3", headers=await auth("admin"), json={"language": language})
        r = await client.get("/api/forecast", headers=await auth("lecteur"))
        assert r.status_code == 200, r.text
        bag = next(i for i in r.json()["items"] if i["sku"] == "KRIBI-TU")
        assert bag["size"] is None and bag["name"] == "Sac Kribi"
    past = (await client.get("/api/forecast/accuracy", headers=await auth("lecteur"))).json()
    assert len(past["periods"]) == 12
