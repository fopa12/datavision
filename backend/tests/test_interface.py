"""Ce que l'interface demande en plus : la configuration publique et la langue de l'écran."""
from datetime import date

import pandas as pd
import pytest

from app.config import settings
from app.models import RunStatus, SyncRun
from app.services import analytics, clientflow, datasets, stockmaster
from tests.test_analytics import shop  # noqa: F401


async def test_config_is_public_and_says_practice(client, monkeypatch):
    monkeypatch.setattr("app.main.today", lambda: date(2026, 12, 30))
    assert (await client.get("/api/config")).json() == {"practice": False, "today": "2026-12-30"}
    monkeypatch.setattr(settings, "datavision_db", "entrainement")
    assert (await client.get("/api/config")).json()["practice"] is True


async def test_screen_language_wins_over_account(client, auth, shop, monkeypatch):  # noqa: F811
    monkeypatch.setattr(analytics, "today", lambda: date(2026, 12, 30))
    headers = await auth("lecteur")  # compte en français

    async def names(**extra):
        r = await client.get("/api/analytics/breakdown", params={"by": "model"}, headers=headers | extra)
        return {row["label"] for row in r.json()}
    assert "Sac Kribi" in await names()
    assert "Kribi bag" in await names(**{"X-Language": "en"})
    assert "Sac Kribi" in await names(**{"X-Language": "zz"})


def test_empty_months_stay_on_the_chart():
    frame = pd.DataFrame({"Date": pd.to_datetime(["2026-01-05", "2026-01-20", "2026-04-02", None]), "Montant": [100.0, 50.0, -30.0, 7.0]})
    columns = [{"name": "Date", "type": "date"}, {"name": "Montant", "type": "number"}]

    def by(how, step="month"):
        return [(g["key"], g["value"], g["rows"]) for g in datasets.aggregate(frame, columns, "Date", "Montant", how, step, 12)]
    assert by("sum") == [("2026-01-01", 150, 2), ("2026-02-01", 0, 0), ("2026-03-01", 0, 0), ("2026-04-01", -30, 1), (None, 7, 1)]
    assert by("mean")[1] == ("2026-02-01", None, 0)  # pas de dépense : la moyenne n'existe pas, elle ne vaut pas 0
    frame.loc[0, "Date"] = pd.Timestamp("1990-01-01")
    with pytest.raises(datasets.FileError, match="Trop de périodes"):
        by("sum", "day")


async def test_nightly_update_needs_the_secret_and_survives_a_failure(client, monkeypatch):
    calls = []

    def fake(name, failed):
        async def sync(session):
            calls.append(name)
            run = SyncRun(source=name, status=RunStatus.FAILED if failed else RunStatus.OK, message=f"{name} ne répond pas" if failed else None)
            session.add(run)
            await session.commit()
            return run
        return sync
    monkeypatch.setattr(stockmaster, "sync", fake("stockmaster", True))
    monkeypatch.setattr(clientflow, "sync", fake("clientflow", False))
    assert (await client.get("/api/sync/cron")).status_code == 401  # aucun secret réglé : porte fermée
    monkeypatch.setattr(settings, "cron_secret", "secret-de-la-nuit")
    assert (await client.get("/api/sync/cron", headers={"Authorization": "Bearer autre"})).status_code == 401
    assert not calls
    r = await client.get("/api/sync/cron", headers={"Authorization": "Bearer secret-de-la-nuit"})
    assert r.status_code == 502 and r.json() == {"stockmaster": "stockmaster ne répond pas", "clientflow": "ok"}
    assert calls == ["stockmaster", "clientflow"]
    monkeypatch.setattr(stockmaster, "sync", fake("stockmaster", False))
    assert (await client.get("/api/sync/cron", headers={"Authorization": "Bearer secret-de-la-nuit"})).status_code == 200
