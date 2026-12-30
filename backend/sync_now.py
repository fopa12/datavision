"""Met DataVision à jour : python sync_now.py  (StockMaster et ClientFlow doivent être démarrés)"""
import asyncio

from sqlalchemy import text

from app.database import SessionLocal, engine
from app.models import RunStatus
from app.services import clientflow, stockmaster

SUMMARY = """
    SELECT count(DISTINCT sale_ref) AS ventes, coalesce(sum(quantity), 0) AS articles,
           coalesce(sum(revenue), 0) AS ca, coalesce(sum(profit), 0) AS benefice
    FROM sales WHERE status = 'confirmed'"""
DEALS = """
    SELECT count(*) FILTER (WHERE stage NOT IN ('won', 'lost')) AS ouvertes,
           coalesce(sum(amount) FILTER (WHERE stage NOT IN ('won', 'lost')), 0) AS montant,
           count(*) FILTER (WHERE stage = 'won') AS gagnees, count(*) FILTER (WHERE stage = 'lost') AS perdues
    FROM deals"""
PEOPLE = """
    SELECT count(*) AS clients, count(*) FILTER (WHERE language IS NOT NULL) AS crm,
           count(*) FILTER (WHERE EXISTS (SELECT 1 FROM sales s WHERE s.customer_id = c.id AND s.status = 'confirmed')) AS acheteurs,
           count(*) FILTER (WHERE language IS NOT NULL AND EXISTS (SELECT 1 FROM sales s WHERE s.customer_id = c.id)) AS relies
    FROM customers c"""


async def main():
    async with SessionLocal() as session:
        failed = False
        for label, source in (("StockMaster", stockmaster), ("ClientFlow ", clientflow)):
            run = await source.sync(session)
            failed |= run.status == RunStatus.FAILED
            print(f"{label} : " + (f"ÉCHEC : {run.message}" if run.status == RunStatus.FAILED else
                                   f"OK, {run.message} (écartées : {run.rows_rejected})"))
        sales = (await session.execute(text(SUMMARY))).one()
        deals = (await session.execute(text(DEALS))).one()
        people = (await session.execute(text(PEOPLE))).one()
    await engine.dispose()
    print(f"\nVentes confirmées : {sales.ventes} ({sales.articles} articles)")
    print(f"Chiffre d'affaires avant taxes : {sales.ca} $, bénéfice brut : {sales.benefice} $")
    print(f"Ventes en cours : {deals.ouvertes} pour {deals.montant} $ ; gagnées : {deals.gagnees}, perdues : {deals.perdues}")
    print(f"Clients anonymes : {people.clients}, dont {people.acheteurs} acheteur(s) ; "
          f"{people.relies} reconnu(s) dans les deux applications")
    print("\n" + ("Une application n'a pas pu être lue : ses anciennes données sont gardées." if failed else "TOUT EST BON"))


if __name__ == "__main__":
    asyncio.run(main())
