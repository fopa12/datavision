"""Dépendances FastAPI : qui est connecté, et a-t-il le droit ?"""
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models import Role, User
from app.security import decode_token, token_matches

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée, reconnecte-toi",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = decode_token(token)
    if not payload or not payload["sub"].isdigit():
        raise unauthorized
    # Le rôle est relu dans la base à chaque requête : le retirer prend effet tout de suite
    user = await session.get(User, int(payload["sub"]))
    if not user or not user.is_active or not token_matches(payload, user.hashed_password):
        raise unauthorized
    return user


async def get_language(x_language: str | None = Header(None, description="fr ou en ; sinon, la langue du compte"),
                       user: User = Depends(get_current_user)) -> str:
    """La langue affichée à l'écran. Elle passe avant celle du compte : on peut changer de langue sans modifier son profil."""
    return x_language if x_language in ("fr", "en") else user.language


def require_roles(*roles: Role):
    """Usage : user: User = Depends(require_roles(Role.ANALYST)). L'admin passe toujours."""
    async def checker(user: User = Depends(get_current_user)) -> User:
        if user.role != Role.ADMIN and user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Ton rôle ne permet pas cette action")
        return user
    return checker
