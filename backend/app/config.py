import os
import zoneinfo
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Fuseaux horaires : toujours ceux du paquet « tzdata », car le Manitoba ne change plus d'heure depuis novembre 2026.
zoneinfo.reset_tzpath(to=[])

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Lit les réglages dans le fichier .env en local, ou dans les variables d'environnement de Vercel."""
    # hide_input_in_errors : un message d'erreur ne doit jamais afficher un morceau de mot de passe
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True)

    database_url: str
    # Base d'entraînement : des ventes fictives, dans une base à part. $env:DATAVISION_DB = "entrainement" pour l'utiliser.
    datavision_db: Literal["reelle", "entrainement"] = "reelle"
    practice_database_url: str = ""
    secret_key: str = "change-moi"
    access_token_expire_minutes: int = 60

    # Limite des tentatives de connexion
    login_max_failures: int = 5        # par e-mail
    login_max_failures_ip: int = 20    # par adresse IP (plusieurs e-mails essayés)
    login_window_minutes: int = 15

    allowed_origins: str = ""  # adresses d'interfaces autorisées en plus (séparées par des virgules)
    # Lien avec StockMaster : adresse de son API et secret partagé (identique à DATAVISION_SECRET). Vide = désactivé.
    stockmaster_url: str = ""
    stockmaster_secret: str = ""

    # Lien avec ClientFlow : même principe, avec un autre secret
    clientflow_url: str = ""
    clientflow_secret: str = ""

    cron_secret: str = ""  # protège la mise à jour automatique de chaque nuit

    business_timezone: str = "America/Winnipeg"
    company_name: str = "Kamershoes Canada"
    transfer_days: int = 21  # jours entre la décision d'envoyer et l'arrivée à Winnipeg (fabrication non comprise)
    db_pooler: bool | None = None  # pooler de Neon ou Supabase en ligne. Vide = détection automatique

    @field_validator("database_url", "practice_database_url")
    @classmethod
    def use_asyncpg(cls, v: str) -> str:
        """Accepte l'adresse telle que Neon la donne et l'adapte au pilote asyncpg."""
        v = v.strip()
        for prefix in ("postgresql://", "postgres://"):
            if v.startswith(prefix):
                v = "postgresql+asyncpg://" + v[len(prefix):]
        if "?" in v:
            base, query = v.split("?", 1)
            params = [("ssl=" + p.split("=", 1)[1]) if p.startswith("sslmode=") else p
                      for p in query.split("&") if p and not p.startswith("channel_binding")]
            v = base + ("?" + "&".join(params) if params else "")
        return v

    @model_validator(mode="after")
    def choose_database(self):
        if self.practice:
            if not self.practice_database_url:
                raise ValueError("Base d'entraînement absente : lance d'abord  python setup_practice.py")
            self.database_url = self.practice_database_url
        return self

    @model_validator(mode="after")
    def refuse_weak_secret_online(self):
        if os.environ.get("VERCEL") and (self.secret_key == "change-moi" or len(self.secret_key) < 32):
            raise ValueError("SECRET_KEY absente ou trop courte : ajoute-la dans les variables d'environnement Vercel")
        return self

    @property
    def practice(self) -> bool:
        return self.datavision_db == "entrainement"

    @property
    def cors_origins(self) -> list[str]:
        # 5175 : StockMaster utilise 5173 et ClientFlow 5174
        local = ["http://localhost:5175", "http://127.0.0.1:5175"]
        return local + [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def use_db_pooler(self) -> bool:
        if self.db_pooler is not None:
            return self.db_pooler
        return "pooler.supabase.com" in self.database_url or "-pooler." in self.database_url or bool(os.environ.get("VERCEL"))


settings = Settings()
