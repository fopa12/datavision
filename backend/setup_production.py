"""
Prépare la mise en ligne : python setup_production.py
Crée quatre fichiers, qui ne vont jamais sur GitHub :
- production.sql : les tables, le calendrier et ton compte administrateur, à coller dans l'éditeur SQL de Neon ;
- production-datavision.env, production-stockmaster.env et production-clientflow.env : les secrets de chaque
  application, à coller dans Vercel. Ils sont neufs : ceux de ton PC ne servent pas en ligne.
Rien n'est envoyé sur Internet par ce script, et ton mot de passe n'y est écrit que haché (bcrypt).
"""
import getpass
import io
import secrets
from contextlib import redirect_stdout
from pathlib import Path

from alembic import command
from alembic.config import Config
from email_validator import EmailNotValidError, validate_email

from app.security import hash_password, password_problem

BACKEND = Path(__file__).resolve().parent
SQL = BACKEND / "production.sql"
FILES = {name: BACKEND / f"production-{name}.env" for name in ("datavision", "stockmaster", "clientflow")}
STOCKMASTER_URL = "https://stockmaster-chi.vercel.app"
CLIENTFLOW_URL = "https://kamershoes-clientflow-api.vercel.app"


def quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def tables() -> str:
    """Le SQL exact de la migration Alembic, sans se connecter à une base."""
    out = io.StringIO()
    config = Config(str(BACKEND / "alembic.ini"), output_buffer=out)
    with redirect_stdout(io.StringIO()):
        command.upgrade(config, "head", sql=True)
    sql = out.getvalue().strip()
    assert sql.startswith("BEGIN;") and sql.endswith("COMMIT;"), "SQL inattendu"
    return sql.removesuffix("COMMIT;")


def write(name: str, **values: str) -> None:
    FILES[name].write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
    print(f"{FILES[name].name} : créé")


def main():
    print("=== Ton compte administrateur pour la version en ligne ===")
    try:
        email = validate_email(input("E-mail : ").strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        raise SystemExit("Adresse e-mail invalide. Relance la commande.")
    name = input("Nom complet : ").strip()
    if not 2 <= len(name) <= 150:
        raise SystemExit("Nom trop court ou trop long. Relance la commande.")
    password = getpass.getpass("Nouveau mot de passe, différent de celui de ton PC (il ne s'affiche pas) : ")
    if problem := password_problem(password):
        raise SystemExit(f"{problem}. Relance la commande.")
    if getpass.getpass("Retape le mot de passe : ") != password:
        raise SystemExit("Les deux mots de passe ne correspondent pas. Relance la commande.")

    admin = ("INSERT INTO users (email, hashed_password, full_name, role, language, is_active) "
             f"VALUES ({quote(email)}, {quote(hash_password(password))}, {quote(name)}, 'admin', 'fr', true);")
    SQL.write_text(f"{tables()}\n{admin}\n\nCOMMIT;\n", encoding="utf-8")
    print("production.sql : créé")

    if any(path.exists() for path in FILES.values()):
        print("Les fichiers de secrets existent déjà, je les garde")
        print("Pour en faire de nouveaux, supprime d'abord les trois fichiers production-….env")
    else:
        stockmaster, clientflow, customers = (secrets.token_urlsafe(48) for _ in range(3))
        write("datavision", DATABASE_URL="COLLE-ICI-L-ADRESSE-DE-NEON", SECRET_KEY=secrets.token_urlsafe(48), CRON_SECRET=secrets.token_urlsafe(48),
              STOCKMASTER_URL=STOCKMASTER_URL, STOCKMASTER_SECRET=stockmaster, CLIENTFLOW_URL=CLIENTFLOW_URL, CLIENTFLOW_SECRET=clientflow)
        # La clé des clients va dans les deux applications, jamais dans DataVision : il ne peut pas retrouver un e-mail
        write("stockmaster", DATAVISION_SECRET=stockmaster, CUSTOMER_KEY_SECRET=customers)
        write("clientflow", DATAVISION_SECRET=clientflow, CUSTOMER_KEY_SECRET=customers)
    print("Ne montre jamais ces quatre fichiers, même en capture d'écran.")


if __name__ == "__main__":
    main()
