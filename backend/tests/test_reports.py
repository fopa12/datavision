"""Rapports PDF : les chiffres figés, la langue, et le contenu réel du fichier."""
import io
from datetime import date

import pytest
from pypdf import PdfReader
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal
from app.practice import fill
from app.services import analytics, report_pdf
from app.services.report_pdf import day, default_title, money, percent
from tests.test_analytics import shop  # noqa: F401

DECEMBER = {"start": "2026-12-01", "end": "2026-12-30"}


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(analytics, "today", lambda: date(2026, 12, 30))


def words(content: bytes) -> str:
    pages = PdfReader(io.BytesIO(content)).pages
    return " ".join(" ".join(p.extract_text() for p in pages).replace("\u00a0", " ").split())


def test_formats_of_each_language():
    assert money("1234.5", "fr").replace("\u00a0", " ") == "1 234,50 $" and money("1234.5", "en") == "$1,234.50"
    assert money("-3", "en") == "-$3.00" and percent(None, "fr") == "" and percent(12.3, "en") == "12.3%"
    assert day("2026-12-01", "fr") == "1er décembre 2026" and day("2026-12-01", "en") == "December 1, 2026"
    assert default_title(date(2026, 12, 1), date(2026, 12, 30), "fr") == "Rapport de ventes, décembre 2026"
    assert default_title(date(2026, 11, 1), date(2026, 12, 30), "en") == "Sales report"


async def create(client, headers, **changes):
    r = await client.post("/api/reports", headers=headers, json=DECEMBER | changes)
    assert r.status_code == 201, r.text
    return r.json()


async def pdf(client, headers, report_id, **params):
    r = await client.get(f"/api/reports/{report_id}/pdf", headers=headers, params=params)
    assert r.status_code == 200 and r.content.startswith(b"%PDF"), r.text[:300]
    return r


async def test_one_report_two_languages(client, auth, shop):  # noqa: F811
    report = await create(client, await auth("analyste"))
    assert report["title"] == "Rapport de ventes, décembre 2026"
    fr = await pdf(client, await auth("lecteur"), report["id"])
    en = await pdf(client, await auth("lecteur"), report["id"], lang="en")
    assert "600,00 $" in words(fr.content) and "Sac Kribi" in words(fr.content) and "+200,0 %" in words(fr.content)
    assert "$600.00" in words(en.content) and "Kribi bag" in words(en.content) and "Sales report, December 2026" in words(en.content)
    assert 'filename="report-2026-12-01-2026-12-30-en.pdf"' in en.headers["content-disposition"]
    assert "FICTIVES" not in words(fr.content)


async def test_figures_are_frozen(client, auth, shop):  # noqa: F811
    headers = await auth("analyste")
    before = await create(client, headers)
    async with SessionLocal() as session:
        await session.execute(text("UPDATE sales SET status = 'cancelled'"))
        await session.commit()
    after = await create(client, headers)
    assert "600,00 $" in words((await pdf(client, headers, before["id"])).content)
    assert "Aucune vente pendant cette période" in words((await pdf(client, headers, after["id"])).content)


async def test_chosen_title_stays(client, auth):
    headers = await auth("analyste")
    report = await create(client, headers, title="  Réunion du 5 janvier – « bilan » 日本 ")
    assert report["title"] == "Réunion du 5 janvier – « bilan » 日本"
    assert "Réunion du 5 janvier" in words((await pdf(client, headers, report["id"], lang="en")).content)  # caractère inconnu : pas de plantage


async def test_roles_list_and_delete(client, auth):
    analyst, viewer = await auth("analyste"), await auth("lecteur")
    assert (await client.post("/api/reports", headers=viewer, json=DECEMBER)).status_code == 403
    report = await create(client, analyst)
    assert [r["id"] for r in (await client.get("/api/reports", headers=viewer)).json()] == [report["id"]]
    url = f"/api/reports/{report['id']}"
    assert (await client.get(url + "/pdf")).status_code == 401
    assert (await client.delete(url, headers=viewer)).status_code == 403
    assert (await client.delete(url, headers=analyst)).status_code == 204
    assert (await client.get(url + "/pdf", headers=viewer)).status_code == 404


@pytest.mark.parametrize("change", [{"end": "2027-01-15"}, {"start": "2026-12-31"}, {"language": "es"}, {"start": "1900-01-01"}])
async def test_bad_period_or_language_refused(client, auth, change):
    assert (await client.post("/api/reports", headers=await auth("analyste"), json=DECEMBER | change)).status_code == 422


@pytest.mark.parametrize("start", ["2026-12-30", "2026-12-01", "2026-07-01", "2025-07-01"])
async def test_every_length_of_period(client, auth, monkeypatch, start):
    """Un jour, un mois, six mois, 18 mois : deux pages, et la mention « données fictives » partout."""
    monkeypatch.setattr(settings, "datavision_db", "entrainement")
    async with SessionLocal() as session:
        await fill(session, date(2026, 12, 30))
    report = await create(client, await auth("analyste"), start=start)
    content = (await pdf(client, await auth("lecteur"), report["id"])).content
    pages = PdfReader(io.BytesIO(content)).pages
    assert len(pages) == 2 and all("FICTIVES" in p.extract_text() for p in pages)


def test_key_points_are_singular_when_needed():
    figures = {"overview": {"now": {"orders": 1, "profit": "0"}, "changes": None}, "models": [{"profit": "0", "label_fr": "A", "label_en": "A"}],
               "loyalty": {"segments": []}, "stock": {"count": 1, "revenue_at_risk": "10"}, "quality": {"to_check": 1}}
    assert [p.split(" à ")[0][:15] for p in report_pdf.key_points(figures, "fr")] == ["1 taille risque", "1 point reste"]
