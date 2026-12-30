"""Mots de passe (bcrypt) et jetons de connexion (JWT)."""
import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import settings

ALGORITHM = "HS256"
MIN_PASSWORD = 8
MAX_PASSWORD_BYTES = 72  # limite de bcrypt : un « é » compte pour 2 octets


def password_problem(password: str) -> str | None:
    """Renvoie ce qui ne va pas dans un nouveau mot de passe, ou None s'il convient."""
    if len(password) < MIN_PASSWORD:
        return f"Mot de passe trop court ({MIN_PASSWORD} caractères minimum)"
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return f"Mot de passe trop long ({MAX_PASSWORD_BYTES} octets maximum)"
    return None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


# Comparé quand l'e-mail est inconnu : la réponse prend le même temps, on ne devine pas qui est inscrit
DUMMY_HASH = hash_password("aucun-compte")


def password_mark(hashed_password: str) -> str:
    """Empreinte courte placée dans le jeton : changer de mot de passe déconnecte toutes les sessions."""
    return hashlib.sha256(hashed_password.encode()).hexdigest()[:16]


def create_access_token(user_id: int, hashed_password: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "pwd": password_mark(hashed_password),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM], options={"require": ["sub", "exp"]})
    except jwt.PyJWTError:
        return None


def token_matches(payload: dict, hashed_password: str) -> bool:
    return hmac.compare_digest(str(payload.get("pwd", "")), password_mark(hashed_password))
