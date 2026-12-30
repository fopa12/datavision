"""
Créer un compte administrateur.
Lancer depuis le dossier backend :  python -m app.create_admin
"""
import asyncio
import getpass

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select

from app.database import SessionLocal, engine
from app.models import Role, User
from app.security import hash_password, password_problem


async def main():
    print("=== Création d'un compte administrateur DataVision ===")
    try:
        email = validate_email(input("E-mail : ").strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        print("Adresse e-mail invalide. Rien n'a été créé.")
        return
    full_name = input("Nom complet : ").strip()
    if len(full_name) < 2:
        print("Nom trop court. Rien n'a été créé.")
        return
    password = getpass.getpass("Mot de passe (8 caractères minimum, il ne s'affiche pas) : ")
    if problem := password_problem(password):
        print(f"{problem}. Rien n'a été créé.")
        return
    if getpass.getpass("Retape le mot de passe : ") != password:
        print("Les deux mots de passe ne correspondent pas. Rien n'a été créé.")
        return

    async with SessionLocal() as session:
        if await session.scalar(select(User).where(func.lower(User.email) == email)):
            print("Un compte existe déjà avec cet e-mail.")
        else:
            session.add(User(email=email, full_name=full_name, role=Role.ADMIN,
                             hashed_password=hash_password(password)))
            await session.commit()
            print(f"Compte admin créé pour {email}")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
