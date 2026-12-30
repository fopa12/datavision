"""
Copie tes comptes dans la base d'entraînement : python copy_accounts.py
Tu te connectes ensuite aux deux bases avec le même e-mail et le même mot de passe.
Aucun mot de passe n'est demandé ni affiché : seule son empreinte est copiée, d'une base de ce PC à l'autre.
"""
import asyncio
from pathlib import Path

import asyncpg
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

COLUMNS = "id, email, full_name, hashed_password, role, language, is_active, created_at"


async def main():
    values = dotenv_values(Path(__file__).resolve().parent / ".env")
    if not values.get("PRACTICE_DATABASE_URL"):
        raise SystemExit("ARRÊT : base d'entraînement absente. Lance d'abord : python setup_practice.py")
    urls = [make_url(values[name]) for name in ("DATABASE_URL", "PRACTICE_DATABASE_URL")]
    if any(u.host not in ("127.0.0.1", "localhost") for u in urls):
        raise SystemExit("ARRÊT : une des deux bases est en ligne. Je ne touche à rien.")
    if urls[1].database != "datavision_entrainement":
        raise SystemExit("ARRÊT : la deuxième base n'est pas la base d'entraînement.")
    real, practice = [await asyncpg.connect(host=u.host, port=u.port or 5432, user=u.username, password=u.password,
                                            database=u.database, ssl=False, timeout=15) for u in urls]
    try:
        users = await real.fetch(f"SELECT {COLUMNS} FROM users ORDER BY id")
        if not users:
            raise SystemExit("Aucun compte dans la vraie base. Lance d'abord : python -m app.create_admin")
        async with practice.transaction():
            # Les fichiers et rapports d'essai appartiennent aux anciens comptes d'entraînement : ils partent avec eux
            await practice.execute("TRUNCATE users RESTART IDENTITY CASCADE")
            marks = ", ".join(f"${i + 1}" for i in range(len(COLUMNS.split(", "))))
            await practice.executemany(f"INSERT INTO users ({COLUMNS}) VALUES ({marks})", [tuple(u) for u in users])
            await practice.execute("SELECT setval(pg_get_serial_sequence('users', 'id'), (SELECT max(id) FROM users))")
    finally:
        await real.close()
        await practice.close()
    print(f"TOUT EST BON : {len(users)} compte(s) copié(s). Même e-mail et même mot de passe dans les deux bases.")


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
