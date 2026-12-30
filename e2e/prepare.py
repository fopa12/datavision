"""Remplit la base d'entraînement et crée deux comptes d'essai. Lancé par GitHub, depuis le dossier backend."""
import asyncio
import os

from app.config import settings
from app.database import SessionLocal, engine
from app.models import Role, User
from app.practice import fill
from app.security import hash_password
from app.services import quality
from app.services.analytics import today


async def main():
    if not settings.practice or not settings.database_url.split("?")[0].endswith("_e2e"):
        raise SystemExit("ARRÊT : cette commande vide la base. Son nom doit se terminer par _e2e.")
    async with SessionLocal() as session:
        await fill(session, today())
        await quality.run_check(session)
        for name, role in (("admin", Role.ADMIN), ("lecteur", Role.VIEWER)):
            session.add(User(email=f"{name}@essai.ca", full_name=f"Essai {name}", role=role, hashed_password=hash_password(os.environ["E2E_PASSWORD"])))
        await session.commit()
    await engine.dispose()


asyncio.run(main())
