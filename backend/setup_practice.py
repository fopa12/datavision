"""
Prépare la base d'entraînement : python setup_practice.py
Crée la base « datavision_entrainement », ses tables et 18 mois de ventes FICTIVES.
Ta vraie base « datavision » n'est pas touchée. Peut être relancé : les données fictives sont refaites.
"""
import asyncio
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import asyncpg
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parent
ENV = BACKEND / ".env"
DB = "datavision_entrainement"


async def create_database() -> None:
    values = dotenv_values(ENV)
    if os.environ.get("DATABASE_URL"):
        raise SystemExit("ARRÊT : ce terminal contient une variable DATABASE_URL. Ferme-le, ouvres-en un nouveau, puis relance.")
    if not values.get("DATABASE_URL"):
        raise SystemExit("ARRÊT : pas de DATABASE_URL dans .env. Lance d'abord : python setup_env.py")
    url = make_url(values["DATABASE_URL"])
    if url.host not in ("127.0.0.1", "localhost"):
        raise SystemExit("ARRÊT : le .env pointe vers une base en ligne. Je ne touche à rien.")
    conn = await asyncpg.connect(host=url.host, port=url.port or 5432, user=url.username, password=url.password,
                                 database=url.database, ssl=False, timeout=15)
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", DB):
            await conn.execute(f'CREATE DATABASE "{DB}"')
    finally:
        await conn.close()
    if not values.get("PRACTICE_DATABASE_URL"):
        content = ENV.read_text(encoding="utf-8").rstrip("\n")
        ENV.write_text(f"{content}\nPRACTICE_DATABASE_URL={url.set(database=DB).render_as_string(hide_password=False)}\n", encoding="utf-8")


async def fill_database() -> None:
    from app.config import settings
    from app.database import SessionLocal, engine
    from app.practice import fill
    if make_url(settings.database_url).database != DB:
        raise SystemExit("ARRÊT : ce n'est pas la base d'entraînement. Je n'efface rien.")
    async with SessionLocal() as session:
        done = await fill(session, datetime.now(ZoneInfo(settings.business_timezone)).date())
    await engine.dispose()
    print(f"Ventes fictives : {done['ventes']} ({done['lignes']} lignes), {done['clients']} clients")
    print(f"Lignes abîmées exprès : {done['erreurs']}. À toi de les retrouver avec  python check_quality.py")


if __name__ == "__main__":
    asyncio.run(create_database(), loop_factory=asyncio.SelectorEventLoop)
    os.environ["DATAVISION_DB"] = "entrainement"
    migration = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, capture_output=True, text=True)
    if migration.returncode:
        raise SystemExit("ARRÊT : les tables n'ont pas pu être créées.\n" + migration.stderr[-800:])
    asyncio.run(fill_database())
    print('TOUT EST BON : tape  $env:DATAVISION_DB = "entrainement"  pour utiliser cette base dans ce terminal')
