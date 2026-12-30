"""Contrôle la qualité des données : python check_quality.py"""
import asyncio
from collections import defaultdict

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal, engine
from app.models import QualityIssue
from app.services import quality


async def main():
    print("Base :", "ENTRAÎNEMENT (ventes fictives)" if settings.practice else "RÉELLE")
    async with SessionLocal() as session:
        run = await quality.run_check(session)
        issues = (await session.scalars(select(QualityIssue).where(QualityIssue.run_id == run.id).order_by(QualityIssue.id))).all()
    await engine.dispose()
    groups = defaultdict(list)
    for issue in issues:
        title, detail = quality.describe(issue, "fr")
        groups[title].append(f"{issue.reference} : {detail}")
    print(f"Lignes de vente contrôlées : {run.rows_read}")
    if run.rows_read:
        print(f"Sans rien à signaler : {quality.score(run)} %")
    for title, lines in groups.items():
        print(f"\n{title} ({len(lines)})")
        for line in lines[:5]:
            print("  -", line)
        if len(lines) > 5:
            print(f"  … et {len(lines) - 5} autre(s)")
    print("\n" + (f"{len(issues)} point(s) à vérifier. Rien n'a été modifié." if issues else "TOUT EST BON : rien à signaler."))


if __name__ == "__main__":
    asyncio.run(main())
