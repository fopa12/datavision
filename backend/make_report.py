"""
Crée un rapport PDF en français et en anglais, dans le dossier « donnees » :
    python make_report.py                          (du 1er du mois à aujourd'hui)
    python make_report.py 2026-07-01 2026-12-30
"""
import asyncio
import sys
from datetime import date
from pathlib import Path

from app.config import settings
from app.database import SessionLocal, engine
from app.services import analytics, quality, report_pdf, reports

FOLDER = Path(__file__).resolve().parent / "donnees"  # jamais envoyé sur GitHub


async def main(start: date, end: date):
    if start > end:
        raise SystemExit("Le premier jour doit être avant le dernier.")
    async with SessionLocal() as session:
        await quality.run_check(session)
        figures = await reports.collect(session, analytics.Period(start, end))
    await engine.dispose()
    FOLDER.mkdir(exist_ok=True)
    print("Base :", "ENTRAÎNEMENT (ventes fictives)" if settings.practice else "RÉELLE")
    for lang in ("fr", "en"):
        path = FOLDER / f"rapport-{start}-{end}-{'fictif-' if settings.practice else ''}{lang}.pdf"
        path.write_bytes(report_pdf.build(report_pdf.default_title(start, end, lang), start, end, figures, lang))
        print("Créé :", path)


if __name__ == "__main__":
    today = analytics.today()
    try:
        first, last = (date.fromisoformat(a) for a in sys.argv[1:3]) if len(sys.argv) > 2 else (today.replace(day=1), today)
    except ValueError:
        raise SystemExit("Écris les dates comme ceci : 2026-07-01 2026-12-30")
    asyncio.run(main(first, last))
