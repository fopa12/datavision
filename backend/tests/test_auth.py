"""Connexion, rôles et gestion des utilisateurs."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.config import settings
from tests.conftest import PASSWORD

NEW = {"email": "awa@test.ca", "full_name": "Awa Diallo", "password": "Bonjour2026"}


async def try_login(client, email, password=PASSWORD, ip="1.1.1.1"):
    return await client.post("/api/auth/login", data={"username": email, "password": password},
                             headers={"X-Forwarded-For": ip})


async def test_login_and_me(client, auth):
    r = await client.get("/api/auth/me", headers=await auth("lecteur"))
    assert r.status_code == 200
    assert r.json()["role"] == "viewer"
    assert "hashed_password" not in r.json()


async def test_login_ignores_email_case(client):
    assert (await try_login(client, " Admin@TEST.ca ")).status_code == 200


async def test_same_message_for_unknown_email_and_wrong_password(client):
    unknown = await try_login(client, "personne@test.ca")
    wrong = await try_login(client, "admin@test.ca", "faux-mot-de-passe")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


async def test_blocked_after_5_failures_even_with_right_password(client):
    for _ in range(5):
        assert (await try_login(client, "admin@test.ca", "faux")).status_code == 401
    r = await try_login(client, "admin@test.ca")
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    assert (await try_login(client, "analyste@test.ca")).status_code == 200  # les autres ne sont pas bloqués


async def test_blocked_after_20_failures_from_same_ip(client):
    for i in range(20):
        await try_login(client, f"inconnu{i}@test.ca", "faux", ip="9.9.9.9")
    assert (await try_login(client, "admin@test.ca", ip="9.9.9.9")).status_code == 429
    assert (await try_login(client, "admin@test.ca", ip="8.8.8.8")).status_code == 200


@pytest.mark.parametrize("method,path", [("GET", "/api/auth/me"), ("GET", "/api/users"), ("POST", "/api/users")])
async def test_no_token_no_access(client, method, path):
    assert (await client.request(method, path)).status_code == 401


@pytest.mark.parametrize("key,delta", [("mauvaise-cle-mauvaise-cle-mauvaise-cle", 60), (None, -60)])
async def test_forged_or_expired_token_refused(client, key, delta):
    token = jwt.encode({"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(minutes=delta)},
                       key or settings.secret_key, algorithm="HS256")
    r = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


@pytest.mark.parametrize("name", ["analyste", "lecteur"])
async def test_only_admin_manages_users(client, auth, name):
    headers = await auth(name)
    assert (await client.get("/api/users", headers=headers)).status_code == 403
    assert (await client.post("/api/users", headers=headers, json=NEW)).status_code == 403
    assert (await client.patch("/api/users/3", headers=headers, json={"role": "admin"})).status_code == 403


async def test_create_user_then_login(client, auth):
    r = await client.post("/api/users", headers=await auth("admin"), json=NEW)
    assert r.status_code == 201
    assert r.json()["role"] == "viewer"  # le rôle le plus limité par défaut
    assert (await try_login(client, NEW["email"], NEW["password"])).status_code == 200


async def test_duplicate_email_refused(client, auth):
    r = await client.post("/api/users", headers=await auth("admin"), json=NEW | {"email": "ANALYSTE@test.ca"})
    assert r.status_code == 409


@pytest.mark.parametrize("change", [
    {"email": "pas-un-email"}, {"password": "court"}, {"password": "é" * 40}, {"role": "patron"}, {"language": "es"},
])
async def test_invalid_user_refused(client, auth, change):
    r = await client.post("/api/users", headers=await auth("admin"), json=NEW | change)
    assert r.status_code == 422


async def test_disabled_user_is_out_immediately(client, auth):
    viewer = await auth("lecteur")
    r = await client.patch("/api/users/3", headers=await auth("admin"), json={"is_active": False})
    assert r.status_code == 200
    assert (await client.get("/api/auth/me", headers=viewer)).status_code == 401
    assert (await try_login(client, "lecteur@test.ca")).status_code == 403


async def test_admin_cannot_lock_himself_out(client, auth):
    admin = await auth("admin")
    for change in ({"is_active": False}, {"role": "viewer"}):
        assert (await client.patch("/api/users/1", headers=admin, json=change)).status_code == 400


async def test_password_change_closes_other_sessions(client, auth):
    old = await auth("lecteur")
    url = "/api/auth/me/password"
    bad = await client.post(url, headers=old, json={"current_password": "faux", "new_password": "Nouveau2026"})
    assert bad.status_code == 400
    ok = await client.post(url, headers=old, json={"current_password": PASSWORD, "new_password": "Nouveau2026"})
    assert ok.status_code == 200
    assert (await client.get("/api/auth/me", headers=old)).status_code == 401
    new = {"Authorization": f"Bearer {ok.json()['access_token']}"}
    assert (await client.get("/api/auth/me", headers=new)).status_code == 200
    assert (await try_login(client, "lecteur@test.ca")).status_code == 401


async def test_health(client):
    r = await client.get("/api/health")
    assert r.json() == {"status": "ok", "database": "ok"}
