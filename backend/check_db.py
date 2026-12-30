"""Vérifie la base de DataVision (lecture seule) : python check_db.py"""
import asyncio

from sqlalchemy import text

from app.database import engine
from app.models import Base

GROUPS = {
    "Dimensions": ("dates", "products", "customers"),
    "Faits": ("sales", "stock_snapshots", "deals"),
    "Suivi": ("sync_runs", "quality_issues"),
    "Fichiers": ("datasets", "dataset_files", "reports"),
    "Comptes": ("users", "login_attempts"),
}


async def main():
    async with engine.connect() as conn:
        found = set(await conn.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")))
        missing = sorted(set(Base.metadata.tables) - found)
        if missing:
            raise SystemExit("Il manque des tables : " + ", ".join(missing) + "\nLance d'abord : alembic upgrade head")
        for title, tables in GROUPS.items():
            print(f"\n{title}")
            for name in tables:
                print(f"  {name:<16} {await conn.scalar(text(f'SELECT count(*) FROM {name}')):>6} ligne(s)")
        first, last = (await conn.execute(text("SELECT min(day), max(day) FROM dates"))).one()
    await engine.dispose()
    print(f"\nCalendrier : du {first} au {last}")
    print(f"TOUT EST BON : {len(Base.metadata.tables)} tables prêtes.")


asyncio.run(main())
