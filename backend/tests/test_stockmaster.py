"""Mise à jour depuis StockMaster, avec un faux StockMaster : aucun appel réseau."""
import copy
import json

import httpx
import pytest
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal
from app.services import stockmaster
from app.services.source import sign

KEY = "a" * 64
PRODUCTS = [{"sku": "BONANJO-42", "model_code": "BONANJO", "name": "Bonanjo", "name_en": "Bonanjo", "category": "Mocassins",
             "category_en": "Loafers", "size": "42", "cost_price": "45.00", "sale_price": "124.99", "reorder_level": 2,
             "is_active": True}]
SALES = [
    {"sale_ref": "SM-2026-00001", "order_ref": None, "sold_at": "2026-12-28T18:00:00+00:00", "channel": "store",
     "status": "confirmed", "province": "MB", "customer_key": KEY,
     "lines": [{"line_no": 1, "sku": "BONANJO-42", "quantity": 2, "unit_price": "124.99", "unit_cost": "45.00"}]},
    # 3 h du matin en UTC le 30 = 22 h le 29 à Winnipeg
    {"sale_ref": "SM-2026-00002", "order_ref": "ATK-0022", "sold_at": "2026-12-30T03:00:00+00:00", "channel": "online",
     "status": "confirmed", "province": "QC", "customer_key": KEY,
     "lines": [{"line_no": 1, "sku": "BONANJO-42", "quantity": 1, "unit_price": "124.99", "unit_cost": "45.00"}]},
]
STOCK = [{"sku": "BONANJO-42", "warehouse": "WPG", "quantity": 7, "reserved": 1}]


@pytest.fixture
def fake():
    """Un faux StockMaster, que chaque test peut modifier. Il vérifie la signature et envoie une ligne par page."""
    data = copy.deepcopy({"products": PRODUCTS, "sales": SALES, "stock": STOCK})
    data["status"] = 200

    def answer(request: httpx.Request) -> httpx.Response:
        stamp = request.headers["X-DataVision-Timestamp"]
        good = sign("secret-de-test-stockmaster", stamp, request.content)
        if data["status"] != 200 or request.headers["X-DataVision-Signature"] != good:
            return httpx.Response(data["status"] if data["status"] != 200 else 401)
        ask = json.loads(request.content)
        items, at = data[ask["kind"]], ask["cursor"]
        return httpx.Response(200, json={"items": items[at:at + 1], "next_cursor": at + 1 if at + 1 < len(items) else None})

    data["transport"] = httpx.MockTransport(answer)
    return data


async def run(fake):
    async with SessionLocal() as session:
        return await stockmaster.sync(session, transport=fake["transport"])


async def value(query):
    async with SessionLocal() as session:
        return await session.scalar(text(query))


async def test_everything_arrives(fake):
    r = await run(fake)
    assert (r.status, r.rows_read, r.rows_saved, r.rows_rejected) == ("ok", 4, 4, 0)
    assert str(await value("SELECT sum(revenue) FROM sales")) == "374.97"
    assert str(await value("SELECT sum(profit) FROM sales")) == "239.97"
    assert await value("SELECT count(*) FROM customers") == 1  # la même personne, en boutique puis en ligne
    assert await value("SELECT province FROM customers") == "QC"
    assert await value("SELECT quantity FROM stock_snapshots") == 7


async def test_running_twice_never_duplicates(fake):
    await run(fake)
    await run(fake)
    assert await value("SELECT count(*) FROM sales") == 2
    assert await value("SELECT count(*) FROM stock_snapshots") == 1


async def test_day_is_the_day_in_winnipeg(fake):
    await run(fake)
    assert str(await value("SELECT day FROM sales WHERE sale_ref = 'SM-2026-00002'")) == "2026-12-29"


async def test_later_cancellation_is_taken_into_account(fake):
    await run(fake)
    fake["sales"][0]["status"] = "cancelled"
    await run(fake)
    assert await value("SELECT count(*) FROM sales WHERE status = 'confirmed'") == 1


async def test_unknown_article_is_rejected_and_reported(fake):
    fake["sales"][1]["lines"][0]["sku"] = "FANTOME-40"
    r = await run(fake)
    assert (r.status, r.rows_saved, r.rows_rejected) == ("ok", 3, 1)
    assert await value("SELECT rule FROM quality_issues") == "unknown_sku"


async def test_date_out_of_calendar_is_rejected(fake):
    fake["sales"][0]["sold_at"] = "1970-01-01T12:00:00+00:00"
    assert (await run(fake)).rows_rejected == 1


@pytest.mark.parametrize("status,words", [(401, "secret"), (404, "redémarre"), (503, "non configuré"), (500, "inattendue")])
async def test_failure_is_explained_and_saves_nothing(fake, status, words):
    fake["status"] = status
    r = await run(fake)
    assert r.status == "failed" and words in r.message and r.finished_at
    assert await value("SELECT count(*) FROM products") == 0


async def test_error_in_the_middle_undoes_everything(fake):
    fake["stock"][0]["quantity"] = "beaucoup"
    assert (await run(fake)).status == "failed"
    assert await value("SELECT count(*) FROM sales") == 0


async def test_empty_stockmaster(fake):
    fake.update(products=[], sales=[], stock=[])
    assert (await run(fake)).status == "ok"


async def test_not_configured(fake, monkeypatch):
    monkeypatch.setattr(settings, "stockmaster_secret", "")
    assert "connect_stockmaster" in (await run(fake)).message


async def test_roles(client, auth, monkeypatch, fake):
    real = stockmaster.sync
    monkeypatch.setattr(stockmaster, "sync", lambda session: real(session, transport=fake["transport"]))
    assert (await client.post("/api/sync/stockmaster", headers=await auth("lecteur"))).status_code == 403
    r = await client.post("/api/sync/stockmaster", headers=await auth("analyste"))
    assert r.status_code == 200 and r.json()["rows_saved"] == 4
    runs = (await client.get("/api/sync/runs", headers=await auth("lecteur"))).json()
    assert len(runs) == 1
    assert (await client.get(f"/api/sync/runs/{runs[0]['id']}/issues", headers=await auth("lecteur"))).json() == []
    assert (await client.get("/api/sync/runs")).status_code == 401
