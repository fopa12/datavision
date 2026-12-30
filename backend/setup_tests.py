"""
Prépare la base de tests (à lancer une seule fois) : python setup_tests.py
Crée la base « datavision_test », séparée de la vraie, et l'ajoute au fichier .env.
"""
import asyncio
import os
from pathlib import Path

import asyncpg
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

ENV = Path(__file__).resolve().parent / ".env"
DB = "datavision_test"


async def main():
    if os.environ.get("DATABASE_URL"):
        raise SystemExit("ARRÊT : ferme ce terminal et ouvres-en un nouveau (variable DATABASE_URL présente).")
    values = dotenv_values(ENV)
    if not values.get("DATABASE_URL"):
        raise SystemExit("ARRÊT : pas de DATABASE_URL dans .env. Lance d'abord setup_env.py.")
    url = make_url(values["DATABASE_URL"])
    if url.host not in ("127.0.0.1", "localhost"):
        raise SystemExit("ARRÊT : le .env pointe vers une base en ligne. Je ne touche à rien.")
    conn = await asyncpg.connect(host=url.host, port=url.port or 5432, user=url.username,
                                 password=url.password, database=url.database, ssl=False, timeout=15)
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", DB):
            await conn.execute(f'CREATE DATABASE "{DB}"')
    finally:
        await conn.close()
    if not values.get("TEST_DATABASE_URL"):
        test_url = url.set(database=DB).render_as_string(hide_password=False)
        text = ENV.read_text(encoding="utf-8")
        ENV.write_text(text.rstrip("\n") + f"\nTEST_DATABASE_URL={test_url}\n", encoding="utf-8")
    print("Base de tests prête : lance maintenant  pytest")


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
