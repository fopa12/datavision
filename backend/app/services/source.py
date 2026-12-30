"""
Ce que toutes les mises à jour ont en commun : demander des données signées, les enregistrer sans doublon,
et garder une trace de chaque passage, réussi ou non.
"""
import hashlib
import hmac
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import func, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import RunStatus, SyncRun

PATH = "/api/integrations/datavision/export"
TIMEOUT_SECONDS = 20
BATCH = 1000
LOCK = 20270104  # verrou PostgreSQL : une seule mise à jour à la fois


class SyncError(Exception):
    """Problème expliqué en clair, à montrer à l'utilisateur."""


@dataclass
class Source:
    """Une application que l'on interroge."""
    name: str    # stockmaster, clientflow
    label: str   # StockMaster, ClientFlow
    url: str
    secret: str
    kinds: tuple[str, ...]


def local_day(iso: str) -> date:
    """Le jour à Winnipeg, pas en UTC : une vente à 22 h compte pour le soir même."""
    return datetime.fromisoformat(iso).astimezone(ZoneInfo(settings.business_timezone)).date()


def sign(secret: str, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


async def fetch(client: httpx.AsyncClient, source: Source, kind: str) -> list[dict]:
    """Lit toutes les pages d'un type de données."""
    items, cursor = [], 0
    while cursor is not None:
        body, stamp = json.dumps({"kind": kind, "cursor": cursor}).encode(), str(int(time.time()))
        try:
            r = await client.post(source.url.rstrip("/") + PATH, content=body, headers={
                "Content-Type": "application/json", "X-DataVision-Timestamp": stamp,
                "X-DataVision-Signature": sign(source.secret, stamp, body)})
        except httpx.HTTPError as err:
            raise SyncError(f"{source.label} ne répond pas ({type(err).__name__}). Est-il démarré ?")
        if r.status_code != 200:
            reasons = {401: "signature refusée : le secret n'est pas le même des deux côtés",
                       404: f"{source.label} n'a pas encore l'export : redémarre-le avec les nouveaux fichiers",
                       503: f"lien non configuré dans {source.label}"}
            raise SyncError(f"{source.label} a répondu {r.status_code} : {reasons.get(r.status_code, 'erreur inattendue')}")
        page = r.json()
        items += page["items"]
        cursor = page["next_cursor"]
    return items


async def upsert(session: AsyncSession, model, rows: list[dict], key: list[str], keep: tuple[str, ...] = (),
                 fill: tuple[str, ...] = ()) -> None:
    """
    Ajoute les nouvelles lignes et remplace celles qui existent déjà.
    keep : colonnes jamais remplacées. fill : complétées seulement si elles sont vides.
    """
    for start in range(0, len(rows), BATCH):
        query = insert(model).values(rows[start:start + BATCH])
        changes = {name: query.excluded[name] for name in rows[0] if name not in key and name not in keep}
        changes |= {name: func.coalesce(getattr(model, name), query.excluded[name]) for name in fill}
        if hasattr(model, "updated_at"):
            changes["updated_at"] = func.now()
        await session.execute(query.on_conflict_do_update(index_elements=key, set_=changes))


async def run_sync(session: AsyncSession, source: Source, save: Callable[..., Awaitable[None]],
                   transport: httpx.AsyncBaseTransport | None = None) -> SyncRun:
    """
    1. Lit tout AVANT de toucher à la base. 2. Enregistre tout dans une seule transaction.
    Une mise à jour est complète, ou elle n'a pas eu lieu.
    """
    run = SyncRun(source=source.name, status=RunStatus.RUNNING)
    session.add(run)
    await session.commit()
    run_id = run.id
    try:
        if settings.practice:
            raise SyncError("Base d'entraînement : les vraies données n'y entrent jamais")
        if not source.url or not source.secret:
            raise SyncError(f"Lien non configuré. Lance d'abord : python connect_{source.name}.py")
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
            data = {kind: await fetch(client, source, kind) for kind in source.kinds}
        await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK})
        await save(session, run, **data)
        run.status = RunStatus.OK
    except Exception as err:
        await session.rollback()  # rien n'est enregistré à moitié
        run = await session.get(SyncRun, run_id, populate_existing=True)
        run.status = RunStatus.FAILED
        run.message = str(err) if isinstance(err, SyncError) else f"Erreur inattendue : {type(err).__name__}"
        if not isinstance(err, SyncError):
            print(f"[SYNC {source.name}] {type(err).__name__} : {err}")
    run.finished_at = datetime.now(timezone.utc)
    await session.commit()
    return run
