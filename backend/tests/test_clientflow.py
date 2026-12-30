"""Mise à jour depuis ClientFlow, avec un faux ClientFlow : aucun appel réseau."""
import json

import httpx
import pytest
from sqlalchemy import text

from app.database import SessionLocal
from app.services import clientflow
from app.services.source import sign
from tests.test_stockmaster import KEY, fake, run as run_stockmaster  # noqa: F401

OTHER = "b" * 64


def deal(source_id=1, **changes):
    return {"source_id": source_id, "customer_key": KEY, "stage": "proposal", "amount": "2000.00",
            "opened_at": "2026-12-20T18:00:00+00:00", "closed_at": None, "lost_reason": None} | changes


@pytest.fixture
def crm():
    data = {"customers": [
        {"customer_key": KEY, "province": "ON", "language": "fr", "created_at": "2026-12-01T18:00:00+00:00"},
        {"customer_key": OTHER, "province": "BC", "language": "en", "created_at": "2026-12-02T18:00:00+00:00"},
    ], "deals": [deal(1), deal(2, customer_key=None, stage="lost", closed_at="2026-12-28T18:00:00+00:00", lost_reason="price")]}

    def answer(request):
        stamp = request.headers["X-DataVision-Timestamp"]
        if request.headers["X-DataVision-Signature"] != sign("secret-de-test-clientflow", stamp, request.content):
            return httpx.Response(401)
        return httpx.Response(200, json={"items": data[json.loads(request.content)["kind"]], "next_cursor": None})

    data["transport"] = httpx.MockTransport(answer)
    return data


async def run(crm):
    async with SessionLocal() as session:
        return await clientflow.sync(session, transport=crm["transport"])


async def rows(query):
    async with SessionLocal() as session:
        return [tuple(r) for r in await session.execute(text(query))]


async def test_everything_arrives_once(crm):
    await run(crm)
    r = await run(crm)
    assert (r.status, r.source, r.rows_read, r.rows_rejected) == ("ok", "clientflow", 4, 0)
    assert await rows("SELECT stage, lost_reason FROM deals ORDER BY source_id") == [("proposal", None), ("lost", "price")]
    assert await rows("SELECT count(*) FROM customers") == [(2,)]


@pytest.mark.parametrize("crm_first", [True, False])
async def test_same_person_in_both_apps(crm, fake, crm_first):  # noqa: F811
    """Quel que soit l'ordre : une seule personne, la province de ses achats, la langue du CRM."""
    if crm_first:
        await run(crm)
    await run_stockmaster(fake)
    await run(crm)
    await run_stockmaster(fake)
    assert await rows(f"SELECT province, language, first_seen_on::text FROM customers WHERE customer_key = '{KEY}'") \
        == [("QC", "fr", "2026-12-28")]
    assert await rows("SELECT count(*) FROM customers") == [(2,)]


async def test_unknown_province_never_erases_a_known_one(crm, fake):  # noqa: F811
    await run(crm)
    for sale in fake["sales"]:
        sale["province"] = None
    await run_stockmaster(fake)
    assert await rows(f"SELECT province FROM customers WHERE customer_key = '{KEY}'") == [("ON",)]


async def test_what_is_deleted_in_the_crm_disappears(crm, fake):  # noqa: F811
    await run_stockmaster(fake)
    await run(crm)
    crm["customers"].clear()
    crm["deals"].pop(0)
    await run(crm)
    assert await rows("SELECT customer_key FROM customers") == [(KEY,)]  # gardé : il a des achats
    assert await rows("SELECT source_id FROM deals") == [(2,)]


async def test_date_out_of_calendar_is_reported(crm):
    crm["deals"][0]["opened_at"] = "1990-01-01T12:00:00+00:00"
    assert (await run(crm)).rows_rejected == 1
    assert await rows("SELECT rule FROM quality_issues") == [("date_out_of_range",)]


async def test_unknown_source_refused(client, auth):
    assert (await client.post("/api/sync/facebook", headers=await auth("admin"))).status_code == 422
