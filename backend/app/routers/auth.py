from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user, require_roles
from app.models import Role, User
from app.security import DUMMY_HASH, create_access_token, hash_password, password_problem, verify_password
from app.services.login_guard import check_not_blocked, clear_failures, client_ip, record_failure

router = APIRouter(tags=["Authentification et utilisateurs"])


# ---------- Schémas ----------

def _valid_password(value: str) -> str:
    if problem := password_problem(value):
        raise ValueError(problem)
    return value


NewPassword = Annotated[str, AfterValidator(_valid_password)]
FullName = Annotated[str, Field(min_length=2, max_length=150)]
Language = Annotated[str, Field(pattern="^(fr|en)$")]


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: Role
    language: str
    is_active: bool


class UserCreate(BaseModel):
    email: EmailStr
    full_name: FullName
    password: NewPassword
    role: Role = Role.VIEWER
    language: Language = "fr"


class UserUpdate(BaseModel):
    full_name: FullName | None = None
    role: Role | None = None
    language: Language | None = None
    is_active: bool | None = None
    new_password: NewPassword | None = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: NewPassword


# ---------- Connexion ----------

@router.post("/auth/login", response_model=Token)
async def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_session),
):
    """Le champ « username » reçoit l'adresse e-mail. 5 échecs en 15 minutes bloquent le compte (429)."""
    email = form.username.lower().strip()[:255]
    ip = client_ip(request)
    await check_not_blocked(session, email, ip)

    user = await session.scalar(select(User).where(func.lower(User.email) == email))
    # Même message et même durée que le compte existe ou non : on ne révèle pas quels e-mails sont inscrits
    password_ok = verify_password(form.password, user.hashed_password if user else DUMMY_HASH)
    if not user or not password_ok:
        await record_failure(session, email, ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou mot de passe incorrect")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Compte désactivé")
    await clear_failures(session, email)
    return Token(access_token=create_access_token(user.id, user.hashed_password))


@router.get("/auth/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


@router.post("/auth/me/password", response_model=Token)
async def change_my_password(
    data: PasswordChange,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Déconnecte toutes les autres sessions. Renvoie un nouveau jeton pour rester connecté ici."""
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe actuel incorrect")
    user.hashed_password = hash_password(data.new_password)
    await session.commit()
    return Token(access_token=create_access_token(user.id, user.hashed_password))


# ---------- Gestion des utilisateurs (admin) ----------

@router.get("/users", response_model=list[UserOut])
async def list_users(
    _: User = Depends(require_roles(Role.ADMIN)),
    session: AsyncSession = Depends(get_session),
):
    return (await session.scalars(select(User).order_by(User.full_name))).all()


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreate,
    _: User = Depends(require_roles(Role.ADMIN)),
    session: AsyncSession = Depends(get_session),
):
    email = data.email.lower()
    if await session.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cet e-mail est déjà utilisé")
    user = User(
        email=email, full_name=data.full_name, role=data.role,
        language=data.language, hashed_password=hash_password(data.password),
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    data: UserUpdate,
    admin: User = Depends(require_roles(Role.ADMIN)),
    session: AsyncSession = Depends(get_session),
):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utilisateur introuvable")
    changes = data.model_dump(exclude_none=True)

    # Garde-fou : l'admin ne peut pas se bloquer lui-même
    if user.id == admin.id and (changes.get("is_active") is False or changes.get("role", Role.ADMIN) != Role.ADMIN):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tu ne peux pas retirer tes propres droits d'admin")

    if "new_password" in changes:
        user.hashed_password = hash_password(changes.pop("new_password"))
    for field, value in changes.items():
        setattr(user, field, value)
    await session.commit()
    return user
