"""
Prépare DataVision sur ce PC (à lancer une fois) : python setup_env.py
Reprend la connexion locale de StockMaster, crée la base « datavision » et écrit le fichier .env.
Aucun mot de passe n'est demandé ni affiché. La base de StockMaster n'est pas modifiée.
"""
import asyncio
import os
import secrets
from pathlib import Path

import asyncpg
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parent
ENV = BACKEND / ".env"
STOCKMASTER_ENV = BACKEND.parent.parent / "stockmaster" / "backend" / ".env"
DB = "datavision"


async def main():
    if os.environ.get("DATABASE_URL"):
        raise SystemExit("ARRÊT : ce terminal contient une variable DATABASE_URL. Ferme-le, ouvres-en un nouveau, puis relance.")
    if ENV.exists():
        raise SystemExit("Le fichier .env existe déjà : je n'y touche pas. Passe à la commande suivante.")
    if not STOCKMASTER_ENV.exists():
        raise SystemExit(f"ARRÊT : fichier introuvable : {STOCKMASTER_ENV}\n"
                         "Le dossier datavision doit être dans Documents, à côté de stockmaster.")
    raw = dotenv_values(STOCKMASTER_ENV).get("DATABASE_URL")
    if not raw:
        raise SystemExit("ARRÊT : pas de DATABASE_URL dans le .env de StockMaster.")
    url = make_url(raw.strip())
    if url.host not in ("127.0.0.1", "localhost"):
        raise SystemExit("ARRÊT : le .env de StockMaster pointe vers une base en ligne. Je ne touche à rien.")
    try:
        conn = await asyncpg.connect(host="127.0.0.1", port=url.port or 5432, user=url.username, password=url.password,
                                     database=url.database, ssl=False, timeout=15)
    except Exception as err:
        raise SystemExit(f"ARRÊT : connexion impossible : {type(err).__name__} : {err}\n"
                         "PostgreSQL est peut-être arrêté. Envoie-moi ce message.")
    print("PostgreSQL   : connexion OK")
    try:
        if await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", DB):
            print("Base         : datavision existe déjà")
        else:
            await conn.execute(f'CREATE DATABASE "{DB}"')
            print("Base         : datavision créée")
    finally:
        await conn.close()
    final = url.set(drivername="postgresql+asyncpg", host="127.0.0.1", database=DB, query={"ssl": "disable"})
    ENV.write_text(f"DATABASE_URL={final.render_as_string(hide_password=False)}\n"
                   f"SECRET_KEY={secrets.token_urlsafe(48)}\n"
                   "BUSINESS_TIMEZONE=America/Winnipeg\n", encoding="utf-8")
    print("Fichier .env : créé")
    print("TOUT EST BON : lance maintenant  alembic upgrade head")


if __name__ == "__main__":
    # Boucle « Selector » : sous Windows, elle laisse voir la vraie erreur de PostgreSQL
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
