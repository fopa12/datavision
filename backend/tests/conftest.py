"""
Préparation des tests.
- Les tests utilisent une base SÉPARÉE (TEST_DATABASE_URL), jamais ta vraie base :
  elle est vidée avant chaque test. Par sécurité, son nom doit se terminer par « _test ».
- Chaque test démarre avec 3 comptes : admin, analyste, lecteur.
"""
import os
from pathlib import Path

from dotenv import dotenv_values

# Ordre de recherche : variable d'environnement (GitHub), puis ligne TEST_DATABASE_URL du fichier .env
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
TEST_DB = os.environ.get("TEST_DATABASE_URL") or dotenv_values(ENV_FILE).get("TEST_DATABASE_URL")
if not TEST_DB:
    raise RuntimeError("Base de tests absente : lance d'abord  python setup_tests.py")
if not TEST_DB.split("?")[0].rstrip("/").endswith("_test"):
    raise RuntimeError("Par sécurité, la base de test doit se terminer par _test (ex. datavision_test)")
os.environ["DATABASE_URL"] = TEST_DB  # avant d'importer l'application
os.environ["DATAVISION_DB"] = "reelle"
os.environ["SECRET_KEY"] = "cle-de-test-uniquement-jamais-en-production-0123456789"
os.environ["STOCKMASTER_URL"] = "http://stockmaster.test"  # une adresse inventée : aucun appel réel
os.environ["STOCKMASTER_SECRET"] = "secret-de-test-stockmaster"
os.environ["CLIENTFLOW_URL"] = "http://clientflow.test"
os.environ["CLIENTFLOW_SECRET"] = "secret-de-test-clientflow"

import httpx  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, Role, User  # noqa: E402
from app.security import hash_password  # noqa: E402

PASSWORD = "MotDePasse123"
PASSWORD_HASH = hash_password(PASSWORD)  # bcrypt est lent exprès : on ne hache qu'une fois
USERS = {"admin": Role.ADMIN, "analyste": Role.ANALYST, "lecteur": Role.VIEWER}


@pytest_asyncio.fixture(scope="session", autouse=True)
async def schema():
    """Crée les tables une fois pour toute la session de tests."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
        # Le calendrier est rempli par la migration : on le recrée ici, une seule fois
        await conn.execute(text("""
            INSERT INTO dates SELECT d::date, extract(year FROM d), extract(quarter FROM d), extract(month FROM d),
                   extract(week FROM d), extract(isodow FROM d), extract(isodow FROM d) >= 6
            FROM generate_series(timestamp '2024-01-01', timestamp '2035-12-31', interval '1 day') AS d"""))
    yield
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def clean_db(schema):
    """Base remise à zéro avant chaque test : les tests ne dépendent pas les uns des autres."""
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name != "dates")
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    async with SessionLocal() as s:
        for name, role in USERS.items():
            s.add(User(email=f"{name}@test.ca", full_name=name.capitalize(), role=role, hashed_password=PASSWORD_HASH))
            await s.flush()  # garde l'ordre : admin = 1, analyste = 2, lecteur = 3
        await s.commit()


@pytest_asyncio.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def auth(client):
    """await auth("lecteur") -> en-têtes de connexion pour ce compte."""
    cache = {}

    async def login(name: str) -> dict:
        if name not in cache:
            r = await client.post("/api/auth/login", data={"username": f"{name}@test.ca", "password": PASSWORD})
            assert r.status_code == 200, r.text
            cache[name] = {"Authorization": f"Bearer {r.json()['access_token']}"}
        return cache[name]

    return login
